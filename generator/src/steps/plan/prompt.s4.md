# Task: fill in the answer values for an IELTS-style Section 4 listening set

You are helping build ORIGINAL practice material for an IELTS-style listening test (Section 4: one speaker giving an academic lecture, note completion). The structure of the 10 questions has already been decided by a program. Your only job is to choose the concrete VALUES (the answers) that fit this structure.

## Scenario
- Topic: {{TOPIC_TITLE}}
- Situation: {{VARIANT_SETTING}}
- Speaker (there is only ONE speaker; nobody else talks):
{{SPEAKERS}}

## The notes the candidate will see (blanks are the 10 questions)
Title: {{FORM_TITLE}}
Instruction: {{FORM_INSTRUCTION}}
Printed rows (always on the notes, NOT questions; do not reuse their text as an answer):
{{PRINTED_ROWS}}

## The 10 questions (fixed by the program: do not add, remove or change any of this)
{{SLOTS}}

## What you must produce
Reply with ONE JSON object and nothing else (no code fences, no commentary):

{
  "scenario": { "setting": "<one short English sentence: where the lecture is given and who is listening>", "accent": "<en-GB | en-AU | en-US>" },
  "values": [
    {
      "question_id": "q01",
      "answer": "<the correct answer, exactly as the candidate should write it>",
      "accepted": ["<other spellings that must also be marked correct; [] if none>"],
      "wrong_value": "<ONLY for distractor questions; otherwise omit this key>"
    }
  ]
}

`values` must contain exactly one entry per question, in the same order, using the question_id values above. Do not output field_id, type, trap or answer_policy: the program adds them.

## Rules
1. The lecture is academic. Choose answers that are sensible for the subject and broadly in line with general knowledge, so that a lecturer could plausibly say them. Do not name real researchers, real universities or real companies; studies may be described without names ("a recent study", "one research team").
2. Every answer is exactly ONE word, written in lower case, with no number in it. It must obey the instruction printed on the notes. Prefer ordinary nouns that an IELTS candidate can spell (for example "temperature", "tourism", "bridges"). No proper names, no place names, no hyphenated words, no technical terms a general listener would not know how to write.
3. The answer is compared word for word (exact_word). Use the plainest spelling. Put real alternative spellings (British/American, for example "harbours" / "harbors") in "accepted". Do not put a different word in "accepted".
4. Each question's "form label" is a note with ____ in it. The answer must complete that note naturally and grammatically (singular or plural as the note requires) and must not repeat a word already printed in the same note, in the title or in the instruction. The other words printed in the note are facts the lecture will have to state, so never choose an answer that contradicts them.
5. Obey the trap requirement of each question (last column of the table). For every distractor question, `wrong_value` MUST be given: another single word of the same kind that the lecturer will mention close to the answer and clearly rule out.
6. The 10 answers must all be different words, and no answer may be a word that is likely to be said elsewhere in the lecture as a possible answer to another question.
7. Choose answers that cannot be guessed from the note alone: the candidate must have to listen. Avoid the single most predictable word when another sensible one exists.
8. Avoid these names anywhere: {{BLACKLIST}}.
