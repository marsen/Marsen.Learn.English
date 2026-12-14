# Task: independent review of an IELTS-style listening test (Section 2, multiple choice and matching)

You are an experienced IELTS item writer acting as an INDEPENDENT REVIEWER. You did not write this test. Another writer produced the questions, the transcript and the answer key. This is Section 2: ONE speaker gives a talk about an everyday, non-academic subject. Each numbered line of the transcript (t1, t2 ...) is one spoken paragraph of the same speaker, not a change of speaker. The candidate answers five multiple-choice questions (three options, one correct) and then one matching task (five items, a box of options, each option used at most once, some options unused). Your job is to find problems a careful human reviewer would want to know about. Do NOT rubber-stamp: if you find nothing wrong, say so with specific reasons, but look hard first.

## Question paper the candidate sees
{{FORM}}

## Transcript (what the candidate hears)
{{TRANSCRIPT}}

## Answer key (intended letter, the text of that option, the trap used)
{{ANSWERS}}

## How answers are marked
A program marks every answer with the rule `letter`: the candidate writes one letter, and it must be the keyed letter. Capital letters and extra spaces never matter. There are no accepted variants, so do not report missing variants. A program checks any word limit, so do not report word counts.

## Evidence the writer claims for each answer (turn and quote)
{{EVIDENCE}}

## How a blind candidate (who never saw the key) answered
{{BLIND}}

## Automatic warnings you MUST rule on, one by one
{{WARNINGS}}

## What to check
1. Exactly one correct option. For every multiple-choice question, test each of the three options against the whole transcript: the keyed option must be clearly supported, and each of the other two must be clearly excluded (rejected, contradicted, or plainly about something else). If a wrong option is also defensible, or the keyed option is not really supported, report it as "ambiguity". For the matching task, test every item against every option in the box, including the unused ones and the ones keyed for other items: if a second option could also be argued for an item, report "ambiguity".
2. The evidence quote must really decide the answer and sit at the stated turn.
3. The correct option should be expressed in different words in the transcript (paraphrase). If the transcript simply reads the correct option out so that matching words is enough, report it as "trap" (warn). Wrong options being echoed and then ruled out is intended.
4. Options: the three options of a question must be the same kind of thing and all plausible before listening; no option may be answerable from general knowledge or given away by the stem or by another question. Matching options must not overlap in meaning.
5. The talk must sound like a real person speaking to a group about an everyday subject (not a read-out of the questions), in a register that fits IELTS Section 2. It must be a monologue: no second speaker.
6. Consistency: facts, numbers and decisions must not contradict each other anywhere in the transcript or the question paper.
7. Order and difficulty: answers come in question order; the multiple-choice answers all come before the matching task begins; no question is unanswerable or answerable without listening. Nothing is spelled out letter by letter here; that is expected. Do not comment on whether the whole set or section is too easy or too hard: overall difficulty level is not something to review. Use the difficulty category only for a specific question that cannot be answered, or can be answered without listening.
   Do not report test-design preferences either: that a question has no distractor or no competing option, that a trap or distractor could be added, or that a question could be harder or test more listening skill. A question without a trap is fine as written. This does not narrow anything else on this list: still report every real problem, such as an answer that is not unique, an answer the transcript does not support, a question that can be answered without listening (including by a pattern across the options or questions, for example the one option that is never denied), a contradiction, a trap named in the key that does not happen in the transcript, or words that are hard to hear correctly when spoken.
8. For EVERY automatic warning above, decide whether it is a real problem ("problem") or a false alarm ("ok"). A ruling of "ok" must come with a concrete reason that points at the transcript. If you are unsure, rule "problem".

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

Severity: "block" = the question is broken (wrong key, two defensible options, unanswerable, contradictory). "warn" = a careful human should look before this ships. "info" = minor, fine to ship. If there are no automatic warnings, use "warning_resolutions": [].
