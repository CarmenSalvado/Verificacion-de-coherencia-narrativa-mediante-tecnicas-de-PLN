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
"evidence": "short literal quote from the chapter",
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
* The `relation` field is NOT a category.
* Use concise normalized English relation names, such as:
  has_profession, has_trait, has_physical_description, lives_in, located_in,
  owns, possesses, knows_secret, has_condition, is_related_to, travels_to,
  transforms_into, dies, gives_object_to, promises_to, is_described_as.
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
"evidence": "short literal quote from the chapter",

}}
]
}}

Rules:

* Return ONLY valid JSON.
* Do not add explanations.
* Do not invent new triples.
* Preserve the original content as much as possible.
* If a triple cannot be repaired safely, omit it.

Malformed response:
{response}
""".strip()