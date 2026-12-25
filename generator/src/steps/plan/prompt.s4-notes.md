# Task: write the notes and the answers for an IELTS-style Section 4 listening set

You are helping build ORIGINAL practice material for an IELTS-style listening test (Section 4: one speaker giving an academic lecture, note completion). The candidate completes a set of notes with 10 blanks while listening. Your job is to write those 10 notes and choose the answer for each blank. Another writer will later write the lecture from your notes.

## Scenario
- Topic: {{TOPIC_TITLE}}
- Situation: {{VARIANT_SETTING}}
- What the candidate is told before the lecture: "{{ANNOUNCE}}"
- Speaker (there is only ONE speaker; nobody else talks):
{{SPEAKERS}}

## Printed on the notes (fixed)
Title: {{FORM_TITLE}}
Instruction: {{FORM_INSTRUCTION}}

## The 10 questions (fixed by the program: the order and the trap of each question)
{{SLOTS}}

## Already asked in this situation: do NOT ask about these facts again
Every note below has already been used in another set about the same situation, with the answers shown (if any). They also show the style and length a note should have.
{{ASKED}}

A program rejects a note that shares most of its content words with one of these, and any answer that is already listed here. But the rule is about MEANING: asking for the same piece of information in other words is also a repeat, even when the wording and the answer are new. Before you write a note, ask "would a candidate who knows one of the facts above already know what this blank is about?" If yes, choose another fact. Stay inside the situation, but look for other parts of it: other examples, causes, effects, methods, places, people, equipment, problems, exceptions, comparisons, later developments.

## What you must produce
Reply with ONE JSON object and nothing else (no code fences, no commentary):

{
  "scenario": { "setting": "<one short English sentence: where the lecture is given and who is listening>", "accent": "<en-GB | en-AU | en-US>" },
  "values": [
    {
      "question_id": "q01",
      "section": "<the heading this note stands under>",
      "note": "<one complete sentence with one blank written as ____>",
      "answer": "<the correct answer, exactly as the candidate should write it>",
      "accepted": ["<other forms that must also be marked correct; [] if none>"],
      "wrong_value": "<ONLY for distractor questions; otherwise omit this key>"
    }
  ]
}

`values` must contain exactly one entry per question, in the order q01 to q10. Do not output field_id, type, trap or answer_policy: the program adds them.

## Rules for the notes (a program checks 1 to 4)
1. Each `note` is one complete sentence of 6 to 16 words (the blank counts as one word) with exactly one blank, written as ____ (four underscores). The blank is never the first word. No curly brackets.
2. Divide the 10 notes into 3 or 4 sections. Give each section a short heading (1 to 5 words). Notes of the same section stand next to each other and use exactly the same heading text; each section has at least 2 notes. Together the sections must read like the plan of one lecture, in a sensible order.
3. No answer (singular or plural) may appear in any note, heading, the title or the instruction.
4. Use the spelling of the country named in the speaker information.
5. ONE THING ONLY must fit the blank. This is the most common reason a set is rejected, so test every note: list the nouns a lecturer would naturally say while explaining this fact (the material, the container, the place, the people, the group and its members, the general word and the specific word). If any of them also makes the note true or sensible, rewrite the note so that it pins down which one is meant. Real failures:
   - "Rising temperatures can be detected in nearby ____." (wells): "water" fits too. "bring ____ to their fields" (hives): "bees" and "insects" fit too.
   - "Its time was checked by ____." fits both the people and the method. "left their homes for several ____" fits both a place and a length of time.
   - "different kinds of ____" (songs): "music" fits too.
6. Do not use an answer whose singular and plural both fit the note (for "carrying dissolved ____", both "gas" and "gases" fit; for "recording ____ underwater", both "sound" and "sounds" fit). Make the note decide it with a word such as "a", "several", "two" or a verb form, or choose another fact.
7. The candidate must have to listen: nobody should be able to fill the blank from general knowledge or from the other notes. Prefer a specific detail (what was used, what was found, where, what went wrong) to a well-known fact.
8. Do not put next to the blank a tell-tale word that the lecturer would have to say word for word (for example "a rough ____"): the question would become catching one word instead of understanding the idea.
9. Every other word of the note is a fact the lecturer will certainly state, in other wording. Do not print a detail the lecture could leave out. Each note must be clear on its own: no "it" or "its" whose meaning is not printed in the same note or heading.

## Rules for the answers
1. The lecture is academic. Choose facts that are sensible for the subject and broadly in line with general knowledge, so that a lecturer could plausibly say them. Do not name real researchers, real universities or real companies; studies may be described without names ("a recent study", "one research team").
2. Every answer is exactly ONE word, written in lower case, with no number in it. It must obey the instruction printed on the notes. Prefer ordinary nouns that an IELTS candidate can spell (for example "temperature", "tourism", "bridges"). No proper names, no place names, no hyphenated words, no technical terms a general listener would not know how to write, no word that sounds almost the same as another word that fits the note ("villages" / "villagers").
3. The answer is compared word for word (exact_word). Use the plainest spelling. Put real alternative spellings (British/American, for example "harbours" / "harbors") in "accepted". Do not put a different word in "accepted".
4. The answer must complete its note naturally and grammatically (singular or plural as the note requires).
5. Obey the trap requirement of each question (last column of the table). For every distractor question, `wrong_value` MUST be given: another single word of the same kind that the lecturer will mention close to the answer and clearly rule out. The note must be false or meaningless with the wrong value in it.
6. The 10 answers must all be different words, and no answer may be a word that is likely to be said elsewhere in the lecture, for example as a central word of the topic or as a possible answer to another question.
7. Avoid the single most predictable word when another sensible one exists.
8. Avoid these names anywhere: {{BLACKLIST}}.
