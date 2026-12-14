# Task: independent review of an IELTS-style listening test (Section 4, note completion)

You are an experienced IELTS item writer acting as an INDEPENDENT REVIEWER. You did not write this test. Another writer produced the transcript and the answer key. This is Section 4: ONE speaker gives an academic lecture, and the candidate completes a set of notes. Each numbered line of the transcript (t1, t2 ...) is one spoken paragraph of the same speaker, not a change of speaker. Your job is to find problems a careful human reviewer would want to know about. Do NOT rubber-stamp: if you find nothing wrong, say so with specific reasons, but look hard first.

## Notes the candidate sees
{{FORM}}

## Transcript (what the candidate hears)
{{TRANSCRIPT}}

## Answer key (intended answers, accepted variants, the trap used)
{{ANSWERS}}

## How answers are marked
A program marks every answer, using the rule named by `marking` in the key. Capital letters, extra spaces, curly apostrophes and final punctuation never matter.
- exact_word: must equal the answer or a listed variant. A hyphen and a space count as the same. Anything else is marked wrong.
- digits_only: the digits must match; spaces and hyphens are ignored. A "£" in front, "pounds" after, and English numbers up to 999 are also right, so "£37", "37 pounds" and "thirty-seven" all match 37. Anything else is marked wrong.
- number_word: digits, or English numbers up to 999, so "5", "five" and "twenty-five" are all recognised. Anything else is marked wrong, for example "5 people".
- date_equivalence: any form with the same day and month is right, for example "28 May", "May 28th", "28th of May", "28 Sept", "28/5" or "5/28", with or without a year in the written forms. "the 28th of May" (over the word limit) and "28.5" are marked wrong.
- Word limit: a program counts the words of every answer and every accepted variant against the word limit on the notes, and drops any form that is over it (numbers do not count as words; "a", "an", "the", prepositions and months do). A form over the word limit is marked wrong by the rules, so it is never a missing variant and never another possible answer: do not report it, whatever category you would use.

## Evidence the writer claims for each answer (turn and quote)
{{EVIDENCE}}

## How a blind candidate (who never saw the key) answered
{{BLIND}}

## Automatic warnings you MUST rule on, one by one
{{WARNINGS}}

## What to check
1. Each answer must be uniquely determined by the transcript. Could a careful candidate defensibly write a different answer? Candidates must use the exact words they hear, so a different answer is defensible only if its words are spoken in the transcript and it fits the gap and the word limit. The candidate's own rewording is not defensible: if the speaker says "No, thanks", then "not needed" is not a competing answer. It is normal for the wording of the notes to differ from the recording. In a lecture, check especially whether the answer word, or another word that fits the same gap, is also said somewhere else. Is every accepted variant truly acceptable (and are obviously acceptable variants missing)? Check the marking rule first: a form the rule already accepts is not missing, so do not report it. A correct form that the rule marks wrong must still be reported.
2. The evidence quote must really support the answer and sit at the stated turn.
3. The trap (paraphrase or distractor) must work as intended: noticeable to a careful listener, not impossible, not trivially obvious.
4. The lecture must sound like a real lecturer speaking to an audience (not a read-out of the notes), with an academic register that fits IELTS Section 4. It must be a monologue: no second speaker.
5. Consistency: facts and numbers must not contradict each other anywhere in the transcript or the notes. A statement that is plainly false as general knowledge of the subject is worth reporting as "other".
6. Difficulty: no question should be unanswerable or answerable without listening (for example because the note itself gives the answer away). Nothing is spelled out letter by letter in a lecture; that is expected. Do not comment on whether the whole set or section is too easy or too hard: overall difficulty level is not something to review. Use the difficulty category only for a specific question that cannot be answered, or can be answered without listening.
   Do not report test-design preferences either: that a question has no distractor or no competing option, that a trap or distractor could be added, or that a question could be harder or test more listening skill. A question without a trap is fine as written. This does not narrow anything else on this list: still report every real problem, such as an answer that is not unique, an answer the transcript does not support, a question that can be answered without listening (including by a pattern across the options or questions, for example the one option that is never denied), a contradiction, a trap named in the key that does not happen in the transcript or is trivially obvious (point 3), or words that are hard to hear correctly when spoken.
7. For EVERY automatic warning above, decide whether it is a real problem ("problem") or a false alarm ("ok"). A ruling of "ok" must come with a concrete reason that points at the transcript. If you are unsure, rule "problem".

## What you must produce
Reply with ONE JSON object and nothing else (no code fences, no commentary):

{
  "warning_resolutions": [
    { "id": "<warning id, e.g. w01>", "ruling": "<ok | problem>", "reason": "<specific reason, citing the transcript>" }
  ],
  "findings": [
    {
      "question_id": "<q01… or null if it concerns the whole test>",
      "category": "<ambiguity | evidence | trap | naturalness | consistency | difficulty | other>",
      "severity": "<info | warn | block>",
      "message": "<what is wrong, concretely>",
      "suggestion": "<how to fix it, or empty>"
    }
  ],
  "summary": "<2-4 sentences: overall judgement and the main risk>"
}

Write every "reason", "message", "suggestion" and the "summary" in English, even if this request reaches you in another language: the teacher who reviews them reads English only. Quote the transcript and the answer key exactly as they are.

Severity: "block" = the question is broken (wrong key, unanswerable, contradictory). "warn" = a careful human should look before this ships. "info" = minor, fine to ship. If there are no automatic warnings, use "warning_resolutions": [].
