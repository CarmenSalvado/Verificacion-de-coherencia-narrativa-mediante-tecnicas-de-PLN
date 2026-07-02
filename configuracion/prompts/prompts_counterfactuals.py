PROMPT_COUNTERFACTUALS = """
Generate local counterfactual replacements using ONLY the provided triples.

Inputs:
- current_facts: all target chapter facts. target_fact_id must come from here.
- previous_facts: earlier relevant facts. anchor_fact_ids must come from here.
- already_selected: counterfactuals already accepted for this chapter.

Return {min_counterfactuals}-{max_counterfactuals} valid items 
Do not duplicate already_selected.

Validity rules:
- original_text must be copied exactly from the target evidence.
- original_text must be the target subject/object or a unique subspan of it.
- target_field must be subject or object.
- modified_text must be copied from a subject/object in current_facts or previous_facts.
- Do not invent replacement text.
- The modified fact must be clearly contradicted by the anchor facts.
- The contradiction must be detectable without comparing against the original wording.
- Prefer narrative_value 3/4 and stable/chapter_local anchors, but keep variety.
- Lower narrative_value or temporary facts are allowed when contradiction is clear.

Return ONLY this JSON object:
{{
  "counterfactuals": [
    {{
      "target_fact_id": "id from current_facts",
      "target_field": "subject",
      "original_text": "exact evidence span",
      "modified_text": "replacement copied from a provided subject/object",
      "anchor_fact_ids": ["id from previous_facts"],
      "reason": "short contradiction explanation"
    }}
  ]
}}

Chapter: {chapter}
Minimum: {min_counterfactuals}
Maximum: {max_counterfactuals}

already_selected:
{already_selected_json}

current_facts:
{current_triples_json}

previous_facts:
{previous_triples_json}
"""

REPAIR_PROMPT = """The following LLM response was supposed to be valid JSON but could not be parsed.
Fix the JSON and return ONLY the corrected JSON object, nothing else.

Broken response:
{response}"""


PROMPT_COUNTERFACTUALS_ARGUMENTALES = """
Generate local narrative-contradiction replacement candidates.

Inputs:
- current_chapter_chunks: large numbered chunks from chapter {chapter}. chunk_id must come from here.
- previous_raptor_summaries: top {top_k} summaries retrieved from chapters up to {previous_chapter}.
- already_selected: candidates already accepted for this chapter.

Task:
Propose local edits in the current chapter that would contradict the previous narrative evolution.
Use the RAPTOR summaries only as previous context. Do not use external knowledge.
The edit must be local: replace one exact span from one chunk with a short modified span.

Validity rules:
- original_text must be copied exactly from the selected current chunk.
- modified_text must be a local replacement, not a rewritten paragraph or whole chunk.
- previous_summary_used must be one id from previous_raptor_summaries.
- The contradiction must be narrative/argumental: plot state, motivation, chronology, causal sequence, identity/status, established situation, but not limited to those.
- Avoid purely factual entity swaps that do not affect narrative evolution.
- Do not duplicate already_selected.

Return ONLY this JSON object:
{{
  "candidates": [
    {{
      "chunk_id": "ch05_chunk_03",
      "original_text": "exact span from the chapter",
      "modified_text": "modified span",
      "previous_summary_used": "id from previous_raptor_summaries",
      "reason": "why this contradicts the previous narrative evolution"
    }}
  ]
}}

Chapter: {chapter}
Maximum candidates: {max_candidates}

already_selected:
{already_selected_json}

previous_raptor_summaries:
{previous_summaries_json}

current_chapter_chunks:
{current_chunks_json}
"""
