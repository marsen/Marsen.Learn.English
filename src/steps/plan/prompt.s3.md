# Task: write the questions for an IELTS-style Section 3 listening set

You are helping build ORIGINAL practice material for an IELTS-style listening test (Section 3: a discussion between TWO people in an educational setting (for example two students, or a student and a tutor, discussing a course project)). The structure of the 10 questions has already been decided by a program: questions q01 to q05 are multiple choice (three options, one correct), questions q06 to q10 are one matching task (five items, a box of seven options). Your job is to write the questions, the options and the correct letters, and to plan how the recording will support them. Another writer will write the transcript afterwards from your plan.

## Scenario
- Topic: {{TOPIC_TITLE}}
- Situation: {{VARIANT_SETTING}}
- Speakers (exactly these two; nobody else talks):
{{SPEAKERS}}
- Title printed on the question paper: {{PAPER_TITLE}}

## The 10 questions (fixed by the program: do not add, remove or change any of this)
{{SLOTS}}

## What you must produce
Reply with ONE JSON object and nothing else (no code fences, no commentary):

{
  "scenario": { "setting": "<one short English sentence: where this takes place and who is listening or talking>", "accent": "<en-GB | en-AU | en-US>" },
  "choice": [
    {
      "question_id": "q01",
      "stem": "<the question, or the first half of a sentence that the options complete>",
      "options": { "A": "<option text>", "B": "<option text>", "C": "<option text>" },
      "answer": "<A | B | C>",
      "plan": "<one or two sentences for the transcript writer: what will be said that makes the correct option right (in different words from the option); which ONE wrong option (the most tempting) will be named and how it is ruled out; the other wrong option is NOT named: say what content excludes it>"
    }
  ],
  "matching": {
    "question": "<one question that covers all five items, e.g. 'What does the speaker say about each of the following activities?'>",
    "options": { "A": "<option text>", "B": "...", "C": "...", "D": "...", "E": "...", "F": "...", "G": "..." },
    "items": [
      { "question_id": "q06", "text": "<the item, a short noun phrase>", "answer": "<one letter A-G>", "plan": "<what will be said about this item that matches the correct option in different words; then, following this item's trap requirement and rule 10: for PARAPHRASE, no other option is named; for DISTRACTOR, which ONE other option is named, how it is ruled out, and which of the ways in rule 10 is used>" }
    ]
  }
}

`choice` must contain exactly the multiple-choice questions listed above and `matching.items` exactly the matching questions, in order, using the question_id values above. Do not output type or trap: the program adds them.

## Rules
1. The discussion is about study: a project, an assignment, research design, findings, what to do next. The answers are mostly opinions, reasons, decisions and agreements reached by the speakers, not bare facts. Do not name real researchers or universities. Invent all names of places, organisations and people; do not use real organisations. Avoid these names anywhere: {{BLACKLIST}}.
2. The questions follow the order of the recording: q01 is answered first, q10 last. The multiple-choice questions cover the first half of the recording and the matching task covers the second half, about a different aspect of the topic, so that the two halves do not overlap.
3. Multiple choice: every question has exactly three options A, B, C and exactly ONE is correct. The three options are the same kind of thing, similar in length and style (short: at most 10 words each), and all three are plausible before listening. No "all of the above", no jokes, no option that common sense rules out. The stem must not give the answer away, and a candidate must not be able to answer from general knowledge.
4. The correct letters must be spread out: across q01 to q05 use each of A, B and C at least once, and never the same letter three times in a row.
5. Matching: the five items are five comparable things (five activities, five rooms, five parts of a report ...), listed in the order they will be talked about. The box has exactly seven options A to G: short phrases of the same kind (at most 6 words each), each a comment, feature or decision that could apply to several of the items before listening. Each item has exactly ONE correct option, each option is used at most once, and two options stay unused. The correct letters must not be in alphabetical order down the list.
6. The options must not overlap in meaning: if one option is true of an item, no other option may also be arguably true of it once the recording has been heard. Avoid pairs such as "is popular" / "is often full".
7. The recording will express every correct option in DIFFERENT words (paraphrase), never by reading the option out. Write options that can be paraphrased naturally, and write each `plan` accordingly.
8. Wrong options must be tempting for a reason you can state. In each multiple-choice question, ONE wrong option (the most tempting one) will be named in the recording and ruled out (it used to be true, it applies to something else, the speaker considered it and decided against it); the other wrong option is NOT named and NOT denied: no sentence talks about it, even in other words (do not plan "we don't ask about X" or "it isn't Y" for it); it is excluded only because the facts given for the correct answer leave no room for it (for example, the talk makes clear the session is in the morning, so "in the evening" cannot be right). Say both in the `plan`. Never plan to go through the options one by one. Follow the trap requirement of each question (last column of the table).
9. Everything in your plan must be consistent: the same fact must not be needed as true for one question and false for another.
10. Matching: the way each answer comes out must vary, so that a candidate cannot simply wait for the sentence after a rejected option. A PARAPHRASE item names no other option from the box and denies nothing near it: the answer is simply said in other words. A DISTRACTOR item names ONE other option from the box and rules it out. When there are two or more distractor items, use at least two different ways across them, for example: the answer comes first and the other option is mentioned and dismissed afterwards; the other option is ruled out first and the answer follows; one speaker suggests the other option and the other speaker corrects them; the same speaker first leans towards the other option and then changes their mind. With only one distractor item (or none), do not name an option in a paraphrase item to make up for it. Do not lead into the answer with the same signal phrase each time (such as "the real problem is ...").
