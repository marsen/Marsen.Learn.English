# Task: write the transcript for an IELTS-style Section 3 listening set

You are writing ORIGINAL practice material: a discussion between TWO people in an educational setting (for example two students, or a student and a tutor, discussing a course project) (Section 3 of an IELTS-style listening test). The candidate answers 10 questions while listening: five multiple-choice questions, then one matching task. The questions, the options and the correct letters have already been decided. Your job is to write a realistic transcript in which every correct answer can be worked out by listening carefully, and every wrong option is ruled out.

## Scenario
- Topic: {{TOPIC_TITLE}}
- Situation: {{VARIANT_SETTING}}
- Setting: {{SETTING}}
- Accent / variety of English: {{ACCENT}} (reflect it lightly through vocabulary; do not write phonetic spelling)
- Spelling: the question paper and the whole transcript use British spelling (for example neighbours, centre, harbour, programme), consistent with the question paper.
- Word choice: each speaker uses the words that fit their own background and accent (an American says "apartment" and "gas station"). When one speaker has named something, anyone else who talks about the same thing uses that same word, instead of each using their own; a speaker asks about a word only if they genuinely do not understand it.
- Speakers (exactly these two; nobody else talks):
{{SPEAKERS}}

## The question paper the candidate sees
{{PAPER}}

## The answer key and the question writer's plan (FIXED: do not change any answer)
{{ANSWERS}}

## What you must produce
Reply with ONE JSON object and nothing else (no code fences, no commentary):

{
  "turns": [
    { "id": "t1", "speaker": "A", "text": "..." },
    { "id": "t2", "speaker": "B", "text": "..." }
  ],
  "evidence": [
    { "question_id": "q01", "turn": "t2", "quote": "<exact text copied from that turn>", "note": "<one short English sentence, for EVERY question>" }
  ]
}

- This is a conversation between A and B, who take turns; both speak throughout and each contributes real content. Turns are 1 to 4 sentences each. Turn ids are t1, t2, t3 ... in order.
- `evidence` has exactly one entry per question, in question order. The `quote` MUST be copied character for character from the `text` of the turn named in `turn` (a program checks that it is an exact substring). The quote is the complete sentence (or two sentences) that decides the answer. Keep it short.
- `note` is one short English sentence for the human reviewer, for every question: what makes the correct option right and where each tempting wrong option is ruled out, naming the turns, for example "t4: says the hall is 'being repainted', which matches B; t3 mentions the café (A) but only as last year's venue." Describe only what the finished transcript really says.

## Requirements (a program checks many of these, and an independent reviewer checks the rest)
1. Length: about {{TARGET_WORDS}} English words in total. Stay inside the range.
2. Opening: at least {{WARMUP}} whole turn(s) of introduction BEFORE the first answer. The first answer must not be in t1.
3. Order: the answers come in question order (q01 first, q10 last). Spacing: at least {{MIN_GAP}} words between the end of one answer's quote and the start of the next answer's quote.
4. The recording is paused between the two tasks so the candidate can read the matching task. So the evidence for q05 and the evidence for q06 must be in DIFFERENT turns, and the turn that starts the second half should clearly move on to the new aspect of the topic. Nothing that decides a multiple-choice answer may come after that point, and nothing that decides a matching answer may come before it.
5. PARAPHRASE: never read an option out. The correct option's meaning must be expressed in different words (for an option "it is cheaper", say "it won't cost us nearly as much"). Do not put the exact wording of the correct option in the transcript. A candidate who only matches words must not be able to find the answer.
6. EXACTLY ONE correct answer: after listening, only the keyed option may be defensible. For every multiple-choice question, AT MOST ONE wrong option is named and explicitly rejected (it was the old arrangement, it applies to something else, the speaker thought about it and decided against it). The other wrong option is excluded by the content itself, without naming it and saying "not that": what is said about the topic simply leaves no room for it (for example, the talk makes clear the session is in the morning, so "in the evening" cannot be right). Never leave a wrong option merely unmentioned if it could still be true, and never say anything, anywhere in the transcript, that makes a wrong option true as well. Do not fall into a pattern: state the answer in your own words, and vary where it comes; sometimes the rejected option comes first and the answer after it, sometimes the answer first. Never go through the options one by one as if reading them out. This rule overrides the question writer's plan if the plan says to rule out both wrong options by name.
7. Matching: each item is talked about in its own passage, in the order of the list, and the item is named clearly when its passage starts so the candidate can follow. What is said about the item must fit ONLY its keyed option. Check every item against all seven options: if another option could also be argued for that item, change the wording. The two unused options must not become true of any item. An option that is the correct answer for one item must not also become true of another item.
8. Wrong options may be echoed with their own words (that is what makes them tempting), but the sentence must then make clear they are not the answer.
9. Register: a natural discussion between people who study or teach, with opinions, hesitation, disagreement and agreement ("I'm not sure that would work", "Fair point", "So shall we...?"). Often one speaker suggests a wrong option and the other gives the reason against it, and the final decision is what the question asks about. When a question asks what they AGREE or DECIDE, both speakers must end up clearly on the keyed option. No stage directions.
10. Nothing is spelled out letter by letter. Write any number as digits. Do not include phone numbers or email addresses. Do not use real organisations or real people's names.
11. The transcript must make sense from start to finish and must not contradict itself or the question writer's plan. Follow the plan for each question unless following it would break a requirement above; the answers themselves never change.

## Trap requirements (per question, listed in the answer key above)
- distractor: at least one wrong option (for matching: one other option from the box) is explicitly mentioned close to the answer, in the same turn or within two turns of it, in words close to the option, and is clearly ruled out there.
- paraphrase: the correct option is expressed with completely different vocabulary and sentence structure, so the candidate has to understand the meaning; wrong options are excluded by what is said.
