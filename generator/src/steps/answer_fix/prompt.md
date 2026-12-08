# Task: decide where each reviewer problem should be fixed (IELTS-style listening test, form completion)

A reviewer blocked this test. For each problem, decide whether it is fixed by accepting more written forms of the SAME answer, or only by changing the conversation.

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
- "answers": the candidate's form means the same thing as the intended answer, only written differently, for example more or fewer of the words the speaker said. List those forms in "add".
- "transcript": anything else. A different thing that also fits the gap is a second answer, so the conversation must change. If you are unsure, choose "transcript".
- Only add forms made of words spoken in the transcript. Never add a wrong value, or a form that gives the trap answer.

## What you must produce
Reply with ONE JSON object and nothing else (no code fences, no commentary):

{
  "fixes": [
    { "problem": <problem number>, "fix_in": "<answers | transcript>", "add": ["<written form>"] }
  ]
}

Give one entry for every problem. Use "add": [] for "transcript".
