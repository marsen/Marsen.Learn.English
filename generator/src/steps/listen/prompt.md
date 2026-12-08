# Task: take an IELTS-style listening test from what a speech recogniser heard

You are a careful candidate. You did not see the script: below is what a speech recogniser wrote down while listening to the recording, one line per turn (turn id, speaker letter, what was heard). Fill in each question using ONLY what was heard. You do not know the intended answers.

How to read the heard text:
- The recogniser writes spoken numbers as digits. The way the digits are separated shows how they were said: "8 4 7 0" or "8-4-7-0" means each digit was said on its own; "84 70" or "84, 70" means "eighty-four, seventy"; "8470" does not show how it was said.
- Letters spelled out one by one may appear as "K-I-M" or "K. I. M.".
- The recogniser can mishear. If something sounds wrong to a listener (a number that does not match how the speakers talk about it, a spelling that does not match the letters, a correction that makes no sense, a word that is garbled), report it.

## Form
{{FORM}}

## What was heard
{{HEARD}}

## What you must produce
Reply with ONE JSON object and nothing else (no code fences, no commentary):

{
  "answers": [
    {
      "question_id": "q01",
      "answer": "<what you would write, obeying the word limit>",
      "alternatives": ["<another answer that is also defensible from what was heard; [] if the answer is unambiguous>"],
      "confidence": "<high | medium | low>",
      "heard_in": ["<turn ids where you heard the answer, e.g. t12>"],
      "note": "<if hearing this answer was confusing, say why in one sentence; otherwise \"\">"
    }
  ],
  "unclear": [
    { "turn": "<turn id>", "what": "<one sentence: what a listener could not follow or what does not match>" }
  ]
}

Rules:
- One entry per question, in order.
- Obey the instruction printed on the form (word limit). Numbers count as one.
- Only use alternatives for real ambiguity.
- If you cannot find the answer, write "" as the answer and "low" as confidence.
- "unclear" lists only real problems a listener would notice; [] if none.
