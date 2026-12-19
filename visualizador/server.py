#!/usr/bin/env python3

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import threading
import uuid
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent


sys.path.insert(0, str(ROOT))
from configuracion import config
from configuracion.config import (
    ARG_COUNTERFACTUALS_CHUNK_CHARS, ARG_COUNTERFACTUALS_MAX_POR_CAPITULO,
    ARG_COUNTERFACTUALS_TOP_K, CARPETA_LIBROS, CARPETA_SALIDAS_ARGUMENTAL as SALIDAS_ARGUMENTAL,
    CARPETA_SALIDAS_FACTUAL as SALIDAS_FACTUAL, EVALUACION_ARGUMENTAL_TOP_K,
    EVALUACION_DESDE_CAPITULO, PIPELINE_RAPTOR_DESDE_CAPITULO, env_int,
)

VISUALIZADOR_HOST = os.getenv("VISUALIZADOR_HOST", "127.0.0.1")
VISUALIZADOR_PORT = env_int("VISUALIZADOR_PORT", 5555)
PIPELINE_SCRIPT = ROOT / "ejecutar_pipeline.py"

MIME_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".json": "application/json; charset=utf-8",
    ".png": "image/png",
    ".svg": "image/svg+xml",
    ".ico": "image/x-icon",
    ".woff2": "font/woff2",
}

_jobs: dict[str, dict[str, Any]] = {}
_jobs_lock = threading.Lock()
_eval_output_paths: dict[str, set[Path]] = {}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    """Read a JSONL file and return a list of dicts."""
    if not path.exists():
        return []
    items = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                try:
                    item = json.loads(line)
                    if isinstance(item, dict):
                        items.append(item)
                except json.JSONDecodeError:
                    continue
    return items


def artifact(root: Path, book: str, *names: str) -> Path:
    branch = "factual" if root == SALIDAS_FACTUAL else "argumental"
    for base in (root, ROOT / "dataset_QWEN" / branch):
        for name in names:
            path = base / book / name
            if path.exists():
                return path
    return root / book / names[0]


def plot_candidates(book: str) -> Path:
    return artifact(SALIDAS_ARGUMENTAL, book, "counterfactuals_argumentales_filtrados.jsonl", "counterfactuals_argumentales.jsonl")


def get_counterfactuals(book_id: str) -> list[dict[str, Any]]:
    factual = artifact(SALIDAS_FACTUAL, book_id, "counterfactuals.jsonl")
    argumental = plot_candidates(book_id)
    return [
        {**cf, "evaluation_type": evaluation_type}
        for path, evaluation_type in ((factual, "factual"), (argumental, "argumental"))
        for cf in read_jsonl(path)
    ]


def _abs_path(path: str | Path) -> Path:
    path = Path(path)
    return path if path.is_absolute() else ROOT / path


def _short_model_name(model: str) -> str:
    return (model or "").split("/")[-1]


def _eval_source_name(path: Path) -> str:
    parts = path.resolve().parts
    if "resultados_TFG" in parts:
        idx = parts.index("resultados_TFG")
        if idx + 1 < len(parts):
            return parts[idx + 1]
    return ""


def _reader_eval_paths(book_id: str, evaluation_type: str = "factual") -> list[Path]:
    paths: list[Path] = []
    for remembered in _eval_output_paths.get(book_id, set()):
        paths.append(remembered)

    eval_dirs = [
        SALIDAS_FACTUAL / book_id / "evaluacion",
        SALIDAS_ARGUMENTAL / book_id / "evaluacion",
    ]
    default_roots = [ROOT / "resultados_TFG", ROOT / "salidas_TEST"]
    for root in default_roots:
        if root.is_dir():
            eval_dirs.extend(
                p for p in root.glob(f"**/{book_id}/evaluacion")
                if p.is_dir() and evaluation_type in str(p.parent)
            )
    for root in [_abs_path(p) for p in os.getenv("VISUALIZADOR_EVALUACION_DIRS", "").split(os.pathsep) if p]:
        if root.is_dir():
            eval_dirs.extend(p for p in root.glob(f"**/{book_id}/evaluacion") if p.is_dir())

    seen: set[Path] = set()
    out: list[Path] = []
    for path in [*paths, *eval_dirs]:
        candidates = [path] if path.suffix == ".jsonl" else sorted(path.rglob("*.jsonl")) if path.is_dir() else []
        for candidate in candidates:
            resolved = candidate.resolve()
            if resolved not in seen:
                seen.add(resolved)
                out.append(candidate)
    return out


def _remember_eval_outputs(params: dict[str, Any]) -> list[Path]:
    book_id = params.get("libro")
    if not book_id:
        return []
    tipo = params.get("tipo") or "todo"
    paths: list[Path] = []
    if tipo in {"factual", "todo"}:
        paths.append(_abs_path(params.get("salida_factual") or SALIDAS_FACTUAL / book_id / "evaluacion" / "factual.jsonl"))
    if tipo in {"argumental", "todo"}:
        paths.append(_abs_path(params.get("salida_argumental") or SALIDAS_FACTUAL / book_id / "evaluacion" / "argumental.jsonl"))
    _eval_output_paths.setdefault(book_id, set()).update(paths)
    return paths


def _normalized_with_map(text: str) -> tuple[str, list[int]]:
    normalized: list[str] = []
    mapping: list[int] = []
    in_space = False
    for i, ch in enumerate(text):
        if ch in "\"'“”‘’_":
            continue
        if ch.isspace():
            if not in_space:
                normalized.append(" ")
                mapping.append(i)
            in_space = True
        else:
            folded = ch.casefold()
            normalized.extend(folded)
            mapping.extend([i] * len(folded))
            in_space = False
    return "".join(normalized), mapping


def _find_text_span(text: str, needle: str, near: int | None = None) -> dict[str, int] | None:
    needle = (needle or "").strip()
    if not needle:
        return None

    positions: list[int] = []
    start = text.find(needle)
    while start != -1:
        positions.append(start)
        start = text.find(needle, start + 1)

    if positions:
        best = min(positions, key=lambda pos: abs(pos - near)) if near is not None else positions[0]
        return {"start": best, "end": best + len(needle)}

    fragments = [part.strip() for part in needle.split("...") if len(part.strip()) > 24]
    if fragments:
        fragment = max(fragments, key=len)
        if fragment != needle:
            return _find_text_span(text, fragment, near)

    normalized_text, mapping = _normalized_with_map(text)
    normalized_needle, _ = _normalized_with_map(needle)
    positions = []
    pos = normalized_text.find(normalized_needle)
    while pos != -1:
        positions.append(pos)
        pos = normalized_text.find(normalized_needle, pos + 1)
    if not positions:
        return None
    pos = min(positions, key=lambda candidate: abs(mapping[candidate] - near)) if near is not None else positions[0]
    end_pos = min(pos + len(normalized_needle) - 1, len(mapping) - 1)
    return {"start": mapping[pos], "end": mapping[end_pos] + 1}


def _book_replacements(book_id: str, chapter: int, evaluation_type: str = "factual") -> list[dict[str, Any]]:
    replacements = []
    base = SALIDAS_ARGUMENTAL if evaluation_type == "argumental" else SALIDAS_FACTUAL
    for row in read_jsonl(artifact(base, book_id, "reemplazos.jsonl")):
        try:
            if int(row.get("chapter", -1)) == chapter:
                replacements.extend(row.get("changes") or [])
        except (TypeError, ValueError):
            continue
    return replacements


def _apply_replacements(text: str, replacements: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    applied = []
    for change in sorted(replacements, key=lambda item: (item.get("patch") or {}).get("char_start") if isinstance((item.get("patch") or {}).get("char_start"), int) else -1, reverse=True):
        patch = change.get("patch") or {}
        start, end = patch.get("char_start"), patch.get("char_end")
        if isinstance(start, int) and isinstance(end, int) and text[start:end] == patch.get("original_text", ""):
            text = text[:start] + (patch.get("modified_text") or "") + text[end:]
            applied.append(change)
    return text, applied[::-1]


def _reader_eval_detections(book_id: str, chapter: int, text: str, evaluation_type: str = "factual") -> list[dict[str, Any]]:
    detections = []
    seen: set[tuple[str, int, str, str, str]] = set()
    for path in _reader_eval_paths(book_id, evaluation_type):
        if not path.is_file() or path.stat().st_size == 0:
            continue
        for row in read_jsonl(path):
            if int(row.get("chapter", -1)) != chapter:
                continue
            if row.get("evaluation_type") and row.get("evaluation_type") != evaluation_type:
                continue
            result = row.get("result") or row
            if not isinstance(result, dict) or not isinstance(result.get("incoherences", []), list):
                continue
            pass_name = row.get("pass_name") or path.stem
            model_name = row.get("model", "")
            model = " · ".join(part for part in [
                _eval_source_name(path),
                _short_model_name(model_name),
                pass_name,
            ] if part)
            for idx, inc in enumerate(result.get("incoherences", [])):
                if not isinstance(inc, dict):
                    continue
                correction = inc.get("correction") or {}
                evidence_candidates = [
                    value for value in [inc.get("evidence_current"), inc.get("current_conflict")]
                    if isinstance(value, str) and value
                ]
                evidence = evidence_candidates[0] if evidence_candidates else ""
                correction_text = correction.get("correct_text", "") if isinstance(correction, dict) else str(correction)
                reason = (correction.get("rationale") or correction.get("explanation") if isinstance(correction, dict) else "") or inc.get("description") or inc.get("current_conflict") or inc.get("conflict_with_context") or ""
                try:
                    near = int(row["chunk_char_start"]) if row.get("chunk_char_start") is not None else None
                except (TypeError, ValueError):
                    near = None
                span = None
                for candidate in evidence_candidates:
                    span = _find_text_span(text, candidate, near)
                    if span:
                        evidence = candidate
                        break
                key = (model, chapter, evidence, correction_text, reason)
                if key in seen:
                    continue
                seen.add(key)
                detections.append({
                    "id": f"{model}-{chapter}-{idx}",
                    "model": model,
                    "model_name": model_name,
                    "pass_name": pass_name,
                    "source_file": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
                    "evidence": evidence,
                    "correction": correction_text,
                    "reason": reason,
                    "span": span,
                })
    return detections


def get_reader_chapter(book_id: str, chapter: int, evaluation_type: str = "factual") -> dict[str, Any]:
    evaluation_type = evaluation_type if evaluation_type in {"factual", "argumental"} else "factual"
    original_path = artifact(SALIDAS_FACTUAL, book_id, "capitulos") / f"cap{chapter}.txt"
    counterfactual_root = SALIDAS_ARGUMENTAL if evaluation_type == "argumental" else SALIDAS_FACTUAL
    current_path = artifact(counterfactual_root, book_id, "counterfactuals") / f"cap{chapter}_errores.txt"
    replacements = _book_replacements(book_id, chapter, evaluation_type)
    text = (current_path if current_path.exists() else original_path).read_text(encoding="utf-8") if (current_path.exists() or original_path.exists()) else ""
    if replacements and not current_path.exists():
        text, replacements = _apply_replacements(text, replacements)

    changes = []
    for change in replacements:
        patch = change.get("patch", {})
        modified = patch.get("modified_text") or ""
        span = _find_text_span(text, modified, patch.get("char_start"))
        changes.append({
            "id": change.get("cf_id", ""),
            "type": change.get("type", "other"),
            "original": patch.get("original_text", ""),
            "modified": modified,
            "fact": change.get("counterfactual_fact", {}),
            "span": span,
        })

    detections = _reader_eval_detections(book_id, chapter, text, evaluation_type)
    return {
        "book_id": book_id,
        "chapter": chapter,
        "evaluation_type": evaluation_type,
        "text": text,
        "source": "counterfactual" if current_path.exists() or replacements else "original",
        "changes": changes,
        "detections": detections,
        "models": sorted({d["model"] for d in detections}),
    }


def count_lines(path: Path) -> int:
    if not path.is_file():
        return 0
    with path.open("rb") as stream:
        return sum(1 for _ in stream)


def discover_books() -> list[dict[str, Any]]:
    books = []
    for source in sorted(CARPETA_LIBROS.glob("*.txt")):
        book_id = source.stem
        if not re.fullmatch(r"[\w-]+", book_id):
            continue
        facts_file = artifact(SALIDAS_FACTUAL, book_id, "hechos_LLM.jsonl")
        cfs_file = artifact(SALIDAS_FACTUAL, book_id, "counterfactuals.jsonl")
        reemplazos_file = artifact(SALIDAS_FACTUAL, book_id, "reemplazos.jsonl")
        caps_dir = artifact(SALIDAS_FACTUAL, book_id, "capitulos")
        raptor_manifest = _raptor_dir(book_id) / "baterias_raptor.jsonl"
        arg_cfs_file = plot_candidates(book_id)
        arg_reemplazos_file = artifact(SALIDAS_ARGUMENTAL, book_id, "reemplazos.jsonl")
        evaluation = SALIDAS_FACTUAL / book_id / "evaluacion" / "factual.jsonl"
        previous = sorted((ROOT / "resultados_TFG").glob(f"*/factual_EVAL/{book_id}/evaluacion/detecciones.jsonl"))
        batteries = get_raptor_batteries(book_id)
        first = batteries[0]["chapter"] + 1 if batteries and arg_reemplazos_file.exists() else 1
        paths = {
            "ei-originales": caps_dir, "ei-errores": artifact(SALIDAS_FACTUAL, book_id, "counterfactuals"),
            "ei-traza": reemplazos_file, "ei-tripletas": facts_file,
            "ei-errores-arg": artifact(SALIDAS_ARGUMENTAL, book_id, "counterfactuals"),
            "ei-traza-arg": arg_reemplazos_file, "ei-raptor": raptor_manifest.parent,
            "sc-evaluacion": evaluation if (evaluation.exists() and evaluation.stat().st_size) or not previous else previous[0],
            "sc-reemplazos": reemplazos_file,
        }

        facts_count = count_lines(facts_file)
        cfs_count = count_lines(cfs_file)
        arg_cfs_count = count_lines(arg_cfs_file)
        chapters_count = len(list(caps_dir.glob("cap*.txt"))) if caps_dir.is_dir() else 0

        stage_status = {
            "hechos": "done" if facts_count > 0 else ("partial" if caps_dir.is_dir() and chapters_count > 0 else "pending"),
            "counterfactuals": "done" if cfs_count > 0 else ("pending"),
            "reemplazos": "done" if reemplazos_file.exists() and reemplazos_file.stat().st_size > 0 else "pending",
            "counterfactuals_factuales": "done" if cfs_count > 0 else "pending",
            "aplicar_counterfactuals_factuales": "done" if reemplazos_file.exists() and reemplazos_file.stat().st_size > 0 else "pending",
            "raptor": "done" if raptor_manifest.exists() else "pending",
            "counterfactuals_argumentales": "done" if arg_cfs_file.exists() and arg_cfs_file.stat().st_size > 0 else "pending",
            "aplicar_counterfactuals_argumentales": "done" if arg_reemplazos_file.exists() and arg_reemplazos_file.stat().st_size > 0 else "pending",
        }

        books.append({
            "id": book_id,
            "start": max(first, EVALUACION_DESDE_CAPITULO),
            "paths": {key: os.path.relpath(path, ROOT) for key, path in paths.items()},
            "facts_count": facts_count,
            "cfs_count": cfs_count + arg_cfs_count,
            "chapters_count": chapters_count,
            "stages": stage_status,
        })
    return books


def get_chapters(book_id: str) -> list[dict[str, Any]]:
    """Return chapter metadata with labels extracted from the first line."""
    caps_dir = artifact(SALIDAS_FACTUAL, book_id, "capitulos")
    if not caps_dir.is_dir():
        return []

    facts = read_jsonl(artifact(SALIDAS_FACTUAL, book_id, "hechos_LLM.jsonl"))
    replacement_counts: dict[str, dict[int, int]] = {"factual": {}, "argumental": {}}
    for kind, root in [("factual", SALIDAS_FACTUAL), ("argumental", SALIDAS_ARGUMENTAL)]:
        for row in read_jsonl(artifact(root, book_id, "reemplazos.jsonl")):
            try:
                ch = int(row.get("chapter", -1))
            except (TypeError, ValueError):
                continue
            replacement_counts[kind][ch] = replacement_counts[kind].get(ch, 0) + len(row.get("changes") or [])

    label_map: dict[int, str] = {}
    for f in facts:
        ch = f.get("chapter")
        lbl = f.get("chapter_label")
        if ch is not None and lbl and ch not in label_map:
            label_map[int(ch)] = lbl

    chapters = []
    for cap_file in sorted(caps_dir.glob("cap*.txt")):
        match = re.search(r"cap(\d+)", cap_file.stem)
        if not match:
            continue
        num = int(match.group(1))
        label = label_map.get(num, f"Chapter {num}")
        chapters.append({
            "number": num,
            "label": label,
            "file": cap_file.name,
            "applied_cfs_count": replacement_counts["factual"].get(num, 0),
            "applied_argumental_cfs_count": replacement_counts["argumental"].get(num, 0),
        })

    chapters.sort(key=lambda c: c["number"])
    return chapters


def _raptor_dir(book_id: str) -> Path:
    if not re.fullmatch(r"[\w-]+", book_id):
        raise ValueError("Invalid book id")
    return artifact(SALIDAS_ARGUMENTAL, book_id, "raptor_incremental")


def get_raptor_batteries(book_id: str) -> list[dict[str, Any]]:
    root = _raptor_dir(book_id)
    if not root.is_dir():
        return []
    batteries = []
    for folder in root.glob("hasta_cap*"):
        match = re.fullmatch(r"hasta_cap(\d+)", folder.name)
        files = sorted(folder.glob("*.pkl"))
        if match and files:
            batteries.append({
                "chapter": int(match.group(1)),
                "size_bytes": files[0].stat().st_size,
            })
    return sorted(batteries, key=lambda item: item["chapter"])


def _load_raptor_tree(path: Path) -> Any:
    from funciones_RAPTOR.inspect_raptor_summaries import load_tree
    return load_tree(path)


def get_raptor_snapshot(book_id: str, chapter: int) -> dict[str, Any]:
    files = sorted((_raptor_dir(book_id) / f"hasta_cap{chapter}").glob("*.pkl"))
    if len(files) != 1:
        raise FileNotFoundError(f"RAPTOR snapshot not found for chapter {chapter}")
    tree = _load_raptor_tree(files[0])
    layers = getattr(tree, "layer_to_nodes", None)
    if not isinstance(layers, dict):
        raise ValueError("The pickle is not a RAPTOR tree")

    nodes = []
    for layer in sorted(layers):
        for node in layers[layer]:
            nodes.append({
                "index": int(getattr(node, "index")),
                "layer": int(layer),
                "text": str(getattr(node, "text", "")),
                "children": sorted(int(index) for index in (getattr(node, "children", set()) or [])),
            })
    child_indexes = {child for node in nodes for child in node["children"]}
    return {
        "chapter": chapter,
        "nodes": nodes,
        "roots": [node["index"] for node in nodes if node["index"] not in child_indexes],
        "layers": {str(layer): len(layer_nodes) for layer, layer_nodes in sorted(layers.items())},
    }


def _run_job(job_id: str, cmd: list[str], cwd: str, settings: dict, outputs: list[Path]) -> None:
    """Run a subprocess in a thread, stream output to job store."""
    with _jobs_lock:
        _jobs[job_id]["status"] = "running"
        _jobs[job_id]["lines"] = []

    try:
        proc = subprocess.Popen(
            cmd,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            bufsize=1,
            env={**os.environ, "PYTHONUNBUFFERED": "1", **settings},
        )
        with _jobs_lock:
            _jobs[job_id]["proc"] = proc
            if _jobs[job_id].get("cancel"):
                proc.terminate()

        with proc.stdout:
            for line in proc.stdout:
                key = settings.get("DEFAULT_API_KEY")
                if key and key != "EMPTY":
                    line = line.replace(key, "[redacted]")
                with _jobs_lock:
                    _jobs[job_id]["lines"].append(line.rstrip("\n"))

        proc.wait()
        if outputs and proc.returncode == 0:
            detections = sum(len((row.get("result") or {}).get("incoherences") or [])
                             for output in outputs for row in read_jsonl(output))
            with _jobs_lock:
                _jobs[job_id]["detections"] = detections
        with _jobs_lock:
            job = _jobs[job_id]
            job.pop("proc", None)
            job["status"] = "done" if proc.returncode == 0 else "error"
            if job.get("cancel"):
                job["status"] = "cancelled"
            elif any(line.startswith("[evaluation error]") for line in job["lines"]):
                job["status"] = "error"
            _jobs[job_id]["returncode"] = proc.returncode

    except Exception as exc:
        with _jobs_lock:
            _jobs[job_id]["status"] = "error"
            _jobs[job_id]["lines"].append(f"[server error] {exc}")
            _jobs[job_id]["returncode"] = -1


def get_pipeline_schema() -> dict[str, Any]:
    pipeline_stages = [
        {
            "id": "hechos",
            "label": "Anotar los hechos",
            "description": "El modelo anotará quién es cada personaje, qué objetos tiene y cómo se relaciona con los demás.",
            "icon": "🔬",
            "output_files": ["hechos_LLM.jsonl"],
            "params": [{"id": "guardar_bd_hechos", "label": "Guardar hechos en MongoDB", "type": "boolean"}],
        },
        {
            "id": "raptor",
            "label": "Resumir la historia",
            "description": "El modelo resumirá lo que ha ocurrido hasta cada capítulo para poder seguir la trama.",
            "icon": "🌲",
            "output_files": ["raptor_incremental/baterias_raptor.jsonl"],
            "params": [
                {"id": "desde_capitulo_raptor", "label": "Desde el capítulo", "type": "number", "default": PIPELINE_RAPTOR_DESDE_CAPITULO, "hint": "--desde-capitulo-raptor"},
                {"id": "guardar_bd_raptor", "label": "Guardar en MongoDB", "type": "boolean", "default": False, "hint": "--guardar-bd-raptor"},
            ],
        },
        {
            "id": "counterfactuals",
            "label": "Crear una copia automática",
            "description": "Se generarán y aplicarán cambios sin que los revises. El original se conservará.",
            "icon": "⚡",
            "output_files": ["counterfactuals.jsonl", "reemplazos.jsonl"],
            "params": [
                {"id": "tripletas_existentes", "label": "Ruta de tripletas (opcional)", "type": "text", "default": "", "hint": "--tripletas-existentes", "isPath": True},
                {"id": "filtros_estrictos_counterfactuals", "label": "Usar filtros estrictos", "type": "boolean", "default": False, "hint": "--filtros-estrictos-counterfactuals"},
            ],
        },
        {
            "id": "counterfactuals_factuales",
            "label": "Proponer cambios",
            "description": "El modelo buscará detalles que pueda cambiar a propósito. Después podrás elegir cuáles incluir.",
            "icon": "🧪",
            "output_files": ["counterfactuals.jsonl"],
            "params": [
                {"id": "tripletas_existentes", "label": "Ruta de tripletas (opcional)", "type": "text", "default": "", "hint": "--tripletas-existentes", "isPath": True},
                {"id": "filtros_estrictos_counterfactuals", "label": "Usar filtros estrictos", "type": "boolean", "default": False, "hint": "--filtros-estrictos-counterfactuals"},
            ],
        },
        {
            "id": "aplicar_counterfactuals_factuales",
            "label": "Crear una copia",
            "description": "Marca los cambios que quieras incluir en la copia de prueba. El original se conservará.",
            "icon": "🧩",
            "output_files": ["counterfactuals/capN_errores.txt", "reemplazos.jsonl"],
            "params": [
                {"id": "counterfactuals_factuales_filtrados", "label": "Ruta del JSONL factual revisado", "type": "text", "default": "", "hint": "--counterfactuals-factuales-filtrados", "isPath": True},
            ],
        },
        {
            "id": "counterfactuals_argumentales",
            "label": "Proponer cambios",
            "description": "El modelo propondrá alterar sucesos que entran en conflicto con lo que ya ocurrió.",
            "icon": "📖",
            "output_files": ["counterfactuals_argumentales.jsonl"],
            "params": [
                {"id": "top_k_argumental", "label": "Cantidad de resúmenes relevantes", "type": "number", "default": ARG_COUNTERFACTUALS_TOP_K, "hint": "--top-k-argumental"},
                {"id": "max_por_capitulo_argumental", "label": "Máximo por capítulo", "type": "number", "default": ARG_COUNTERFACTUALS_MAX_POR_CAPITULO, "hint": "--max-por-capitulo-argumental"},
                {"id": "chunk_chars_argumental", "label": "Caracteres por fragmento", "type": "number", "default": ARG_COUNTERFACTUALS_CHUNK_CHARS, "hint": "--chunk-chars-argumental"},
                {"id": "raptor_incluir_chunks", "label": "Incluir fragmentos del texto original", "type": "boolean", "default": False, "hint": "--raptor-incluir-chunks"},
                {"id": "usar_bd_raptor_argumental", "label": "Leer RAPTOR desde MongoDB", "type": "boolean", "default": False, "hint": "--usar-bd-raptor-argumental"},
                {"id": "carpeta_raptor_argumental", "label": "Carpeta RAPTOR local (opcional)", "type": "text", "default": "", "hint": "--carpeta-raptor-argumental", "isPath": True},
            ],
        },
        {
            "id": "aplicar_counterfactuals_argumentales",
            "label": "Crear una copia",
            "description": "Marca los cambios que quieras incluir en la copia de prueba. El original se conservará.",
            "icon": "🧩",
            "output_files": ["counterfactuals/capN_errores.txt", "reemplazos.jsonl"],
            "params": [
                {"id": "counterfactuals_argumentales_filtrados", "label": "Ruta del JSONL argumental revisado", "type": "text", "default": "", "hint": "--counterfactuals-argumentales-filtrados", "isPath": True},
            ],
        },
    ]

    eval_tools = [
        {
            "id": "evaluar",
            "label": "Buscar contradicciones",
            "description": "Comprueba si el modelo descubre los cambios de la copia.",
            "icon": "🔍",
            "endpoint": "/api/run/evaluar",
            "script": "evaluacion/evaluar_incoherencias.py",
            "param_sections": [
                {
                    "label": "Alcance de la lectura",
                    "params": [
                        {"id": "ei-libro", "label": "Novela", "type": "select", "placeholder": "e.g. holmes", "autofill": "book_id"},
                        {"id": "ei-tipo", "label": "¿Qué quieres comprobar?", "type": "select", "options": [
                            {"value": "todo", "label": "Ambas (factual y argumental)"},
                            {"value": "factual", "label": "Factual · Datos y personajes"},
                            {"value": "argumental", "label": "Argumental · Trama y acontecimientos"},
                        ]},
                        {"id": "ei-desde", "label": "Desde el capítulo", "type": "number", "default": EVALUACION_DESDE_CAPITULO, "min": 1},
                        {"id": "ei-hasta", "label": "Hasta el capítulo", "type": "number", "placeholder": "El último", "min": 1},
                    ],
                },
                {
                    "label": "Rutas y fuentes de datos", "advanced": True,
                    "params": [
                        {"id": "ei-originales", "label": "Carpeta de capítulos originales", "type": "text", "placeholder": "salidas/factual/<libro>/capitulos", "isPath": True, "autofill": "caps_dir", "wide": True},
                        {"id": "ei-errores", "label": "Capítulos con cambios de datos", "type": "text", "placeholder": "salidas/factual/<libro>/counterfactuals", "isPath": True, "autofill": "cfs_dir", "wide": True},
                        {"id": "ei-traza", "label": "Registro de cambios de datos (.jsonl)", "type": "text", "placeholder": "salidas/factual/<libro>/reemplazos.jsonl", "isPath": True, "autofill": "reemplazos_file", "wide": True},
                        {"id": "ei-tripletas", "label": "Hechos guardados (.jsonl)", "type": "text", "placeholder": "salidas/factual/<libro>/hechos_LLM.jsonl", "isPath": True, "autofill": "facts_file", "wide": True},
                        {"id": "ei-errores-arg", "label": "Capítulos con cambios de trama", "type": "text", "wide": True},
                        {"id": "ei-traza-arg", "label": "Registro de cambios de trama (.jsonl)", "type": "text", "wide": True},
                        {"id": "ei-raptor", "label": "Carpeta de resúmenes RAPTOR", "type": "text", "wide": True},
                        {"id": "ei-bd", "label": "Leer hechos de MongoDB", "type": "boolean"},
                        {"id": "ei-bd-arg", "label": "Leer resúmenes de MongoDB", "type": "boolean"},
                        {"id": "ei-salida-factual", "label": "Guardar detecciones de datos en…", "type": "text", "placeholder": "auto", "isPath": True, "wide": True},
                        {"id": "ei-salida-argumental", "label": "Guardar detecciones de trama en…", "type": "text", "placeholder": "auto", "isPath": True, "wide": True},
                    ],
                },
                {
                    "label": "Factual · Cómo comprobar los datos",
                    "params": [
                        {"id": "ei-mode-ft", "label": "Leer los capítulos anteriores", "hint": "Compara el texto completo con lo que ya se contó.", "type": "boolean", "default": True, "flag_value": "factual_text_only", "group": "modos_factuales"},
                        {"id": "ei-mode-ftr", "label": "Consultar los hechos", "hint": "Contrasta detalles con los datos que guardaste sobre la novela.", "type": "boolean", "default": False, "flag_value": "factual_triplets", "group": "modos_factuales"},
                        {"id": "ei-mode-rlmdt", "label": "Buscar pasajes relevantes", "hint": "Para cada fragmento, busca escenas anteriores relacionadas.", "type": "boolean", "default": False, "flag_value": "rlm_dynamic_text", "group": "modos_factuales"},
                        {"id": "ei-mode-rlmdtr", "label": "Buscar hechos relevantes", "hint": "Consulta solo los datos relacionados con cada fragmento.", "type": "boolean", "default": False, "flag_value": "rlm_dynamic_triplets", "group": "modos_factuales"},
                    ],
                },
                {
                    "label": "Argumental · Cómo comprobar la trama",
                    "params": [
                        {"id": "ei-arg-topk", "label": "Elegir resúmenes relacionados", "hint": "Usa las partes de la trama más cercanas al capítulo.", "type": "boolean", "default": False, "flag_value": "raptor_topk", "group": "modos_argumentales"},
                        {"id": "ei-arg-all", "label": "Leer todos los resúmenes", "hint": "Tiene en cuenta toda la historia resumida hasta ese momento.", "type": "boolean", "default": False, "flag_value": "raptor_all", "group": "modos_argumentales"},
                        {"id": "ei-arg-text", "label": "Leer el texto original", "hint": "Usa los capítulos anteriores completos, sin resúmenes.", "type": "boolean", "default": True, "flag_value": "text_only", "group": "modos_argumentales"},
                        {"id": "ei-arg-chunks", "label": "Incluir fragmentos originales", "hint": "--raptor-incluir-chunks", "type": "boolean", "default": False, "flag_value": "raptor_chunks", "group": "raptor_chunks_flag"},
                    ],
                },
                {
                    "label": "Parámetros de generación", "advanced": True,
                    "params": [
                        {"id": "ei-temperatura", "label": "Creatividad del modelo (temperatura)", "type": "number", "step": 0.1, "min": 0, "max": 2, "placeholder": "0.0"},
                        {"id": "ei-max-tokens", "label": "Límite de respuesta en tokens", "type": "number", "placeholder": "(config)", "min": 1},
                        {"id": "ei-top-k", "label": "Cantidad de resúmenes relevantes", "type": "number", "default": EVALUACION_ARGUMENTAL_TOP_K, "min": 1},
                    ],
                },
            ],
        },
        {
            "id": "score",
            "label": "Medir los aciertos",
            "description": "Compara los avisos con los cambios de datos que introdujiste.",
            "icon": "📈",
            "endpoint": "/api/run/score",
            "script": "evaluacion/score_detector_factual.py",
            "param_sections": [
                {
                    "label": "Archivos de entrada",
                    "params": [
                        {"id": "sc-evaluacion", "label": "Evaluación JSONL", "type": "text", "placeholder": "salidas/factual/<libro>/evaluacion/factual.jsonl", "isPath": True, "required": True, "autofill": "eval_file", "wide": True},
                        {"id": "sc-reemplazos", "label": "Registro de cambios conocidos (opcional)", "type": "text", "placeholder": "salidas/factual/<libro>/reemplazos.jsonl", "isPath": True, "autofill": "reemplazos_file", "wide": True},
                        {"id": "sc-detalles", "label": "Guardar detalles en un archivo .jsonl (opcional)", "type": "text", "placeholder": "Dejar vacío para ver solo en pantalla", "isPath": True, "wide": True},
                    ],
                },
                {
                    "label": "Opciones",
                    "params": [
                        {"id": "sc-json", "label": "Mostrar tabla de métricas", "hint": "Agrupar por modo", "type": "boolean", "default": True},
                    ],
                },
            ],
        },
    ]

    return {
        "base_url": config.DEFAULT_BASE_URL,
        "pipeline_stages": pipeline_stages,
        "eval_tools": eval_tools,
        "script_pipeline": str(PIPELINE_SCRIPT.relative_to(ROOT)),
        "script_evaluar": "evaluacion/evaluar_incoherencias.py",
        "script_score": "evaluacion/score_detector_factual.py",
    }


def launch_job(cmd: list[str], settings: dict | None = None, outputs: list[Path] | None = None) -> str:
    """Register and start a background job. Returns job_id."""
    job_id = str(uuid.uuid4())
    with _jobs_lock:
        _jobs[job_id] = {"status": "starting", "lines": [], "returncode": None}
    t = threading.Thread(target=_run_job, args=(job_id, cmd, str(ROOT), settings or {}, outputs or []), daemon=True)
    t.start()
    return job_id


def get_job_status(job_id: str, from_line: int = 0) -> dict[str, Any] | None:
    with _jobs_lock:
        job = _jobs.get(job_id)
        if job is None:
            return None
        lines = job["lines"][from_line:]
        return {
            "status": job["status"],
            "returncode": job["returncode"],
            "lines": lines,
            "total_lines": len(job["lines"]),
            "detections": job.get("detections", 0),
        }


def build_pipeline_cmd(params: dict[str, Any]) -> list[str]:
    """Build the command for ejecutar_pipeline.py from UI params."""
    cmd = [sys.executable, str(PIPELINE_SCRIPT)]

    libros = params.get("libros", [])
    if isinstance(libros, str):
        libros = [libros]
    if not libros or any(not re.fullmatch(r"[\w-]+", book) or not (CARPETA_LIBROS / f"{book}.txt").is_file() for book in libros):
        raise ValueError("Selecciona una novela de la biblioteca.")
    cmd += [f"{book}.txt" for book in libros]
    if params.get("guardar_bd_hechos"):
        cmd.append("--guardar-bd-hechos")

    pipeline = params.get("pipeline", "hechos")
    cmd += ["--pipeline", pipeline]

    if len(libros) > 1 and (pipeline.startswith("aplicar_") or params.get("tripletas_existentes") or params.get("carpeta_raptor_argumental")):
        raise ValueError("Selecciona una sola novela para usar archivos propios o revisar cambios.")
    if len(libros) == 1:
        book = libros[0]
        if pipeline in ("counterfactuals", "counterfactuals_factuales") and not params.get("tripletas_existentes"):
            cmd += ["--tripletas-existentes", str(artifact(SALIDAS_FACTUAL, book, "hechos_LLM.jsonl"))]
        if pipeline == "counterfactuals_argumentales" and not params.get("usar_bd_raptor_argumental") and not params.get("carpeta_raptor_argumental"):
            cmd += ["--carpeta-raptor-argumental", str(_raptor_dir(book))]
    if params.get("tripletas_existentes"):
        cmd += ["--tripletas-existentes", params["tripletas_existentes"]]
    if params.get("desde_capitulo_raptor") is not None:
        cmd += ["--desde-capitulo-raptor", str(params["desde_capitulo_raptor"])]
    if params.get("guardar_bd_raptor"):
        cmd.append("--guardar-bd-raptor")
    if params.get("filtros_estrictos_counterfactuals"):
        cmd.append("--filtros-estrictos-counterfactuals")
    if params.get("top_k_argumental") is not None:
        cmd += ["--top-k-argumental", str(params["top_k_argumental"])]
    if params.get("max_por_capitulo_argumental") is not None:
        cmd += ["--max-por-capitulo-argumental", str(params["max_por_capitulo_argumental"])]
    if params.get("chunk_chars_argumental") is not None:
        cmd += ["--chunk-chars-argumental", str(params["chunk_chars_argumental"])]
    if params.get("usar_bd_raptor_argumental"):
        cmd.append("--usar-bd-raptor-argumental")
    if params.get("carpeta_raptor_argumental"):
        cmd += ["--carpeta-raptor-argumental", params["carpeta_raptor_argumental"]]
    if params.get("raptor_incluir_chunks"):
        cmd.append("--raptor-incluir-chunks")
    if params.get("counterfactuals_factuales_filtrados"):
        cmd += [
            "--counterfactuals-factuales-filtrados",
            params["counterfactuals_factuales_filtrados"],
        ]
    if params.get("counterfactuals_argumentales_filtrados"):
        cmd += [
            "--counterfactuals-argumentales-filtrados",
            params["counterfactuals_argumentales_filtrados"],
        ]

    return cmd


def build_evaluar_cmd(params: dict[str, Any]) -> list[str]:
    """Build the command for evaluar_incoherencias.py from UI params."""
    script = str(ROOT / "evaluacion" / "evaluar_incoherencias.py")
    cmd = [sys.executable, script]

    book = params.get("libro") or ""
    if not re.fullmatch(r"[\w-]+", book):
        raise ValueError("Select a book.")
    tipo = params["tipo"]
    cmd += ["--libro", book, "--tipo", tipo]
    start = params.get("desde", EVALUACION_DESDE_CAPITULO)
    if start < 1 or (params.get("hasta") is not None and params["hasta"] < start):
        raise ValueError("Comprueba el rango de capítulos.")
    def add_path(key, root, name):
        path = params.get(key) or artifact(root, book, name)
        if not _abs_path(path).exists():
            hint = {"errores": "Aplica los cambios factuales antes de evaluar.",
                    "errores_argumentales": "Aplica los cambios argumentales antes de evaluar.",
                    "tripletas": "Extrae primero los hechos.", "raptor_local": "Genera primero los resúmenes RAPTOR."}
            raise ValueError(f"{hint.get(key, 'No se encuentra la entrada.')} {path}")
        cmd.extend(["--" + key.replace("_", "-"), str(path)])
        return _abs_path(path)

    add_path("originales", SALIDAS_FACTUAL, "capitulos")
    for branch, root, modes_key, errors_key, trace_key in (
        ("factual", SALIDAS_FACTUAL, "modos_factuales", "errores", "traza_reemplazos"),
        ("argumental", SALIDAS_ARGUMENTAL, "modos_argumentales", "errores_argumentales", "traza_reemplazos_argumental"),
    ):
        if tipo not in (branch, "todo"):
            continue
        modes = params.get(modes_key)
        if not modes:
            raise ValueError(f"Elige al menos un modo de evaluación {branch}.")
        cmd.extend(["--" + modes_key.replace("_", "-"), *modes])
        folder = add_path(errors_key, root, "counterfactuals")
        for chapter in range(start, (params.get("hasta") or start) + 1):
            if not (folder / f"cap{chapter}_errores.txt").is_file():
                raise ValueError(f"No se encuentra el capítulo {chapter}. Revisa el intervalo elegido.")
        add_path(trace_key, root, "reemplazos.jsonl")
        if any(m.endswith("triplets") for m in modes):
            if params.get("usar_bd_tripletas"):
                cmd.append("--usar-bd-tripletas")
            else:
                add_path("tripletas", root, "hechos_LLM.jsonl")
        if any(m.startswith("raptor_") for m in modes):
            source = params.get("raptor_fuente", "local")
            cmd.extend(["--raptor-fuente", source])
            if source == "local":
                tree = add_path("raptor_local", root, "raptor_incremental")
                if start > 1 and not (tree / f"hasta_cap{start-1}").exists():
                    raise ValueError(f"Falta el resumen del capítulo {start-1}. Empieza más adelante o elige leer el texto original.")

    if params.get("desde") is not None:
        cmd += ["--desde", str(params["desde"])]
    if params.get("hasta") is not None:
        cmd += ["--hasta", str(params["hasta"])]
    if params.get("modelo"):
        cmd += ["--modelo", params["modelo"]]
    if params.get("temperatura") is not None:
        cmd += ["--temperatura", str(params["temperatura"])]
    if params.get("max_tokens") is not None:
        cmd += ["--max-tokens", str(params["max_tokens"])]
    if tipo == "todo":
        output = SALIDAS_FACTUAL / book / "evaluacion"
        factual = _abs_path(params.get("salida_factual") or output / "factual.jsonl")
        plot = _abs_path(params.get("salida_argumental") or output / "argumental.jsonl")
        if factual.resolve() == plot.resolve():
            raise ValueError("Elige archivos distintos para los resultados de datos y de trama.")
    if params.get("salida_factual"):
        cmd += ["--salida-factual", params["salida_factual"]]
    if params.get("salida_argumental"):
        cmd += ["--salida-argumental", params["salida_argumental"]]
    if params.get("raptor_incluir_chunks"):
        cmd.append("--raptor-incluir-chunks")
    if params.get("top_k") is not None:
        cmd += ["--top-k", str(params["top_k"])]
    if params.get("chunk_chars") is not None:
        cmd += ["--chunk-chars", str(params["chunk_chars"])]

    return cmd


def build_score_cmd(params: dict[str, Any]) -> list[str]:
    """Build the command for score_detector_factual.py from UI params."""
    script = str(ROOT / "evaluacion" / "score_detector_factual.py")
    cmd = [sys.executable, script]

    if params.get("evaluacion"):
        cmd.append(params["evaluacion"])
    else:
        raise ValueError("The 'evaluacion' field (path to the JSONL file) is required.")

    if params.get("reemplazos"):
        cmd += ["--reemplazos", params["reemplazos"]]
    if params.get("detalles"):
        cmd += ["--detalles", params["detalles"]]
    if params.get("json_output"):
        cmd.append("--json")

    return cmd


def import_book(params: dict, preview: bool) -> dict:
    from ejecutar_pipeline import escribir_capitulos, segmentar_libro

    book = params["libro"]
    text = params["text"]
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,99}", book):
        raise ValueError("Use lowercase letters, digits, hyphens or underscores for the book ID.")
    if not text.strip() or "\0" in text:
        raise ValueError("Elige un archivo de texto UTF-8 con contenido.")
    source = CARPETA_LIBROS / f"{book}.txt"
    folder = SALIDAS_FACTUAL / book
    if source.exists() or folder.exists() or (SALIDAS_ARGUMENTAL / book).exists() or any(
        (ROOT / "dataset_QWEN" / branch / book).exists() for branch in ("factual", "argumental")
    ):
        raise ValueError("Ya existe una novela con ese identificador. Elige otro.")
    chapters = segmentar_libro(text, source.name)
    if not chapters or not chapters[0]["texto"]:
        raise ValueError("No readable text found.")
    if not preview:
        CARPETA_LIBROS.mkdir(parents=True, exist_ok=True)
        with source.open("x", encoding="utf-8") as file:
            file.write(text)
        escribir_capitulos(chapters, folder / "capitulos")
    return {"count": len(chapters), "paths": [os.path.relpath(source, ROOT),
            os.path.relpath(folder / "capitulos" / "capN.txt", ROOT)]}


MODEL_KEYS = {
    "hechos": "MODELO_HECHOS", "counterfactuals": "MODELO_HECHOS",
    "counterfactuals_factuales": "MODELO_HECHOS", "raptor": "MODELO_NARRATIVA",
    "counterfactuals_argumentales": "MODELO_COUNTERFACTUALS_ARGUMENTALES",
}


def connection(params: dict) -> tuple[str, str]:
    url = (params.get("base_url") or config.DEFAULT_BASE_URL).strip().rstrip("/")
    parts = urlsplit(url)
    if not parts.hostname or parts.username is not None or parts.query or parts.fragment or any(c.isspace() for c in url):
        raise ValueError("Enter an API base URL without credentials or query parameters.")
    key = params.get("api_key") or (config.DEFAULT_API_KEY if url == config.DEFAULT_BASE_URL.rstrip("/") else "EMPTY")
    if parts.scheme != "https" and not (parts.scheme == "http" and
            (parts.hostname in ("localhost", "127.0.0.1", "::1") or key == "EMPTY")):
        raise ValueError("Use HTTPS for remote providers with an API key.")
    return url, key


def available_models(params: dict) -> list[str]:
    import httpx

    url, key = connection(params)
    try:
        response = httpx.get(url + "/models", headers={"Authorization": f"Bearer {key}"}, timeout=10)
        response.raise_for_status()
        return sorted(item["id"] for item in response.json()["data"] if isinstance(item.get("id"), str))
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError) as exc:
        status = f" (HTTP {exc.response.status_code})" if isinstance(exc, httpx.HTTPStatusError) else ""
        raise ValueError(f"No se pudieron consultar los modelos{status}. Comprueba la URL y la clave o introduce el modelo manualmente.") from None


def selected_changes(params: dict) -> tuple[Path, list[dict]]:
    stage = params["pipeline"]
    if stage not in ("aplicar_counterfactuals_factuales", "aplicar_counterfactuals_argumentales") or len(params["libros"]) != 1:
        raise ValueError("Elige una sola novela para revisar sus cambios.")
    book = params["libros"][0]
    plot = stage.endswith("_argumentales")
    source = plot_candidates(book) if plot else artifact(SALIDAS_FACTUAL, book, "counterfactuals.jsonl")
    ids = set(params["seleccion"])
    if not ids or not all(isinstance(item, str) and item for item in ids):
        raise ValueError("Marca al menos un cambio para crear la copia.")
    changes = [row for row in read_jsonl(source) if row.get("cf_id") in ids]
    if len(changes) != len(ids) or {row["cf_id"] for row in changes} != ids:
        raise ValueError("La lista ha cambiado. Vuelve a seleccionar los cambios.")
    root = SALIDAS_ARGUMENTAL if plot else SALIDAS_FACTUAL
    return root / book / "seleccion_visualizador.jsonl", changes


def preview_job(tool: str, params: dict) -> dict:
    files = []
    models = []
    stage = params.get("pipeline", "hechos")
    def add(path: Path, log=False):
        exists = any(path.parent.glob(path.name)) if "*" in path.name else path.exists()
        files.append({"path": os.path.relpath(path, ROOT), "exists": exists, "log": log})

    if tool == "pipeline":
        from ejecutar_pipeline import preparar_libro, rutas_salida_libro

        if stage in MODEL_KEYS:
            models.append(getattr(config, MODEL_KEYS[stage]))
        if isinstance(params["libros"], str):
            params["libros"] = [params["libros"]]
        for book in params["libros"]:
            paths = rutas_salida_libro(book)
            if stage == "raptor":
                count = len(preparar_libro(book + ".txt")["capitulos"])
                start = params.get("desde_capitulo_raptor") or PIPELINE_RAPTOR_DESDE_CAPITULO
                if not 1 <= start <= count:
                    raise ValueError(f"{book} has {count} chapters. Choose a start chapter from 1 to {count}.")
                folder = paths["carpeta_argumental"] / "raptor_incremental"
                add(folder / "baterias_raptor.jsonl")
                for n in range(start, count + 1):
                    add(folder / f"hasta_cap{n}" / f"{book}_narrativa_raptor_hasta_cap{n}.pkl")
                continue
            add(paths["carpeta_capitulos"] / "cap*.txt")
            if stage == "hechos":
                add(paths["ruta_tripletas"])
                add(paths["carpeta_logs"] / "cap*" / "llm_*.json", True)
            if stage in ("counterfactuals", "counterfactuals_factuales"):
                triples = params.get("tripletas_existentes") or (artifact(SALIDAS_FACTUAL, book, "hechos_LLM.jsonl")
                          if len(params["libros"]) == 1 else paths["ruta_tripletas"])
                if not _abs_path(triples).is_file():
                    raise ValueError(f"Extrae los hechos de {book} o indica un archivo de tripletas.")
                add(paths["ruta_counterfactuals"])
                add(paths["carpeta_logs_counterfactuals"] / "cap*" / "cf_*.json", True)
            if stage == "counterfactuals_argumentales":
                raptor = params.get("carpeta_raptor_argumental") or (_raptor_dir(book) if len(params["libros"]) == 1
                         else SALIDAS_ARGUMENTAL / book / "raptor_incremental")
                if not params.get("usar_bd_raptor_argumental") and not _abs_path(raptor).is_dir():
                    raise ValueError(f"Genera primero los resúmenes RAPTOR de {book}.")
                add(paths["ruta_counterfactuals_argumentales"])
                add(paths["carpeta_logs_counterfactuals_argumentales"] / "cap*" / "argcf_*.json", True)
            if stage.startswith("aplicar_") or stage == "counterfactuals":
                if stage.startswith("aplicar_"):
                    filtered = params.get(stage.removeprefix("aplicar_") + "_filtrados")
                    if "seleccion" in params:
                        add(_abs_path(filtered))
                    elif not filtered or not _abs_path(filtered).is_file():
                        raise ValueError("Indica la ruta al JSONL revisado antes de aplicar cambios.")
                plot = stage.endswith("_argumentales")
                add(paths["carpeta_counterfactuals_argumentales" if plot else "carpeta_counterfactuals"] / "cap*_errores.txt")
                add(paths["ruta_cambios_counterfactual_argumental" if plot else "ruta_cambios_counterfactual"])
    elif tool == "evaluar":
        for branch, model in (("factual", config.METRICAS_FACTUALES_MODELO), ("argumental", config.METRICAS_ARGUMENTALES_MODELO)):
            if params["tipo"] in (branch, "todo"):
                models.append(model)
                output = _abs_path(params.get("salida_" + branch) or SALIDAS_FACTUAL / params["libro"] / "evaluacion" / f"{branch}.jsonl")
                add(output)
                add(output.with_suffix("") / "prompts" / "*.txt", True)
    elif not _abs_path(params["evaluacion"]).is_file():
        raise ValueError("Selecciona una evaluación existente o ejecuta primero la detección factual.")
    elif params.get("detalles"):
        add(_abs_path(params["detalles"]))
    return {"files": files, "models": list(dict.fromkeys(models))}


class VisualizerHandler(SimpleHTTPRequestHandler):
    """Handle API routes and serve static files from the visualizador dir."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(HERE), **kwargs)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_POST(self):
        origin = self.headers.get("Origin")
        host = self.headers.get("Host", "").split(":")[0]
        if self.server.server_address[0] == "127.0.0.1" and host not in ("127.0.0.1", "localhost"):
            return self._json_response({"error": "Invalid host"}, status=403)
        if self.headers.get_content_type() != "application/json" or (origin and origin != "http://" + self.headers.get("Host", "")):
            return self._json_response({"error": "Invalid origin or content type"}, status=403)
        path = self.path.split("?")[0]
        limit = 32 * 1024 * 1024 if path == "/api/import" else 1000000
        length = self.headers.get("Content-Length", "0")
        if not length.isdecimal() or len(length) > 8 or int(length) > limit:
            return self._json_response({"error": "Invalid content length"}, status=400)
        length = int(length)
        body = self.rfile.read(length) if length else b"{}"
        try:
            params = json.loads(body)
            if not isinstance(params, dict):
                return self._json_response({"error": "Expected a JSON object"}, status=400)
        except (json.JSONDecodeError, UnicodeDecodeError):
            self._json_response({"error": "Invalid JSON in request body"}, status=400)
            return

        match = re.fullmatch(r"/api/jobs/([\w-]+)/stop", path)
        if match:
            with _jobs_lock:
                job = _jobs.get(match[1])
                if job:
                    job["cancel"] = True
                    if job.get("proc"):
                        job["proc"].terminate()
            return self._json_response({"stopped": bool(job)})

        try:
            if path == "/api/import":
                return self._json_response(import_book(params, params.get("preview") is not False))
            if path == "/api/models":
                return self._json_response(available_models(params))
        except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
            return self._json_response({"error": str(exc)}, status=400)

        tool = path.rsplit("/", 1)[-1]
        builder = {"/api/run/pipeline": build_pipeline_cmd, "/api/run/evaluar": build_evaluar_cmd,
                   "/api/run/score": build_score_cmd}.get(path)
        if not builder:
            return self._json_response({"error": "Unknown route"}, status=404)
        try:
            for key in ("salida_factual", "salida_argumental", "detalles"):
                if params.get(key):
                    path = _abs_path(params[key]).resolve()
                    if path.suffix != ".jsonl" or any(path.is_relative_to(ROOT / folder) for folder in ("dataset_QWEN", "resultados_TFG")):
                        raise ValueError("Elige un archivo .jsonl fuera de las carpetas de referencia.")
                    if any(_abs_path(value).resolve() == path for field, value in params.items()
                           if field != key and isinstance(value, str) and value.endswith(".jsonl")):
                        raise ValueError("Selecciona archivos distintos para leer y guardar los resultados.")
            cmd = builder(params)
            if tool == "pipeline" and "seleccion" in params:
                selection, changes = selected_changes(params)
                params[params["pipeline"].removeprefix("aplicar_") + "_filtrados"] = str(selection)
                cmd = builder(params)
            plan = preview_job(tool, params)
            if params.get("preview"):
                return self._json_response(plan)
            if tool == "pipeline" and "seleccion" in params:
                selection.parent.mkdir(parents=True, exist_ok=True)
                temporary = selection.with_suffix(f".{uuid.uuid4()}.tmp")
                temporary.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in changes), encoding="utf-8")
                temporary.replace(selection)
            settings = {"TFG_GUARDAR_LOGS": "1" if params.get("logs") else "0"}
            if plan["models"]:
                url, key = connection(params)
                settings.update(DEFAULT_BASE_URL=url, DEFAULT_API_KEY=key)
                if tool == "pipeline" and params.get("modelo"):
                    settings[MODEL_KEYS[params["pipeline"]]] = params["modelo"]
            outputs = _remember_eval_outputs(params) if builder == build_evaluar_cmd else []
            job_id = launch_job(cmd, settings, outputs)
        except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
            return self._json_response({"error": str(exc)}, status=400)
        response = {"job_id": job_id, "cmd": cmd}
        if builder == build_evaluar_cmd:
            response["outputs"] = [str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path) for path in outputs]
            response["factual_output"] = str(SALIDAS_FACTUAL / params["libro"] / "evaluacion" / "factual.jsonl")
        self._json_response(response)

    def do_GET(self):
        path = self.path.split("?")[0]
        qs = {}
        if "?" in self.path:
            for part in self.path.split("?", 1)[1].split("&"):
                if "=" in part:
                    k, v = part.split("=", 1)
                    qs[k] = v

        if path == "/api/books":
            self._json_response(discover_books())
            return

        if path == "/api/pipeline/schema":
            self._json_response(get_pipeline_schema())
            return

        match = re.match(r"^/api/books/([^/]+)/facts$", path)
        if match:
            book_id = match.group(1)
            data = read_jsonl(artifact(SALIDAS_FACTUAL, book_id, "hechos_LLM.jsonl"))
            self._json_response(data)
            return

        match = re.match(r"^/api/books/([^/]+)/counterfactuals$", path)
        if match:
            book_id = match.group(1)
            self._json_response(get_counterfactuals(book_id))
            return

        match = re.match(r"^/api/books/([^/]+)/chapters$", path)
        if match:
            book_id = match.group(1)
            self._json_response(get_chapters(book_id))
            return

        match = re.match(r"^/api/books/([^/]+)/chapters/(\d+)/text$", path)
        if match:
            book_id = match.group(1)
            cap_num = match.group(2)
            cap_file = artifact(SALIDAS_FACTUAL, book_id, "capitulos") / f"cap{cap_num}.txt"
            if cap_file.exists():
                text = cap_file.read_text(encoding="utf-8")
                self._json_response({"text": text})
            else:
                self._json_response({"text": ""}, status=404)
            return

        match = re.match(r"^/api/books/([^/]+)/reader/(\d+)$", path)
        if match:
            book_id = match.group(1)
            chapter = int(match.group(2))
            self._json_response(get_reader_chapter(book_id, chapter, qs.get("type", "factual")))
            return

        match = re.match(r"^/api/books/([^/]+)/raptor$", path)
        if match:
            try:
                self._json_response(get_raptor_batteries(match.group(1)))
            except ValueError as exc:
                self._json_response({"error": str(exc)}, status=400)
            return

        match = re.match(r"^/api/books/([^/]+)/raptor/(\d+)$", path)
        if match:
            try:
                self._json_response(get_raptor_snapshot(match.group(1), int(match.group(2))))
            except FileNotFoundError as exc:
                self._json_response({"error": str(exc)}, status=404)
            except ValueError as exc:
                self._json_response({"error": str(exc)}, status=400)
            return

        match = re.match(r"^/api/jobs/([^/]+)$", path)
        if match:
            job_id = match.group(1)
            from_line = int(qs.get("from", "0"))
            data = get_job_status(job_id, from_line)
            if data is None:
                self._json_response({"error": "Job not found"}, status=404)
            else:
                self._json_response(data)
            return

        match = re.match(r"^/api/jobs/([^/]+)/result$", path)
        if match:
            job_id = match.group(1)
            with _jobs_lock:
                job = _jobs.get(job_id)
            if job is None:
                self._json_response({"error": "Job not found"}, status=404)
                return
            lines = job.get("lines", [])
            result_json = None
            for line in reversed(lines):
                try:
                    result_json = json.loads(line)
                    break
                except Exception:
                    continue
            self._json_response({"result": result_json, "status": job["status"]})
            return

        if path == "/" or path == "":
            self.path = "/index.html"

        super().do_GET()

    def _json_response(self, data: Any, status: int = 200):
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def guess_type(self, path):
        ext = Path(path).suffix.lower()
        return MIME_TYPES.get(ext, "application/octet-stream")

    def log_message(self, fmt, *args):
        msg = fmt % args
        if " 200 " in msg:
            sys.stderr.write(f"\033[92m{msg}\033[0m\n")
        elif " 404 " in msg:
            sys.stderr.write(f"\033[93m{msg}\033[0m\n")
        else:
            sys.stderr.write(f"{msg}\n")


def main():
    parser = argparse.ArgumentParser(description="Results visualizer server")
    parser.add_argument("--port", type=int, default=VISUALIZADOR_PORT, help="Port to listen on")
    parser.add_argument("--host", default=VISUALIZADOR_HOST, help="Host interface to listen on")
    parser.add_argument("--open", action="store_true", help="Open the visualizer in your browser")
    args = parser.parse_args()

    import errno
    import webbrowser
    url = f"http://{args.host}:{args.port}/"
    try:
        server = ThreadingHTTPServer((args.host, args.port), VisualizerHandler)
    except OSError as exc:
        if not args.open or exc.errno != errno.EADDRINUSE:
            raise
        webbrowser.open(url)
        return
    if args.open:
        webbrowser.open(url)
    print("Results visualizer")
    print(f"Server: http://localhost:{args.port}")
    print(f"Data source: {SALIDAS_FACTUAL}")
    print(f"Books: {len(discover_books())}")

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Server stopped.")
        server.server_close()


if __name__ == "__main__":
    main()
