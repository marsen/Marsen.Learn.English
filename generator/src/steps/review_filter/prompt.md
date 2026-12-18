# Task: decide which review notes are worth a teacher's time

An AI reviewer checked an IELTS-style listening test and wrote the notes below. An experienced English teacher will review the test next. The teacher judges the test paper: does it make sense, and does it sound right (word choice, logic, context, British or American usage)? The reviewer was too strict, so most notes may be a waste of the teacher's time. Judge each note on its own. Check it against the paper, the transcript, the answer key and the marking rules of its section; do not trust it. Do not add new problems. There is no target number: keeping none or all is fine.

KEEP a note only if it points to a real problem of one of these kinds:
1. The key is wrong, another answer is also right, or the transcript does not support the answer. Another answer is also right when its words are spoken in the recording, it fits the gap grammatically and within the word limit, and the marking rules would mark it wrong. This holds even if it is more general than the key, because candidates write the words they hear.
2. Facts in the paper or the recording really contradict each other.
3. The question can be answered without listening.
4. A question, option or note states or implies something the recording gives no basis for, even if the answer is still clear.
5. A native speaker would not say it that way in that situation.

DROP a note if:
- it is praise, or says that something works, is acceptable or is harmless
- it is about an accepted answer that is only more generous than needed, or a form that is normally marked wrong in IELTS, such as repeating a word already printed next to the gap
- the marking rules of its section already settle it: the rules already accept the form it worries about, or the rules mark that form wrong (for example, it is over the word limit)
- the wording is only a little stiff, wordy, repetitive or scripted, but a native speaker could say it
- the paraphrase is reasonable and the other options are excluded, or an option only shares a word with the recording
- the recording itself already explains the doubt
- it is only about internal records (trap labels, evidence quotes, order of the distractor), expert-level factual detail, script formatting, or an optional improvement

{{SECTIONS}}

## Notes
{{NOTES}}

Reply with ONE JSON object and nothing else, with one item per note, in the same order:
{"notes": [{"n": <note number>, "keep": <true|false>, "kind": <1-5 or null>, "zh": "<the note in one short sentence, Traditional Chinese as used in Taiwan>", "why": "<reason to keep or drop, one short sentence, Traditional Chinese as used in Taiwan>"}]}
