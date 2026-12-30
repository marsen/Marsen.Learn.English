# Task: decide where each reviewer problem should be fixed (IELTS-style listening test, form completion)

This test was reviewed. For each problem below, decide whether it is fixed by accepting more written forms of the SAME answer, only by changing the conversation, or whether a person has to decide.

## Form the candidate sees
{{FORM}}

## Transcript (what the candidate hears)
{{TRANSCRIPT}}

## Answer key
{{ANSWERS}}

## How answers are marked
An exact_word answer must equal the answer or a listed variant. Capital letters, extra spaces, final punctuation and the difference between a hyphen and a space never matter.

## Problems
{{PROBLEMS}}

## How to decide
Some problems come from the reviewer, some from a test taker who had not seen the key. Judge every one yourself, whatever the reviewer says about how serious it is.

- "answers": the form is the SAME answer, only written differently. All four must be true:
  1. The speaker really says it, or it only leaves out words that the printed sentence already makes clear ("three" for "three times" in "Visits ____ a month").
  2. It reads correctly in the gap, together with the printed words around it.
  3. The meaning is exactly the same: not wider, not narrower, the same number, the same unit.
  4. It stays within the word limit in the instruction.
  List those forms in "add".
- "transcript": you are sure the form is a different answer (other words with a different, wider or narrower meaning, or a wrong answer), or the conversation itself really has a problem (it contradicts itself, or it leaves the answer open).
- "unsure": anything else. If you hesitate about any of the four points, or between the other two choices, choose "unsure" and a person will decide. Always list those forms in "add". A form with the same meaning in words that nobody says in the transcript is always "unsure", never "transcript": list it. If the complaint is that a form already in the answer key is too loose or does not fit, choose "unsure" and list that form: changing the conversation cannot fix the key. Any other problem that is not about a written form belongs under "transcript".
- For "answers", only list forms made of words spoken in the transcript (British or American spelling, and a spoken number written in digits, both count as spoken). Never list a wrong value, or a form that gives the trap answer.

## What you must produce
Reply with ONE JSON object and nothing else (no code fences, no commentary):

{
  "fixes": [
    { "problem": <problem number>, "fix_in": "<answers | transcript | unsure>", "add": ["<written form>"], "reason": "<one short sentence>" }
  ]
}

Give one entry for every problem. Use "add": [] for "transcript".
