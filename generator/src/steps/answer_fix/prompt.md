# Task: decide where each reviewer problem should be fixed (IELTS-style listening test, form completion)

This test was reviewed. For each problem below, decide whether it is about another written form of the SAME answer, whether the conversation has to change, or whether you cannot tell.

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

Judge the meaning only. Whether the speakers really say a form, and whether it stays within the word limit, is checked by a program afterwards: never let that change your choice.

- "answers": the form means the same as the answer (the same thing, the same number, the same unit) and reads correctly in the gap, together with the printed words around it. This includes a form in words that nobody says in the transcript.
- "transcript": a careful listener could choose a DIFFERENT fact as the answer (another person, place, time, number or thing that the conversation also supports, or a name that is never spelled out and could be written another way), or the conversation itself has a problem (it contradicts itself, or it leaves the answer open). A form that only uses other words, or is a little wider or narrower, and that nobody says, is NOT "transcript".
- "unsure": anything else, or you hesitate between the two. If the complaint is that a form already in the answer key is too loose or does not fit, choose "unsure" and list that form: changing the conversation cannot fix the key.
- British and American spelling: if a form has another spelling of the same word (licence / license) and it means the same here, list both spellings, whichever one the transcript uses. If the other spelling makes a different word here (a story in a book and the storey of a building, to check and a bank cheque), it is never "answers": choose "unsure".
- For "answers" and "unsure", always list in "add" every written form the problem is about, exactly as the problem writes it. If the problem says what a test taker wrote, list that form. Never leave "add" empty, and never list a wrong value or a form that gives the trap answer.

## What you must produce
Reply with ONE JSON object and nothing else (no code fences, no commentary):

{
  "fixes": [
    { "problem": <problem number>, "fix_in": "<answers | transcript | unsure>", "add": ["<written form>"], "reason": "<one short sentence>" }
  ]
}

Give one entry for every problem. Use "add": [] for "transcript".
