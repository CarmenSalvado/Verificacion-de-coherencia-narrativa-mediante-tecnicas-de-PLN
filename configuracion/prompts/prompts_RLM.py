# Prompts para extraccion factual directa con LLM.

# No contiene logica de counterfactuals.

LLM_CHUNK_PROMPT = """
Extract narratively useful factual triples from this literary chapter chunk.

Chapter number: {chapter_number}
Chapter label: {chapter_label}
Chunk: {chunk_index}/{chunk_count}

Return ONLY valid JSON with this exact structure:

{{
"triples": [
{{
"subject": "...",
"relation": "...",
"object": "...",
"type": "character|place|event|social_relation|object|other",
"evidence": "short literal quote from the chapter",
"narrative_value": 1,
"persistence": "temporary|chapter_local|stable|unknown"
}}
]
}}

Rules:

* Extract factual triples that are useful for building a narrative memory.
* Prefer facts that may help detect future inconsistencies:
  character identity, traits, conditions, professions, relationships, possessions,
  locations, key objects, secrets, repeated habits, important decisions,
  irreversible events, and plot-state changes.
* For a normal narrative chunk, aim for 5 to 15 useful triples when the text supports them.
* Do NOT extract trivial one-off actions unless they create a relevant narrative state.
  Avoid facts such as a character merely looking, smiling, nodding, walking,
  sitting, standing, asking, answering, saying something generic, opening a door,
  or making a simple gesture, unless the action:

  * changes possession, location, identity, relation, condition, or knowledge;
  * introduces or uses a key object;
  * causes a later consequence;
  * is repeated as a habit;
  * is irreversible or plot-central.
* Do NOT extract redundant low-level facts if a broader, more useful fact already captures them.
* The `type` field is ONLY a category. Use exactly one of:
  character, place, event, social_relation, object, other.
* The `relation` field is NOT a category. Never use character, place, event,
  social_relation, object, or other as a relation.
* Use concise normalized English relation names, such as:
  has_profession, has_trait, has_physical_description, lives_in, located_in,
  owns, possesses, knows_secret, has_condition, is_related_to, travels_to,
  transforms_into, dies, gives_object_to, promises_to, is_described_as.
* Use English only for `relation` and `type` values.
* Resolve pronouns when the referent is clear. If a fact appears with
  "he", "she", "him", "her", "his", or "hers", use the named character
  they refer to as subject or object.
* Canonicalize character names consistently. Treat spacing, underscores, and
  title punctuation variants as the same entity: "Mr. Hyde", "Mr Hyde",
  "Mr_Hyde", and "Mr.Hyde" must be returned as "Mr. Hyde".
* Never use pronouns such as "he", "she", "him", "her", "his", "hers",
  "they", "them", "their", "it", or "its" as `subject` or `object`.
* If a pronoun's referent is ambiguous or unnamed, omit that fact.
* Every evidence value must be copied verbatim from the chunk.
* Do not paraphrase evidence.
* Do not summarize evidence.
* Do not modernize spelling, punctuation, quotes, names, or wording in evidence.
* If you cannot copy an exact short quote from the chunk, omit that triple.
* Keep evidence short, preferably under 25 words.
* Assign `narrative_value` in this same JSON object:
  * 4: central durable fact. Identity, transformation, death, secret, family tie,
    core social relation, key possession, key location, major condition,
    irreversible event, or plot-changing revelation.
  * 3: useful stable fact. Character trait, profession, habit, condition,
    recurring relationship, important object, relevant place, or durable state.
  * 2: useful chapter-level fact. Concrete event or action worth remembering because
    it changes location, possession, knowledge, relation, condition, or plot state.
  * 1: discard. Incidental, redundant, purely local, atmospheric, or too simple to
    help detect future narrative inconsistency.
* Use value 1 for simple one-off actions, generic dialogue acts, gestures,
  redundant facts, and facts that would not help detect a future contradiction.
* Assign `persistence` in this same JSON object:
  * stable: likely to remain true across later chapters.
  * chapter_local: relevant mainly to the current chapter or scene.
  * temporary: explicitly temporary, changing, or momentary.
  * unknown: unclear duration.
* Do not invent information.
* Avoid vague facts.

Text:
{chunk}
""".strip()

LLM_REPAIR_PROMPT = """
The following response should be valid JSON but may be malformed.

Repair it into valid JSON with this exact structure:

{{
"triples": [
{{
"subject": "...",
"relation": "...",
"object": "...",
"type": "character|place|event|social_relation|object|other",
"evidence": "short literal quote from the chapter",
"narrative_value": 1,
"persistence": "temporary|chapter_local|stable|unknown"
}}
]
}}

Rules:

* Return ONLY valid JSON.
* Do not add explanations.
* Do not invent new triples.
* Preserve the original content as much as possible.
* Preserve narrative_value and persistence when they are present.
* If narrative_value is missing or invalid, set it to 1.
* If persistence is missing or invalid, set it to "unknown".
* If a triple cannot be repaired safely, omit it.

Malformed response:
{response}
""".strip()
