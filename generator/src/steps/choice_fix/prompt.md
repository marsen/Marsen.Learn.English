# Task: decide where each reviewer problem should be fixed (IELTS-style listening test, multiple choice and matching)

A reviewer blocked this test. Another writer planned the questions (the stems, the options, the matching box and the correct letters) and then a transcript was written from that plan. For each problem, decide whether it can only be fixed by changing the QUESTIONS, or whether changing what is SAID in the transcript is enough.

## Question paper the candidate sees
{{FORM}}

## Transcript (what the candidate hears)
{{TRANSCRIPT}}

## Answer key (intended letter and the text of that option)
{{ANSWERS}}

## Problems
{{PROBLEMS}}

## How to decide
- "questions": the problem is in the question paper or the key itself, so no transcript, however it is rewritten, would fix it. For example: two options mean nearly the same thing; an option can be chosen from general knowledge or from the stem alone; an unused matching option is so close to what must be said about an item that the talk cannot rule it out naturally; the keyed letter is wrong for what the question asks; the wording of the question paper itself is wrong or inconsistent (spelling, names, facts printed on the paper).
- "transcript": the questions, options and letters can stay exactly as they are and the problem goes away if the speaker says something different. For example: a wrong option is not clearly ruled out; the evidence for the right option is missing, unclear or in the wrong place; the talk contradicts itself; the talk contradicts the question paper and the talk is the part that is wrong.
- If you are unsure, choose "transcript".

## What you must produce
Reply with ONE JSON object and nothing else (no code fences, no commentary):

{
  "fixes": [
    { "problem": <problem number>, "fix_in": "<questions | transcript>", "reason": "<one sentence in English>" }
  ]
}

Give one entry for every problem.
