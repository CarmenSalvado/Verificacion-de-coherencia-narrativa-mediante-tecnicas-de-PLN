#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any, Callable
from uuid import uuid4

import httpx
from openai import OpenAI

RAIZ_PROYECTO = Path(__file__).resolve().parents[1]
if str(RAIZ_PROYECTO) not in sys.path:
    sys.path.insert(0, str(RAIZ_PROYECTO))

from configuracion.config import (
    GUARDAR_LOGS,
    COUNTERFACTUALS_APPEND_SALIDA,
    COUNTERFACTUALS_BATCH_SIZE,
    COUNTERFACTUALS_ESCRITURA_INCREMENTAL,
    COUNTERFACTUALS_MAX_POR_LLAMADA,
    COUNTERFACTUALS_MAX_TOKENS,
    COUNTERFACTUALS_REPAIR_TEMPERATURA,
    COUNTERFACTUALS_TEMPERATURA,
    DEFAULT_API_KEY,
    DEFAULT_BASE_URL,
    LLM_CONNECT_TIMEOUT_SECONDS,
    LLM_MAX_RETRIES,
    LLM_REQUEST_TIMEOUT_SECONDS,
    MODELO_HECHOS,
    RLM_CF_LIMIT,
    RLM_CF_MIN,
)
from configuracion.prompts.prompts_counterfactuals import (
    PROMPT_COUNTERFACTUALS,
    REPAIR_PROMPT,
)


def crear_cliente_openai(base_url: str, api_key: str) -> OpenAI:
    timeout = httpx.Timeout(
        LLM_REQUEST_TIMEOUT_SECONDS,
        connect=LLM_CONNECT_TIMEOUT_SECONDS,
    )
    return OpenAI(
        base_url=base_url,
        api_key=api_key,
        timeout=timeout,
        max_retries=LLM_MAX_RETRIES,
        http_client=httpx.Client(timeout=timeout),
    )


def leer_tripletas(ruta: Path) -> list[dict[str, Any]]:
    if ruta.suffix == ".jsonl":
        return [
            json.loads(linea)
            for linea in ruta.read_text(encoding="utf-8").splitlines()
            if linea.strip()
        ]

    datos = json.loads(ruta.read_text(encoding="utf-8"))
    if isinstance(datos, list):
        return datos
    if isinstance(datos, dict):
        if isinstance(datos.get("tripletas"), list):
            return datos["tripletas"]
        if isinstance(datos.get("triples"), list):
            return datos["triples"]
        hechos = datos.get("hechos")
        if isinstance(hechos, dict) and isinstance(hechos.get("tripletas"), list):
            return hechos["tripletas"]

    raise ValueError(
        "El archivo debe ser JSONL, una lista JSON, o un objeto con "
        "'tripletas', 'triples' o 'hechos.tripletas'."
    )


def escribir_jsonl(ruta: Path, registros: list[dict[str, Any]]) -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open("w", encoding="utf-8") as archivo:
        for registro in registros:
            archivo.write(json.dumps(registro, ensure_ascii=False) + "\n")


def anexar_jsonl(ruta: Path, registros: list[dict[str, Any]]) -> None:
    if not registros:
        return
    ruta.parent.mkdir(parents=True, exist_ok=True)
    with ruta.open("a", encoding="utf-8") as archivo:
        for registro in registros:
            archivo.write(json.dumps(registro, ensure_ascii=False) + "\n")
        archivo.flush()


def escribir_log_counterfactuals(
    log_dir: str | Path | None,
    *,
    chapter_number: int,
    payload: dict[str, Any],
) -> None:
    if not GUARDAR_LOGS or log_dir is None:
        return
    resolved_log_dir = Path(log_dir)
    resolved_log_dir.mkdir(parents=True, exist_ok=True)
    ruta = resolved_log_dir / f"cf_{chapter_number}_{uuid4().hex[:8]}.json"
    ruta.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def capitulo_de_tripleta(tripleta: dict[str, Any]) -> int:
    valor = tripleta.get("chapter", 0)
    try:
        return int(valor)
    except (TypeError, ValueError):
        return 0


def por_capitulo(tripletas: list[dict[str, Any]]) -> dict[int, list[dict[str, Any]]]:
    agrupadas: dict[int, list[dict[str, Any]]] = {}
    for tripleta in tripletas:
        capitulo = capitulo_de_tripleta(tripleta)
        if capitulo <= 0:
            continue
        agrupadas.setdefault(capitulo, []).append(tripleta)
    return agrupadas


def lotes(items: list[dict[str, Any]], tamano: int) -> list[list[dict[str, Any]]]:
    if tamano <= 0:
        return [items]
    return [items[indice : indice + tamano] for indice in range(0, len(items), tamano)]


def evidencia_de_tripleta(tripleta: dict[str, Any]) -> str:
    return str(tripleta.get("evidence") or "").strip()


def fact_id_de_tripleta(tripleta: dict[str, Any]) -> str:
    return str(tripleta.get("fact_id") or "").strip()


def book_id_de_tripleta(tripleta: dict[str, Any]) -> str:
    return str(tripleta.get("book_id") or "").strip()


def json_compacto(datos: Any) -> str:
    return json.dumps(datos, ensure_ascii=False, separators=(",", ":"))


def persistencia_de_tripleta(tripleta: dict[str, Any]) -> str:
    return str(tripleta.get("persistence") or "").strip().casefold()


def valor_narrativo_de_tripleta(tripleta: dict[str, Any]) -> int:
    try:
        return int(tripleta.get("narrative_value") or 0)
    except (TypeError, ValueError):
        return 0


def tripleta_previa_relevante(tripleta: dict[str, Any]) -> bool:
    return persistencia_de_tripleta(tripleta) in {"stable", "chapter_local"} or (
        valor_narrativo_de_tripleta(tripleta) >= 3
    )


def tripletas_previas_relevantes(tripletas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [
        tripleta
        for tripleta in tripletas
        if tripleta_previa_relevante(tripleta)
    ]


def construir_cf_id(book_id: str, chapter: int, indice_capitulo: int) -> str:
    return f"{book_id}_ch{chapter:02d}_cf_{indice_capitulo:02d}"



def serializar_tripleta_prompt(
    tripleta: dict[str, Any],
    *,
    incluir_evidence: bool,
) -> dict[str, Any]:
    serializada = {
        "fact_id": tripleta.get("fact_id", ""),
        "subject": tripleta.get("subject", ""),
        "relation": tripleta.get("relation", ""),
        "object": tripleta.get("object", ""),
        "type": tripleta.get("type", "other"),
        "narrative_value": tripleta.get("narrative_value", ""),
        "persistence": tripleta.get("persistence", ""),
    }
    if incluir_evidence:
        serializada["evidence"] = evidencia_de_tripleta(tripleta)
    return serializada


def leer_textos_capitulos(carpeta_capitulos: Path | None) -> dict[int, str]:
    if carpeta_capitulos is None or not carpeta_capitulos.exists():
        return {}

    textos: dict[int, str] = {}
    for ruta in sorted(carpeta_capitulos.glob("cap*.txt")):
        if not ruta.is_file():
            continue
        coincidencia = re.search(r"(\d+)", ruta.stem)
        if not coincidencia:
            continue
        textos[int(coincidencia.group(1))] = ruta.read_text(encoding="utf-8")
    return textos


def buscar_todos(texto: str, aguja: str) -> list[tuple[int, int]]:
    if not aguja:
        return []

    coincidencias = []
    inicio = 0
    while True:
        posicion = texto.find(aguja, inicio)
        if posicion == -1:
            return coincidencias
        coincidencias.append((posicion, posicion + len(aguja)))
        inicio = posicion + len(aguja)


def localizar_patch_en_capitulo(
    texto_capitulo: str,
    evidence: str,
    original: str,
) -> tuple[int, int] | None:
    if not texto_capitulo or not original:
        return None

    coincidencias: list[tuple[int, int]] = []
    referencias = [evidence] if evidence else []
    evidence_limpia = evidence.strip().strip('"').strip("'").strip()
    if evidence_limpia and evidence_limpia != evidence:
        referencias.append(evidence_limpia)

    for referencia in referencias:
        for inicio_evidencia, _ in buscar_todos(texto_capitulo, referencia):
            inicio_local = referencia.find(original)
            while inicio_local != -1:
                inicio = inicio_evidencia + inicio_local
                coincidencias.append((inicio, inicio + len(original)))
                inicio_local = referencia.find(original, inicio_local + len(original))

    if not coincidencias:
        coincidencias = buscar_todos(texto_capitulo, original)

    coincidencias_unicas = sorted(set(coincidencias))
    if len(coincidencias_unicas) != 1:
        return None
    return coincidencias_unicas[0]


def campo_objetivo_valido(
    target_field: str,
    original: str,
    tripleta: dict[str, Any],
    *,
    relajar_filtros: bool = False,
) -> bool:
    if target_field not in {"subject", "object"}:
        return False
    valor = str(tripleta.get(target_field) or "").strip()
    if original == valor:
        return True
    return relajar_filtros and bool(original) and valor.count(original) == 1


def normalizar_valor_para_comparar(valor: str) -> str:
    valor = " ".join(valor.casefold().split())
    valor = re.sub(r"^(?:the|a|an)\s+", "", valor)
    return valor.strip(".,;:!?\"'")


def valor_modificado_permitido(
    modificado: str,
    valores_permitidos: set[str],
    *,
    relajar_filtros: bool = False,
) -> bool:
    if modificado in valores_permitidos:
        return True
    if not relajar_filtros:
        return False

    modificado_normalizado = normalizar_valor_para_comparar(modificado)
    return any(
        modificado_normalizado == normalizar_valor_para_comparar(valor)
        for valor in valores_permitidos
    )


def reemplazar_campo_fact(
    valor: str,
    original: str,
    modificado: str,
    *,
    relajar_filtros: bool = False,
) -> str:
    if valor == original:
        return modificado
    if relajar_filtros and original and valor.count(original) == 1:
        return valor.replace(original, modificado, 1)
    return valor


def construir_counterfactual_fact(
    tripleta: dict[str, Any],
    target_field: str,
    modificado: str,
    original: str,
    *,
    relajar_filtros: bool = False,
) -> dict[str, str]:
    subject = str(tripleta.get("subject") or "").strip()
    obj = str(tripleta.get("object") or "").strip()
    return {
        "subject": (
            reemplazar_campo_fact(
                subject,
                original,
                modificado,
                relajar_filtros=relajar_filtros,
            )
            if target_field == "subject"
            else subject
        ),
        "relation": str(tripleta.get("relation") or "").strip(),
        "object": (
            reemplazar_campo_fact(
                obj,
                original,
                modificado,
                relajar_filtros=relajar_filtros,
            )
            if target_field == "object"
            else obj
        ),
    }


def extraer_json_objeto(texto: str) -> dict[str, Any]:
    limpio = texto.strip()
    limpio = re.sub(r"^```(?:json)?\s*", "", limpio, flags=re.IGNORECASE)
    limpio = re.sub(r"\s*```$", "", limpio)
    try:
        resultado = json.loads(limpio)
    except json.JSONDecodeError:
        coincidencia = re.search(r"\{.*\}", limpio, re.DOTALL)
        if not coincidencia:
            raise
        resultado = json.loads(coincidencia.group(0))

    if not isinstance(resultado, dict):
        raise ValueError("La respuesta del LLM debe ser un objeto JSON.")
    return resultado


def llamar_llm_json_con_traza(
    cliente: OpenAI,
    modelo: str,
    prompt: str,
    *,
    temperatura: float,
    max_tokens: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    respuesta = cliente.chat.completions.create(
        model=modelo,
        messages=[{"role": "user", "content": prompt}],
        temperature=temperatura,
        max_tokens=max_tokens,
    )
    contenido = respuesta.choices[0].message.content or ""
    traza = {
        "raw_response": contenido,
        "repaired": False,
        "parse_error": "",
        "repair_response": "",
    }
    try:
        return extraer_json_objeto(contenido), traza
    except Exception as error:
        traza["parse_error"] = str(error)
        reparacion = cliente.chat.completions.create(
            model=modelo,
            messages=[{"role": "user", "content": REPAIR_PROMPT.format(response=contenido)}],
            temperature=COUNTERFACTUALS_REPAIR_TEMPERATURA,
            max_tokens=max_tokens,
        )
        traza["repaired"] = True
        traza["repair_response"] = reparacion.choices[0].message.content or ""
        return extraer_json_objeto(traza["repair_response"]), traza


def texto_counterfactual_valido(
    original: str,
    modificado: str,
    evidence: str,
    *,
    relajar_filtros: bool = False,
) -> bool:
    if not original or not modificado:
        return False
    if "\n" in original or "\r" in original or "\n" in modificado or "\r" in modificado:
        return False
    if original not in evidence:
        return False
    if original.casefold() == modificado.casefold():
        return False
    if "_" in modificado:
        return False

    palabras_original = re.findall(r"\S+", original)
    palabras_modificado = re.findall(r"\S+", modificado)
    if not palabras_original or not palabras_modificado:
        return False
    if (
        not relajar_filtros
        and len(palabras_original) == 1
        and len(palabras_modificado) != 1
    ):
        return False
    if len(palabras_original) <= 3 and len(palabras_modificado) > len(palabras_original) + 2:
        return False

    original_clave = " ".join(original.casefold().split())
    modificado_clave = " ".join(modificado.casefold().split())
    return re.search(rf"(?<!\w){re.escape(original_clave)}(?!\w)", modificado_clave) is None


PRONOMBRES_NO_REEMPLAZABLES = {
    "he",
    "she",
    "him",
    "her",
    "his",
    "hers",
    "himself",
    "herself",
    "they",
    "them",
    "their",
    "theirs",
    "themselves",
    "it",
    "its",
    "itself",
    "this",
    "that",
}


def valores_subject_object(tripletas: list[dict[str, Any]]) -> set[str]:
    valores = set()
    for tripleta in tripletas:
        for campo in ("subject", "object"):
            valor = str(tripleta.get(campo) or "").strip()
            if valor:
                valores.add(valor)
    return valores


def texto_origen_explicito_valido(
    original: str,
    tripleta: dict[str, Any],
    evidence: str,
    *,
    relajar_filtros: bool = False,
) -> bool:
    if original.casefold() in PRONOMBRES_NO_REEMPLAZABLES:
        return False
    candidatos = {
        str(tripleta.get("subject") or "").strip(),
        str(tripleta.get("object") or "").strip(),
    }
    candidatos.discard("")
    if original in candidatos and original in evidence:
        return True
    return (
        relajar_filtros
        and original in evidence
        and any(valor.count(original) == 1 for valor in candidatos)
    )


def anchor_fact_ids_validos(
    item: dict[str, Any],
    previas: list[dict[str, Any]],
    capitulo_actual: int,
) -> list[str]:
    previas_por_id = {
        fact_id_de_tripleta(tripleta): tripleta
        for tripleta in previas
        if fact_id_de_tripleta(tripleta)
    }

    ids = item.get("anchor_fact_ids")
    if isinstance(ids, list):
        normalizados = []
        for fact_id in ids:
            fact_id_limpio = str(fact_id or "").strip()
            tripleta = previas_por_id.get(fact_id_limpio)
            if not tripleta:
                continue
            if capitulo_de_tripleta(tripleta) >= capitulo_actual:
                continue
            if fact_id_limpio not in normalizados:
                normalizados.append(fact_id_limpio)
        if normalizados:
            return normalizados

    return []


def normalizar_counterfactual(
    item: dict[str, Any],
    triples_lote: list[dict[str, Any]],
    previas_relevantes: list[dict[str, Any]],
    capitulo_actual: int,
    indice_capitulo: int,
    texto_capitulo: str,
    *,
    relajar_filtros: bool = False,
) -> tuple[dict[str, Any] | None, str]:
    target_id = str(item.get("target_fact_id") or "").strip()
    if not target_id:
        return None, "missing_target_fact_id"

    tripleta = next(
        (t for t in triples_lote if fact_id_de_tripleta(t) == target_id),
        None,
    )
    if tripleta is None:
        return None, "target_not_in_current_facts"
    tipo_origen = str(tripleta.get("type") or "other").strip() or "other"
    fact_id = fact_id_de_tripleta(tripleta)
    book_id = book_id_de_tripleta(tripleta)
    if not fact_id or not book_id:
        return None, "missing_fact_or_book_id"

    evidence = evidencia_de_tripleta(tripleta)
    original = str(item.get("original_text") or "").strip()
    modificado = str(item.get("modified_text") or "").strip()
    if not texto_counterfactual_valido(
        original,
        modificado,
        evidence,
        relajar_filtros=relajar_filtros,
    ):
        return None, "invalid_patch_text"
    if not texto_origen_explicito_valido(
        original,
        tripleta,
        evidence,
        relajar_filtros=relajar_filtros,
    ):
        return None, "original_not_subject_or_object"

    valores_permitidos = valores_subject_object([*triples_lote, *previas_relevantes])
    if not valor_modificado_permitido(
        modificado,
        valores_permitidos,
        relajar_filtros=relajar_filtros,
    ):
        return None, "modified_text_not_allowed"

    target_field = str(item.get("target_field") or "").strip()
    if not campo_objetivo_valido(
        target_field,
        original,
        tripleta,
        relajar_filtros=relajar_filtros,
    ):
        return None, "invalid_target_field"

    anchor_fact_ids = anchor_fact_ids_validos(item, previas_relevantes, capitulo_actual)
    if not anchor_fact_ids:
        return None, "invalid_anchor_fact_ids"

    span = localizar_patch_en_capitulo(texto_capitulo, evidence, original)
    if span is None:
        return None, "span_not_unique_or_missing"
    char_start, char_end = span

    cf_id = construir_cf_id(book_id, capitulo_actual, indice_capitulo)
    return {
        "cf_id": cf_id,
        "book_id": book_id,
        "chapter": capitulo_actual,
        "type": tipo_origen,
        "counterfactual_fact": construir_counterfactual_fact(
            tripleta,
            target_field,
            modificado,
            original,
            relajar_filtros=relajar_filtros,
        ),
        "target_fact_id": fact_id,
        "anchor_fact_ids": anchor_fact_ids,
        "patch": {
            "target_field": target_field,
            "original_text": original,
            "modified_text": modificado,
            "char_start": char_start,
            "char_end": char_end,
        },
        "reason": item.get("reason", ""),
    }, "ok"


def generar_counterfactuals(
    tripletas: list[dict[str, Any]],
    cliente: OpenAI,
    *,
    textos_capitulos: dict[int, str] | None = None,
    modelo: str,
    temperatura: float,
    max_tokens: int,
    batch_size: int,
    min_por_capitulo: int,
    max_por_capitulo: int,
    max_por_llamada: int,
    desde: int | None = None,
    hasta: int | None = None,
    relajar_filtros: bool = False,
    al_terminar_capitulo: Callable[[int, list[dict[str, Any]]], None] | None = None,
    carpeta_logs: Path | None = None,
    modelo_log: str = "",
    base_url_log: str = "",
) -> list[dict[str, Any]]:
    agrupadas = por_capitulo(tripletas)
    resultado: list[dict[str, Any]] = []
    previas_acumuladas: list[dict[str, Any]] = []
    textos_capitulos = textos_capitulos or {}

    for capitulo in sorted(agrupadas):
        actuales = agrupadas[capitulo]
        print(
            f"[tripletas_llm] cap{capitulo}: preparando {len(actuales)} "
            "tripletas actuales",
            flush=True,
        )
        if desde is not None and capitulo < desde:
            previas_acumuladas.extend(actuales)
            continue
        if hasta is not None and capitulo > hasta:
            break
        if not previas_acumuladas:
            print(
                f"[tripletas_llm] cap{capitulo}: sin tripletas previas, omitido",
                flush=True,
            )
            previas_acumuladas.extend(actuales)
            continue
        texto_capitulo = textos_capitulos.get(capitulo, "")
        if not texto_capitulo:
            print(
                f"[tripletas_llm] cap{capitulo}: sin texto de capitulo, omitido",
                flush=True,
            )
            previas_acumuladas.extend(actuales)
            continue

        generados_capitulo = 0
        counterfactuals_capitulo: list[dict[str, Any]] = []
        claves_counterfactuals_capitulo: set[tuple[str, str, str, str]] = set()
        rechazos_capitulo: Counter[str] = Counter()
        logs_peticiones: list[dict[str, Any]] = []
        chapter_label = str(actuales[0].get("chapter_label") or "") if actuales else ""
        for lote in lotes(actuales, batch_size):
            if generados_capitulo >= max_por_capitulo:
                break
            intentos_lote = max(
                1,
                (max_por_capitulo + max(1, max_por_llamada) - 1)
                // max(1, max_por_llamada),
            )
            for intento_lote in range(1, intentos_lote + 1):
                if generados_capitulo >= max_por_capitulo:
                    break
                previas_relevantes_prompt = tripletas_previas_relevantes(
                    previas_acumuladas
                )
                print(
                    f"[tripletas_llm] cap{capitulo}: construyendo prompt "
                    f"intento {intento_lote}/{intentos_lote} con "
                    f"{len(lote)} actuales y {len(previas_relevantes_prompt)}/"
                    f"{len(previas_acumuladas)} previas relevantes",
                    flush=True,
                )
                max_solicitados = min(
                    max(1, max_por_llamada),
                    max_por_capitulo - generados_capitulo,
                )
                min_solicitados = min(
                    max_solicitados,
                    max(0, min_por_capitulo - generados_capitulo),
                )
                max_tokens_llamada = min(
                    max_tokens,
                    max(1200, 500 * max_solicitados),
                )

                already_selected_json = json_compacto(
                    [
                        {
                            "target_fact_id": cf["target_fact_id"],
                            "patch": cf["patch"],
                        }
                        for cf in counterfactuals_capitulo
                    ]
                )
                current_triples_json = json_compacto(
                    [
                        serializar_tripleta_prompt(
                            tripleta,
                            incluir_evidence=True,
                        )
                        for tripleta in lote
                    ],
                )
                previous_triples_json = json_compacto(
                    [
                        serializar_tripleta_prompt(
                            tripleta,
                            incluir_evidence=True,
                        )
                        for tripleta in previas_relevantes_prompt
                    ],
                )

                prompt = PROMPT_COUNTERFACTUALS.format(
                    chapter=capitulo,
                    min_counterfactuals=min_solicitados,
                    max_counterfactuals=max_solicitados,
                    already_selected_json=already_selected_json,
                    current_triples_json=current_triples_json,
                    previous_triples_json=previous_triples_json,
                )
                prompt_base_chars = len(prompt) - (
                    len(already_selected_json)
                    + len(current_triples_json)
                    + len(previous_triples_json)
                )
                prompt_section_chars = {
                    "instructions_and_headers": prompt_base_chars,
                    "already_selected_json": len(already_selected_json),
                    "current_facts_json": len(current_triples_json),
                    "previous_facts_json": len(previous_triples_json),
                    "total": len(prompt),
                }
                print(
                    f"[tripletas_llm] cap{capitulo}: llamando LLM con "
                    f"{len(lote)} actuales, {len(previas_relevantes_prompt)}/"
                    f"{len(previas_acumuladas)} previas relevantes, "
                    f"solicitados={min_solicitados}-{max_solicitados}, "
                    f"prompt={len(prompt)} chars "
                    f"(instr={prompt_section_chars['instructions_and_headers']}, "
                    f"actuales={prompt_section_chars['current_facts_json']}, "
                    f"previas={prompt_section_chars['previous_facts_json']}), "
                    f"max_tokens={max_tokens_llamada}",
                    flush=True,
                )
                inicio_llm = time.monotonic()
                try:
                    respuesta, traza_llm = llamar_llm_json_con_traza(
                        cliente,
                        modelo,
                        prompt,
                        temperatura=temperatura,
                        max_tokens=max_tokens_llamada,
                    )
                except Exception as error:
                    duracion_llm = time.monotonic() - inicio_llm
                    error_payload = {
                        "current_facts_count": len(lote),
                        "previous_relevant_facts_count": len(previas_relevantes_prompt),
                        "previous_total_facts_count": len(previas_acumuladas),
                        "min_counterfactuals": min_solicitados,
                        "max_counterfactuals": max_solicitados,
                        "prompt_chars": len(prompt),
                        "prompt_section_chars": prompt_section_chars,
                        "prompt": prompt,
                        "max_tokens": max_tokens_llamada,
                        "duration_seconds": round(duracion_llm, 3),
                        "error_type": type(error).__name__,
                        "error": str(error),
                    }
                    logs_peticiones.append(error_payload)
                    print(
                        f"[tripletas_llm] cap{capitulo}: error LLM tras "
                        f"{duracion_llm:.1f}s: {type(error).__name__}: {error}",
                        flush=True,
                    )
                    break
                duracion_llm = time.monotonic() - inicio_llm
                items = respuesta.get("counterfactuals", [])
                if not isinstance(items, list):
                    items = []
                print(
                    f"[tripletas_llm] cap{capitulo}: LLM respondio en "
                    f"{duracion_llm:.1f}s con {len(items)} candidatos brutos",
                    flush=True,
                )

                aceptados_peticion: list[dict[str, Any]] = []
                rechazos_peticion: Counter[str] = Counter()
                for item in items:
                    if not isinstance(item, dict):
                        rechazos_capitulo["item_not_object"] += 1
                        rechazos_peticion["item_not_object"] += 1
                        continue
                    normalizado, motivo = normalizar_counterfactual(
                        item,
                        lote,
                        previas_acumuladas,
                        capitulo_actual=capitulo,
                        indice_capitulo=generados_capitulo + 1,
                        texto_capitulo=texto_capitulo,
                        relajar_filtros=relajar_filtros,
                    )
                    if normalizado is None:
                        rechazos_capitulo[motivo] += 1
                        rechazos_peticion[motivo] += 1
                        continue
                    clave_cf = (
                        normalizado["target_fact_id"],
                        normalizado["patch"]["target_field"],
                        normalizado["patch"]["original_text"],
                        normalizado["patch"]["modified_text"],
                    )
                    if clave_cf in claves_counterfactuals_capitulo:
                        rechazos_capitulo["duplicate_counterfactual"] += 1
                        rechazos_peticion["duplicate_counterfactual"] += 1
                        continue
                    claves_counterfactuals_capitulo.add(clave_cf)
                    resultado.append(normalizado)
                    counterfactuals_capitulo.append(normalizado)
                    aceptados_peticion.append(normalizado)
                    generados_capitulo += 1
                    if generados_capitulo >= max_por_capitulo:
                        break

                logs_peticiones.append(
                    {
                        "current_facts_count": len(lote),
                        "previous_relevant_facts_count": len(
                            previas_relevantes_prompt
                        ),
                        "previous_total_facts_count": len(previas_acumuladas),
                        "min_counterfactuals": min_solicitados,
                        "max_counterfactuals": max_solicitados,
                        "prompt_chars": len(prompt),
                        "prompt_section_chars": prompt_section_chars,
                        "prompt": prompt,
                        "max_tokens": max_tokens_llamada,
                        "duration_seconds": round(duracion_llm, 3),
                        "parse_repaired": traza_llm["repaired"],
                        "parse_error": traza_llm["parse_error"],
                        "raw_response": traza_llm["raw_response"],
                        "repair_response": traza_llm["repair_response"],
                        "raw_counterfactuals": items,
                        "accepted_counterfactuals": aceptados_peticion,
                        "rejection_counts": dict(rechazos_peticion),
                    }
                )
                if not aceptados_peticion and generados_capitulo >= min_por_capitulo:
                    break

        if generados_capitulo < min_por_capitulo:
            faltantes = min_por_capitulo - generados_capitulo
            logs_peticiones.append(
                {
                    "type": "llm_minimum_not_reached",
                    "minimum": min_por_capitulo,
                    "accepted": generados_capitulo,
                    "missing": faltantes,
                }
            )
            print(
                f"[tripletas_llm] cap{capitulo}: LLM genero "
                f"{generados_capitulo}/{min_por_capitulo}; sin fallback",
                flush=True,
            )

        if al_terminar_capitulo is not None:
            al_terminar_capitulo(capitulo, counterfactuals_capitulo)

        escribir_log_counterfactuals(
            carpeta_logs / f"cap{capitulo}" if carpeta_logs is not None else None,
            chapter_number=capitulo,
            payload={
                "chapter_number": capitulo,
                "chapter_label": chapter_label,
                "model": modelo_log,
                "base_url": base_url_log,
                "current_facts_total": len(actuales),
                "previous_relevant_facts_total": len(
                    tripletas_previas_relevantes(previas_acumuladas)
                ),
                "previous_facts_total": len(previas_acumuladas),
                "min_counterfactuals": min_por_capitulo,
                "max_counterfactuals": max_por_capitulo,
                "relaxed_filters": relajar_filtros,
                "requests": logs_peticiones,
                "raw_candidates": sum(
                    len(peticion.get("raw_counterfactuals", []))
                    for peticion in logs_peticiones
                ),
                "accepted": len(counterfactuals_capitulo),
                "rejection_counts": dict(rechazos_capitulo),
                "counterfactuals": counterfactuals_capitulo,
            },
        )

        print(
            f"[tripletas_llm] cap{capitulo}: {generados_capitulo} counterfactuals "
            f"(min {min_por_capitulo}, max {max_por_capitulo}) "
            f"con {len(tripletas_previas_relevantes(previas_acumuladas))}/"
            f"{len(previas_acumuladas)} tripletas previas relevantes"
            ,
            flush=True,
        )
        if rechazos_capitulo:
            resumen_rechazos = ", ".join(
                f"{motivo}={cantidad}"
                for motivo, cantidad in rechazos_capitulo.most_common()
            )
            print(
                f"[tripletas_llm] cap{capitulo}: descartes: {resumen_rechazos}",
                flush=True,
            )
        previas_acumuladas.extend(actuales)

    return resultado


def generar_counterfactuals_desde_archivo(
    ruta_tripletas: Path,
    ruta_salida: Path,
    *,
    carpeta_capitulos: Path | None = None,
    carpeta_logs: Path | None = None,
    modelo: str = MODELO_HECHOS,
    base_url: str = DEFAULT_BASE_URL,
    api_key: str = DEFAULT_API_KEY,
    temperatura: float = COUNTERFACTUALS_TEMPERATURA,
    max_tokens: int = COUNTERFACTUALS_MAX_TOKENS,
    batch_size: int = COUNTERFACTUALS_BATCH_SIZE,
    min_por_capitulo: int = RLM_CF_MIN,
    max_por_capitulo: int = RLM_CF_LIMIT,
    max_por_llamada: int = COUNTERFACTUALS_MAX_POR_LLAMADA,
    desde: int | None = None,
    hasta: int | None = None,
    relajar_filtros: bool = False,
    escritura_incremental: bool = COUNTERFACTUALS_ESCRITURA_INCREMENTAL,
    append_salida: bool = COUNTERFACTUALS_APPEND_SALIDA,
) -> dict[str, Any]:
    tripletas = leer_tripletas(ruta_tripletas)
    if carpeta_capitulos is None:
        candidata = ruta_tripletas.parent / "capitulos"
        carpeta_capitulos = candidata if candidata.exists() else None
    textos_capitulos = leer_textos_capitulos(carpeta_capitulos)
    if escritura_incremental:
        ruta_salida.parent.mkdir(parents=True, exist_ok=True)
        if not append_salida:
            ruta_salida.write_text("", encoding="utf-8")
    print(
        f"[tripletas_llm] cliente LLM: modelo={modelo}, base_url={base_url}",
        flush=True,
    )
    cliente = crear_cliente_openai(base_url=base_url, api_key=api_key)
    try:
        counterfactuals = generar_counterfactuals(
            tripletas,
            cliente,
            textos_capitulos=textos_capitulos,
            modelo=modelo,
            temperatura=temperatura,
            max_tokens=max_tokens,
            batch_size=batch_size,
            min_por_capitulo=min_por_capitulo,
            max_por_capitulo=max_por_capitulo,
            max_por_llamada=max_por_llamada,
            desde=desde,
            hasta=hasta,
            relajar_filtros=relajar_filtros,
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
        escribir_jsonl(ruta_salida, counterfactuals)
    return {
        "tripletas": tripletas,
        "counterfactuals": counterfactuals,
        "ruta_tripletas": str(ruta_tripletas),
        "ruta_counterfactuals": str(ruta_salida),
        "carpeta_capitulos": str(carpeta_capitulos) if carpeta_capitulos else "",
        "escritura_incremental": escritura_incremental,
        "append_salida": append_salida,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Genera counterfactuals con un LLM usando solo tripletas y "
            "anclandolos en hechos de capitulos anteriores."
        )
    )
    parser.add_argument("tripletas", type=Path, help="JSON/JSONL de tripletas.")
    parser.add_argument(
        "--carpeta-capitulos",
        type=Path,
        help="Carpeta con capN.txt para calcular char_start/char_end.",
    )
    parser.add_argument(
        "--salida",
        type=Path,
        help="JSONL de counterfactuals. Por defecto se crea junto al archivo de tripletas.",
    )
    parser.add_argument(
        "--carpeta-logs",
        type=Path,
        help="Carpeta donde guardar logs JSON por capitulo de la generacion CF.",
    )
    parser.add_argument("--modelo", default=MODELO_HECHOS)
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--api-key", default=DEFAULT_API_KEY)
    parser.add_argument("--temperatura", type=float, default=COUNTERFACTUALS_TEMPERATURA)
    parser.add_argument("--max-tokens", type=int, default=COUNTERFACTUALS_MAX_TOKENS)
    parser.add_argument(
        "--batch-size",
        type=int,
        default=COUNTERFACTUALS_BATCH_SIZE,
        help=(
            "Numero de tripletas actuales por llamada. Usa 0 para mandar "
            "todas las tripletas del capitulo juntas."
        ),
    )
    parser.add_argument(
        "--min-por-capitulo",
        type=int,
        default=RLM_CF_MIN,
        help="Minimo objetivo de counterfactuals validos por capitulo.",
    )
    parser.add_argument(
        "--max-por-capitulo",
        type=int,
        default=RLM_CF_LIMIT,
        help="Limite de counterfactuals aceptados por capitulo.",
    )
    parser.add_argument(
        "--max-por-llamada",
        type=int,
        default=COUNTERFACTUALS_MAX_POR_LLAMADA,
        help="Maximo de counterfactuals que se piden en cada llamada al LLM.",
    )
    parser.add_argument("--desde", type=int, help="Primer capitulo a procesar.")
    parser.add_argument("--hasta", type=int, help="Ultimo capitulo a procesar.")
    parser.add_argument(
        "--append-salida",
        action="store_true",
        help=(
            "No vacia el JSONL de salida antes de escribir. Util para continuar "
            "desde un capitulo concreto conservando counterfactuals previos."
        ),
    )
    parser.add_argument(
        "--relajar-filtros",
        action="store_true",
        help=(
            "Acepta candidatos aplicables con equivalencias textuales mas flexibles "
            "para generar una salida menos filtrada."
        ),
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    ruta_salida = args.salida or args.tripletas.with_name(
        f"{args.tripletas.stem}_counterfactuals_llm.jsonl"
    )
    resultado = generar_counterfactuals_desde_archivo(
        args.tripletas,
        ruta_salida,
        carpeta_capitulos=args.carpeta_capitulos,
        carpeta_logs=args.carpeta_logs,
        modelo=args.modelo,
        base_url=args.base_url,
        api_key=args.api_key,
        temperatura=args.temperatura,
        max_tokens=args.max_tokens,
        batch_size=args.batch_size,
        min_por_capitulo=args.min_por_capitulo,
        max_por_capitulo=args.max_por_capitulo,
        max_por_llamada=args.max_por_llamada,
        desde=args.desde,
        hasta=args.hasta,
        append_salida=args.append_salida,
        relajar_filtros=args.relajar_filtros,
    )
    print(
        json.dumps(
            {
                "tripletas": len(resultado["tripletas"]),
                "counterfactuals": len(resultado["counterfactuals"]),
                "ruta_salida": resultado["ruta_counterfactuals"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
