# Task: write the lecture transcript for an IELTS-style Section 4 listening set

You are writing ORIGINAL practice material: an academic lecture given by ONE speaker (Section 4 of an IELTS-style listening test). The candidate completes a set of notes while listening. The answers have already been decided. Your job is to write a realistic lecture that contains each answer once, in the order of the notes, with the required traps.

## Scenario
- Topic: {{TOPIC_TITLE}}
- Situation: {{VARIANT_SETTING}}
- Setting: {{SETTING}}
- Accent / variety of English: {{ACCENT}} (reflect it lightly through rhythm and phrasing; do not write phonetic spelling)
- Spelling: the question paper and the whole transcript use British spelling (for example neighbours, centre, harbour, programme), consistent with the question paper.
- Word choice: each speaker uses the words that fit their own background and accent (an American says "apartment" and "gas station"). When one speaker has named something, anyone else who talks about the same thing uses that same word, instead of each using their own; a speaker asks about a word only if they genuinely do not understand it.
- Speaker (the ONLY speaker):
{{SPEAKERS}}

## The notes the candidate sees
Title: {{FORM_TITLE}}
{{FORM_ROWS}}

## The answers (FIXED: do not change, add or drop any)
{{ANSWERS}}

## What you must produce
Reply with ONE JSON object and nothing else (no code fences, no commentary):

{
  "turns": [
    { "id": "t1", "speaker": "A", "text": "..." },
    { "id": "t2", "speaker": "A", "text": "..." }
  ],
  "evidence": [
    { "question_id": "q01", "turn": "t2", "quote": "<exact text copied from that turn>", "note": "<ONLY when this question's trap is not none; otherwise omit this key>" }
  ]
}

- This is a monologue. EVERY turn has "speaker": "A". A "turn" here is one short spoken paragraph of the lecture: 2 to 5 sentences each. Turn ids are t1, t2, t3 ... in order.
- `evidence` has exactly one entry per question, in question order. The `quote` MUST be copied character for character from the `text` of the turn named in `turn` (a program checks that it is an exact substring). The quote must be a complete sentence (or sentences) that contains the answer, so it can be located later. Keep the quote short.
- `note` is one short English sentence for the human reviewer, written only for questions whose trap is not `none`. It says how the trap actually plays out and names the turns, for example "t7: the lecturer first mentions fishing and rules it out; t8: gives tourism as the real source of income." Describe only what the finished transcript really says.

## Requirements (a program checks every one of these)
1. Length: about {{TARGET_WORDS}} English words in total. Fewer words is better than padding, but stay inside the range.
2. Opening: at least {{WARMUP}} whole turn(s) of introduction BEFORE the first answer (greet the audience, say what the lecture will cover). The first answer must not be in t1. The opening must sound like a university lecture: the speaker is a lecturer talking to students on a course (for example linking to an earlier session or to their coursework), not a speaker at a public evening talk for local residents.
3. Spacing: at least {{MIN_GAP}} words between the end of one answer's quote and the start of the next answer's quote, so answers never crowd together.
4. Order: the answers must be spoken in question order (q01 first, q10 last), matching the order of the notes. Follow the headings of the notes: signal each new part the way a lecturer does ("Let's turn to...", "So what did the researchers find?").
5. Each answer is spoken exactly in the form given (same word, same singular or plural). Each answer word is said in ONE place only: do not use that word anywhere else in the lecture, before or after, not even in passing, because a listener could then write it for another gap.
6. Do NOT read the notes out loud. The notes are a summary; the lecture says the same things in different, fuller wording, in a different sentence structure, so the candidate has to follow the meaning. Never reproduce a whole note sentence word for word.
7. Register: academic but spoken. Use the vocabulary of the subject, explain ideas clearly, and sound like a real lecturer talking to an audience ("Now,", "What's interesting here is...", "as I mentioned"). No dialogue, no questions answered by another person, no stage directions.
8. Nothing is spelled out letter by letter. Do not write any letter-by-letter spelling such as H-A-R-L-O-W.
9. Numbers: write any number as digits. Do not include phone numbers or email addresses. Do not name real researchers, universities or companies.
10. The answer must be the only reasonable answer for its gap. Do not mention a second word that would fit the same gap equally well, unless it is this question's distractor and is clearly ruled out. In particular: do not follow or precede an answer with examples, a list, or a more specific or more general noun that would also complete the note (for an answer "housing", do not add "such as foundations and walls for family homes"; for an answer "domes", do not also say that concrete was used for roads, harbours and baths). When you need to illustrate the point, use a verb phrase or a description, not another single noun that fits the gap. Before you finish, read each note with every other noun from the surrounding two turns in the gap: if any of them makes a sensible, grammatical note, rewrite that part of the lecture.
11. A distractor (wrong_value) must be spoken literally, as that exact word, in the same turn as the answer or within two turns of it, and clearly ruled out there (it was the old view, it applies to something else, it turned out not to matter). Do not place it earlier or later.
12. The lecture must make sense from start to finish and must not contradict itself. Every fact printed in the notes (the words around the blanks) must be true in the lecture and must be stated in it in natural wording. A printed fact must not be the answer to a question.
13. The content should be broadly in line with general knowledge of the subject. Studies may be described without names.

## Trap requirements (per question, listed with the answers above)
- distractor: the `wrong_value` is mentioned in the same turn as the answer or within two turns before or after it, but it is clearly NOT the answer (it is ruled out, or belongs to something else).
- paraphrase: the lecturer does not use the wording of the note around the gap; the idea is expressed with different words, so the candidate has to understand meaning, not match words. The answer word itself is still said exactly.
- none: the answer is stated directly, once, with no tricks.
