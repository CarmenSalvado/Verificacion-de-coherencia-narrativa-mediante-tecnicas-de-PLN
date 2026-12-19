#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import math
import re
import sys
import time
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

from openai import OpenAI

RAIZ_PROYECTO = Path(__file__).resolve().parents[1]
if str(RAIZ_PROYECTO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROYECTO))

from configuracion.config import (
    GUARDAR_LOGS,
    ARG_COUNTERFACTUALS_APPEND_SALIDA,
    ARG_COUNTERFACTUALS_CHUNK_CHARS,
    ARG_COUNTERFACTUALS_ESCRITURA_INCREMENTAL,
    ARG_COUNTERFACTUALS_INCLUIR_CHUNKS_RAPTOR,
    ARG_COUNTERFACTUALS_MAX_POR_CAPITULO,
    ARG_COUNTERFACTUALS_MAX_SPAN_CHARS,
    ARG_COUNTERFACTUALS_MAX_TOKENS,
    ARG_COUNTERFACTUALS_TEMPERATURA,
    ARG_COUNTERFACTUALS_TOP_K,
    ARG_COUNTERFACTUALS_USAR_BD_RAPTOR,
    CARPETA_SALIDAS_ARGUMENTAL,
    DEFAULT_API_KEY,
    DEFAULT_BASE_URL,
    MODELO_COUNTERFACTUALS_ARGUMENTALES,
    MONGO_COLECCION_LIBROS,
    MONGO_DATABASE,
    MONGO_URI,
    RAPTOR_EMBEDDING_MODEL_NAME,
)
from configuracion.prompts.prompts_counterfactuals import (
    PROMPT_COUNTERFACTUALS_ARGUMENTALES,
)
from BD.base_factual import cargar_documento_libro as cargar_documento_mongodb
from BD.base_resumenes import resumenes_desde_arbol
from factual.generar_counterfactuals import (
    anexar_jsonl,
    crear_cliente_openai,
    json_compacto,
    llamar_llm_json_con_traza,
)
from funciones_RAPTOR.inspect_raptor_summaries import load_tree
from funciones_RAPTOR.raptor_init import LocalSBertEmbeddingModel, choose_embedding_device


@dataclass(frozen=True)
class ChapterChunk:
    chunk_id: str
    text: str
    char_start: int
    char_end: int


def leer_textos_capitulos(carpeta_capitulos: Path) -> dict[int, str]:
    if not carpeta_capitulos.exists():
        raise FileNotFoundError(f"No existe la carpeta de capitulos: {carpeta_capitulos}")

    textos: dict[int, str] = {}
    for ruta in sorted(carpeta_capitulos.glob("cap*.txt")):
        if not ruta.is_file():
            continue
        coincidencia = re.search(r"(\d+)", ruta.stem)
        if coincidencia:
            textos[int(coincidencia.group(1))] = ruta.read_text(encoding="utf-8")
    if not textos:
        raise FileNotFoundError(f"No hay archivos cap*.txt en {carpeta_capitulos}")
    return textos


def carpeta_raptor_por_defecto(nombre_libro: str) -> Path:
    return CARPETA_SALIDAS_ARGUMENTAL / nombre_libro / "raptor_incremental"


def cargar_documento_libro(nombre_libro: str) -> dict[str, Any]:
    return cargar_documento_mongodb(
        nombre_libro=nombre_libro,
        mongo_uri=MONGO_URI,
        database_name=MONGO_DATABASE,
        collection_name=MONGO_COLECCION_LIBROS,
    )


def cargar_nodos_raptor_previos_bd(
    documento: dict[str, Any],
    capitulo_actual: int,
    *,
    incluir_chunks: bool = False,
) -> list[dict[str, Any]]:
    hasta_capitulo = capitulo_actual - 1
    if hasta_capitulo <= 0:
        return []
    clave = f"hasta_cap{hasta_capitulo}"
    bateria = ((documento.get("resumenes_incrementales") or {}).get(clave)) or {}
    campo = "nodos" if incluir_chunks else "resumenes"
    nodos = bateria.get(campo) or []
    if not isinstance(nodos, list):
        return []
    return filtrar_nodos_raptor(nodos, incluir_chunks=incluir_chunks)


def ruta_manifest_raptor(carpeta_raptor: Path) -> Path:
    return carpeta_raptor / "baterias_raptor.jsonl"


def buscar_ruta_raptor_en_manifest(
    carpeta_raptor: Path,
    hasta_capitulo: int,
) -> Path | None:
    clave = f"hasta_cap{hasta_capitulo}"
    manifest = ruta_manifest_raptor(carpeta_raptor)
    if not manifest.exists():
        return None

    for linea in manifest.read_text(encoding="utf-8").splitlines():
        if not linea.strip():
            continue
        try:
            registro = json.loads(linea)
        except json.JSONDecodeError:
            continue
        if registro.get("bateria") != clave and registro.get("hasta_capitulo") != hasta_capitulo:
            continue
        ruta = Path(str(registro.get("ruta_raptor") or ""))
        if ruta.exists():
            return ruta
        ruta_relativa = carpeta_raptor / ruta
        if ruta_relativa.exists():
            return ruta_relativa
    return None


def buscar_ruta_raptor_local(carpeta_raptor: Path, hasta_capitulo: int) -> Path:
    clave = f"hasta_cap{hasta_capitulo}"
    desde_manifest = buscar_ruta_raptor_en_manifest(carpeta_raptor, hasta_capitulo)
    if desde_manifest is not None:
        return desde_manifest

    candidatos = [
        *sorted((carpeta_raptor / clave).glob("*.pkl")),
        *sorted((carpeta_raptor / clave).glob("**/*.pkl")),
        *sorted(carpeta_raptor.glob(f"{clave}.pkl")),
        *sorted(carpeta_raptor.glob(f"*_{clave}.pkl")),
        *sorted(carpeta_raptor.glob(f"**/{clave}.pkl")),
        *sorted(carpeta_raptor.glob(f"**/*_{clave}.pkl")),
    ]
    unicos = []
    vistos = set()
    for candidato in candidatos:
        if not candidato.is_file():
            continue
        resuelto = candidato.resolve()
        if resuelto in vistos:
            continue
        vistos.add(resuelto)
        unicos.append(candidato)

    if len(unicos) == 1:
        return unicos[0]
    if not unicos:
        raise FileNotFoundError(
            f"No existe RAPTOR local para {clave} en {carpeta_raptor}. "
            "Esperaba baterias_raptor.jsonl o un .pkl bajo esa carpeta."
        )
    raise ValueError(
        f"RAPTOR local ambiguo para {clave} en {carpeta_raptor}: "
        + ", ".join(str(ruta) for ruta in unicos)
    )


def cargar_nodos_raptor_previos_local(
    nombre_libro: str,
    carpeta_raptor: Path,
    capitulo_actual: int,
    *,
    incluir_chunks: bool = False,
) -> list[dict[str, Any]]:
    hasta_capitulo = capitulo_actual - 1
    if hasta_capitulo <= 0:
        return []

    ruta_raptor = buscar_ruta_raptor_local(carpeta_raptor, hasta_capitulo)
    tree = load_tree(ruta_raptor)
    bateria = resumenes_desde_arbol(
        tree,
        nombre_libro=nombre_libro,
        ruta_arbol=ruta_raptor,
        hasta_capitulo=hasta_capitulo,
    )
    campo = "nodos" if incluir_chunks else "resumenes"
    nodos = bateria.get(campo) or []
    if not isinstance(nodos, list):
        return []
    return filtrar_nodos_raptor(nodos, incluir_chunks=incluir_chunks)


def es_nodo_hoja_raptor(nodo: dict[str, Any]) -> bool:
    return nodo.get("kind") == "chunk" or nodo.get("layer") == 0


def filtrar_nodos_raptor(
    nodos: list[Any],
    *,
    incluir_chunks: bool,
) -> list[dict[str, Any]]:
    filtrados = []
    for nodo in nodos:
        if not isinstance(nodo, dict):
            continue
        if not incluir_chunks and es_nodo_hoja_raptor(nodo):
            continue
        filtrados.append(nodo)
    return filtrados


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return float("-inf")
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return float("-inf")
    return dot / (norm_a * norm_b)


def embedding_texto(modelo_embeddings: LocalSBertEmbeddingModel, texto: str) -> list[float]:
    vector = modelo_embeddings.create_embedding(texto)
    if hasattr(vector, "tolist"):
        vector = vector.tolist()
    return [float(valor) for valor in vector]


def top_k_nodos(
    nodos: list[dict[str, Any]],
    query_embedding: list[float],
    k: int,
) -> list[dict[str, Any]]:
    candidatos = []
    for nodo in nodos:
        embedding = nodo.get("embedding")
        if not isinstance(embedding, list):
            continue
        try:
            vector = [float(valor) for valor in embedding]
        except (TypeError, ValueError):
            continue
        candidatos.append(
            {
                **nodo,
                "similarity": cosine_similarity(query_embedding, vector),
            }
        )
    return sorted(candidatos, key=lambda item: item["similarity"], reverse=True)[:k]


def id_nodo_raptor(nodo: dict[str, Any], indice: int) -> str:
    node_id = str(nodo.get("node_id") or "").strip()
    if node_id:
        return node_id
    return f"raptor_summary_{indice:02d}"


def serializar_nodo_prompt(nodo: dict[str, Any], indice: int) -> dict[str, Any]:
    texto = " ".join(str(nodo.get("text") or "").split())
    return {
        "id": id_nodo_raptor(nodo, indice),
        "kind": nodo.get("kind", ""),
        "layer": nodo.get("layer", ""),
        "node_index": nodo.get("node_index", ""),
        "similarity": nodo.get("similarity", ""),
        "text": texto,
    }


def dividir_capitulo_en_chunks(
    texto: str,
    capitulo: int,
    *,
    max_chars: int,
) -> list[ChapterChunk]:
    if max_chars <= 0 or len(texto) <= max_chars:
        return [
            ChapterChunk(
                chunk_id=f"ch{capitulo:02d}_chunk_01",
                text=texto,
                char_start=0,
                char_end=len(texto),
            )
        ]

    chunks: list[ChapterChunk] = []
    inicio = 0
    indice = 1
    while inicio < len(texto):
        objetivo = min(len(texto), inicio + max_chars)
        fin = objetivo
        if objetivo < len(texto):
            minimo = inicio + max(1, max_chars // 2)
            corte = texto.rfind("\n\n", minimo, objetivo)
            if corte != -1:
                fin = corte + 2
            else:
                corte = texto.rfind("\n", minimo, objetivo)
                if corte != -1:
                    fin = corte + 1
        if fin <= inicio:
            fin = objetivo

        chunks.append(
            ChapterChunk(
                chunk_id=f"ch{capitulo:02d}_chunk_{indice:02d}",
                text=texto[inicio:fin],
                char_start=inicio,
                char_end=fin,
            )
        )
        inicio = fin
        indice += 1
    return chunks


def serializar_chunk_prompt(chunk: ChapterChunk) -> dict[str, str]:
    return {
        "chunk_id": chunk.chunk_id,
        "text": chunk.text,
    }


def construir_argcf_id(book_id: str, chapter: int, indice_capitulo: int) -> str:
    return f"{book_id}_ch{chapter:02d}_argcf_{indice_capitulo:02d}"


def normalizar_espacios(texto: str) -> str:
    return " ".join(texto.split())


def texto_candidato_valido(original: str, modificado: str, max_span_chars: int) -> bool:
    if not original or not modificado:
        return False
    if original.casefold() == modificado.casefold():
        return False
    if len(original) > max_span_chars or len(modificado) > max_span_chars:
        return False
    return True


def patron_whitespace_flexible(texto: str) -> re.Pattern[str]:
    partes = re.split(r"\s+", texto.strip())
    patron = r"\s+".join(re.escape(parte) for parte in partes if parte)
    return re.compile(patron)


def encontrar_span_unico(chunk_text: str, original: str) -> tuple[int, int, str] | None:
    coincidencias = []
    inicio = 0
    while True:
        posicion = chunk_text.find(original, inicio)
        if posicion == -1:
            break
        coincidencias.append((posicion, posicion + len(original)))
        inicio = posicion + len(original)

    if len(coincidencias) == 1:
        start, end = coincidencias[0]
        return start, end, chunk_text[start:end]
    if len(coincidencias) > 1:
        return None

    patron = patron_whitespace_flexible(original)
    coincidencias = [(match.start(), match.end()) for match in patron.finditer(chunk_text)]
    if len(coincidencias) != 1:
        return None

    start, end = coincidencias[0]
    return start, end, chunk_text[start:end]


def normalizar_candidato_argumental(
    item: dict[str, Any],
    *,
    book_id: str,
    capitulo: int,
    indice_capitulo: int,
    chunks_por_id: dict[str, ChapterChunk],
    resumenes_por_id: set[str],
    max_span_chars: int,
) -> tuple[dict[str, Any] | None, str]:
    chunk_id = str(item.get("chunk_id") or "").strip()
    chunk = chunks_por_id.get(chunk_id)
    if chunk is None:
        return None, "invalid_chunk_id"

    original = str(item.get("original_text") or "").strip()
    modificado = normalizar_espacios(str(item.get("modified_text") or ""))
    if not texto_candidato_valido(original, modificado, max_span_chars):
        return None, "invalid_patch_text"

    summary_id = str(item.get("previous_summary_used") or "").strip()
    if summary_id not in resumenes_por_id:
        return None, "invalid_previous_summary_used"

    span = encontrar_span_unico(chunk.text, original)
    if span is None:
        return None, "span_not_unique_or_missing_in_chunk"

    inicio_relativo, fin_relativo, original_exacto = span
    if len(original_exacto) > max_span_chars:
        return None, "invalid_patch_text"

    char_start = chunk.char_start + inicio_relativo
    char_end = chunk.char_start + fin_relativo
    cf_id = construir_argcf_id(book_id, capitulo, indice_capitulo)
    return {
        "cf_id": cf_id,
        "book_id": book_id,
        "chapter": capitulo,
        "type": "argumental",
        "counterfactual_fact": {
            "type": "argumental",
            "chunk_id": chunk_id,
            "previous_summary_used": summary_id,
        },
        "previous_summary_used": summary_id,
        "chunk_id": chunk_id,
        "patch": {
            "target_field": "text",
            "chunk_id": chunk_id,
            "original_text": original_exacto,
            "modified_text": modificado,
            "char_start": char_start,
            "char_end": char_end,
        },
        "reason": str(item.get("reason") or "").strip(),
    }, "ok"


def escribir_log_argumental(
    carpeta_logs: Path | None,
    *,
    capitulo: int,
    payload: dict[str, Any],
) -> None:
    if not GUARDAR_LOGS or carpeta_logs is None:
        return
    carpeta_logs.mkdir(parents=True, exist_ok=True)
    ruta = carpeta_logs / f"argcf_{capitulo}_{uuid4().hex[:8]}.json"
    ruta.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def generar_counterfactuals_argumentales(
    *,
    nombre_libro: str,
    textos_capitulos: dict[int, str],
    documento_raptor: dict[str, Any] | None = None,
    carpeta_raptor: Path | None = None,
    usar_bd_raptor: bool = False,
    cliente: OpenAI,
    modelo_embeddings: LocalSBertEmbeddingModel,
    modelo: str,
    temperatura: float,
    max_tokens: int,
    top_k: int = ARG_COUNTERFACTUALS_TOP_K,
    max_por_capitulo: int = ARG_COUNTERFACTUALS_MAX_POR_CAPITULO,
    chunk_chars: int = ARG_COUNTERFACTUALS_CHUNK_CHARS,
    max_span_chars: int = ARG_COUNTERFACTUALS_MAX_SPAN_CHARS,
    desde: int | None = None,
    hasta: int | None = None,
    incluir_chunks_raptor: bool = ARG_COUNTERFACTUALS_INCLUIR_CHUNKS_RAPTOR,
    al_terminar_capitulo: Callable[[int, list[dict[str, Any]]], None] | None = None,
    carpeta_logs: Path | None = None,
    modelo_log: str = "",
    base_url_log: str = "",
) -> list[dict[str, Any]]:
    resultado: list[dict[str, Any]] = []
    capitulos = sorted(textos_capitulos)

    for capitulo in capitulos:
        if desde is not None and capitulo < desde:
            continue
        if hasta is not None and capitulo > hasta:
            break
        if capitulo <= 1:
            print(f"[argumental_llm] cap{capitulo}: sin capitulos previos, omitido", flush=True)
            continue

        texto_capitulo = textos_capitulos[capitulo]
        if usar_bd_raptor:
            if documento_raptor is None:
                raise ValueError("usar_bd_raptor=True requiere documento_raptor.")
            nodos_previos = cargar_nodos_raptor_previos_bd(
                documento_raptor,
                capitulo,
                incluir_chunks=incluir_chunks_raptor,
            )
        else:
            if carpeta_raptor is None:
                raise ValueError("usar_bd_raptor=False requiere carpeta_raptor.")
            try:
                nodos_previos = cargar_nodos_raptor_previos_local(
                    nombre_libro,
                    carpeta_raptor,
                    capitulo,
                    incluir_chunks=incluir_chunks_raptor,
                )
            except FileNotFoundError as error:
                print(f"[argumental_llm] cap{capitulo}: {error}; omitido", flush=True)
                continue
        if not nodos_previos:
            print(
                f"[argumental_llm] cap{capitulo}: sin RAPTOR hasta cap{capitulo - 1}, omitido",
                flush=True,
            )
            continue

        print(
            f"[argumental_llm] cap{capitulo}: recuperando top {top_k} "
            f"de {len(nodos_previos)} nodos RAPTOR previos",
            flush=True,
        )
        query_embedding = embedding_texto(modelo_embeddings, texto_capitulo)
        seleccionados = top_k_nodos(nodos_previos, query_embedding, top_k)
        if not seleccionados:
            print(
                f"[argumental_llm] cap{capitulo}: sin nodos RAPTOR con embedding valido, omitido",
                flush=True,
            )
            continue
        resumenes_prompt = [
            serializar_nodo_prompt(nodo, indice)
            for indice, nodo in enumerate(seleccionados, start=1)
        ]
        resumenes_por_id = {str(resumen["id"]) for resumen in resumenes_prompt}
        chunks = dividir_capitulo_en_chunks(
            texto_capitulo,
            capitulo,
            max_chars=chunk_chars,
        )
        chunks_por_id = {chunk.chunk_id: chunk for chunk in chunks}

        already_selected_json = "[]"
        previous_summaries_json = json_compacto(resumenes_prompt)
        current_chunks_json = json_compacto(
            [serializar_chunk_prompt(chunk) for chunk in chunks]
        )
        prompt = PROMPT_COUNTERFACTUALS_ARGUMENTALES.format(
            chapter=capitulo,
            previous_chapter=capitulo - 1,
            top_k=top_k,
            max_candidates=max_por_capitulo,
            already_selected_json=already_selected_json,
            previous_summaries_json=previous_summaries_json,
            current_chunks_json=current_chunks_json,
        )
        prompt_section_chars = {
            "previous_summaries_json": len(previous_summaries_json),
            "current_chunks_json": len(current_chunks_json),
            "total": len(prompt),
        }

        print(
            f"[argumental_llm] cap{capitulo}: llamando LLM con "
            f"{len(chunks)} chunks, {len(seleccionados)} resumenes, "
            f"prompt={len(prompt)} chars",
            flush=True,
        )
        inicio_llm = time.monotonic()
        logs_peticiones: list[dict[str, Any]] = []
        rechazos_capitulo: Counter[str] = Counter()
        candidatos_capitulo: list[dict[str, Any]] = []
        try:
            respuesta, traza_llm = llamar_llm_json_con_traza(
                cliente,
                modelo,
                prompt,
                temperatura=temperatura,
                max_tokens=max_tokens,
            )
        except Exception as error:
            duracion_llm = time.monotonic() - inicio_llm
            logs_peticiones.append(
                {
                    "prompt": prompt,
                    "prompt_chars": len(prompt),
                    "prompt_section_chars": prompt_section_chars,
                    "max_tokens": max_tokens,
                    "duration_seconds": round(duracion_llm, 3),
                    "error_type": type(error).__name__,
                    "error": str(error),
                }
            )
            escribir_log_argumental(
                carpeta_logs / f"cap{capitulo}" if carpeta_logs is not None else None,
                capitulo=capitulo,
                payload={
                    "chapter_number": capitulo,
                    "model": modelo_log,
                    "base_url": base_url_log,
                    "requests": logs_peticiones,
                    "accepted": 0,
                    "rejection_counts": {},
                    "counterfactuals": [],
                },
            )
            print(
                f"[argumental_llm] cap{capitulo}: error LLM tras "
                f"{duracion_llm:.1f}s: {type(error).__name__}: {error}",
                flush=True,
            )
            continue

        duracion_llm = time.monotonic() - inicio_llm
        items = respuesta.get("candidates", [])
        if not isinstance(items, list):
            items = []
        print(
            f"[argumental_llm] cap{capitulo}: LLM respondio en "
            f"{duracion_llm:.1f}s con {len(items)} candidatos brutos",
            flush=True,
        )

        claves_vistas: set[tuple[str, str, str]] = set()
        for item in items:
            if not isinstance(item, dict):
                rechazos_capitulo["item_not_object"] += 1
                continue
            normalizado, motivo = normalizar_candidato_argumental(
                item,
                book_id=nombre_libro,
                capitulo=capitulo,
                indice_capitulo=len(candidatos_capitulo) + 1,
                chunks_por_id=chunks_por_id,
                resumenes_por_id=resumenes_por_id,
                max_span_chars=max_span_chars,
            )
            if normalizado is None:
                rechazos_capitulo[motivo] += 1
                continue
            clave = (
                normalizado["chunk_id"],
                normalizado["patch"]["original_text"],
                normalizado["patch"]["modified_text"],
            )
            if clave in claves_vistas:
                rechazos_capitulo["duplicate_candidate"] += 1
                continue
            claves_vistas.add(clave)
            candidatos_capitulo.append(normalizado)
            resultado.append(normalizado)
            if len(candidatos_capitulo) >= max_por_capitulo:
                break

        logs_peticiones.append(
            {
                "prompt": prompt,
                "prompt_chars": len(prompt),
                "prompt_section_chars": prompt_section_chars,
                "max_tokens": max_tokens,
                "duration_seconds": round(duracion_llm, 3),
                "parse_repaired": traza_llm["repaired"],
                "parse_error": traza_llm["parse_error"],
                "raw_response": traza_llm["raw_response"],
                "repair_response": traza_llm["repair_response"],
                "raw_candidates": items,
                "accepted_counterfactuals": candidatos_capitulo,
                "rejection_counts": dict(rechazos_capitulo),
            }
        )

        if al_terminar_capitulo is not None:
            al_terminar_capitulo(capitulo, candidatos_capitulo)

        escribir_log_argumental(
            carpeta_logs / f"cap{capitulo}" if carpeta_logs is not None else None,
            capitulo=capitulo,
            payload={
                "chapter_number": capitulo,
                "model": modelo_log,
                "base_url": base_url_log,
                "summary_battery": f"hasta_cap{capitulo - 1}",
                "raptor_source": "nodos" if incluir_chunks_raptor else "resumenes",
                "raptor_pool": len(nodos_previos),
                "raptor_top": resumenes_prompt,
                "chunk_chars": chunk_chars,
                "chunks": [
                    {
                        "chunk_id": chunk.chunk_id,
                        "char_start": chunk.char_start,
                        "char_end": chunk.char_end,
                        "text_chars": len(chunk.text),
                    }
                    for chunk in chunks
                ],
                "requests": logs_peticiones,
                "raw_candidates": len(items),
                "accepted": len(candidatos_capitulo),
                "rejection_counts": dict(rechazos_capitulo),
                "counterfactuals": candidatos_capitulo,
            },
        )

        print(
            f"[argumental_llm] cap{capitulo}: {len(candidatos_capitulo)} "
            "candidatos argumentales aceptados",
            flush=True,
        )
        if rechazos_capitulo:
            resumen_rechazos = ", ".join(
                f"{motivo}={cantidad}"
                for motivo, cantidad in rechazos_capitulo.most_common()
            )
            print(f"[argumental_llm] cap{capitulo}: descartes: {resumen_rechazos}", flush=True)

    return resultado


def generar_counterfactuals_argumentales_desde_archivo(
    *,
    nombre_libro: str,
    carpeta_capitulos: Path,
    ruta_salida: Path,
    carpeta_raptor: Path | None = None,
    usar_bd_raptor: bool = ARG_COUNTERFACTUALS_USAR_BD_RAPTOR,
    carpeta_logs: Path | None = None,
    modelo: str = MODELO_COUNTERFACTUALS_ARGUMENTALES,
    base_url: str = DEFAULT_BASE_URL,
    api_key: str = DEFAULT_API_KEY,
    temperatura: float = ARG_COUNTERFACTUALS_TEMPERATURA,
    max_tokens: int = ARG_COUNTERFACTUALS_MAX_TOKENS,
    top_k: int = ARG_COUNTERFACTUALS_TOP_K,
    max_por_capitulo: int = ARG_COUNTERFACTUALS_MAX_POR_CAPITULO,
    chunk_chars: int = ARG_COUNTERFACTUALS_CHUNK_CHARS,
    max_span_chars: int = ARG_COUNTERFACTUALS_MAX_SPAN_CHARS,
    desde: int | None = None,
    hasta: int | None = None,
    incluir_chunks_raptor: bool = ARG_COUNTERFACTUALS_INCLUIR_CHUNKS_RAPTOR,
    escritura_incremental: bool = ARG_COUNTERFACTUALS_ESCRITURA_INCREMENTAL,
    append_salida: bool = ARG_COUNTERFACTUALS_APPEND_SALIDA,
) -> dict[str, Any]:
    textos_capitulos = leer_textos_capitulos(carpeta_capitulos)
    documento_raptor = cargar_documento_libro(nombre_libro) if usar_bd_raptor else None
    if not usar_bd_raptor:
        carpeta_raptor = carpeta_raptor or carpeta_raptor_por_defecto(nombre_libro)
        if not carpeta_raptor.exists():
            raise FileNotFoundError(f"No existe la carpeta RAPTOR local: {carpeta_raptor}")
    if escritura_incremental:
        ruta_salida.parent.mkdir(parents=True, exist_ok=True)
        if not append_salida:
            ruta_salida.write_text("", encoding="utf-8")

    print(
        f"[argumental_llm] cliente LLM: modelo={modelo}, base_url={base_url}",
        flush=True,
    )
    print(
        f"[argumental_llm] embeddings: {RAPTOR_EMBEDDING_MODEL_NAME}",
        flush=True,
    )
    if usar_bd_raptor:
        print("[argumental_llm] raptor fuente: MongoDB", flush=True)
    else:
        print(f"[argumental_llm] raptor local: {carpeta_raptor}", flush=True)
    cliente = crear_cliente_openai(base_url=base_url, api_key=api_key)
    modelo_embeddings = LocalSBertEmbeddingModel(
        model_name=RAPTOR_EMBEDDING_MODEL_NAME,
        device=choose_embedding_device(),
    )
    try:
        counterfactuals = generar_counterfactuals_argumentales(
            nombre_libro=nombre_libro,
            textos_capitulos=textos_capitulos,
            documento_raptor=documento_raptor,
            carpeta_raptor=carpeta_raptor,
            usar_bd_raptor=usar_bd_raptor,
            cliente=cliente,
            modelo_embeddings=modelo_embeddings,
            modelo=modelo,
            temperatura=temperatura,
            max_tokens=max_tokens,
            top_k=top_k,
            max_por_capitulo=max_por_capitulo,
            chunk_chars=chunk_chars,
            max_span_chars=max_span_chars,
            desde=desde,
            hasta=hasta,
            incluir_chunks_raptor=incluir_chunks_raptor,
            al_terminar_capitulo=(
                (lambda _capitulo, registros: anexar_jsonl(ruta_salida, registros))
                if escritura_incremental
                else None
            ),
            carpeta_logs=carpeta_logs,
            modelo_log=modelo,
            base_url_log=base_url,
        )
    finally:
        cliente.close()

    if not escritura_incremental:
        ruta_salida.parent.mkdir(parents=True, exist_ok=True)
        ruta_salida.write_text("", encoding="utf-8")
        anexar_jsonl(ruta_salida, counterfactuals)

    return {
        "nombre_libro": nombre_libro,
        "counterfactuals": counterfactuals,
        "ruta_counterfactuals": str(ruta_salida),
        "carpeta_capitulos": str(carpeta_capitulos),
        "raptor_fuente": "mongodb" if usar_bd_raptor else "local",
        "carpeta_raptor": str(carpeta_raptor) if carpeta_raptor else "",
        "top_k": top_k,
        "max_por_capitulo": max_por_capitulo,
        "chunk_chars": chunk_chars,
        "escritura_incremental": escritura_incremental,
        "append_salida": append_salida,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Genera candidatos poisoned argumentales con RAPTOR hasta n-1 "
            "y spans locales aplicables como counterfactuals."
        )
    )
    parser.add_argument("nombre_libro", help="Nombre del libro, por ejemplo jh.")
    parser.add_argument("carpeta_capitulos", type=Path, help="Carpeta con capN.txt.")
    parser.add_argument(
        "--salida",
        type=Path,
        required=True,
        help="JSONL de candidatos argumentales compatibles con el aplicador.",
    )
    parser.add_argument(
        "--carpeta-logs",
        type=Path,
        help="Carpeta donde guardar logs JSON por capitulo.",
    )
    parser.add_argument(
        "--carpeta-raptor",
        type=Path,
        help=(
            "Carpeta local con RAPTOR incremental. Por defecto usa "
            "salidas/argumental/{nombre_libro}/raptor_incremental."
        ),
    )
    parser.add_argument(
        "--usar-bd-raptor",
        action="store_true",
        dest="usar_bd_raptor",
        default=ARG_COUNTERFACTUALS_USAR_BD_RAPTOR,
        help=(
            "Lee RAPTOR desde MongoDB en vez de usar la carpeta local."
        ),
    )
    parser.add_argument(
        "--no-usar-bd-raptor",
        action="store_false",
        dest="usar_bd_raptor",
        default=argparse.SUPPRESS,
        help=(
            "Compatibilidad: usa RAPTOR local, que ya es el valor por defecto."
        ),
    )
    parser.add_argument("--modelo", default=MODELO_COUNTERFACTUALS_ARGUMENTALES)
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--api-key", default=DEFAULT_API_KEY)
    parser.add_argument("--temperatura", type=float, default=ARG_COUNTERFACTUALS_TEMPERATURA)
    parser.add_argument("--max-tokens", type=int, default=ARG_COUNTERFACTUALS_MAX_TOKENS)
    parser.add_argument("--top-k", type=int, default=ARG_COUNTERFACTUALS_TOP_K)
    parser.add_argument("--max-por-capitulo", type=int, default=ARG_COUNTERFACTUALS_MAX_POR_CAPITULO)
    parser.add_argument("--chunk-chars", type=int, default=ARG_COUNTERFACTUALS_CHUNK_CHARS)
    parser.add_argument("--max-span-chars", type=int, default=ARG_COUNTERFACTUALS_MAX_SPAN_CHARS)
    parser.add_argument("--desde", type=int, help="Primer capitulo a procesar.")
    parser.add_argument("--hasta", type=int, help="Ultimo capitulo a procesar.")
    parser.add_argument(
        "--raptor-incluir-chunks",
        action="store_true",
        help=(
            "Recupera tambien chunks de layer 0. Por defecto se excluyen "
            "los nodos hoja copiados."
        ),
    )
    parser.add_argument(
        "--append-salida",
        action="store_true",
        help="No vacia el JSONL de salida antes de escribir.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    resultado = generar_counterfactuals_argumentales_desde_archivo(
        nombre_libro=args.nombre_libro,
        carpeta_capitulos=args.carpeta_capitulos,
        ruta_salida=args.salida,
        carpeta_raptor=args.carpeta_raptor,
        usar_bd_raptor=args.usar_bd_raptor,
        carpeta_logs=args.carpeta_logs,
        modelo=args.modelo,
        base_url=args.base_url,
        api_key=args.api_key,
        temperatura=args.temperatura,
        max_tokens=args.max_tokens,
        top_k=args.top_k,
        max_por_capitulo=args.max_por_capitulo,
        chunk_chars=args.chunk_chars,
        max_span_chars=args.max_span_chars,
        desde=args.desde,
        hasta=args.hasta,
        incluir_chunks_raptor=args.raptor_incluir_chunks,
        append_salida=args.append_salida,
    )
    print(
        json.dumps(
            {
                "counterfactuals": len(resultado["counterfactuals"]),
                "ruta_salida": resultado["ruta_counterfactuals"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
