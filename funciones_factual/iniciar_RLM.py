from __future__ import annotations

import json
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
from openai import OpenAI

from configuracion.config import (
    GUARDAR_LOGS,
    DEFAULT_API_KEY,
    DEFAULT_BASE_URL,
    CARPETA_LOGS_EXTRACCION_HECHOS,
    MODELO_HECHOS,
    RLM_BATCH_MAX_WORKERS,
    RLM_CHUNK_CHARS,
    RLM_CONNECT_TIMEOUT_SECONDS,
    RLM_EVIDENCE_MAX_CHARS,
    RLM_HTTP_TIMEOUT_NONE,
    RLM_LLM_MAX_TOKENS,
    RLM_LLM_TEMPERATURE,
    RLM_NARRATIVE_VALUE_MAX,
    RLM_NARRATIVE_VALUE_MIN,
    RLM_REPAIR_MAX_TOKENS,
    RLM_REPAIR_TEMPERATURE,
    RLM_REQUEST_TIMEOUT_SECONDS,
)
from configuracion.prompts.prompts_RLM import (
    LLM_CHUNK_PROMPT,
    LLM_REPAIR_PROMPT,
)

_CATEGORIES = {
    "character",
    "place",
    "event",
    "social_relation",
    "object",
    "other",
}

_PERSISTENCE_VALUES = {
    "temporary",
    "chapter_local",
    "stable",
    "unknown",
}

_PRONOUN_ENTITIES = {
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
    "it",
    "its",
    "itself",
}

_TITLE_CANONICAL = {
    "mr": "Mr.",
    "mrs": "Mrs.",
    "ms": "Ms.",
    "miss": "Miss",
    "dr": "Dr.",
    "prof": "Prof.",
    "sir": "Sir",
}

_LOW_VALUE_RELATIONS = {
    "looks",
    "looks_at",
    "watches",
    "smiles",
    "laughs",
    "nods",
    "turns",
    "turns_to",
    "sits",
    "sits_down",
    "stands",
    "stands_up",
    "opens",
    "closes",
    "answers",
    "replies",
    "cries",
    "shouts",
    "exclaims",
}


def crear_cliente_openai(base_url: str, api_key: str) -> OpenAI:
    timeout = (
        None
        if RLM_HTTP_TIMEOUT_NONE
        else httpx.Timeout(RLM_REQUEST_TIMEOUT_SECONDS, connect=RLM_CONNECT_TIMEOUT_SECONDS)
    )
    return OpenAI(
        base_url=base_url,
        api_key=api_key,
        http_client=httpx.Client(timeout=timeout),
    )


def chunk_text(text: str, max_chars: int = RLM_CHUNK_CHARS) -> list[str]:
    max_chars = int(max_chars or RLM_CHUNK_CHARS)
    paragraphs = [part.strip() for part in re.split(r"\n\s*\n", text) if part.strip()]
    if not paragraphs:
        paragraphs = [text.strip()] if text.strip() else []

    chunks = []
    current = ""

    for paragraph in paragraphs:
        separator = "\n\n" if current else ""
        if len(paragraph) > max_chars:
            if current:
                chunks.append(current)
                current = ""
            for start in range(0, len(paragraph), max_chars):
                part = paragraph[start : start + max_chars].strip()
                if part:
                    chunks.append(part)
            continue

        if current and len(current) + len(separator) + len(paragraph) > max_chars:
            chunks.append(current)
            current = paragraph
        else:
            current = current + separator + paragraph

    if current:
        chunks.append(current)
    return chunks


def json_object_from_text(text: str) -> dict[str, Any]:
    cleaned = str(text or "").strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        parsed = json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if not match:
            raise
        parsed = json.loads(match.group(0))

    if not isinstance(parsed, dict):
        raise ValueError("La respuesta del LLM debe ser un objeto JSON.")
    return parsed


def canonical_entity(value: Any) -> str:
    text = " ".join(str(value or "").replace("*", " ").strip().split())

    def replace_title(match: re.Match[str]) -> str:
        title = _TITLE_CANONICAL.get(match.group(1).casefold(), match.group(1))
        return title + " "

    text = re.sub(
        r"\b(Mr|Mrs|Ms|Miss|Dr|Prof|Sir)\b\.?\s*",
        replace_title,
        text,
        flags=re.IGNORECASE,
    )
    return " ".join(text.split())


def normalize_relation(relation: Any) -> str:
    value = str(relation or "").strip().casefold().replace("*", " ")
    if value in _CATEGORIES:
        return ""

    value = re.sub(r"[^a-z0-9]+", "_", value).strip("_")
    if value in _CATEGORIES:
        return ""
    return value


def normalize_quote_text(value: Any) -> str:
    return " ".join(
        str(value or "")
        .replace("“", '"')
        .replace("”", '"')
        .replace("‘", "'")
        .replace("’", "'")
        .split()
    )


def quote_is_literal_in_text(evidence: Any, text: str) -> bool:
    if not evidence:
        return False

    evidence_text = str(evidence).strip()
    if evidence_text in text:
        return True

    normalized_text = normalize_quote_text(text)
    normalized_evidence = normalize_quote_text(evidence_text).strip('"').strip("'")
    return bool(normalized_evidence and normalized_evidence in normalized_text)


def normalize_triple(triple: Any) -> dict[str, Any] | None:
    if not isinstance(triple, dict):
        return None

    subject = canonical_entity(triple.get("subject", ""))
    relation = normalize_relation(triple.get("relation", ""))
    obj = canonical_entity(triple.get("object", ""))
    evidence = triple.get("evidence")
    triple_type = str(triple.get("type", "")).strip().casefold()
    persistence = str(triple.get("persistence", "unknown")).strip()

    if evidence is None or triple_type not in _CATEGORIES:
        return None
    if persistence not in _PERSISTENCE_VALUES:
        persistence = "unknown"
    try:
        narrative_value = int(triple.get("narrative_value", 1))
    except (TypeError, ValueError):
        narrative_value = 1

    evidence = str(evidence).strip()
    if subject.casefold() in _PRONOUN_ENTITIES:
        return None
    if obj.casefold() in _PRONOUN_ENTITIES:
        return None
    if not subject or not relation or not obj or not evidence:
        return None

    return {
        "subject": subject,
        "relation": relation,
        "object": obj,
        "type": triple_type,
        "evidence": evidence[:RLM_EVIDENCE_MAX_CHARS],
        "narrative_value": max(
            RLM_NARRATIVE_VALUE_MIN,
            min(RLM_NARRATIVE_VALUE_MAX, narrative_value),
        ),
        "persistence": persistence,
    }


def call_llm(
    cliente: OpenAI,
    *,
    modelo: str,
    prompt: str,
    temperature: float = RLM_LLM_TEMPERATURE,
    max_tokens: int = RLM_LLM_MAX_TOKENS,
) -> str:
    respuesta = cliente.chat.completions.create(
        model=modelo,
        messages=[{"role": "user", "content": prompt}],
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return respuesta.choices[0].message.content or ""


def call_llm_batched(
    prompts: list[str],
    *,
    modelo: str,
    base_url: str,
    api_key: str,
    temperature: float = RLM_LLM_TEMPERATURE,
    max_tokens: int = RLM_LLM_MAX_TOKENS,
) -> list[str]:
    if not prompts:
        return []

    def run(prompt: str) -> str:
        cliente = crear_cliente_openai(base_url=base_url, api_key=api_key)
        try:
            return call_llm(
                cliente,
                modelo=modelo,
                prompt=prompt,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        finally:
            cliente.close()

    with ThreadPoolExecutor(max_workers=min(RLM_BATCH_MAX_WORKERS, len(prompts))) as executor:
        return list(executor.map(run, prompts))


def parse_or_repair_response(
    response: str,
    *,
    modelo: str,
    base_url: str,
    api_key: str,
) -> dict[str, Any]:
    try:
        parsed = json_object_from_text(response)
    except Exception:
        cliente = crear_cliente_openai(base_url=base_url, api_key=api_key)
        try:
            repaired = call_llm(
                cliente,
                modelo=modelo,
                prompt=LLM_REPAIR_PROMPT.format(response=str(response)),
                temperature=RLM_REPAIR_TEMPERATURE,
                max_tokens=RLM_REPAIR_MAX_TOKENS,
            )
        finally:
            cliente.close()
        parsed = json_object_from_text(repaired)

    if isinstance(parsed.get("triples"), list):
        return parsed
    return {"triples": []}


def deduplicate_triples(triples: list[dict[str, Any]]) -> list[dict[str, Any]]:
    unique = []
    seen = set()
    for triple in triples:
        key = (
            triple["subject"].casefold(),
            triple["relation"].casefold(),
            triple["object"].casefold(),
        )
        if key in seen:
            continue
        seen.add(key)
        unique.append(triple)
    return unique


def filter_low_value_triples(
    scored_triples: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    kept = []
    discarded = []

    for triple in scored_triples:
        try:
            value = int(triple.get("narrative_value", 1))
        except (TypeError, ValueError):
            value = 1

        if value <= 1 or (
            triple.get("type") == "event" and triple.get("relation", "") in _LOW_VALUE_RELATIONS
        ):
            discarded.append(triple)
        else:
            kept.append(triple)

    return kept, discarded


def write_llm_log(
    log_dir: str | Path | None,
    *,
    chapter_number: int,
    payload: dict[str, Any],
) -> None:
    if not GUARDAR_LOGS:
        return
    resolved_log_dir = Path(log_dir) if log_dir is not None else CARPETA_LOGS_EXTRACCION_HECHOS
    resolved_log_dir.mkdir(parents=True, exist_ok=True)
    ruta = resolved_log_dir / f"llm_{chapter_number}_{uuid4().hex[:8]}.json"
    ruta.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def extract_chapter_facts(
    chapter_text: str,
    *,
    chapter_number: int,
    chapter_label: str,
    model_name: str = MODELO_HECHOS,
    base_url: str = DEFAULT_BASE_URL,
    api_key: str = DEFAULT_API_KEY,
    max_iterations: int | None = None,
    max_depth: int | None = None,
    log_dir: str | Path | None = None,
    verbose: bool = False,
    chunk_chars: int = RLM_CHUNK_CHARS,
) -> dict[str, Any]:
    del max_iterations, max_depth

    chunks = chunk_text(chapter_text, max_chars=chunk_chars)
    print(
        f"[LLM] cap{chapter_number}: {len(chunks)} chunks preparados",
        flush=True,
    )
    prompts = [
        LLM_CHUNK_PROMPT.format(
            chapter_number=chapter_number,
            chapter_label=chapter_label,
            chunk_index=index,
            chunk_count=len(chunks),
            chunk=chunk,
        )
        for index, chunk in enumerate(chunks, start=1)
    ]

    print(f"[LLM] cap{chapter_number}: llamando al modelo", flush=True)
    responses = call_llm_batched(
        prompts,
        modelo=model_name,
        base_url=base_url,
        api_key=api_key,
        temperature=RLM_LLM_TEMPERATURE,
        max_tokens=RLM_LLM_MAX_TOKENS,
    )
    print(f"[LLM] cap{chapter_number}: respuestas recibidas", flush=True)

    accepted_triples = []
    parse_errors = 0
    invalid_evidence = 0
    for response, chunk in zip(responses, chunks):
        try:
            parsed = parse_or_repair_response(
                response,
                modelo=model_name,
                base_url=base_url,
                api_key=api_key,
            )
        except Exception:
            parse_errors += 1
            continue

        for triple in parsed.get("triples", []):
            normalized = normalize_triple(triple)
            if normalized is None:
                continue

            if quote_is_literal_in_text(normalized["evidence"], chunk):
                accepted_triples.append(normalized)
            else:
                invalid_evidence += 1

    validated_triples = deduplicate_triples(accepted_triples)
    final_triples, _ = filter_low_value_triples(validated_triples)
    print(
        f"[LLM] cap{chapter_number}: {len(accepted_triples)} con evidencia literal, "
        f"{len(final_triples)} finales",
        flush=True,
    )
    if parse_errors or invalid_evidence:
        print(
            f"[LLM] cap{chapter_number}: descartes "
            f"parse={parse_errors}, evidencia_no_literal={invalid_evidence}",
            flush=True,
        )

    result = {
        "triples": final_triples,
    }

    write_llm_log(
        log_dir,
        chapter_number=chapter_number,
        payload={
            "chapter_number": chapter_number,
            "chapter_label": chapter_label,
            "model": model_name,
            "base_url": base_url,
            "chunks": len(chunks),
            "parse_errors": parse_errors,
            "invalid_evidence": invalid_evidence,
            "triples": final_triples,
        },
    )
    if verbose:
        print(f"[LLM] cap{chapter_number}: {len(final_triples)} hechos extraidos")

    return result
