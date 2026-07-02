#!/usr/bin/env python3
#Aplicamos el counterfactual del RLM, no usa LLM, es determinista

from __future__ import annotations

import json
import re
from bisect import bisect_right
from pathlib import Path
from typing import Any, Iterable

# Error controlado de reemplazo.
class ReplacementError(ValueError):
    """Raised when a replacement cannot be safely applied."""

# Archivo de un capitulo.
class ChapterFile:
    def __init__(self, chapter: int, path: Path):
        self.chapter = chapter
        self.path = path


# Cambio ya localizado.
class LocatedReplacement:
    def __init__(
        self,
        change: dict[str, Any],
        original_start: int,
        original_end: int,
        modified_start: int,
        modified_end: int,
    ):
        self.change = change
        self.original_start = original_start
        self.original_end = original_end
        self.modified_start = modified_start
        self.modified_end = modified_end


REPORT_CHANGE_FIELDS = (
    "cf_id",
    "book_id",
    "chapter",
    "type",
    "counterfactual_fact",
    "target_fact_id",
    "anchor_fact_ids",
    "previous_summary_used",
    "chunk_id",
    "patch",
    "evidence",
    "token_start",
    "token_end",
    "before_text",
    "after_text",
    "error",
)


# Extrae el numero del capitulo.
def extract_chapter_number(path: Path) -> int | None:
    filename = path.stem.lower()
    preferred_match = re.search(
        r"(?:capitulo|chapter|cap)[^\d]*(\d+)",
        filename,
    )

    if preferred_match:
        return int(preferred_match.group(1))

    fallback_match = re.search(r"(\d+)", filename)
    return int(fallback_match.group(1)) if fallback_match else None


# Busca archivos de capitulos.
def discover_chapter_files(root: Path, chapter_glob: str) -> list[ChapterFile]:
    if not root.exists():
        raise FileNotFoundError(f"Chapter directory does not exist: {root}")

    chapter_files = []

    for path in sorted(root.glob(chapter_glob)):
        if not path.is_file():
            continue

        chapter = extract_chapter_number(path)
        if chapter is None:
            continue

        chapter_files.append(ChapterFile(chapter=chapter, path=path))

    if not chapter_files:
        raise FileNotFoundError(
            f"No chapter files found with glob {chapter_glob!r} in {root}"
        )

    return chapter_files


# Valida un texto obligatorio.
def require_non_empty_string(value: Any, error_message: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ReplacementError(error_message)

    return value.strip()


# Itera coincidencias exactas.
def iter_match_spans(text: str, needle: str):
    if not needle:
        return

    search_from = 0

    while True:
        start = text.find(needle, search_from)

        if start == -1:
            return

        end = start + len(needle)
        yield start, end
        search_from = end


# Devuelve todas las coincidencias.
def find_all_matches(text: str, needle: str) -> list[tuple[int, int]]:
    """Return all non-overlapping exact match spans."""
    return list(iter_match_spans(text, needle))


# Calcula inicios de linea.
def line_starts_for_text(text: str) -> list[int]:
    """Return char offsets where each 1-based line starts."""
    return [0, *[match.end() for match in re.finditer(r"\n", text)]]


# Convierte offset a linea.
def line_number_from_starts(line_starts: list[int], char_start: int) -> int:
    """Return the 1-based line number for a char offset."""
    return bisect_right(line_starts, char_start)


# Crea una muestra del contexto.
def context_snippet(text: str, char_start: int, char_end: int, radius: int = 80) -> str:
    """Return a compact one-line context snippet around a char span."""
    snippet_start = max(0, char_start - radius)
    snippet_end = min(len(text), char_end + radius)
    return " ".join(text[snippet_start:snippet_end].split())


# Lista candidatos ambiguos.
def build_match_candidates(
    text: str,
    needle: str,
    radius: int = 80,
) -> list[dict[str, Any]]:
    """Build manual disambiguation candidates for every match."""
    candidates = []
    line_starts = line_starts_for_text(text)

    for index, (start, end) in enumerate(find_all_matches(text, needle), start=1):
        candidates.append(
            {
                "match_index": index,
                "char_start": start,
                "char_end": end,
                "line": line_number_from_starts(line_starts, start),
                "snippet": context_snippet(text, start, end, radius=radius),
            }
        )

    return candidates


# Usa contexto antes/despues.
def span_by_context_in_spans(
    text: str,
    needle: str,
    spans: list[tuple[int, int]],
    before_text: str | None = None,
    after_text: str | None = None,
) -> tuple[int, int]:
    """Find one precomputed span constrained by before/after context."""
    matches = []

    for start, end in spans:
        if before_text is not None and before_text not in text[:start]:
            continue

        if after_text is not None and after_text not in text[end:]:
            continue

        matches.append((start, end))

    if not matches:
        raise ReplacementError(
            f"original_text was not found with the provided context: {needle!r}"
        )

    if len(matches) > 1:
        raise ReplacementError(
            f"context matched {len(matches)} spans for original_text: {needle!r}"
        )

    return matches[0]


# Usa la cita como ancla.
def span_by_evidence(
    text: str,
    needle: str,
    evidence: str,
) -> tuple[int, int] | None:
    """Locate needle by constraining it to an exact evidence quote."""
    if not evidence:
        return None

    matches = []
    evidence_values = [evidence]
    stripped_evidence = evidence.strip().strip('"').strip("'").strip()
    if stripped_evidence and stripped_evidence != evidence:
        evidence_values.append(stripped_evidence)

    for reference in evidence_values:
        for ref_start, ref_end in find_all_matches(text, reference):
            local_start = reference.find(needle)

            while local_start != -1:
                start = ref_start + local_start
                end = start + len(needle)
                matches.append((start, end))
                local_start = reference.find(needle, local_start + len(needle))

            if needle not in reference:
                for start, end in find_all_matches(text[ref_start:ref_end], needle):
                    matches.append((ref_start + start, ref_start + end))

    if not matches:
        return None

    unique_matches = sorted(set(matches))

    if len(unique_matches) > 1:
        raise ReplacementError(
            f"evidence matched {len(unique_matches)} spans for "
            f"original_text: {needle!r}"
        )

    return unique_matches[0]


# Deduce la localizacion del cambio.
def infer_change_location(
    text: str,
    change: dict[str, Any],
    *,
    allow_ambiguous_first: bool = False,
) -> dict[str, Any]:
    """Return a change with char_start set, refusing ambiguous automatic matches."""
    normalized_change = dict(change)
    original_text = normalized_change.get("original_text")

    if not isinstance(original_text, str) or not original_text:
        raise ReplacementError("Change has invalid original_text.")

    spans = find_all_matches(text, original_text)
    char_start = normalized_change.get("char_start")

    # Prioriza posicion exacta.
    if char_start is not None:
        if not isinstance(char_start, int) or char_start < 0:
            raise ReplacementError("Change char_start must be a non-negative integer.")

        char_end = char_start + len(original_text)

        if text[char_start:char_end] != original_text:
            raise ReplacementError(
                f"char_start does not point to original_text: {original_text!r}"
            )

        return normalized_change

    before_text = normalized_change.get("before_text")
    after_text = normalized_change.get("after_text")

    # Luego prueba contexto lateral.
    if before_text is not None or after_text is not None:
        if before_text is not None and not isinstance(before_text, str):
            raise ReplacementError("Change before_text must be a string.")

        if after_text is not None and not isinstance(after_text, str):
            raise ReplacementError("Change after_text must be a string.")

        start, end = span_by_context_in_spans(
            text,
            original_text,
            spans,
            before_text=before_text,
            after_text=after_text,
        )
        normalized_change["char_start"] = start
        return normalized_change

    evidence = normalized_change.get("evidence")

    # Usa la cita como ultimo anclaje.
    if isinstance(evidence, str) and evidence:
        source_span = span_by_evidence(text, original_text, evidence)

        if source_span is not None:
            start, end = source_span
            normalized_change["char_start"] = start
            return normalized_change

    match_count = len(spans)

    if match_count == 0:
        raise ReplacementError(f"original_text was not found: {original_text!r}")

    if match_count > 1 and not allow_ambiguous_first:
        candidates = build_match_candidates(text, original_text)
        raise ReplacementError(
            f"original_text appears {match_count} times and no unique locator "
            f"was provided: {original_text!r}. Candidates: "
            f"{json.dumps(candidates, ensure_ascii=False)}"
        )

    normalized_change["char_start"] = spans[0][0]
    return normalized_change


# Itera tokens por espacios.
def iter_token_spans(text: str):
    """Yield 1-based token indexes with char spans."""
    for token_index, match in enumerate(re.finditer(r"\S+", text), start=1):
        yield token_index, match.start(), match.end()


# Mapea caracteres a tokens.
def token_span_from_token_spans(
    token_spans: list[tuple[int, int, int]],
    char_start: int,
    char_end: int,
) -> tuple[int, int]:
    """Return 1-based whitespace token span from cached token spans."""
    token_start = None
    token_end = None

    for token_index, start, end in token_spans:
        if end <= char_start:
            continue

        if start >= char_end:
            break

        if token_start is None:
            token_start = token_index

        token_end = token_index

    if token_start is None or token_end is None:
        raise ReplacementError(
            f"Could not map char span {char_start}-{char_end} to token positions."
        )

    return token_start, token_end


# Valida un cambio del RLM.
def validate_change_payload(change: Any, index: int) -> dict[str, Any]:
    """Validate one RLM counterfactual as a local replacement."""
    if not isinstance(change, dict):
        raise ReplacementError(f"Change {index} must be an object.")

    patch = change.get("patch")
    if not isinstance(patch, dict):
        raise ReplacementError(f"Change {index} has invalid patch.")

    original_text = require_non_empty_string(
        patch.get("original_text"),
        f"Change {index} has invalid original_text.",
    )
    modified_text = require_non_empty_string(
        patch.get("modified_text"),
        f"Change {index} has invalid modified_text.",
    )

    if modified_text.casefold() == original_text.casefold():
        raise ReplacementError(f"Change {index} does not modify original_text.")

    if "\n" in modified_text or "\r" in modified_text:
        raise ReplacementError(f"Change {index} modified_text must be one line.")

    normalized_change = {
        "original_text": original_text,
        "modified_text": modified_text,
    }

    for key in (
        "cf_id",
        "book_id",
        "chapter",
        "type",
        "counterfactual_fact",
        "target_fact_id",
        "anchor_fact_ids",
        "previous_summary_used",
        "chunk_id",
        "patch",
        "evidence",
        "before_text",
        "after_text",
    ):
        if key in change:
            normalized_change[key] = change[key]

    for key in ("char_start", "char_end", "target_field"):
        if key in patch:
            normalized_change[key] = patch[key]

    return normalized_change


# Localiza cambios sin solapes.
def locate_replacements(
    original_text: str,
    changes: list[dict[str, Any]],
) -> list[tuple[dict[str, Any], int, int]]:
    """Locate all replacements in the original text and reject overlaps."""
    located: list[tuple[dict[str, Any], int, int]] = []

    for change in changes:
        start = change.get("char_start")
        if not isinstance(start, int) or start < 0:
            raise ReplacementError("Change char_start must be a non-negative integer.")

        end = start + len(change["original_text"])
        if original_text[start:end] != change["original_text"]:
            raise ReplacementError(
                f"char_start does not point to original_text: "
                f"{change['original_text']!r}"
            )

        located.append((change, start, end))

    located.sort(key=lambda item: (item[1], item[2]))
    previous_end = -1

    for change, start, end in located:
        if start < previous_end:
            raise ReplacementError(
                f"Overlapping replacement for original_text: {change['original_text']!r}"
            )

        previous_end = end

    return located


# Aplica cambios ya localizados.
def apply_located_replacements(
    original_text: str,
    located: list[tuple[dict[str, Any], int, int]],
) -> tuple[str, list[LocatedReplacement]]:
    """Apply located replacements and return enriched location metadata."""
    output_parts: list[str] = []
    enriched: list[LocatedReplacement] = []
    original_cursor = 0
    modified_cursor = 0

    for change, start, end in located:
        unchanged = original_text[original_cursor:start]
        output_parts.append(unchanged)
        modified_cursor += len(unchanged)

        replacement = change["modified_text"]
        output_parts.append(replacement)
        modified_start = modified_cursor
        modified_end = modified_start + len(replacement)
        modified_cursor = modified_end
        original_cursor = end
        enriched.append(
            LocatedReplacement(
                change=change,
                original_start=start,
                original_end=end,
                modified_start=modified_start,
                modified_end=modified_end,
            )
        )

    tail = original_text[original_cursor:]
    output_parts.append(tail)
    return "".join(output_parts), enriched


# Aplica cambios a un capitulo.
def apply_counterfactuals_to_chapter(
    chapter_text: str,
    counterfactuals: list[dict[str, Any]],
    chapter: int,
    *,
    allow_ambiguous_first: bool = False,
    skip_invalid: bool = False,
) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]]]:
    """Apply RLM counterfactuals to one chapter."""
    valid_changes = []
    skipped_changes = []

    # Valida y normaliza cambios.
    for index, change in enumerate(counterfactuals, start=1):
        try:
            normalized = validate_change_payload(change, index)
            valid_changes.append(
                infer_change_location(
                    chapter_text,
                    normalized,
                    allow_ambiguous_first=allow_ambiguous_first,
                )
            )
        except ReplacementError as error:
            if isinstance(change, dict):
                skipped_change = {
                    key: change[key]
                    for key in REPORT_CHANGE_FIELDS
                    if key in change
                }
            else:
                skipped_change = {"value": change}
            skipped_change["error"] = str(error)
            skipped_changes.append(skipped_change)

            if not skip_invalid:
                raise

    if not valid_changes:
        return chapter_text, [], skipped_changes

    located_valid_changes = []

    for change in valid_changes:
        start = change["char_start"]
        end = start + len(change["original_text"])
        located_valid_changes.append((change, start, end))

    located_valid_changes.sort(key=lambda item: (item[1], item[2]))

    # Si se permite saltar errores, descarta solapes.
    if skip_invalid:
        non_overlapping_changes = []
        previous_end = -1

        for change, start, end in located_valid_changes:
            if start < previous_end:
                skipped_change = {
                    key: change[key]
                    for key in REPORT_CHANGE_FIELDS
                    if key in change
                }
                skipped_change["error"] = "Replacement overlaps an earlier change."
                skipped_changes.append(skipped_change)
                continue

            non_overlapping_changes.append(change)
            previous_end = end

        valid_changes = non_overlapping_changes

        if not valid_changes:
            return chapter_text, [], skipped_changes

    located = locate_replacements(original_text=chapter_text, changes=valid_changes)
    modified_chapter, located_replacements = apply_located_replacements(
        original_text=chapter_text,
        located=located,
    )
    original_token_spans = list(iter_token_spans(chapter_text))
    enriched_changes = []

    # Anade metadatos de posiciones.
    for change_index, replacement in enumerate(located_replacements, start=1):
        original_token_start, original_token_end = token_span_from_token_spans(
            original_token_spans,
            replacement.original_start,
            replacement.original_end,
        )
        source_change = replacement.change
        change = {
            key: source_change[key]
            for key in REPORT_CHANGE_FIELDS
            if key in source_change
        }
        change["char_start"] = replacement.original_start
        change["char_end"] = replacement.original_end
        change["token_start"] = original_token_start
        change["token_end"] = original_token_end
        if isinstance(change.get("patch"), dict):
            change["patch"] = dict(change["patch"])
            change["patch"]["original_text"] = source_change["original_text"]
            change["patch"]["modified_text"] = source_change["modified_text"]
            change["patch"]["char_start"] = replacement.original_start
            change["patch"]["char_end"] = replacement.original_end
        enriched_changes.append(change)

    return modified_chapter, enriched_changes, skipped_changes


# Extrae counterfactuals de varias formas.
def es_counterfactual_nuevo(payload: Any) -> bool:
    if not isinstance(payload, dict):
        return False
    patch = payload.get("patch")
    tiene_metadatos_factuales = (
        isinstance(payload.get("target_fact_id"), str)
        and isinstance(payload.get("anchor_fact_ids"), list)
    )
    tiene_metadatos_argumentales = (
        payload.get("type") == "argumental"
        and isinstance(payload.get("previous_summary_used"), str)
    )
    return (
        isinstance(payload.get("cf_id"), str)
        and isinstance(payload.get("book_id"), str)
        and isinstance(payload.get("chapter"), int)
        and isinstance(payload.get("counterfactual_fact"), dict)
        and (tiene_metadatos_factuales or tiene_metadatos_argumentales)
        and isinstance(patch, dict)
        and isinstance(patch.get("target_field"), str)
        and isinstance(patch.get("original_text"), str)
        and isinstance(patch.get("modified_text"), str)
        and isinstance(patch.get("char_start"), int)
        and isinstance(patch.get("char_end"), int)
    )


def extract_counterfactual_items(payload: Any) -> list[dict[str, Any]]:
    """Extract counterfactual dictionaries from supported RLM payload shapes."""
    if isinstance(payload, dict):
        if isinstance(payload.get("counterfactuals"), list):
            return [
                item
                for item in payload["counterfactuals"]
                if es_counterfactual_nuevo(item)
            ]

        if es_counterfactual_nuevo(payload):
            return [payload]

        return []

    if isinstance(payload, list):
        items = []

        for item in payload:
            items.extend(extract_counterfactual_items(item))

        return items

    return []


# Lee JSON o JSONL de counterfactuals.
def parse_counterfactual_file(path: Path) -> list[dict[str, Any]]:
    """Parse JSONL or JSON RLM counterfactual output."""
    text = path.read_text(encoding="utf-8")

    try:
        payload = json.loads(text)
    except json.JSONDecodeError:
        items = []

        with path.open("r", encoding="utf-8") as file_handle:
            for line_number, line in enumerate(file_handle, start=1):
                stripped = line.strip()

                if not stripped:
                    continue

                try:
                    payload = json.loads(stripped)
                except json.JSONDecodeError as error:
                    raise ReplacementError(
                        f"Invalid JSONL in {path} at line {line_number}: {error}"
                    ) from error

                items.extend(extract_counterfactual_items(payload))

        return items

    return extract_counterfactual_items(payload)


# Agrupa cambios por capitulo.
def group_counterfactuals_by_chapter(
    counterfactuals: Iterable[dict[str, Any]],
) -> dict[int, list[dict[str, Any]]]:
    """Group counterfactuals by integer chapter id."""
    grouped: dict[int, list[dict[str, Any]]] = {}

    for index, counterfactual in enumerate(counterfactuals, start=1):
        chapter = counterfactual.get("chapter")

        if not isinstance(chapter, int):
            raise ReplacementError(f"Counterfactual {index} has invalid chapter.")

        grouped.setdefault(chapter, []).append(counterfactual)

    return grouped


# Escribe una linea de traza.
def write_jsonl_record(record: dict[str, Any], report_handle: Any) -> None:
    """Write and flush one JSONL report record."""
    report_handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    report_handle.flush()


# Procesa todos los capitulos.
def aplicar_counterfactuals_a_capitulos(
    carpeta_capitulos: Path,
    ruta_counterfactuals: Path,
    carpeta_salida: Path,
    ruta_cambios_counterfactual: Path,
    *,
    chapter_glob: str = "cap*.txt",
    skip_invalid: bool = True,
    allow_ambiguous_first: bool = False,
) -> dict[str, Any]:
    # Carga entradas y las agrupa.
    try:
        chapter_files = discover_chapter_files(carpeta_capitulos, chapter_glob)
        counterfactuals = parse_counterfactual_file(ruta_counterfactuals)
        counterfactuals_by_chapter = group_counterfactuals_by_chapter(counterfactuals)
    except (FileNotFoundError, ReplacementError) as error:
        raise RuntimeError(error) from error

    carpeta_salida.mkdir(parents=True, exist_ok=True)
    ruta_cambios_counterfactual.parent.mkdir(parents=True, exist_ok=True)

    summary = {
        "chapters_written": 0,
        "changes_applied": 0,
        "changes_skipped": 0,
        "chapters_skipped": 0,
    }

    with ruta_cambios_counterfactual.open("w", encoding="utf-8") as report_handle:
        for chapter_file in chapter_files:
            source_text = chapter_file.path.read_text(encoding="utf-8")
            output_path = carpeta_salida / f"cap{chapter_file.chapter}_errores.txt"
            changes = counterfactuals_by_chapter.get(chapter_file.chapter, [])

            # Copia capitulos si no tienen propuesta de cambios.
            if not changes:
                output_path.write_text(source_text, encoding="utf-8")
                summary["chapters_written"] += 1
                write_jsonl_record(
                    {
                        "chapter": chapter_file.chapter,
                        "input_path": str(chapter_file.path),
                        "output_path": str(output_path),
                        "changes": [],
                        "skipped_changes": [],
                    },
                    report_handle,
                )
                continue

            # Aplica cambios del capitulo.
            try:
                modified_text, applied_changes, skipped_changes = (
                    apply_counterfactuals_to_chapter(
                        chapter_text=source_text,
                        counterfactuals=changes,
                        chapter=chapter_file.chapter,
                        allow_ambiguous_first=allow_ambiguous_first,
                        skip_invalid=skip_invalid,
                    )
                )
            except ReplacementError as error:
                raise RuntimeError(f"capitulo {chapter_file.chapter}: {error}") from error

            output_path.write_text(modified_text, encoding="utf-8")
            summary["chapters_written"] += 1

            summary["changes_applied"] += len(applied_changes)
            summary["changes_skipped"] += len(skipped_changes)
            write_jsonl_record(
                {
                    "chapter": chapter_file.chapter,
                    "input_path": str(chapter_file.path),
                    "output_path": str(output_path),
                    "changes": applied_changes,
                    "skipped_changes": skipped_changes,
                },
                report_handle,
            )

    return {
        **summary,
        "counterfactuals_loaded": len(counterfactuals),
        "output_dir": str(carpeta_salida),
        "trace_path": str(ruta_cambios_counterfactual),
    }
