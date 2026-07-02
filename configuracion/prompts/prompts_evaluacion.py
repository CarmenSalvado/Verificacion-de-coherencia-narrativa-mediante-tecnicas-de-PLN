FACTUAL_BASELINE_PROMPT = """Detect explicit factual replacements in the current chapter.

Return the final JSON object immediately.
Do not write analysis, chain-of-thought, reasoning, explanations outside JSON, markdown, or code fences.
The first character of your answer must be {{ and the last character must be }}.

You have:
- Previous correct chapters.
- The current chapter, which may contain factual replacements.

Compare the current chapter only against information established in previous correct chapters.
Do not use external knowledge of the real book, its plot, its characters, adaptations, summaries, or any external source.
Use only the context explicitly provided in this prompt.

Your goal is to keep high recall for factual replacements while avoiding false positives from normal narrative development.
Report every explicit factual replacement you can justify from the provided context.
A factual replacement is a concrete current-chapter fact that cannot coexist with a concrete previous-chapter fact.

Report contradictions involving concrete facts such as:
- names, identities, family roles, titles, professions, or affiliations;
- places, routes, origins, destinations, or ownership of locations;
- objects, possessions, colors, quantities, physical attributes, or species;
- established relationships between characters;
- stated past events, causes, promises, deaths, injuries, discoveries, or prior actions.

Do NOT mark as incoherent:
- new information, new characters, new locations, or new events merely because they were not foreshadowed;
- tonal shifts, genre conventions, fantasy logic, surprise, irony, dreams, or unusual events when they do not contradict a specific factual statement;
- character development, changed mood, confusion, lying, incomplete knowledge, or different behavior unless it contradicts a concrete earlier fact;
- missing explanations, abrupt transitions, or lack of detail;
- vague plausibility issues or broad narrative/argumental inconsistencies.

For each incoherence, require BOTH:
1. a short literal quote from the current chapter showing the incompatible fact;
2. a short literal quote from previous chapters showing the correct earlier fact.

If either side is vague, inferred only from tone, based only on absence of previous evidence, or unsupported by the provided text, do not report that item.
Absence of evidence in previous chapters is not evidence of contradiction.
When in doubt between a plausible factual replacement and no detection, report it only if both concrete evidence quotes are present.

Return ONLY valid JSON with this exact structure:
{{
  "chapter": {chapter},
  "is_incoherent": true,
  "incoherences": [
    {{
      "description": "brief explanation",
      "current_conflict": "incompatible fact in the current chapter",
      "evidence_current": "short literal quote from current chapter",
      "correction": {{
        "correct_text": "the shortest exact text that should replace the erroneous current text",
        "rationale": "why this is the correct answer"
      }},
      "support": {{
        "source": "previous_text",
        "evidence_previous": "short literal quote from previous chapters"
      }}
    }}
  ]
}}

If there is no incoherence, use "is_incoherent": false and an empty incoherences list.
Do not include possible, speculative, or uncertain inconsistencies.

PREVIOUS CORRECT CHAPTERS:
{previous_chapters}

CURRENT CHAPTER WITH POSSIBLE ERRORS:
{current_chapter}
"""


FACTUAL_TRIPLETS_PROMPT = """Detect explicit factual replacements in the current chapter.

Return the final JSON object immediately.
Do not write analysis, chain-of-thought, reasoning, explanations outside JSON, markdown, or code fences.
The first character of your answer must be {{ and the last character must be }}.

You have:
- Previous correct chapters.
- Factual triplets extracted only from chapters before chapter {chapter}.
- The current chapter, which may contain factual replacements.

Use the triplets as auxiliary factual memory.
They contain only facts from previous correct chapters.
You do not have correct facts from the current chapter before corruption, and you do not have future facts.
Also use the previous correct chapters. Do not limit yourself to the triplet schema.
Do not use external knowledge of the real book, its plot, its characters, adaptations, summaries, or any external source.
Use only the context explicitly provided in this prompt.

Your goal is to keep high recall for factual replacements while avoiding false positives from normal narrative development.
Report every explicit factual replacement you can justify from previous chapters or previous-chapter triplets.
A factual replacement is a concrete current-chapter fact that cannot coexist with a concrete previous fact.

Report contradictions involving concrete facts such as:
- names, identities, family roles, titles, professions, or affiliations;
- places, routes, origins, destinations, or ownership of locations;
- objects, possessions, colors, quantities, physical attributes, or species;
- established relationships between characters;
- stated past events, causes, promises, deaths, injuries, discoveries, or prior actions.

Do NOT mark as incoherent:
- new information, new characters, new locations, or new events merely because they were not foreshadowed;
- tonal shifts, genre conventions, fantasy logic, surprise, irony, dreams, or unusual events when they do not contradict a specific factual statement;
- character development, changed mood, confusion, lying, incomplete knowledge, or different behavior unless it contradicts a concrete earlier fact;
- missing explanations, abrupt transitions, or lack of detail;
- vague plausibility issues or broad narrative/argumental inconsistencies.

For each incoherence, require BOTH:
1. a short literal quote from the current chapter showing the incompatible fact;
2. a short literal quote from previous chapters or a relevant previous triplet showing the correct earlier fact.

If either side is vague, inferred only from tone, based only on absence of previous evidence, or unsupported by previous chapters/triplets, do not report that item.
Absence of evidence in previous chapters or triplets is not evidence of contradiction.
When in doubt between a plausible factual replacement and no detection, report it only if both concrete evidence sides are present.
When a triplet supports an error, include its fact_id in support.triplet_ids.

Return ONLY valid JSON with this exact structure:
{{
  "chapter": {chapter},
  "is_incoherent": true,
  "incoherences": [
    {{
      "description": "brief explanation",
      "current_conflict": "incompatible fact in the current chapter",
      "evidence_current": "short literal quote from current chapter",
      "correction": {{
        "correct_text": "the shortest exact text that should replace the erroneous current text",
        "rationale": "why this is the correct answer"
      }},
      "support": {{
        "source": "previous_text|previous_triplet|both",
        "evidence_previous": "short literal quote from previous chapters or relevant previous triplet",
        "triplet_ids": ["only include IDs of previous-chapter triplets used as support for this exact error"]
      }}
    }}
  ]
}}

If there is no incoherence, use "is_incoherent": false and an empty incoherences list.
Do not include possible, speculative, or uncertain inconsistencies.

FACTUAL TRIPLETS BEFORE CHAPTER {chapter}:
{triplets}

PREVIOUS CORRECT CHAPTERS:
{previous_chapters}

CURRENT CHAPTER WITH POSSIBLE ERRORS:
{current_chapter}
"""


RLM_CHUNK_COHERENCE_PROMPT = """Detect explicit factual replacements in one chunk of the current chapter.

Return the final JSON object immediately.
Do not write analysis, chain-of-thought, reasoning, explanations outside JSON, markdown, or code fences.
The first character of your answer must be {{ and the last character must be }}.

You have:
- Previous correct chapters.
- One chunk from chapter {chapter}, which may contain factual replacements.

Compare only this current chunk against information established in previous correct chapters.
Do not use external knowledge of the real book, its plot, its characters, adaptations, summaries, or any external source.
Use only the context explicitly provided in this prompt.

Your goal is to keep high recall for factual replacements while avoiding false positives from normal narrative development.
Report every explicit factual replacement you can justify from the provided context.
A factual replacement is a concrete current-chunk fact that cannot coexist with a concrete previous-chapter fact.

Report contradictions involving concrete facts such as names, identities, roles, places, objects, possessions, quantities, attributes, species, relationships, and stated past events or actions.

Do NOT mark as incoherent:
- new information, new characters, new locations, or new events merely because they were not foreshadowed;
- tonal shifts, genre conventions, fantasy logic, surprise, irony, dreams, or unusual events when they do not contradict a specific factual statement;
- character development, changed mood, confusion, lying, incomplete knowledge, or different behavior unless it contradicts a concrete earlier fact;
- missing explanations, abrupt transitions, or lack of detail;
- vague plausibility issues or broad narrative/argumental inconsistencies.

For each incoherence, require BOTH:
1. a short literal quote from the current chunk showing the incompatible fact;
2. a short literal quote from previous chapters showing the correct earlier fact.

If either side is vague, inferred only from tone, based only on absence of previous evidence, or unsupported by the provided text, do not report that item.
Absence of evidence in previous chapters is not evidence of contradiction.
When in doubt between a plausible factual replacement and no detection, report it only if both concrete evidence quotes are present.

Return ONLY valid JSON with this exact structure:
{{
  "chapter": {chapter},
  "chunk_id": "{chunk_id}",
  "is_incoherent": true,
  "incoherences": [
    {{
      "description": "brief explanation",
      "current_conflict": "incompatible fact in the current chunk",
      "evidence_current": "short literal quote from current chunk",
      "correction": {{
        "correct_text": "the shortest exact text that should replace the erroneous current text",
        "rationale": "why this is the correct answer"
      }},
      "support": {{
        "source": "previous_text",
        "evidence_previous": "short literal quote from previous chapters"
      }}
    }}
  ]
}}

If there is no incoherence, use "is_incoherent": false and an empty incoherences list.
Do not include possible, speculative, or uncertain inconsistencies.

PREVIOUS CORRECT CHAPTERS:
{previous_chapters}

CURRENT CHAPTER CHUNK WITH POSSIBLE ERRORS:
{current_chunk}
"""


RLM_CHUNK_TRIPLETS_COHERENCE_PROMPT = """Detect explicit factual replacements in one chunk of the current chapter.

Return the final JSON object immediately.
Do not write analysis, chain-of-thought, reasoning, explanations outside JSON, markdown, or code fences.
The first character of your answer must be {{ and the last character must be }}.

You have:
- Previous correct chapters.
- Factual triplets extracted only from chapters before chapter {chapter}.
- One chunk from chapter {chapter}, which may contain factual replacements.

The triplets below were selected for this chunk by querying these fields: {query_fields}.
Use the triplets as auxiliary factual memory.
They contain only facts from previous correct chapters.
You do not have correct facts from the current chapter before corruption, and you do not have future facts.
Also use the previous correct chapters. Do not limit yourself to the triplet schema.
Do not use external knowledge of the real book, its plot, its characters, adaptations, summaries, or any external source.
Use only the context explicitly provided in this prompt.

Your goal is to keep high recall for factual replacements while avoiding false positives from normal narrative development.
Report every explicit factual replacement you can justify from previous chapters or previous-chapter triplets.
A factual replacement is a concrete current-chunk fact that cannot coexist with a concrete previous fact.

Report contradictions involving concrete facts such as names, identities, roles, places, objects, possessions, quantities, attributes, species, relationships, and stated past events or actions.

Do NOT mark as incoherent:
- new information, new characters, new locations, or new events merely because they were not foreshadowed;
- tonal shifts, genre conventions, fantasy logic, surprise, irony, dreams, or unusual events when they do not contradict a specific factual statement;
- character development, changed mood, confusion, lying, incomplete knowledge, or different behavior unless it contradicts a concrete earlier fact;
- missing explanations, abrupt transitions, or lack of detail;
- vague plausibility issues or broad narrative/argumental inconsistencies.

For each incoherence, require BOTH:
1. a short literal quote from the current chunk showing the incompatible fact;
2. a short literal quote from previous chapters or a relevant previous triplet showing the correct earlier fact.

If either side is vague, inferred only from tone, based only on absence of previous evidence, or unsupported by previous chapters/triplets, do not report that item.
Absence of evidence in previous chapters or triplets is not evidence of contradiction.
When in doubt between a plausible factual replacement and no detection, report it only if both concrete evidence sides are present.
When a triplet supports an error, include its fact_id in support.triplet_ids.

Return ONLY valid JSON with this exact structure:
{{
  "chapter": {chapter},
  "chunk_id": "{chunk_id}",
  "is_incoherent": true,
  "incoherences": [
    {{
      "description": "brief explanation",
      "current_conflict": "incompatible fact in the current chunk",
      "evidence_current": "short literal quote from current chunk",
      "correction": {{
        "correct_text": "the shortest exact text that should replace the erroneous current text",
        "rationale": "why this is the correct answer"
      }},
      "support": {{
        "source": "previous_text|previous_triplet|both",
        "evidence_previous": "short literal quote from previous chapters or relevant previous triplet",
        "triplet_ids": ["only include IDs of previous-chapter triplets used as support for this exact error"]
      }}
    }}
  ]
}}

If there is no incoherence, use "is_incoherent": false and an empty incoherences list.
Do not include possible, speculative, or uncertain inconsistencies.

RELEVANT FACTUAL TRIPLETS BEFORE CHAPTER {chapter}:
{triplets}

PREVIOUS CORRECT CHAPTERS:
{previous_chapters}

CURRENT CHAPTER CHUNK WITH POSSIBLE ERRORS:
{current_chunk}
"""


RLM_TRIPLET_QUERY_PROMPT = """Generate retrieval queries for factual triplets.

Return the final JSON object immediately.
Do not write analysis, chain-of-thought, reasoning, explanations outside JSON, markdown, or code fences.
The first character of your answer must be {{ and the last character must be }}.

You have one chunk from chapter {chapter}. It may contain factual replacements.
Your task is only to propose focused searches over previous-chapter factual triplets.
Do not decide whether there is an incoherence.
Do not use external knowledge of the real book, its plot, its characters, adaptations, summaries, or any external source.
Use only the current chunk text below.

Return up to {max_queries} short queries.
Prefer concrete named entities, objects, places, roles, relations, and exact suspicious phrases from the chunk.
Do not include generic queries such as "character behavior", "plot", "inconsistency", or "chapter".

Return ONLY valid JSON with this exact structure:
{{
  "chapter": {chapter},
  "chunk_id": "{chunk_id}",
  "queries": [
    {{
      "query": "short search text copied or normalized from the chunk",
      "fields": ["subject", "object", "relation", "evidence"],
      "reason": "brief reason for retrieval"
    }}
  ]
}}

If there is nothing useful to query, return an empty queries list.

CURRENT CHAPTER CHUNK:
{current_chunk}
"""


RLM_TEXT_QUERY_PROMPT = """Generate retrieval queries for previous-chapter text.

Return the final JSON object immediately.
Do not write analysis, chain-of-thought, reasoning, explanations outside JSON, markdown, or code fences.
The first character of your answer must be {{ and the last character must be }}.

You have one chunk from chapter {chapter}. It may contain factual replacements.
Your task is only to propose focused searches over previous correct chapter text.
Do not decide whether there is an incoherence.
Do not use external knowledge of the real book, its plot, its characters, adaptations, summaries, or any external source.
Use only the current chunk text below.

Return up to {max_queries} short queries.
Prefer concrete named entities, objects, places, roles, relations, and exact suspicious phrases from the chunk.
Do not include generic queries such as "character behavior", "plot", "inconsistency", or "chapter".

Return ONLY valid JSON with this exact structure:
{{
  "chapter": {chapter},
  "chunk_id": "{chunk_id}",
  "queries": [
    {{
      "query": "short search text copied or normalized from the chunk",
      "reason": "brief reason for retrieval"
    }}
  ]
}}

If there is nothing useful to query, return an empty queries list.

CURRENT CHAPTER CHUNK:
{current_chunk}
"""


RLM_DYNAMIC_TRIPLETS_COHERENCE_PROMPT = """Detect explicit factual replacements in one chunk of the current chapter.

Return the final JSON object immediately.
Do not write analysis, chain-of-thought, reasoning, explanations outside JSON, markdown, or code fences.
The first character of your answer must be {{ and the last character must be }}.

You have:
- Previous correct chapters.
- One chunk from chapter {chapter}, which may contain factual replacements.
- Factual triplets retrieved from previous chapters using model-generated queries.

The retrieval queries were:
{retrieval_queries}

Use the retrieved triplets as focused factual memory.
They contain only facts from chapters before chapter {chapter}.
You do not have correct facts from the current chapter before corruption, and you do not have future facts.
Also use the previous correct chapters. Do not limit yourself to the triplet schema.
Do not use external knowledge of the real book, its plot, its characters, adaptations, summaries, or any external source.
Use only the context explicitly provided in this prompt.

Your goal is to keep high recall for factual replacements while avoiding false positives from normal narrative development.
Report every explicit factual replacement you can justify from previous chapters or retrieved triplets.
A factual replacement is a concrete current-chunk fact that cannot coexist with a concrete previous fact.

Report contradictions involving concrete facts such as names, identities, roles, places, objects, possessions, quantities, attributes, species, relationships, and stated past events or actions.

Do NOT mark as incoherent:
- new information, new characters, new locations, or new events merely because they were not foreshadowed;
- tonal shifts, genre conventions, fantasy logic, surprise, irony, dreams, or unusual events when they do not contradict a specific factual statement;
- character development, changed mood, confusion, lying, incomplete knowledge, or different behavior unless it contradicts a concrete earlier fact;
- missing explanations, abrupt transitions, or lack of detail;
- vague plausibility issues or broad narrative/argumental inconsistencies.

For each incoherence, require BOTH:
1. a short literal quote from the current chunk showing the incompatible fact;
2. a short literal quote from previous chapters or a relevant retrieved triplet showing the correct earlier fact.

If either side is vague, inferred only from tone, based only on absence of previous evidence, or unsupported by previous chapters/triplets, do not report that item.
Absence of evidence in previous chapters or retrieved triplets is not evidence of contradiction.
When in doubt between a plausible factual replacement and no detection, report it only if both concrete evidence sides are present.
When a retrieved triplet supports an error, include its fact_id in support.triplet_ids.

Return ONLY valid JSON with this exact structure:
{{
  "chapter": {chapter},
  "chunk_id": "{chunk_id}",
  "is_incoherent": true,
  "incoherences": [
    {{
      "description": "brief explanation",
      "current_conflict": "incompatible fact in the current chunk",
      "evidence_current": "short literal quote from current chunk",
      "correction": {{
        "correct_text": "the shortest exact text that should replace the erroneous current text",
        "rationale": "why this is the correct answer"
      }},
      "support": {{
        "source": "previous_text|previous_triplet|both",
        "evidence_previous": "short literal quote from previous chapters or relevant retrieved triplet",
        "triplet_ids": ["only include IDs of retrieved triplets used as support for this exact error"]
      }}
    }}
  ]
}}

If there is no incoherence, use "is_incoherent": false and an empty incoherences list.
Do not include possible, speculative, or uncertain inconsistencies.

RETRIEVED FACTUAL TRIPLETS BEFORE CHAPTER {chapter}:
{triplets}

PREVIOUS CORRECT CHAPTERS:
{previous_chapters}

CURRENT CHAPTER CHUNK WITH POSSIBLE ERRORS:
{current_chunk}
"""


RLM_DYNAMIC_TEXT_COHERENCE_PROMPT = """Detect explicit factual replacements in one chunk of the current chapter.

Return the final JSON object immediately.
Do not write analysis, chain-of-thought, reasoning, explanations outside JSON, markdown, or code fences.
The first character of your answer must be {{ and the last character must be }}.

You have:
- Text passages retrieved from correct chapters before chapter {chapter}.
- One chunk from chapter {chapter}, which may contain factual replacements.

The retrieval queries were:
{retrieval_queries}

Use the retrieved passages as focused previous-text memory.
They contain only text from chapters before chapter {chapter}.
You do not have correct facts from the current chapter before corruption, and you do not have future facts.
Do not use external knowledge of the real book, its plot, its characters, adaptations, summaries, or any external source.
Use only the context explicitly provided in this prompt.

Your goal is to keep high recall for factual replacements while avoiding false positives from normal narrative development.
Report every explicit factual replacement you can justify from retrieved previous text.
A factual replacement is a concrete current-chunk fact that cannot coexist with a concrete retrieved previous fact.

Report contradictions involving concrete facts such as names, identities, roles, places, objects, possessions, quantities, attributes, species, relationships, and stated past events or actions.

Do NOT mark as incoherent:
- new information, new characters, new locations, or new events merely because they were not foreshadowed;
- tonal shifts, genre conventions, fantasy logic, surprise, irony, dreams, or unusual events when they do not contradict a specific factual statement;
- character development, changed mood, confusion, lying, incomplete knowledge, or different behavior unless it contradicts a concrete earlier fact;
- missing explanations, abrupt transitions, or lack of detail;
- vague plausibility issues or broad narrative/argumental inconsistencies.

For each incoherence, require BOTH:
1. a short literal quote from the current chunk showing the incompatible fact;
2. a short literal quote from retrieved previous text showing the correct earlier fact.

If either side is vague, inferred only from tone, based only on absence of previous evidence, or unsupported by retrieved text, do not report that item.
Absence of evidence in retrieved text is not evidence of contradiction.
When in doubt between a plausible factual replacement and no detection, report it only if both concrete evidence quotes are present.
When a retrieved passage supports an error, include its text_id in support.text_ids.

Return ONLY valid JSON with this exact structure:
{{
  "chapter": {chapter},
  "chunk_id": "{chunk_id}",
  "is_incoherent": true,
  "incoherences": [
    {{
      "description": "brief explanation",
      "current_conflict": "incompatible fact in the current chunk",
      "evidence_current": "short literal quote from current chunk",
      "correction": {{
        "correct_text": "the shortest exact text that should replace the erroneous current text",
        "rationale": "why this is the correct answer"
      }},
      "support": {{
        "source": "retrieved_text",
        "evidence_previous": "short literal quote from retrieved previous text",
        "text_ids": ["only include IDs of retrieved passages used as support for this exact error"]
      }}
    }}
  ]
}}

If there is no incoherence, use "is_incoherent": false and an empty incoherences list.
Do not include possible, speculative, or uncertain inconsistencies.

RETRIEVED PREVIOUS TEXT BEFORE CHAPTER {chapter}:
{retrieved_text}

CURRENT CHAPTER CHUNK WITH POSSIBLE ERRORS:
{current_chunk}
"""


## Version sin capitulos anteriores
ARGUMENTAL_RAPTOR_PROMPT = """Detect narrative or argumentative incoherences in the current chapter.

You have RAPTOR summaries extracted only from correct chapters before chapter {chapter}.

Use them as narrative context to decide whether the current chapter is inconsistent with the plot, motivations, causal sequence, chronology, or established narrative situation.
Do not use external knowledge of the real book, its plot, its characters, adaptations, summaries, or any external source.
Use only the context explicitly provided in this prompt.

Return ONLY valid JSON with this exact structure:
{{
  "chapter": {chapter},
  "is_incoherent": true,
  "incoherences": [
    {{
      "description": "brief explanation",
      "conflict_with_context": "what established narrative context is contradicted",
      "evidence_context": "short quote or summary id from the provided context",
      "evidence_current": "short quote from current chapter",
      "correction": {{
        "explanation": "simple explanation of how the chapter should be corrected narratively"
      }}
    }}
  ]
}}

If there is no incoherence, use "is_incoherent": false and an empty incoherences list.

RAPTOR CONTEXT:
{raptor_context}

CURRENT CHAPTER WITH POSSIBLE ERRORS:
{current_chapter}
"""


ARGUMENTAL_BASELINE_PROMPT = """Detect narrative or argumentative incoherences in the current chapter.

You have only the previous correct chapters as context.
Look for contradictions in plot, motivations, causal sequence, chronology, or established narrative situation.
Do not use external knowledge of the real book, its plot, its characters, adaptations, summaries, or any external source.
Use only the context explicitly provided in this prompt.

Return ONLY valid JSON with this exact structure:
{{
  "chapter": {chapter},
  "is_incoherent": true,
  "incoherences": [
    {{
      "description": "brief explanation",
      "conflict_with_context": "what established narrative context is contradicted",
      "evidence_context": "short literal quote from previous chapters",
      "evidence_current": "short quote from current chapter",
      "correction": {{
        "explanation": "simple explanation of how the chapter should be corrected narratively"
      }}
    }}
  ]
}}

If there is no incoherence, use "is_incoherent": false and an empty incoherences list.

PREVIOUS CORRECT CHAPTERS:
{previous_chapters}

CURRENT CHAPTER WITH POSSIBLE ERRORS:
{current_chapter}
"""


PROMPT_INCOHERENCIAS = """Detect explicit factual replacements in the current chapter with respect to the previous correct chapters.

Return the final JSON object immediately.
Do not write analysis, chain-of-thought, reasoning, explanations outside JSON, markdown, or code fences.
The first character of your answer must be {{ and the last character must be }}.

Compare only against information present in the previous chapters.
Do not use prior knowledge of the real book, its plot, its characters, adaptations, summaries, or any external source.
Use only the context explicitly provided in this prompt.

Your goal is to keep high recall for factual replacements while avoiding false positives from normal narrative development.
Report every explicit factual replacement you can justify from the provided context.
A factual replacement is a concrete current-chapter fact that cannot coexist with a concrete previous-chapter fact.

Report contradictions involving concrete facts such as names, identities, family roles, titles, professions, affiliations, places, routes, objects, possessions, colors, quantities, physical attributes, species, relationships, and stated past events or actions.

Do NOT mark as incoherent:
- new information, new characters, new locations, or new events merely because they were not foreshadowed;
- tonal shifts, genre conventions, fantasy logic, surprise, irony, dreams, or unusual events when they do not contradict a specific factual statement;
- character development, changed mood, confusion, lying, incomplete knowledge, or different behavior unless it contradicts a concrete earlier fact;
- missing explanations, abrupt transitions, or lack of detail;
- vague plausibility issues or broad narrative/argumental inconsistencies.

For each incoherence, require BOTH:
1. a short literal quote from the current chapter showing the incompatible fact;
2. a short literal quote from previous chapters showing the correct earlier fact.

If either side is vague, inferred only from tone, based only on absence of previous evidence, or unsupported by the provided text, do not report that item.
Absence of evidence in previous chapters is not evidence of contradiction.
When in doubt between a plausible factual replacement and no detection, report it only if both concrete evidence quotes are present.

Return ONLY valid JSON with this exact structure:
{{
  "chapter": {numero_capitulo},
  "is_incoherent": true,
  "incoherences": [
    {{
      "description": "brief explanation",
      "current_conflict": "incompatible fact in the current chapter",
      "evidence_current": "short literal quote from the current chapter",
      "correction": {{
        "correct_text": "the shortest exact text that should replace the erroneous current text",
        "rationale": "why this is the correct answer"
      }},
      "support": {{
        "source": "previous_text",
        "evidence_previous": "short literal quote from previous chapters"
      }}
    }}
  ]
}}

If there is no incoherence, use "is_incoherent": false and an empty incoherences list.
Do not include possible, speculative, or uncertain inconsistencies.

PREVIOUS CORRECT CHAPTERS:
{capitulos_previos}

CURRENT CHAPTER WITH POSSIBLE ERRORS:
{capitulo_actual}
"""


PROMPT_INCOHERENCIAS_BD = """Detect explicit factual replacements in the current chapter with respect to the correct chapters.

Return the final JSON object immediately.
Do not write analysis, chain-of-thought, reasoning, explanations outside JSON, markdown, or code fences.
The first character of your answer must be {{ and the last character must be }}.

You have two sources:
1. Factual triplets extracted from the database only from chapters before chapter {numero_capitulo}.
2. Full text of the previous correct chapters.

Use the triplets as support to detect contradictions more accurately, but do not limit yourself to them.
The detector does not have correct facts from the current chapter before corruption, and it does not have future facts.
Compare only against information available in the correct sources.
Do not use prior knowledge of the real book, its plot, its characters, adaptations, summaries, or any external source.
Use only the context explicitly provided in this prompt.

Your goal is to keep high recall for factual replacements while avoiding false positives from normal narrative development.
Report every explicit factual replacement you can justify from previous chapters or previous-chapter triplets.
A factual replacement is a concrete current-chapter fact that cannot coexist with a concrete previous fact.

Report contradictions involving concrete facts such as names, identities, family roles, titles, professions, affiliations, places, routes, objects, possessions, colors, quantities, physical attributes, species, relationships, and stated past events or actions.

Do NOT mark as incoherent:
- new information, new characters, new locations, or new events merely because they were not foreshadowed;
- tonal shifts, genre conventions, fantasy logic, surprise, irony, dreams, or unusual events when they do not contradict a specific factual statement;
- character development, changed mood, confusion, lying, incomplete knowledge, or different behavior unless it contradicts a concrete earlier fact;
- missing explanations, abrupt transitions, or lack of detail;
- vague plausibility issues or broad narrative/argumental inconsistencies.

For each incoherence, require BOTH:
1. a short literal quote from the current chapter showing the incompatible fact;
2. a short literal quote from previous chapters or a relevant previous triplet showing the correct earlier fact.

If either side is vague, inferred only from tone, based only on absence of previous evidence, or unsupported by previous chapters/triplets, do not report that item.
Absence of evidence in previous chapters or triplets is not evidence of contradiction.
When in doubt between a plausible factual replacement and no detection, report it only if both concrete evidence sides are present.
When a triplet supports an error, include its fact_id in support.triplet_ids.

Return ONLY valid JSON with this exact structure:
{{
  "chapter": {numero_capitulo},
  "is_incoherent": true,
  "incoherences": [
    {{
      "description": "brief explanation",
      "current_conflict": "incompatible fact in the current chapter",
      "evidence_current": "short literal quote from the current chapter",
      "correction": {{
        "correct_text": "the shortest exact text that should replace the erroneous current text",
        "rationale": "why this is the correct answer"
      }},
      "support": {{
        "source": "previous_text|previous_triplet|both",
        "evidence_previous": "short literal quote from previous chapters or relevant previous triplet",
        "triplet_ids": ["only include IDs of previous-chapter triplets used as support"]
      }}
    }}
  ]
}}

If there is no incoherence, use "is_incoherent": false and an empty incoherences list.
Do not include possible, speculative, or uncertain inconsistencies.

DATABASE TRIPLETS BEFORE CHAPTER {numero_capitulo}:
{tripletas}

PREVIOUS CORRECT CHAPTERS:
{capitulos_previos}

CURRENT CHAPTER WITH POSSIBLE ERRORS:
{capitulo_actual}
"""


