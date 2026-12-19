#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

STOPWORDS = {
    "about",
    "again",
    "also",
    "and",
    "chapter",
    "conflict",
    "contradiction",
    "contradicts",
    "correct",
    "correction",
    "current",
    "described",
    "does",
    "earlier",
    "evidence",
    "fact",
    "factual",
    "from",
    "has",
    "have",
    "her",
    "him",
    "his",
    "incoherence",
    "incoherent",
    "inconsistent",
    "into",
    "its",
    "narrative",
    "not",
    "object",
    "only",
    "previous",
    "prior",
    "relation",
    "she",
    "subject",
    "that",
    "the",
    "their",
    "them",
    "this",
    "with",
}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    if not path.exists():
        return rows
    with path.open(encoding="utf-8") as handle:
        for line_number, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as error:
                row = {"error": {"type": "JSONLineError", "message": str(error)}}
            if isinstance(row, dict):
                row["_line"] = line_number
                rows.append(row)
    return rows


def normalize_text(value: Any) -> str:
    text = "" if value is None else str(value)
    return (
        text.replace("“", '"')
        .replace("”", '"')
        .replace("‘", "'")
        .replace("’", "'")
        .casefold()
    )


def words(value: Any) -> list[str]:
    found = re.findall(r"[a-z0-9áéíóúüñ]+", normalize_text(value), flags=re.IGNORECASE)
    return [word for word in found if len(word) > 2 and word not in STOPWORDS]


def token_set(value: Any) -> set[str]:
    return set(words(value))


def dice(left: Any, right: Any) -> float:
    left_tokens = token_set(left)
    right_tokens = token_set(right)
    if not left_tokens or not right_tokens:
        return 0.0
    return 2 * len(left_tokens & right_tokens) / (len(left_tokens) + len(right_tokens))


def contains_loose(haystack: Any, needle: Any) -> bool:
    normalized_haystack = normalize_text(haystack)
    normalized_needle = normalize_text(needle)
    if normalized_needle and normalized_needle in normalized_haystack:
        return True

    needle_tokens = token_set(needle)
    if len(needle_tokens) < 2:
        return False
    haystack_tokens = token_set(haystack)
    return len(needle_tokens & haystack_tokens) / len(needle_tokens) >= 0.75


def contains_replacement_value(
    haystack: Any,
    value: Any,
    cf_fact: dict[str, Any],
    target_field: str,
) -> bool:
    if not contains_loose(haystack, value):
        return False

    field_texts = {
        "subject": str(cf_fact.get("subject") or ""),
        "relation": str(cf_fact.get("relation") or "").replace("_", " "),
        "object": str(cf_fact.get("object") or ""),
    }
    value_tokens = token_set(value)
    if not value_tokens:
        return False

    for field, field_text in field_texts.items():
        if field == target_field:
            continue
        field_tokens = token_set(field_text)
        if len(field_tokens) >= 2 and value_tokens <= field_tokens:
            scrubbed = normalize_text(haystack).replace(normalize_text(field_text), " ")
            if not contains_loose(scrubbed, value):
                return False
    return True


def detection_text(detection: dict[str, Any]) -> str:
    correction = detection.get("correction") if isinstance(detection.get("correction"), dict) else {}
    support = detection.get("support") if isinstance(detection.get("support"), dict) else {}
    fields = [
        detection.get("description", ""),
        detection.get("current_conflict", ""),
        detection.get("conflict_with_context", ""),
        detection.get("evidence_current", ""),
        correction.get("correct_text", ""),
        correction.get("explanation", ""),
        correction.get("rationale", ""),
        support.get("evidence_previous", ""),
    ]
    return " ".join(str(field) for field in fields if field)


def detection_claim_text(detection: dict[str, Any]) -> str:
    fields = [
        detection.get("description", ""),
        detection.get("current_conflict", ""),
        detection.get("conflict_with_context", ""),
    ]
    return " ".join(str(field) for field in fields if field)


def extract_detections(record: dict[str, Any]) -> list[dict[str, Any]]:
    result = record.get("result")
    incoherences = result.get("incoherences") if isinstance(result, dict) else record.get("incoherences")
    return [item for item in (incoherences or []) if isinstance(item, dict)]


def normalize_change(change: dict[str, Any], book: str, chapter: int, index: int) -> dict[str, Any] | None:
    patch = change.get("patch") if isinstance(change.get("patch"), dict) else {}
    cf_fact = change.get("counterfactual_fact") if isinstance(change.get("counterfactual_fact"), dict) else {}
    original_text = str(change.get("original_text") or patch.get("original_text") or "")
    modified_text = str(change.get("modified_text") or patch.get("modified_text") or "")
    if not original_text and not modified_text and not cf_fact:
        return None
    return {
        "id": str(change.get("cf_id") or change.get("id") or f"{book}_ch{chapter}_{index}"),
        "chapter": chapter,
        "original_text": original_text,
        "modified_text": modified_text,
        "target_field": str(patch.get("target_field") or ""),
        "counterfactual_fact": cf_fact,
        "anchor_fact_ids": [str(item) for item in (change.get("anchor_fact_ids") or [])],
        "reason": str(change.get("reason") or ""),
    }


def load_gold_file(path: Path, book: str = "book") -> dict[int, list[dict[str, Any]]]:
    by_chapter: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for record in read_jsonl(path):
        chapter = record.get("chapter")
        if not isinstance(chapter, int):
            continue
        record_book = str(record.get("book") or record.get("book_id") or book)
        for index, change in enumerate(record.get("changes") or [], start=1):
            if not isinstance(change, dict):
                continue
            normalized = normalize_change(change, record_book, chapter, index)
            if normalized:
                by_chapter[chapter].append(normalized)
    return by_chapter


def gold_for_record(record: dict[str, Any], gold_by_chapter: dict[int, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    expected = record.get("expected_changes")
    if isinstance(expected, list):
        book = str(record.get("book") or "book")
        chapter = record.get("chapter")
        if isinstance(chapter, int):
            changes = []
            for index, change in enumerate(expected, start=1):
                if isinstance(change, dict):
                    normalized = normalize_change(change, book, chapter, index)
                    if normalized:
                        changes.append(normalized)
            return changes

    chapter = record.get("chapter")
    return gold_by_chapter.get(chapter, []) if isinstance(chapter, int) else []


def support_triplet_ids(detection: dict[str, Any]) -> set[str]:
    support = detection.get("support") if isinstance(detection.get("support"), dict) else {}
    return {str(item) for item in (support.get("triplet_ids") or [])}


def is_short_replacement(value: Any) -> bool:
    return len(words(value)) <= 3


def fact_subject_object_match(current: str, cf_fact: dict[str, Any]) -> bool:
    subject = str(cf_fact.get("subject") or "")
    obj = str(cf_fact.get("object") or "")
    if not token_set(subject) or not token_set(obj):
        return False
    return contains_loose(current, subject) and contains_loose(current, obj)


def fact_subject_or_object_match(current: str, cf_fact: dict[str, Any]) -> bool:
    subject = str(cf_fact.get("subject") or "")
    obj = str(cf_fact.get("object") or "")
    subject_ok = bool(token_set(subject)) and contains_loose(current, subject)
    object_ok = bool(token_set(obj)) and contains_loose(current, obj)
    return subject_ok or object_ok


def relation_anchor_match(claim: str, cf_fact: dict[str, Any]) -> bool:
    relation = str(cf_fact.get("relation") or "").casefold()
    if not relation:
        return False

    claim_norm = normalize_text(claim).replace("_", " ")
    relation_words = {
        word
        for word in relation.replace("_", " ").split()
        if word not in {"has", "is", "to", "of", "in", "for", "as", "by"}
    }
    keyword_groups: list[set[str]] = []

    if any(token in relation for token in ("possess", "own", "carr", "hold", "wear")):
        keyword_groups.append({"possess", "own", "owns", "carrying", "carries", "carry", "holding", "holds", "wears", "wearing", "with"})
    if any(token in relation for token in ("give", "gift", "receive", "bring", "send", "letter", "deliver", "hand")):
        keyword_groups.append({"gave", "give", "gives", "gift", "gifted", "received", "receives", "brought", "brings", "sent", "sends", "letter", "delivered", "handed"})
    if any(token in relation for token in ("warn", "tell", "say", "ask", "answer", "speak", "call")):
        keyword_groups.append({"warn", "warns", "warned", "tell", "tells", "told", "say", "says", "said", "ask", "asks", "asked", "answer", "answers", "answered", "speak", "speaks", "spoke", "call", "calls", "called"})
    if any(token in relation for token in ("transform", "become", "change", "turn")):
        keyword_groups.append({"transform", "transforms", "transformed", "becomes", "became", "become", "turned", "turns", "changed", "changes"})
    if any(token in relation for token in ("located", "lives", "resides", "travels", "returns", "arrives", "stays", "enters", "destination", "near", "at")):
        keyword_groups.append({"located", "location", "lives", "resides", "travels", "travel", "returns", "return", "arrives", "arrive", "stays", "enters", "destination", "near"})
    if any(token in relation for token in ("made", "stuffed", "covered", "built", "paved", "clamped")):
        keyword_groups.append({"made", "stuffed", "covered", "built", "paved", "clamped", "composed", "filled"})
    if any(token in relation for token in ("contain", "include")):
        keyword_groups.append({"contains", "contain", "contained", "includes", "include", "included"})
    if any(token in relation for token in ("description", "described", "condition", "trait", "expression", "state", "species", "name", "identified", "known", "alias", "title", "profession")):
        keyword_groups.append({"described", "description", "condition", "trait", "expression", "state", "species", "named", "name", "identified", "known", "alias", "title", "profession", "called", "appears", "looks"})
    if any(token in relation for token in ("attack", "kill", "destroy", "defeat", "murder", "poison", "bite", "break")):
        keyword_groups.append({"attack", "attacked", "kills", "killed", "destroy", "destroyed", "defeat", "defeated", "murder", "poison", "poisoned", "bite", "breaks", "broke"})
    if any(token in relation for token in ("repair", "rescue", "release", "save", "aid", "assist", "help")):
        keyword_groups.append({"repair", "repairs", "repaired", "fix", "fixed", "mend", "rescues", "rescued", "release", "released", "saved", "aids", "assists", "helps", "help"})
    if any(token in relation for token in ("want", "desire", "seek", "goal", "intends", "plans", "promises", "expects")):
        keyword_groups.append({"wants", "want", "desires", "desire", "seeks", "goal", "intends", "plans", "promises", "expects", "wishes"})
    if any(token in relation for token in ("married", "wife", "spouse", "child", "parent", "brother", "daughter", "son", "uncle", "cousin", "friend", "guardian")):
        keyword_groups.append({"married", "wife", "spouse", "child", "parent", "brother", "daughter", "son", "uncle", "cousin", "friend", "guardian", "related"})
    if any(token in relation for token in ("rule", "ruler", "command", "obey", "appoint", "enslave")):
        keyword_groups.append({"rules", "ruler", "command", "commands", "obey", "appoint", "appointed", "enslaved"})
    if any(token in relation for token in ("walk", "ride", "transport", "accompan", "lead", "take", "use")):
        keyword_groups.append({"walk", "walks", "ride", "rides", "transport", "transports", "accompany", "accompanies", "lead", "leads", "take", "takes", "uses", "use"})

    keywords = set(relation_words)
    for group in keyword_groups:
        keywords.update(group)

    if not keywords:
        return False

    claim_tokens = token_set(claim_norm)
    if keywords & claim_tokens:
        return True

    for phrase in keywords:
        if " " in phrase and phrase in claim_norm:
            return True
    return False


def short_replacement_has_independent_support(
    *,
    claim: str,
    current: str,
    correction_text: str,
    previous_text: str,
    text: str,
    detection: dict[str, Any],
    gold: dict[str, Any],
    fact_text: str,
    cf_fact: dict[str, Any],
    correct_text: str,
) -> tuple[bool, list[str]]:
    signals: list[str] = []
    modified = gold.get("modified_text", "")
    original = gold.get("original_text", "")
    target_field = str(gold.get("target_field") or "")
    claim_has_modified = bool(modified and contains_replacement_value(claim, modified, cf_fact, target_field))
    claim_has_original = bool(original and contains_replacement_value(claim, original, cf_fact, target_field))
    claim_has_subject_object = fact_subject_object_match(claim, cf_fact)
    claim_has_subject_or_object = fact_subject_or_object_match(claim, cf_fact)
    claim_has_relation = relation_anchor_match(claim, cf_fact)

    if claim_has_modified:
        signals.append("gate_claim_modified")

    if claim_has_original:
        signals.append("gate_claim_original")

    if claim_has_subject_object:
        signals.append("gate_claim_fact_subject_object")

    if claim_has_subject_or_object:
        signals.append("gate_claim_fact_subject_or_object")

    if claim_has_relation:
        signals.append("gate_claim_relation")

    correct_text_has_modified = bool(
        modified and contains_replacement_value(correct_text, modified, cf_fact, target_field)
    )
    correct_text_has_original = bool(
        original and contains_replacement_value(correct_text, original, cf_fact, target_field)
    )
    if correct_text_has_modified:
        signals.append("gate_correct_text_modified")
    if correct_text_has_original:
        signals.append("gate_correct_text_original")

    claim_fact_overlap = dice(claim, fact_text)
    if claim_fact_overlap >= 0.55:
        signals.append(f"gate_claim_fact_overlap:{claim_fact_overlap:.2f}")

    if original and (
        contains_replacement_value(correction_text, original, cf_fact, target_field)
        or contains_replacement_value(previous_text, original, cf_fact, target_field)
    ):
        signals.append("gate_original_support")

    if fact_subject_object_match(current, cf_fact):
        signals.append("gate_fact_subject_object")

    anchors = set(gold.get("anchor_fact_ids") or [])
    if anchors & support_triplet_ids(detection):
        signals.append("gate_anchor_support")

    fact_overlap = dice(text, fact_text)
    if fact_overlap >= 0.55:
        signals.append(f"gate_fact_overlap:{fact_overlap:.2f}")

    claim_supported = claim_has_modified
    relation_supported = claim_has_relation
    independently_supported = any(
        signal
        in {
            "gate_original_support",
            "gate_claim_fact_subject_object",
            "gate_fact_subject_object",
            "gate_anchor_support",
        }
        or signal.startswith("gate_claim_fact_overlap:")
        or signal.startswith("gate_fact_overlap:")
        for signal in signals
    )
    explicit_substitution = (
        claim_has_modified
        and (claim_has_original or "gate_original_support" in signals)
        and claim_has_subject_or_object
        and (relation_supported or claim_has_subject_object)
    )
    relation_aligned = claim_has_modified and relation_supported and claim_has_subject_or_object
    full_fact_aligned = claim_has_modified and claim_has_subject_object and (
        relation_supported
        or "gate_anchor_support" in signals
        or any(signal.startswith("gate_claim_fact_overlap:") for signal in signals)
        or any(signal.startswith("gate_fact_overlap:") for signal in signals)
    )
    correct_text_repeats_modified = correct_text_has_modified and not correct_text_has_original
    if correct_text_repeats_modified:
        signals.append("reject_correct_text_repeats_modified")

    return (
        claim_supported
        and independently_supported
        and not correct_text_repeats_modified
        and (explicit_substitution or relation_aligned or full_fact_aligned)
    ), signals


def is_direction_inverted(
    *,
    current: str,
    correction_text: str,
    gold: dict[str, Any],
) -> bool:
    modified = gold.get("modified_text", "")
    original = gold.get("original_text", "")
    if not modified or not original:
        return False
    current_has_original = contains_loose(current, original)
    correction_has_modified = contains_loose(correction_text, modified)
    correction_has_original = contains_loose(correction_text, original)
    return current_has_original and correction_has_modified and not correction_has_original


def score_match(detection: dict[str, Any], gold: dict[str, Any]) -> tuple[float, list[str]]:
    text = detection_text(detection)
    claim = detection_claim_text(detection)
    current = " ".join(
        str(detection.get(field) or "")
        for field in ("description", "current_conflict", "conflict_with_context", "evidence_current")
    )
    correction = detection.get("correction") if isinstance(detection.get("correction"), dict) else {}
    support = detection.get("support") if isinstance(detection.get("support"), dict) else {}
    correction_text = " ".join(str(correction.get(field) or "") for field in ("correct_text", "explanation", "rationale"))
    previous_text = str(support.get("evidence_previous") or "")

    modified = gold.get("modified_text", "")
    original = gold.get("original_text", "")
    cf_fact = gold.get("counterfactual_fact") if isinstance(gold.get("counterfactual_fact"), dict) else {}
    target_field = str(gold.get("target_field") or "")
    fact_text = " ".join(str(cf_fact.get(field) or "") for field in ("subject", "relation", "object"))

    score = 0.0
    signals: list[str] = []

    if modified and contains_replacement_value(current, modified, cf_fact, target_field):
        score += 5.0
        signals.append("modified_in_current")
    elif modified and contains_replacement_value(text, modified, cf_fact, target_field):
        score += 3.0
        signals.append("modified_in_text")

    if original and contains_replacement_value(correction_text, original, cf_fact, target_field):
        score += 3.0
        signals.append("original_in_correction")
    elif original and contains_replacement_value(previous_text, original, cf_fact, target_field):
        score += 2.0
        signals.append("original_in_previous")

    anchors = set(gold.get("anchor_fact_ids") or [])
    supported_anchors = anchors & support_triplet_ids(detection)
    if supported_anchors:
        score += 2.0
        signals.append("anchor_support")

    fact_overlap = dice(text, fact_text)
    if fact_overlap >= 0.50:
        score += 2.0 * fact_overlap
        signals.append(f"fact:{fact_overlap:.2f}")

    subject_object = " ".join(str(cf_fact.get(field) or "") for field in ("subject", "object"))
    subj_obj_overlap = dice(current, subject_object)
    if subj_obj_overlap >= 0.45:
        score += 1.0
        signals.append(f"subj_obj:{subj_obj_overlap:.2f}")

    if fact_subject_object_match(current, cf_fact):
        signals.append("fact_subject_object")

    modified_original_overlap = dice(text, f"{modified} {original}")
    if modified_original_overlap >= 0.28:
        score += modified_original_overlap
        signals.append(f"patch:{modified_original_overlap:.2f}")

    if modified and is_short_replacement(modified) and score > 0.0:
        if is_direction_inverted(
            current=current,
            correction_text=correction_text,
            gold=gold,
        ):
            signals.append("reject_direction_inverted")
            return 0.0, signals
        supported, gate_signals = short_replacement_has_independent_support(
            claim=claim,
            current=current,
            correction_text=correction_text,
            previous_text=previous_text,
            text=text,
            detection=detection,
            gold=gold,
            fact_text=fact_text,
            cf_fact=cf_fact,
            correct_text=str(correction.get("correct_text") or ""),
        )
        signals.extend(gate_signals)
        if not supported:
            signals.append("reject_short_replacement_without_independent_support")
            return 0.0, signals

    return score, signals


def precision_recall_f1(tp: int, fp: int, fn: int) -> tuple[float, float, float]:
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return precision, recall, f1


def evaluate_record(record: dict[str, Any], gold: list[dict[str, Any]], threshold: float) -> tuple[Counter, list[dict[str, Any]]]:
    detections = extract_detections(record)
    candidates: list[tuple[float, int, int, list[str]]] = []
    for detection_index, detection in enumerate(detections):
        for gold_index, gold_change in enumerate(gold):
            score, signals = score_match(detection, gold_change)
            if score >= threshold:
                candidates.append((score, detection_index, gold_index, signals))

    matched_detections: set[int] = set()
    matched_gold: set[int] = set()
    matches: list[dict[str, Any]] = []

    for score, detection_index, gold_index, signals in sorted(candidates, reverse=True):
        if detection_index in matched_detections or gold_index in matched_gold:
            continue
        matched_detections.add(detection_index)
        matched_gold.add(gold_index)
        matches.append(
            {
                "detection_index": detection_index + 1,
                "gold_id": gold[gold_index]["id"],
                "score": round(score, 4),
                "signals": signals,
            }
        )

    return Counter(
        records=1,
        gold=len(gold),
        detections=len(detections),
        tp=len(matched_gold),
        fp=len(detections) - len(matched_detections),
        fn=len(gold) - len(matched_gold),
        errors=1 if "error" in record or record.get("status") == "error" else 0,
    ), matches


def main() -> None:
    parser = argparse.ArgumentParser(description="Estimate factual metrics using automatic change matching.")
    parser.add_argument("evaluation", type=Path)
    parser.add_argument("--reemplazos", type=Path)
    parser.add_argument("--detalles", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.reemplazos and not args.reemplazos.is_file():
        parser.error(f"Missing replacements: {args.reemplazos}")
    gold = load_gold_file(args.reemplazos) if args.reemplazos else {}
    passes = defaultdict(Counter)
    details = []
    for record in read_jsonl(args.evaluation):
        if record.get("evaluation_type", "factual") != "factual" or not record.get("pass_name"):
            continue
        name = record["pass_name"]
        stats, matches = evaluate_record(record, gold_for_record(record, gold), 4.0)
        passes[name].update(stats)
        details.append(dict(stats, pass_name=name, chapter=record.get("chapter"), line=record["_line"], matches=matches))
    if not passes:
        parser.error(f"No factual records in {args.evaluation}")
    for stats in passes.values():
        precision, recall, f1 = precision_recall_f1(stats["tp"], stats["fp"], stats["fn"])
        stats.update(precision=precision, recall=recall, f1=f1)
    if args.detalles:
        args.detalles.parent.mkdir(parents=True, exist_ok=True)
        args.detalles.write_text("".join(json.dumps(row) + "\n" for row in details), encoding="utf-8")
    print(json.dumps({"passes": passes}, indent=None if args.json else 2))


if __name__ == "__main__":
    main()
