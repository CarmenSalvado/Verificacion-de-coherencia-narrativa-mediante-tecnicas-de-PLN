from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import httpx
from openai import OpenAI

RAIZ_PROYECTO = Path(__file__).resolve().parents[1]
if str(RAIZ_PROYECTO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROYECTO))

from configuracion import config as CONFIG
from configuracion.config import (
    CARPETA_SALIDAS_ARGUMENTAL,
    CARPETA_SALIDAS_FACTUAL,
    DEFAULT_API_KEY,
    DEFAULT_BASE_URL,
    LIBRO_ACTUAL,
    METRICAS_ARGUMENTALES_MODELO,
    METRICAS_FACTUALES_MAX_TOKENS,
    METRICAS_FACTUALES_MODELO,
    METRICAS_FACTUALES_TEMPERATURA,
    MONGO_COLECCION_LIBROS,
    MONGO_DATABASE,
    MONGO_URI,
    RAPTOR_EMBEDDING_MODEL_NAME,
    RLM_CHUNK_CHARS,
)
from configuracion.prompts.prompts_evaluacion import (
    ARGUMENTAL_RAPTOR_PROMPT,
    ARGUMENTAL_BASELINE_PROMPT,
    FACTUAL_BASELINE_PROMPT,
    FACTUAL_TRIPLETS_PROMPT,
    RLM_CHUNK_COHERENCE_PROMPT,
    RLM_DYNAMIC_TEXT_COHERENCE_PROMPT,
    RLM_DYNAMIC_TRIPLETS_COHERENCE_PROMPT,
    RLM_CHUNK_TRIPLETS_COHERENCE_PROMPT,
    RLM_TEXT_QUERY_PROMPT,
    RLM_TRIPLET_QUERY_PROMPT,
)
from BD.base_resumenes import resumenes_desde_arbol
from funciones_factual.iniciar_RLM import chunk_text
from funciones_RAPTOR.inspect_raptor_summaries import load_tree
from funciones_RAPTOR.raptor_init import LocalSBertEmbeddingModel, choose_embedding_device


CATEGORIAS = "character|place|event|social_relation|object|other"

EVALUACION_TIPO = getattr(CONFIG, "EVALUACION_TIPO", "todo")
EVALUACION_DESDE_CAPITULO = getattr(CONFIG, "EVALUACION_DESDE_CAPITULO", 2)
EVALUACION_MODOS_FACTUALES = getattr(
    CONFIG,
    "EVALUACION_MODOS_FACTUALES",
    ["factual_text_only", "factual_triplets"],
)
EVALUACION_MODOS_ARGUMENTALES = getattr(
    CONFIG,
    "EVALUACION_MODOS_ARGUMENTALES",
    ["raptor_topk", "raptor_all", "text_only"],
)
EVALUACION_RLM_CAMPOS_TRIPLETAS = getattr(
    CONFIG,
    "EVALUACION_RLM_CAMPOS_TRIPLETAS",
    ["subject", "object", "relation", "evidence"],
)
EVALUACION_RLM_TOP_K_TRIPLETAS = getattr(CONFIG, "EVALUACION_RLM_TOP_K_TRIPLETAS", 40)
EVALUACION_RLM_MIN_SCORE_TRIPLETAS = getattr(
    CONFIG,
    "EVALUACION_RLM_MIN_SCORE_TRIPLETAS",
    1.0,
)
EVALUACION_RLM_TOP_K_TEXT_CHUNKS = getattr(CONFIG, "EVALUACION_RLM_TOP_K_TEXT_CHUNKS", 8)
EVALUACION_RLM_MIN_SCORE_TEXT_CHUNKS = getattr(
    CONFIG,
    "EVALUACION_RLM_MIN_SCORE_TEXT_CHUNKS",
    1.0,
)
EVALUACION_RLM_MAX_QUERIES = getattr(CONFIG, "EVALUACION_RLM_MAX_QUERIES", 8)
EVALUACION_RLM_QUERY_MAX_CHARS = getattr(CONFIG, "EVALUACION_RLM_QUERY_MAX_CHARS", 800)
EVALUACION_RLM_QUERY_REASON_MAX_CHARS = getattr(
    CONFIG,
    "EVALUACION_RLM_QUERY_REASON_MAX_CHARS",
    240,
)
EVALUACION_ARGUMENTAL_TOP_K = getattr(CONFIG, "EVALUACION_ARGUMENTAL_TOP_K", 3)
EVALUACION_RAPTOR_FUENTE = getattr(CONFIG, "EVALUACION_RAPTOR_FUENTE", "mongodb")
LLM_HTTP_TIMEOUT_NONE = getattr(CONFIG, "LLM_HTTP_TIMEOUT_NONE", True)
LLM_REQUEST_TIMEOUT_SECONDS = getattr(CONFIG, "LLM_REQUEST_TIMEOUT_SECONDS", 180.0)
LLM_CONNECT_TIMEOUT_SECONDS = getattr(CONFIG, "LLM_CONNECT_TIMEOUT_SECONDS", 20.0)

CAMPOS_TRIPLETA_RLM_CONSULTABLES = {
    "fact_id",
    "book_id",
    "chapter",
    "chapter_label",
    "subject",
    "relation",
    "object",
    "type",
    "evidence",
    "narrative_value",
    "persistence",
}

CAMPOS_TRIPLETA_RLM_PROMPT = (
    "fact_id",
    "chapter",
    "subject",
    "relation",
    "object",
    "type",
    "evidence",
    "narrative_value",
    "persistence",
    "_retrieval_score",
    "_retrieval_fields",
)

STOPWORDS_RLM = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "he",
    "her",
    "him",
    "his",
    "i",
    "in",
    "is",
    "it",
    "its",
    "of",
    "on",
    "or",
    "she",
    "that",
    "the",
    "their",
    "them",
    "they",
    "this",
    "to",
    "was",
    "were",
    "with",
}


@dataclass(frozen=True)
class ChunkCapitulo:
    chunk_id: str
    index: int
    count: int
    text: str
    char_start: int
    char_end: int


@dataclass(frozen=True)
class ChunkTextoPrevio:
    text_id: str
    chapter: int
    index: int
    count: int
    text: str
    char_start: int
    char_end: int


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def leer_texto(ruta: Path) -> str:
    return ruta.read_text(encoding="utf-8").strip()


def escribir_jsonl(ruta: Path, registro: dict[str, Any]) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open("a", encoding="utf-8") as archivo:
        archivo.write(json.dumps(registro, ensure_ascii=False) + "\n")


def guardar_prompt(carpeta: Path, nombre: str, prompt: str) -> str:
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / nombre
    ruta.write_text(prompt, encoding="utf-8")
    return str(ruta)


def extraer_json(texto: str | None) -> dict[str, Any]:
    if not texto or not texto.strip():
        raise ValueError("La respuesta del LLM esta vacia.")

    limpio = texto.strip()
    limpio = re.sub(r"^```(?:json)?\s*", "", limpio, flags=re.IGNORECASE)
    limpio = re.sub(r"\s*```$", "", limpio)
    try:
        valor = json.loads(limpio)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", limpio, re.DOTALL)
        if not match:
            raise ValueError(f"La respuesta no contiene JSON. Preview: {limpio[:500]!r}")
        valor = json.loads(match.group(0))

    if not isinstance(valor, dict):
        raise ValueError("La respuesta JSON debe ser un objeto.")
    return valor


def cliente_llm(base_url: str, api_key: str) -> OpenAI:
    timeout = (
        None
        if LLM_HTTP_TIMEOUT_NONE
        else httpx.Timeout(LLM_REQUEST_TIMEOUT_SECONDS, connect=LLM_CONNECT_TIMEOUT_SECONDS)
    )
    return OpenAI(
        base_url=base_url,
        api_key=api_key,
        http_client=httpx.Client(timeout=timeout),
    )


def llamar_llm(
    cliente: OpenAI,
    *,
    modelo: str,
    prompt: str,
    temperatura: float,
    max_tokens: int,
) -> tuple[dict[str, Any], str]:
    errores_vacios: list[str] = []
    for intento, tokens_intento in enumerate((max_tokens, max_tokens * 2), start=1):
        respuesta = cliente.chat.completions.create(
            model=modelo,
            messages=[{"role": "user", "content": prompt}],
            temperature=temperatura,
            max_tokens=tokens_intento,
        )
        choice = respuesta.choices[0]
        contenido = choice.message.content or ""
        if contenido.strip():
            return extraer_json(contenido), contenido

        try:
            response_dump = respuesta.model_dump()
        except AttributeError:
            response_dump = respuesta.dict()
        errores_vacios.append(
            "intento="
            f"{intento}; max_tokens={tokens_intento}; "
            f"finish_reason={getattr(choice, 'finish_reason', None)!r}; "
            f"usage={response_dump.get('usage')!r}; "
            f"response={json.dumps(response_dump, ensure_ascii=False)[:2000]}"
        )

        if getattr(choice, "finish_reason", None) != "length":
            break

    raise ValueError(
        "La respuesta del LLM esta vacia. " + " | ".join(errores_vacios)
    )


def capitulos_disponibles(carpeta_errores: Path) -> list[int]:
    capitulos = []
    for ruta in carpeta_errores.glob("cap*_errores.txt"):
        match = re.fullmatch(r"cap(\d+)_errores\.txt", ruta.name)
        if match:
            capitulos.append(int(match.group(1)))
    return sorted(capitulos)


def texto_capitulos_previos(carpeta_originales: Path, hasta_excluido: int) -> str:
    textos = []
    for numero in range(1, hasta_excluido):
        ruta = carpeta_originales / f"cap{numero}.txt"
        if ruta.exists():
            textos.append(f"[CAPITULO {numero}]\n{leer_texto(ruta)}")
    return "\n\n".join(textos)


def cargar_documento_libro(nombre_libro: str) -> dict[str, Any]:
    from pymongo import MongoClient

    cliente = MongoClient(MONGO_URI)
    try:
        documento = cliente[MONGO_DATABASE][MONGO_COLECCION_LIBROS].find_one(
            {"nombre_libro": nombre_libro}
        )
    finally:
        cliente.close()

    if not documento:
        raise ValueError(f"No existe documento MongoDB para el libro {nombre_libro!r}.")
    return documento


def extraer_tripletas_payload(payload: Any) -> list[dict[str, Any]]:
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return []

    candidatos = [
        payload.get("tripletas"),
        payload.get("triples"),
        payload.get("facts"),
        (payload.get("hechos") or {}).get("tripletas")
        if isinstance(payload.get("hechos"), dict)
        else None,
    ]
    for candidato in candidatos:
        if isinstance(candidato, list):
            return [item for item in candidato if isinstance(item, dict)]

    if {"chapter", "subject", "relation", "object"}.issubset(payload):
        return [payload]
    return []


def cargar_tripletas_json(ruta: Path) -> list[dict[str, Any]]:
    if not ruta.exists():
        raise FileNotFoundError(f"No existe el archivo de tripletas: {ruta}")

    if ruta.suffix.lower() == ".jsonl":
        tripletas: list[dict[str, Any]] = []
        with ruta.open(encoding="utf-8") as archivo:
            for numero_linea, linea in enumerate(archivo, start=1):
                linea = linea.strip()
                if not linea:
                    continue
                try:
                    payload = json.loads(linea)
                except json.JSONDecodeError as error:
                    raise ValueError(
                        f"{ruta}:{numero_linea}: JSON invalido en tripletas: {error}"
                    ) from error
                tripletas.extend(extraer_tripletas_payload(payload))
        return tripletas

    payload = json.loads(ruta.read_text(encoding="utf-8"))
    return extraer_tripletas_payload(payload)


def cargar_tripletas_documento(documento: dict[str, Any]) -> list[dict[str, Any]]:
    return extraer_tripletas_payload(documento)


def capitulo_desde_fact_id(fact_id: Any) -> int | None:
    match = re.search(r"_ch(\d+)_fact_", str(fact_id or ""))
    if not match:
        return None
    return int(match.group(1))


def capitulo_tripleta(tripleta: dict[str, Any]) -> int | None:
    capitulo_id = capitulo_desde_fact_id(tripleta.get("fact_id"))
    capitulo_raw = tripleta.get("chapter")
    try:
        capitulo_campo = int(capitulo_raw)
    except (TypeError, ValueError):
        capitulo_campo = None

    if capitulo_id is not None and capitulo_campo is not None:
        if capitulo_id != capitulo_campo:
            return None
        return capitulo_id
    return capitulo_id if capitulo_id is not None else capitulo_campo


CAMPOS_TRIPLETA_EXCLUIDOS_PROMPT = {
    "book_id",
    "chapter_label",
    "narrative_value",
    "persistence",
    "type",
}


def preparar_tripletas_para_prompt(
    tripletas: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    return [
        {
            campo: valor
            for campo, valor in tripleta.items()
            if campo not in CAMPOS_TRIPLETA_EXCLUIDOS_PROMPT
        }
        for tripleta in tripletas
    ]


def filtrar_tripletas_previas(
    tripletas: list[dict[str, Any]],
    capitulo_actual: int,
) -> list[dict[str, Any]]:
    resultado = []
    for tripleta in tripletas:
        capitulo = capitulo_tripleta(tripleta)
        if capitulo is not None and capitulo < capitulo_actual:
            resultado.append(tripleta)
    return resultado


def validar_tripletas_previas(
    tripletas: list[dict[str, Any]],
    capitulo_actual: int,
) -> None:
    invalidas = []
    for tripleta in tripletas:
        capitulo = capitulo_tripleta(tripleta)
        if capitulo is None or capitulo >= capitulo_actual:
            invalidas.append(str(tripleta.get("fact_id") or tripleta.get("chapter")))
    if invalidas:
        raise ValueError(
            "Tripletas no previas detectadas para capitulo "
            f"{capitulo_actual}: {', '.join(invalidas[:20])}"
        )


def normalizar_texto_rlm(valor: Any) -> str:
    texto = str(valor or "").casefold()
    texto = re.sub(r"[^a-z0-9]+", " ", texto)
    return " ".join(texto.split())


def tokens_campo_rlm(valor: Any) -> set[str]:
    return {
        token
        for token in normalizar_texto_rlm(valor).split()
        if len(token) >= 3 and token not in STOPWORDS_RLM
    }


def dividir_capitulo_en_chunks(
    texto: str,
    *,
    capitulo: int,
    chunk_chars: int,
) -> list[ChunkCapitulo]:
    chunks_texto = chunk_text(texto, max_chars=chunk_chars)
    chunks: list[ChunkCapitulo] = []
    cursor = 0
    total = len(chunks_texto)

    for indice, chunk in enumerate(chunks_texto, start=1):
        posicion = texto.find(chunk, cursor)
        if posicion < 0:
            posicion = cursor
        fin = posicion + len(chunk)
        chunks.append(
            ChunkCapitulo(
                chunk_id=f"ch{capitulo:02d}_chunk_{indice:02d}",
                index=indice,
                count=total,
                text=chunk,
                char_start=posicion,
                char_end=fin,
            )
        )
        cursor = fin

    return chunks


def cargar_chunks_texto_previos(
    carpeta_originales: Path,
    hasta_excluido: int,
    *,
    chunk_chars: int,
) -> list[ChunkTextoPrevio]:
    chunks: list[ChunkTextoPrevio] = []
    for numero in range(1, hasta_excluido):
        ruta = carpeta_originales / f"cap{numero}.txt"
        if not ruta.exists():
            continue
        texto = leer_texto(ruta)
        for chunk in dividir_capitulo_en_chunks(
            texto,
            capitulo=numero,
            chunk_chars=chunk_chars,
        ):
            chunks.append(
                ChunkTextoPrevio(
                    text_id=f"cap{numero}_{chunk.chunk_id}",
                    chapter=numero,
                    index=chunk.index,
                    count=chunk.count,
                    text=chunk.text,
                    char_start=chunk.char_start,
                    char_end=chunk.char_end,
                )
            )
    return chunks


def validar_campos_tripletas_rlm(campos: list[str]) -> list[str]:
    normalizados = []
    for campo in campos:
        campo_limpio = str(campo or "").strip()
        if not campo_limpio:
            continue
        if campo_limpio not in CAMPOS_TRIPLETA_RLM_CONSULTABLES:
            raise ValueError(
                f"Campo de tripleta no consultable: {campo_limpio}. "
                f"Validos: {', '.join(sorted(CAMPOS_TRIPLETA_RLM_CONSULTABLES))}"
            )
        if campo_limpio not in normalizados:
            normalizados.append(campo_limpio)
    if not normalizados:
        raise ValueError("Debe indicarse al menos un campo de tripleta RLM.")
    return normalizados


def puntuacion_tripleta_para_chunk(
    tripleta: dict[str, Any],
    chunk_texto: str,
    chunk_tokens: set[str],
    campos: list[str],
) -> float:
    chunk_normalizado = normalizar_texto_rlm(chunk_texto)
    score = 0.0

    for campo in campos:
        valor = tripleta.get(campo)
        if valor is None or valor == "":
            continue

        valor_normalizado = normalizar_texto_rlm(valor)
        if valor_normalizado and valor_normalizado in chunk_normalizado:
            if campo in {"subject", "object"}:
                score += 8.0
            elif campo == "relation":
                score += 4.0
            elif campo == "type":
                score += 1.0
            else:
                score += 2.0

        tokens = tokens_campo_rlm(valor)
        if tokens:
            score += len(tokens & chunk_tokens) / max(len(tokens), 1)

    try:
        narrative_value = int(tripleta.get("narrative_value", 1))
    except (TypeError, ValueError):
        narrative_value = 1
    score += min(max(narrative_value, 1), 4) * 0.1

    return score


def consultar_tripletas_por_campos(
    tripletas: list[dict[str, Any]],
    chunk: ChunkCapitulo,
    *,
    campos: list[str],
    top_k: int,
    min_score: float,
) -> list[dict[str, Any]]:
    chunk_tokens = tokens_campo_rlm(chunk.text)
    puntuadas = []

    for indice, tripleta in enumerate(tripletas):
        score = puntuacion_tripleta_para_chunk(
            tripleta,
            chunk.text,
            chunk_tokens,
            campos,
        )
        if score >= min_score:
            puntuadas.append((score, indice, tripleta))

    puntuadas.sort(key=lambda item: (-item[0], item[1]))
    return [
        {
            **tripleta,
            "_retrieval_score": round(score, 4),
            "_retrieval_fields": campos,
        }
        for score, _, tripleta in puntuadas[:top_k]
    ]


def limitar_texto_consulta(texto: str, max_chars: int = EVALUACION_RLM_QUERY_MAX_CHARS) -> str:
    texto = " ".join(str(texto or "").split())
    return texto[:max_chars]


def normalizar_campos_consulta(
    campos: Any,
    campos_default: list[str],
) -> list[str]:
    if not isinstance(campos, list):
        return campos_default

    normalizados = []
    for campo in campos:
        campo_limpio = str(campo or "").strip()
        if campo_limpio in CAMPOS_TRIPLETA_RLM_CONSULTABLES and campo_limpio not in normalizados:
            normalizados.append(campo_limpio)
    return normalizados or campos_default


def extraer_consultas_tripletas(
    payload: dict[str, Any],
    *,
    campos_default: list[str],
    max_queries: int,
) -> list[dict[str, Any]]:
    consultas = payload.get("queries")
    if not isinstance(consultas, list):
        return []

    resultado = []
    for consulta in consultas:
        if not isinstance(consulta, dict):
            continue
        texto = limitar_texto_consulta(
            consulta.get("query")
            or consulta.get("text")
            or consulta.get("search")
            or consulta.get("term")
            or ""
        )
        if not texto:
            continue
        resultado.append(
            {
                "query": texto,
                "fields": normalizar_campos_consulta(
                    consulta.get("fields"),
                    campos_default,
                ),
                "reason": limitar_texto_consulta(
                    consulta.get("reason") or "",
                    EVALUACION_RLM_QUERY_REASON_MAX_CHARS,
                ),
            }
        )
        if len(resultado) >= max_queries:
            break
    return resultado


def extraer_consultas_texto(
    payload: dict[str, Any],
    *,
    max_queries: int,
) -> list[dict[str, Any]]:
    consultas = payload.get("queries")
    if not isinstance(consultas, list):
        return []

    resultado = []
    for consulta in consultas:
        if not isinstance(consulta, dict):
            continue
        texto = limitar_texto_consulta(
            consulta.get("query")
            or consulta.get("text")
            or consulta.get("search")
            or consulta.get("term")
            or ""
        )
        if not texto:
            continue
        resultado.append(
            {
                "query": texto,
                "reason": limitar_texto_consulta(
                    consulta.get("reason") or "",
                    EVALUACION_RLM_QUERY_REASON_MAX_CHARS,
                ),
            }
        )
        if len(resultado) >= max_queries:
            break
    return resultado


def puntuacion_texto_para_consulta(
    chunk: ChunkTextoPrevio,
    texto_consulta: str,
    tokens_consulta: set[str],
) -> float:
    texto_normalizado = normalizar_texto_rlm(chunk.text)
    consulta_normalizada = normalizar_texto_rlm(texto_consulta)
    if not consulta_normalizada:
        return 0.0

    score = 0.0
    if consulta_normalizada in texto_normalizado:
        score += 8.0

    tokens_chunk = tokens_campo_rlm(chunk.text)
    if tokens_consulta:
        score += len(tokens_consulta & tokens_chunk) / max(len(tokens_consulta), 1)
        score += len(tokens_consulta & tokens_chunk) * 0.25
    return score


def consultar_textos_por_consultas(
    chunks_previos: list[ChunkTextoPrevio],
    consultas: list[dict[str, Any]],
    *,
    top_k: int,
    min_score: float,
) -> list[dict[str, Any]]:
    puntuados = []
    for indice_consulta, consulta in enumerate(consultas, start=1):
        texto_consulta = str(consulta.get("query") or "")
        if not texto_consulta:
            continue
        tokens_consulta = tokens_campo_rlm(texto_consulta)
        for indice_chunk, chunk in enumerate(chunks_previos):
            score = puntuacion_texto_para_consulta(
                chunk,
                texto_consulta,
                tokens_consulta,
            )
            if score >= min_score:
                puntuados.append((score, indice_consulta, indice_chunk, consulta, chunk))

    puntuados.sort(key=lambda item: (-item[0], item[1], item[2]))
    seleccionados = []
    vistos: set[str] = set()
    for score, indice_consulta, _, consulta, chunk in puntuados:
        if chunk.text_id in vistos:
            continue
        vistos.add(chunk.text_id)
        seleccionados.append(
            {
                "text_id": chunk.text_id,
                "chapter": chunk.chapter,
                "chunk_index": chunk.index,
                "chunk_count": chunk.count,
                "char_start": chunk.char_start,
                "char_end": chunk.char_end,
                "text": chunk.text,
                "_retrieval_score": round(score, 4),
                "_retrieval_query_index": indice_consulta,
                "_retrieval_query": consulta.get("query"),
            }
        )
        if len(seleccionados) >= top_k:
            break
    return seleccionados


def consultar_tripletas_por_consultas(
    tripletas: list[dict[str, Any]],
    consultas: list[dict[str, Any]],
    *,
    top_k: int,
    min_score: float,
) -> list[dict[str, Any]]:
    puntuadas = []
    for indice_consulta, consulta in enumerate(consultas, start=1):
        texto_consulta = str(consulta.get("query") or "")
        campos = [
            str(campo)
            for campo in consulta.get("fields", [])
            if str(campo) in CAMPOS_TRIPLETA_RLM_CONSULTABLES
        ]
        if not texto_consulta or not campos:
            continue
        tokens_consulta = tokens_campo_rlm(texto_consulta)
        for indice_tripleta, tripleta in enumerate(tripletas):
            score = puntuacion_tripleta_para_chunk(
                tripleta,
                texto_consulta,
                tokens_consulta,
                campos,
            )
            if score >= min_score:
                puntuadas.append(
                    (
                        score,
                        indice_consulta,
                        indice_tripleta,
                        consulta,
                        campos,
                        tripleta,
                    )
                )

    puntuadas.sort(key=lambda item: (-item[0], item[1], item[2]))
    seleccionadas = []
    vistas: set[str] = set()
    for score, indice_consulta, _, consulta, campos, tripleta in puntuadas:
        clave = str(
            tripleta.get("fact_id")
            or (
                tripleta.get("chapter"),
                tripleta.get("subject"),
                tripleta.get("relation"),
                tripleta.get("object"),
            )
        )
        if clave in vistas:
            continue
        vistas.add(clave)
        seleccionadas.append(
            {
                **tripleta,
                "_retrieval_score": round(score, 4),
                "_retrieval_fields": campos,
                "_retrieval_query_index": indice_consulta,
                "_retrieval_query": consulta.get("query"),
            }
        )
        if len(seleccionadas) >= top_k:
            break
    return seleccionadas


def serializar_tripletas_rlm_para_prompt(
    tripletas: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    return [
        {
            campo: tripleta[campo]
            for campo in CAMPOS_TRIPLETA_RLM_PROMPT
            if campo in tripleta and tripleta[campo] not in (None, "")
        }
        for tripleta in tripletas
    ]


def serializar_textos_rlm_para_prompt(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    campos = (
        "text_id",
        "chapter",
        "chunk_index",
        "chunk_count",
        "char_start",
        "char_end",
        "text",
        "_retrieval_score",
        "_retrieval_query_index",
        "_retrieval_query",
    )
    return [
        {
            campo: chunk[campo]
            for campo in campos
            if campo in chunk and chunk[campo] not in (None, "")
        }
        for chunk in chunks
    ]


def cargar_resumenes_raptor(
    documento: dict[str, Any],
    hasta_capitulo: int,
    *,
    incluir_chunks: bool = False,
) -> list[dict[str, Any]]:
    clave = f"hasta_cap{hasta_capitulo}"
    bateria = ((documento.get("resumenes_incrementales") or {}).get(clave)) or {}
    campo = "nodos" if incluir_chunks else "resumenes"
    resumenes = bateria.get(campo) or []
    if not isinstance(resumenes, list):
        return []
    return [resumen for resumen in resumenes if isinstance(resumen, dict)]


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
    unicos: list[Path] = []
    vistos: set[Path] = set()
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


def cargar_resumenes_raptor_local(
    nombre_libro: str,
    carpeta_raptor: Path,
    hasta_capitulo: int,
    *,
    incluir_chunks: bool = False,
) -> list[dict[str, Any]]:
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
    resumenes = bateria.get(campo) or []
    if not isinstance(resumenes, list):
        return []
    return [resumen for resumen in resumenes if isinstance(resumen, dict)]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return float("-inf")
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return float("-inf")
    return dot / (norm_a * norm_b)


def crear_modelo_embeddings() -> LocalSBertEmbeddingModel:
    return LocalSBertEmbeddingModel(
        model_name=RAPTOR_EMBEDDING_MODEL_NAME,
        device=choose_embedding_device(),
    )


def embedding_texto(modelo_embeddings: LocalSBertEmbeddingModel, texto: str) -> list[float]:
    vector = modelo_embeddings.create_embedding(texto)
    if hasattr(vector, "tolist"):
        vector = vector.tolist()
    return [float(valor) for valor in vector]


def top_k_resumenes(
    resumenes: list[dict[str, Any]],
    query_embedding: list[float],
    k: int,
) -> list[dict[str, Any]]:
    candidatos = []
    for resumen in resumenes:
        embedding = resumen.get("embedding")
        if not isinstance(embedding, list):
            continue
        try:
            vector = [float(valor) for valor in embedding]
        except (TypeError, ValueError):
            continue
        candidatos.append(
            {
                **resumen,
                "similarity": cosine_similarity(query_embedding, vector),
            }
        )
    return sorted(candidatos, key=lambda item: item["similarity"], reverse=True)[:k]


def formatear_resumenes(resumenes: list[dict[str, Any]]) -> str:
    bloques = []
    for indice, resumen in enumerate(resumenes, start=1):
        texto = " ".join(str(resumen.get("text", "")).split())
        bloques.append(
            "\n".join(
                [
                    f"[SUMMARY {indice}]",
                    f"node_id: {resumen.get('node_id', '')}",
                    f"kind: {resumen.get('kind', '')}",
                    f"layer: {resumen.get('layer', '')}",
                    f"node_index: {resumen.get('node_index', '')}",
                    f"similarity: {resumen.get('similarity', '')}",
                    f"text: {texto}",
                ]
            )
        )
    return "\n\n".join(bloques)


def serializar_nodo_raptor(nodo: dict[str, Any]) -> dict[str, Any]:
    texto = " ".join(str(nodo.get("text", "")).split())
    return {
        "node_id": nodo.get("node_id"),
        "similarity": nodo.get("similarity"),
        "text": texto,
    }


def metricas_raptor_contexto(
    disponibles: list[dict[str, Any]],
    seleccionados: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    seleccionados = seleccionados or []
    return {
        "top": len(seleccionados),
        "top_nodos": [serializar_nodo_raptor(nodo) for nodo in seleccionados],
    }


def leer_traza_reemplazos(ruta: Path | None) -> dict[int, list[dict[str, Any]]]:
    if ruta is None or not ruta.exists():
        return {}
    por_capitulo: dict[int, list[dict[str, Any]]] = {}
    with ruta.open(encoding="utf-8") as archivo:
        for linea in archivo:
            linea = linea.strip()
            if not linea:
                continue
            try:
                registro = json.loads(linea)
            except json.JSONDecodeError:
                continue
            capitulo = registro.get("chapter")
            if not isinstance(capitulo, int):
                continue
            cambios = registro.get("changes") or []
            if isinstance(cambios, list):
                por_capitulo[capitulo] = [
                    cambio for cambio in cambios if isinstance(cambio, dict)
                ]
    return por_capitulo


def normalizar_para_busqueda(valor: Any) -> str:
    texto = str(valor or "")
    texto = (
        texto.replace("“", '"')
        .replace("”", '"')
        .replace("‘", "'")
        .replace("’", "'")
    )
    return re.sub(r"\s+", " ", texto).strip().casefold()


def texto_original_cambio(cambio: dict[str, Any]) -> str:
    patch = cambio.get("patch") if isinstance(cambio.get("patch"), dict) else {}
    return str(cambio.get("original_text") or patch.get("original_text") or "")


def texto_modificado_cambio(cambio: dict[str, Any]) -> str:
    patch = cambio.get("patch") if isinstance(cambio.get("patch"), dict) else {}
    return str(cambio.get("modified_text") or patch.get("modified_text") or "")


def rango_cambio(cambio: dict[str, Any]) -> tuple[int, int] | None:
    patch = cambio.get("patch") if isinstance(cambio.get("patch"), dict) else {}
    inicio_raw = cambio.get("char_start", patch.get("char_start"))
    fin_raw = cambio.get("char_end", patch.get("char_end"))
    try:
        inicio = int(inicio_raw)
        fin = int(fin_raw)
    except (TypeError, ValueError):
        return None
    if fin < inicio:
        return None
    return inicio, fin


def rangos_solapan(
    inicio_a: int,
    fin_a: int,
    inicio_b: int,
    fin_b: int,
) -> bool:
    return inicio_a < fin_b and inicio_b < fin_a


def filtrar_cambios_en_chunk(
    cambios: list[dict[str, Any]],
    texto: str,
    *,
    chunk_start: int,
    chunk_end: int,
) -> list[dict[str, Any]]:
    texto_normalizado = normalizar_para_busqueda(texto)
    resultado = []
    for cambio in cambios:
        rango = rango_cambio(cambio)
        if rango is not None:
            inicio, fin = rango
            if rangos_solapan(inicio, fin, chunk_start, chunk_end):
                resultado.append(cambio)
            continue

        modificado = normalizar_para_busqueda(texto_modificado_cambio(cambio))
        original = normalizar_para_busqueda(texto_original_cambio(cambio))
        if modificado:
            if modificado in texto_normalizado:
                resultado.append(cambio)
            continue
        if original and original in texto_normalizado:
            resultado.append(cambio)
    return resultado


def registro_error(
    *,
    evaluation_type: str,
    pass_name: str,
    nombre_libro: str,
    chapter: int,
    error: Exception,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "evaluation_type": evaluation_type,
        "pass_name": pass_name,
        "book": nombre_libro,
        "chapter": chapter,
        "error": {"type": type(error).__name__, "message": str(error)},
        **(extra or {}),
    }


def ejecutar_pasada_llm(
    *,
    cliente: OpenAI,
    modelo: str,
    temperatura: float,
    max_tokens: int,
    prompt: str,
    prompt_dir: Path,
    prompt_name: str,
    log_path: Path,
    base_record: dict[str, Any],
) -> dict[str, Any]:
    guardar_prompt(prompt_dir, prompt_name, prompt)
    try:
        parsed, _ = llamar_llm(
            cliente,
            modelo=modelo,
            prompt=prompt,
            temperatura=temperatura,
            max_tokens=max_tokens,
        )
        record = {
            **base_record,
            "model": modelo,
            "prompt_chars": len(prompt),
            "result": parsed,
            "detected_count": len(parsed.get("incoherences") or []),
        }
    except Exception as error:
        record = registro_error(
            evaluation_type=str(base_record["evaluation_type"]),
            pass_name=str(base_record["pass_name"]),
            nombre_libro=str(base_record["book"]),
            chapter=int(base_record["chapter"]),
            error=error,
            extra={
                "model": modelo,
                "prompt_chars": len(prompt),
            },
        )
    escribir_jsonl(log_path, record)
    return record


def ejecutar_pasada_rlm_dinamica_texto(
    *,
    cliente: OpenAI,
    modelo: str,
    temperatura: float,
    max_tokens: int,
    nombre_libro: str,
    chapter: int,
    chunk: ChunkCapitulo,
    chunks_previos: list[ChunkTextoPrevio],
    top_k: int,
    min_score: float,
    prompt_dir: Path,
    log_path: Path,
    base_record: dict[str, Any],
    max_queries: int = EVALUACION_RLM_MAX_QUERIES,
) -> dict[str, Any]:
    query_prompt = RLM_TEXT_QUERY_PROMPT.format(
        chapter=chapter,
        chunk_id=chunk.chunk_id,
        max_queries=max_queries,
        current_chunk=chunk.text,
    )
    query_prompt_path = guardar_prompt(
        prompt_dir,
        f"cap{chapter}_{chunk.chunk_id}_rlm_dynamic_text_queries.txt",
        query_prompt,
    )
    final_prompt = ""
    final_prompt_path = ""
    consultas: list[dict[str, Any]] = []
    chunks_recuperados: list[dict[str, Any]] = []
    fallback_consulta = False

    try:
        query_payload, _ = llamar_llm(
            cliente,
            modelo=modelo,
            prompt=query_prompt,
            temperatura=temperatura,
            max_tokens=max_tokens,
        )
        consultas = extraer_consultas_texto(
            query_payload,
            max_queries=max_queries,
        )
        if not consultas:
            fallback_consulta = True
            consultas = [
                {
                    "query": limitar_texto_consulta(chunk.text),
                    "reason": "fallback_chunk_text",
                }
            ]

        chunks_recuperados = consultar_textos_por_consultas(
            chunks_previos,
            consultas,
            top_k=top_k,
            min_score=min_score,
        )
        chunks_prompt = serializar_textos_rlm_para_prompt(chunks_recuperados)
        final_prompt = RLM_DYNAMIC_TEXT_COHERENCE_PROMPT.format(
            chapter=chapter,
            chunk_id=chunk.chunk_id,
            retrieval_queries=json.dumps(consultas, ensure_ascii=False, indent=2),
            retrieved_text=json.dumps(chunks_prompt, ensure_ascii=False, indent=2),
            current_chunk=chunk.text,
        )
        final_prompt_path = guardar_prompt(
            prompt_dir,
            f"cap{chapter}_{chunk.chunk_id}_rlm_dynamic_text.txt",
            final_prompt,
        )
        parsed, _ = llamar_llm(
            cliente,
            modelo=modelo,
            prompt=final_prompt,
            temperatura=temperatura,
            max_tokens=max_tokens,
        )
        record = {
            **base_record,
            "model": modelo,
            "pass_name": "rlm_dynamic_text",
            "query_prompt_chars": len(query_prompt),
            "query_prompt_path": query_prompt_path,
            "prompt_chars": len(final_prompt),
            "prompt_path": final_prompt_path,
            "retrieval_query_count": len(consultas),
            "retrieval_queries": consultas,
            "retrieval_query_fallback": fallback_consulta,
            "retrieved_text_count": len(chunks_recuperados),
            "text_top_k": top_k,
            "text_min_score": min_score,
            "selected_text_ids": [
                chunk_recuperado.get("text_id")
                for chunk_recuperado in chunks_recuperados
            ],
            "result": parsed,
            "detected_count": len(parsed.get("incoherences") or []),
        }
    except Exception as error:
        record = registro_error(
            evaluation_type=str(base_record["evaluation_type"]),
            pass_name="rlm_dynamic_text",
            nombre_libro=nombre_libro,
            chapter=chapter,
            error=error,
            extra={
                **{
                    key: value
                    for key, value in base_record.items()
                    if key
                    not in {
                        "evaluation_type",
                        "pass_name",
                        "book",
                        "chapter",
                    }
                },
                "model": modelo,
                "query_prompt_chars": len(query_prompt),
                "query_prompt_path": query_prompt_path,
                "prompt_chars": len(final_prompt),
                "prompt_path": final_prompt_path,
                "retrieval_query_count": len(consultas),
                "retrieval_queries": consultas,
                "retrieval_query_fallback": fallback_consulta,
                "retrieved_text_count": len(chunks_recuperados),
                "text_top_k": top_k,
                "text_min_score": min_score,
                "selected_text_ids": [
                    chunk_recuperado.get("text_id")
                    for chunk_recuperado in chunks_recuperados
                ],
            },
        )
    escribir_jsonl(log_path, record)
    return record


def ejecutar_pasada_rlm_dinamica(
    *,
    cliente: OpenAI,
    modelo: str,
    temperatura: float,
    max_tokens: int,
    nombre_libro: str,
    chapter: int,
    chunk: ChunkCapitulo,
    previous_chapters: str,
    tripletas_previas: list[dict[str, Any]],
    campos_default: list[str],
    top_k: int,
    min_score: float,
    prompt_dir: Path,
    log_path: Path,
    base_record: dict[str, Any],
    max_queries: int = EVALUACION_RLM_MAX_QUERIES,
) -> dict[str, Any]:
    query_prompt = RLM_TRIPLET_QUERY_PROMPT.format(
        chapter=chapter,
        chunk_id=chunk.chunk_id,
        max_queries=max_queries,
        current_chunk=chunk.text,
    )
    query_prompt_path = guardar_prompt(
        prompt_dir,
        f"cap{chapter}_{chunk.chunk_id}_rlm_dynamic_queries.txt",
        query_prompt,
    )
    final_prompt = ""
    final_prompt_path = ""
    consultas: list[dict[str, Any]] = []
    tripletas_prompt: list[dict[str, Any]] = []
    tripletas_recuperadas: list[dict[str, Any]] = []
    fallback_consulta = False

    try:
        query_payload, _ = llamar_llm(
            cliente,
            modelo=modelo,
            prompt=query_prompt,
            temperatura=temperatura,
            max_tokens=max_tokens,
        )
        consultas = extraer_consultas_tripletas(
            query_payload,
            campos_default=campos_default,
            max_queries=max_queries,
        )
        if not consultas:
            fallback_consulta = True
            consultas = [
                {
                    "query": limitar_texto_consulta(chunk.text),
                    "fields": campos_default,
                    "reason": "fallback_chunk_text",
                }
            ]

        tripletas_recuperadas = consultar_tripletas_por_consultas(
            tripletas_previas,
            consultas,
            top_k=top_k,
            min_score=min_score,
        )
        validar_tripletas_previas(tripletas_recuperadas, chapter)
        tripletas_prompt = serializar_tripletas_rlm_para_prompt(tripletas_recuperadas)
        final_prompt = RLM_DYNAMIC_TRIPLETS_COHERENCE_PROMPT.format(
            chapter=chapter,
            chunk_id=chunk.chunk_id,
            retrieval_queries=json.dumps(consultas, ensure_ascii=False, indent=2),
            triplets=json.dumps(tripletas_prompt, ensure_ascii=False, indent=2),
            previous_chapters=previous_chapters,
            current_chunk=chunk.text,
        )
        final_prompt_path = guardar_prompt(
            prompt_dir,
            f"cap{chapter}_{chunk.chunk_id}_rlm_dynamic_triplets.txt",
            final_prompt,
        )
        parsed, _ = llamar_llm(
            cliente,
            modelo=modelo,
            prompt=final_prompt,
            temperatura=temperatura,
            max_tokens=max_tokens,
        )
        record = {
            **base_record,
            "model": modelo,
            "pass_name": "rlm_dynamic_triplets",
            "query_prompt_chars": len(query_prompt),
            "query_prompt_path": query_prompt_path,
            "prompt_chars": len(final_prompt),
            "prompt_path": final_prompt_path,
            "retrieval_query_count": len(consultas),
            "retrieval_queries": consultas,
            "retrieval_query_fallback": fallback_consulta,
            "triplet_count": len(tripletas_recuperadas),
            "triplet_top_k": top_k,
            "triplet_min_score": min_score,
            "selected_triplet_ids": [
                tripleta.get("fact_id") for tripleta in tripletas_recuperadas
            ],
            "result": parsed,
            "detected_count": len(parsed.get("incoherences") or []),
        }
    except Exception as error:
        record = registro_error(
            evaluation_type=str(base_record["evaluation_type"]),
            pass_name="rlm_dynamic_triplets",
            nombre_libro=nombre_libro,
            chapter=chapter,
            error=error,
            extra={
                **{
                    key: value
                    for key, value in base_record.items()
                    if key
                    not in {
                        "evaluation_type",
                        "pass_name",
                        "book",
                        "chapter",
                    }
                },
                "model": modelo,
                "query_prompt_chars": len(query_prompt),
                "query_prompt_path": query_prompt_path,
                "prompt_chars": len(final_prompt) if final_prompt else 0,
                "prompt_path": final_prompt_path or None,
                "retrieval_query_count": len(consultas),
                "retrieval_queries": consultas,
                "triplet_count": len(tripletas_prompt),
            },
        )

    escribir_jsonl(log_path, record)
    return record


def evaluar_factual(
    *,
    nombre_libro: str,
    carpeta_originales: Path,
    carpeta_errores: Path,
    ruta_salida: Path,
    ruta_traza_reemplazos: Path | None,
    ruta_tripletas: Path | None,
    modos: list[str],
    desde: int,
    hasta: int | None,
    modelo: str,
    base_url: str,
    api_key: str,
    temperatura: float,
    max_tokens: int,
    chunk_chars: int,
    campos_tripletas_rlm: list[str],
    top_k_tripletas_rlm: int,
    min_score_tripletas_rlm: float,
    top_k_texto_rlm: int,
    min_score_texto_rlm: float,
) -> dict[str, Any]:
    modos_validos = {
        "factual_text_only",
        "factual_triplets",
        "rlm_chunks",
        "rlm_chunks_triplets",
        "rlm_dynamic_text",
        "rlm_dynamic_triplets",
    }
    invalidos = sorted(set(modos) - modos_validos)
    if invalidos:
        raise ValueError(f"Modos factuales invalidos: {', '.join(invalidos)}")

    requiere_tripletas = bool(
        {"factual_triplets", "rlm_chunks_triplets", "rlm_dynamic_triplets"} & set(modos)
    )
    if {"rlm_chunks_triplets", "rlm_dynamic_triplets"} & set(modos):
        campos_tripletas_rlm = validar_campos_tripletas_rlm(campos_tripletas_rlm)
    cliente = cliente_llm(base_url, api_key)
    if requiere_tripletas and ruta_tripletas is not None:
        tripletas_disponibles: list[dict[str, Any]] = cargar_tripletas_json(ruta_tripletas)
        fuente_tripletas: dict[str, Any] | None = {"type": "json", "path": str(ruta_tripletas)}
    elif requiere_tripletas:
        documento = cargar_documento_libro(nombre_libro)
        tripletas_disponibles = cargar_tripletas_documento(documento)
        fuente_tripletas = {"type": "mongodb", "book": nombre_libro}
    else:
        tripletas_disponibles = []
        fuente_tripletas = None
    ultimo = hasta or max(capitulos_disponibles(carpeta_errores))
    trazas = leer_traza_reemplazos(ruta_traza_reemplazos)
    prompt_dir = ruta_salida.with_suffix("") / "prompts"
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    ruta_salida.write_text("", encoding="utf-8")

    summary = {
        "book": nombre_libro,
        "evaluation_type": "factual",
        "chapters": [],
        "passes": {modo: 0 for modo in modos},
        "output": str(ruta_salida),
        "triplets_source": fuente_tripletas,
        "chunk_chars": chunk_chars
        if {"rlm_chunks", "rlm_chunks_triplets", "rlm_dynamic_text", "rlm_dynamic_triplets"}
        & set(modos)
        else None,
        "rlm_triplet_query_fields": (
            campos_tripletas_rlm
            if {"rlm_chunks_triplets", "rlm_dynamic_triplets"} & set(modos)
            else None
        ),
        "rlm_triplet_top_k": (
            top_k_tripletas_rlm
            if {"rlm_chunks_triplets", "rlm_dynamic_triplets"} & set(modos)
            else None
        ),
        "rlm_text_top_k": top_k_texto_rlm if "rlm_dynamic_text" in modos else None,
        "rlm_text_min_score": min_score_texto_rlm
        if "rlm_dynamic_text" in modos
        else None,
        "rlm_triplet_min_score": (
            min_score_tripletas_rlm
            if {"rlm_chunks_triplets", "rlm_dynamic_triplets"} & set(modos)
            else None
        ),
    }

    for chapter in range(desde, ultimo + 1):
        current_path = carpeta_errores / f"cap{chapter}_errores.txt"
        current_chapter = leer_texto(current_path)
        previous_chapters = texto_capitulos_previos(carpeta_originales, chapter)
        expected_changes = trazas.get(chapter, [])
        tripletas_previas = (
            filtrar_tripletas_previas(tripletas_disponibles, chapter)
            if requiere_tripletas
            else []
        )
        chunks_texto_previos = (
            cargar_chunks_texto_previos(
                carpeta_originales,
                chapter,
                chunk_chars=chunk_chars,
            )
            if "rlm_dynamic_text" in modos
            else []
        )
        if requiere_tripletas:
            validar_tripletas_previas(tripletas_previas, chapter)

        common = {
            "evaluation_type": "factual",
            "book": nombre_libro,
            "chapter": chapter,
            "previous_chapters_until": chapter - 1,
            "expected_change_count": len(expected_changes),
            "expected_changes": expected_changes,
        }

        if "factual_text_only" in modos:
            text_prompt = FACTUAL_BASELINE_PROMPT.format(
                chapter=chapter,
                categories=CATEGORIAS,
                previous_chapters=previous_chapters,
                current_chapter=current_chapter,
            )
            ejecutar_pasada_llm(
                cliente=cliente,
                modelo=modelo,
                temperatura=temperatura,
                max_tokens=max_tokens,
                prompt=text_prompt,
                prompt_dir=prompt_dir,
                prompt_name=f"cap{chapter}_factual_text_only.txt",
                log_path=ruta_salida,
                base_record={**common, "pass_name": "factual_text_only"},
            )
            summary["passes"]["factual_text_only"] += 1

        if "factual_triplets" in modos:
            triplets_prompt_payload = preparar_tripletas_para_prompt(tripletas_previas)
            triplets_prompt = FACTUAL_TRIPLETS_PROMPT.format(
                chapter=chapter,
                categories=CATEGORIAS,
                triplets=json.dumps(
                    triplets_prompt_payload,
                    ensure_ascii=False,
                    indent=2,
                ),
                previous_chapters=previous_chapters,
                current_chapter=current_chapter,
            )
            ejecutar_pasada_llm(
                cliente=cliente,
                modelo=modelo,
                temperatura=temperatura,
                max_tokens=max_tokens,
                prompt=triplets_prompt,
                prompt_dir=prompt_dir,
                prompt_name=f"cap{chapter}_factual_triplets.txt",
                log_path=ruta_salida,
                base_record={
                    **common,
                    "pass_name": "factual_triplets",
                    "triplet_count": len(tripletas_previas),
                    "triplets_until_chapter": chapter - 1,
                    "triplets_source": fuente_tripletas,
                },
            )
            summary["passes"]["factual_triplets"] += 1

        if (
            "rlm_chunks" in modos
            or "rlm_chunks_triplets" in modos
            or "rlm_dynamic_text" in modos
            or "rlm_dynamic_triplets" in modos
        ):
            chunks = dividir_capitulo_en_chunks(
                current_chapter,
                capitulo=chapter,
                chunk_chars=chunk_chars,
            )
            for chunk in chunks:
                expected_changes_chunk = filtrar_cambios_en_chunk(
                    expected_changes,
                    chunk.text,
                    chunk_start=chunk.char_start,
                    chunk_end=chunk.char_end,
                )
                chunk_common = {
                    **common,
                    "chunk_id": chunk.chunk_id,
                    "chunk_index": chunk.index,
                    "chunk_count": chunk.count,
                    "chunk_char_start": chunk.char_start,
                    "chunk_char_end": chunk.char_end,
                    "chunk_chars": chunk_chars,
                    "expected_change_count": len(expected_changes_chunk),
                    "expected_changes": expected_changes_chunk,
                }

                if "rlm_chunks" in modos:
                    prompt = RLM_CHUNK_COHERENCE_PROMPT.format(
                        chapter=chapter,
                        chunk_id=chunk.chunk_id,
                        previous_chapters=previous_chapters,
                        current_chunk=chunk.text,
                    )
                    ejecutar_pasada_llm(
                        cliente=cliente,
                        modelo=modelo,
                        temperatura=temperatura,
                        max_tokens=max_tokens,
                        prompt=prompt,
                        prompt_dir=prompt_dir,
                        prompt_name=f"cap{chapter}_{chunk.chunk_id}_rlm_chunks.txt",
                        log_path=ruta_salida,
                        base_record={**chunk_common, "pass_name": "rlm_chunks"},
                    )
                    summary["passes"]["rlm_chunks"] += 1

                if "rlm_chunks_triplets" in modos:
                    tripletas_chunk = consultar_tripletas_por_campos(
                        tripletas_previas,
                        chunk,
                        campos=campos_tripletas_rlm,
                        top_k=top_k_tripletas_rlm,
                        min_score=min_score_tripletas_rlm,
                    )
                    validar_tripletas_previas(tripletas_chunk, chapter)
                    tripletas_prompt = serializar_tripletas_rlm_para_prompt(
                        tripletas_chunk
                    )
                    prompt = RLM_CHUNK_TRIPLETS_COHERENCE_PROMPT.format(
                        chapter=chapter,
                        chunk_id=chunk.chunk_id,
                        query_fields=", ".join(campos_tripletas_rlm),
                        triplets=json.dumps(
                            tripletas_prompt,
                            ensure_ascii=False,
                            indent=2,
                        ),
                        previous_chapters=previous_chapters,
                        current_chunk=chunk.text,
                    )
                    ejecutar_pasada_llm(
                        cliente=cliente,
                        modelo=modelo,
                        temperatura=temperatura,
                        max_tokens=max_tokens,
                        prompt=prompt,
                        prompt_dir=prompt_dir,
                        prompt_name=(
                            f"cap{chapter}_{chunk.chunk_id}_rlm_chunks_triplets.txt"
                        ),
                        log_path=ruta_salida,
                        base_record={
                            **chunk_common,
                            "pass_name": "rlm_chunks_triplets",
                            "triplet_count": len(tripletas_chunk),
                            "triplets_until_chapter": chapter - 1,
                            "triplets_source": fuente_tripletas,
                            "triplet_query_fields": campos_tripletas_rlm,
                            "triplet_top_k": top_k_tripletas_rlm,
                            "triplet_min_score": min_score_tripletas_rlm,
                            "selected_triplet_ids": [
                                tripleta.get("fact_id")
                                for tripleta in tripletas_chunk
                            ],
                        },
                    )
                    summary["passes"]["rlm_chunks_triplets"] += 1

                if "rlm_dynamic_text" in modos:
                    ejecutar_pasada_rlm_dinamica_texto(
                        cliente=cliente,
                        modelo=modelo,
                        temperatura=temperatura,
                        max_tokens=max_tokens,
                        nombre_libro=nombre_libro,
                        chapter=chapter,
                        chunk=chunk,
                        chunks_previos=chunks_texto_previos,
                        top_k=top_k_texto_rlm,
                        min_score=min_score_texto_rlm,
                        prompt_dir=prompt_dir,
                        log_path=ruta_salida,
                        base_record={
                            **chunk_common,
                            "pass_name": "rlm_dynamic_text",
                            "text_until_chapter": chapter - 1,
                            "text_chunk_count_available": len(chunks_texto_previos),
                        },
                    )
                    summary["passes"]["rlm_dynamic_text"] += 1

                if "rlm_dynamic_triplets" in modos:
                    ejecutar_pasada_rlm_dinamica(
                        cliente=cliente,
                        modelo=modelo,
                        temperatura=temperatura,
                        max_tokens=max_tokens,
                        nombre_libro=nombre_libro,
                        chapter=chapter,
                        chunk=chunk,
                        previous_chapters=previous_chapters,
                        tripletas_previas=tripletas_previas,
                        campos_default=campos_tripletas_rlm,
                        top_k=top_k_tripletas_rlm,
                        min_score=min_score_tripletas_rlm,
                        prompt_dir=prompt_dir,
                        log_path=ruta_salida,
                        base_record={
                            **chunk_common,
                            "pass_name": "rlm_dynamic_triplets",
                            "triplets_until_chapter": chapter - 1,
                            "triplets_source": fuente_tripletas,
                            "triplet_query_fields": campos_tripletas_rlm,
                        },
                    )
                    summary["passes"]["rlm_dynamic_triplets"] += 1
        summary["chapters"].append(chapter)
        print(f"[evaluacion factual] cap{chapter}: registrado", flush=True)

    return summary


def evaluar_argumental(
    *,
    nombre_libro: str,
    carpeta_originales: Path,
    carpeta_errores: Path,
    ruta_salida: Path,
    ruta_traza_reemplazos: Path | None,
    desde: int,
    hasta: int | None,
    modelo: str,
    base_url: str,
    api_key: str,
    temperatura: float,
    max_tokens: int,
    top_k: int,
    modos: list[str],
    usar_chunks: bool,
    fuente_raptor: str,
    carpeta_raptor: Path | None,
) -> dict[str, Any]:
    modos_validos = {"raptor_topk", "raptor_all", "text_only"}
    invalidos = sorted(set(modos) - modos_validos)
    if invalidos:
        raise ValueError(f"Modos argumentales invalidos: {', '.join(invalidos)}")
    if fuente_raptor not in {"mongodb", "local"}:
        raise ValueError("fuente_raptor debe ser 'mongodb' o 'local'.")

    requiere_raptor = bool({"raptor_topk", "raptor_all"} & set(modos))
    cliente = cliente_llm(base_url, api_key)
    documento = (
        cargar_documento_libro(nombre_libro)
        if requiere_raptor and fuente_raptor == "mongodb"
        else None
    )
    carpeta_raptor = carpeta_raptor or (
        CARPETA_SALIDAS_ARGUMENTAL / nombre_libro / "raptor_incremental"
    )
    ultimo = hasta or max(capitulos_disponibles(carpeta_errores))
    trazas = leer_traza_reemplazos(ruta_traza_reemplazos)
    prompt_dir = ruta_salida.with_suffix("") / "prompts"
    ruta_salida.parent.mkdir(parents=True, exist_ok=True)
    ruta_salida.write_text("", encoding="utf-8")
    modelo_embeddings = crear_modelo_embeddings() if "raptor_topk" in modos else None

    summary = {
        "book": nombre_libro,
        "evaluation_type": "argumental",
        "chapters": [],
        "passes": {modo: 0 for modo in modos},
        "output": str(ruta_salida),
        "top_k": top_k,
        "usar_chunks": usar_chunks,
    }

    for chapter in range(desde, ultimo + 1):
        current_path = carpeta_errores / f"cap{chapter}_errores.txt"
        current_chapter = leer_texto(current_path)
        previous_chapters = texto_capitulos_previos(carpeta_originales, chapter)
        raptor_hasta_capitulo = chapter - 1
        if not requiere_raptor:
            resumenes = []
        elif fuente_raptor == "local":
            resumenes = cargar_resumenes_raptor_local(
                nombre_libro,
                carpeta_raptor,
                raptor_hasta_capitulo,
                incluir_chunks=usar_chunks,
            )
        else:
            assert documento is not None
            resumenes = cargar_resumenes_raptor(
                documento,
                raptor_hasta_capitulo,
                incluir_chunks=usar_chunks,
            )
        common = {
            "evaluation_type": "argumental",
            "book": nombre_libro,
            "chapter": chapter,
            "expected_change_count": len(trazas.get(chapter, [])),
            "expected_changes": trazas.get(chapter, []),
        }

        if "raptor_topk" in modos:
            assert modelo_embeddings is not None
            query_embedding = embedding_texto(modelo_embeddings, current_chapter)
            seleccionados = top_k_resumenes(resumenes, query_embedding, top_k)
            prompt = ARGUMENTAL_RAPTOR_PROMPT.format(
                chapter=chapter,
                raptor_context=formatear_resumenes(seleccionados),
                current_chapter=current_chapter,
            )
            ejecutar_pasada_llm(
                cliente=cliente,
                modelo=modelo,
                temperatura=temperatura,
                max_tokens=max_tokens,
                prompt=prompt,
                prompt_dir=prompt_dir,
                prompt_name=f"cap{chapter}_argumental_raptor_top{top_k}.txt",
                log_path=ruta_salida,
                base_record={
                    **common,
                    "pass_name": "raptor_topk",
                    "top_k": top_k,
                    "raptor_top": metricas_raptor_contexto(
                        resumenes,
                        seleccionados,
                    ),
                },
            )
            summary["passes"]["raptor_topk"] += 1

        if "raptor_all" in modos:
            prompt = ARGUMENTAL_RAPTOR_PROMPT.format(
                chapter=chapter,
                raptor_context=formatear_resumenes(resumenes),
                current_chapter=current_chapter,
            )
            ejecutar_pasada_llm(
                cliente=cliente,
                modelo=modelo,
                temperatura=temperatura,
                max_tokens=max_tokens,
                prompt=prompt,
                prompt_dir=prompt_dir,
                prompt_name=f"cap{chapter}_argumental_raptor_all.txt",
                log_path=ruta_salida,
                base_record={
                    **common,
                    "pass_name": "raptor_all",
                    "raptor_top": metricas_raptor_contexto(
                        resumenes,
                        resumenes,
                    ),
                },
            )
            summary["passes"]["raptor_all"] += 1

        if "text_only" in modos:
            prompt = ARGUMENTAL_BASELINE_PROMPT.format(
                chapter=chapter,
                previous_chapters=previous_chapters,
                current_chapter=current_chapter,
            )
            ejecutar_pasada_llm(
                cliente=cliente,
                modelo=modelo,
                temperatura=temperatura,
                max_tokens=max_tokens,
                prompt=prompt,
                prompt_dir=prompt_dir,
                prompt_name=f"cap{chapter}_argumental_text_only.txt",
                log_path=ruta_salida,
                base_record={
                    **common,
                    "pass_name": "text_only",
                    "previous_chapters_until": chapter - 1,
                },
            )
            summary["passes"]["text_only"] += 1

        summary["chapters"].append(chapter)
        print(f"[evaluacion argumental] cap{chapter}: registrado", flush=True)

    return summary


def ruta_por_defecto(nombre_libro: str, nombre: str) -> Path:
    return CARPETA_SALIDAS_FACTUAL / nombre_libro / "evaluacion" / nombre


def parse_args() -> argparse.Namespace:
    nombre_libro = Path(LIBRO_ACTUAL).stem
    carpeta_factual = CARPETA_SALIDAS_FACTUAL / nombre_libro
    carpeta_argumental = CARPETA_SALIDAS_ARGUMENTAL / nombre_libro
    parser = argparse.ArgumentParser(description="Evalua incoherencias factuales y argumentales.")
    parser.add_argument("--libro", default=nombre_libro)
    parser.add_argument(
        "--tipo",
        choices=("factual", "argumental", "todo"),
        default=EVALUACION_TIPO,
    )
    parser.add_argument("--originales", type=Path, default=carpeta_factual / "capitulos")
    parser.add_argument("--errores", type=Path, default=carpeta_factual / "counterfactuals")
    parser.add_argument("--traza-reemplazos", type=Path, default=carpeta_factual / "reemplazos.jsonl")
    parser.add_argument(
        "--traza-reemplazos-argumental",
        type=Path,
        default=carpeta_argumental / "reemplazos.jsonl",
        help="JSONL de reemplazos argumentales usado como gold en la salida de evaluacion.",
    )
    parser.add_argument(
        "--tripletas",
        type=Path,
        help=(
            "JSON/JSONL de tripletas para factual_triplets, rlm_chunks_triplets "
            "o rlm_dynamic_triplets. Si se omite, se cargan desde MongoDB."
        ),
    )
    parser.add_argument(
        "--modos-factuales",
        nargs="+",
        default=EVALUACION_MODOS_FACTUALES,
        choices=(
            "factual_text_only",
            "factual_triplets",
            "rlm_chunks",
            "rlm_chunks_triplets",
            "rlm_dynamic_text",
            "rlm_dynamic_triplets",
        ),
        help=(
            "Pasadas factuales a ejecutar. Usa solo factual_text_only o "
            "rlm_chunks para evitar cargar tripletas o MongoDB. "
            "rlm_dynamic_text genera consultas por chunk para recuperar texto previo. "
            "rlm_dynamic_triplets genera consultas por chunk antes de recuperar tripletas."
        ),
    )
    parser.add_argument("--chunk-chars", type=int, default=RLM_CHUNK_CHARS)
    parser.add_argument(
        "--campos-tripletas-rlm",
        nargs="+",
        default=EVALUACION_RLM_CAMPOS_TRIPLETAS,
        help=(
            "Campos usados para seleccionar tripletas previas relevantes "
            "en rlm_chunks_triplets."
        ),
    )
    parser.add_argument("--top-k-tripletas-rlm", type=int, default=EVALUACION_RLM_TOP_K_TRIPLETAS)
    parser.add_argument("--min-score-tripletas-rlm", type=float, default=EVALUACION_RLM_MIN_SCORE_TRIPLETAS)
    parser.add_argument("--top-k-texto-rlm", type=int, default=EVALUACION_RLM_TOP_K_TEXT_CHUNKS)
    parser.add_argument("--min-score-texto-rlm", type=float, default=EVALUACION_RLM_MIN_SCORE_TEXT_CHUNKS)
    parser.add_argument("--salida-factual", type=Path)
    parser.add_argument("--salida-argumental", type=Path)
    parser.add_argument("--desde", type=int, default=EVALUACION_DESDE_CAPITULO)
    parser.add_argument("--hasta", type=int)
    parser.add_argument(
        "--modelo",
        help=(
            "Modelo comun para todas las evaluaciones. Si se indica, "
            "sobrescribe --modelo-factual y --modelo-argumental."
        ),
    )
    parser.add_argument("--modelo-factual", default=METRICAS_FACTUALES_MODELO)
    parser.add_argument("--modelo-argumental", default=METRICAS_ARGUMENTALES_MODELO)
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--api-key", default=DEFAULT_API_KEY)
    parser.add_argument("--temperatura", type=float, default=METRICAS_FACTUALES_TEMPERATURA)
    parser.add_argument("--max-tokens", type=int, default=METRICAS_FACTUALES_MAX_TOKENS)
    parser.add_argument("--top-k", type=int, default=EVALUACION_ARGUMENTAL_TOP_K)
    parser.add_argument(
        "--raptor-incluir-chunks",
        action="store_true",
        help=(
            "Incluye tambien nodos chunk de layer 0 en las variantes RAPTOR. "
            "Por defecto solo se usan nodos de resumen."
        ),
    )
    parser.add_argument(
        "--raptor-fuente",
        choices=("mongodb", "local"),
        default=EVALUACION_RAPTOR_FUENTE,
        help="Fuente de las baterias RAPTOR para las pasadas argumentales.",
    )
    parser.add_argument(
        "--raptor-local",
        type=Path,
        help=(
            "Carpeta local con baterias RAPTOR incrementales. Por defecto usa "
            "salidas/argumental/<libro>/raptor_incremental cuando "
            "--raptor-fuente=local."
        ),
    )
    parser.add_argument(
        "--modos-argumentales",
        nargs="+",
        default=EVALUACION_MODOS_ARGUMENTALES,
        choices=("raptor_topk", "raptor_all", "text_only"),
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    modelo_factual = args.modelo or args.modelo_factual
    modelo_argumental = args.modelo or args.modelo_argumental
    salida_factual = args.salida_factual or ruta_por_defecto(
        args.libro,
        "factual.jsonl",
    )
    salida_argumental = args.salida_argumental or ruta_por_defecto(
        args.libro,
        "argumental.jsonl",
    )
    resumenes = []

    if args.tipo in {"factual", "todo"}:
        resumenes.append(
            evaluar_factual(
                nombre_libro=args.libro,
                carpeta_originales=args.originales,
                carpeta_errores=args.errores,
                ruta_salida=salida_factual,
                ruta_traza_reemplazos=args.traza_reemplazos,
                ruta_tripletas=args.tripletas,
                modos=args.modos_factuales,
                desde=args.desde,
                hasta=args.hasta,
                modelo=modelo_factual,
                base_url=args.base_url,
                api_key=args.api_key,
                temperatura=args.temperatura,
                max_tokens=args.max_tokens,
                chunk_chars=args.chunk_chars,
                campos_tripletas_rlm=args.campos_tripletas_rlm,
                top_k_tripletas_rlm=args.top_k_tripletas_rlm,
                min_score_tripletas_rlm=args.min_score_tripletas_rlm,
                top_k_texto_rlm=args.top_k_texto_rlm,
                min_score_texto_rlm=args.min_score_texto_rlm,
            )
        )

    if args.tipo in {"argumental", "todo"}:
        resumenes.append(
            evaluar_argumental(
                nombre_libro=args.libro,
                carpeta_originales=args.originales,
                carpeta_errores=args.errores,
                ruta_salida=salida_argumental,
                ruta_traza_reemplazos=args.traza_reemplazos_argumental,
                desde=args.desde,
                hasta=args.hasta,
                modelo=modelo_argumental,
                base_url=args.base_url,
                api_key=args.api_key,
                temperatura=args.temperatura,
                max_tokens=args.max_tokens,
                top_k=args.top_k,
                modos=args.modos_argumentales,
                usar_chunks=args.raptor_incluir_chunks,
                fuente_raptor=args.raptor_fuente,
                carpeta_raptor=args.raptor_local,
            )
        )

    print(json.dumps(resumenes, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
