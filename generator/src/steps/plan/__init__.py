"""步驟：plan（AI）— 填值
讀：skeleton.json　寫：plan.json
AI 只填「值」（答案、可接受寫法、wrong_value）；骨架已經抽好值的題（#406）要照用。
Section 4 連筆記表的句子也是 AI 寫的（#405，prompt.s4-notes.md，存在 plan.form）。
欄位、陷阱、比對規則、題號一律由骨架決定，這裡把兩邊合起來。給 AI 的 prompt 樣板在同資料夾的 prompt.md。
"""
from ...core.answer import answer_words, drop_over_limit, instruction_limit, number_word_to_digits, parse_date
from ...core.choice import CHOICE_INSTRUCTION, CHOICE_KEYS, MATCHING_EXTRA, is_choice, matching_instruction
from ...core.locale import locale_of
from ...core.notes import ai_notes, notes_form, notes_problems
from ...core.prompt_kit import fill, label_of, printed_text, prompt_key, read_step_prompt, section_of, speakers_text
from ...core.spelling import spelling_problems
from ...core.values import changed_values, spaced_prefix
from ...errors import AssembleError
from ..base import Step
from ..draw import NAME_TYPES


# 每種陷阱在「填值」階段的要求
PLAN_TRAP = {
    "spelling": "SPELLING: a name that will be spelled out letter by letter. Choose a plausible, uncommon-but-real-sounding word of 5 to 10 letters, with a letter pattern that is easy to mishear (double letters, silent letters). Not a famous name.",
    "similar_numbers": "SIMILAR NUMBERS: the answer must contain a confusable chunk: a teen next to its 'ty' twin, i.e. 13 vs 30, 14 vs 40 ... 19 vs 90 (for example 15, or 3417 which contains 17/70). Pick a value that contains such a chunk.",
    "self_correction": "SELF-CORRECTION: also give `wrong_value`, the first (wrong) value the speaker will say before correcting to the answer. Same type and format as the answer, but different.",
    "distractor": "DISTRACTOR: also give `wrong_value`, another plausible value of the same kind that will be mentioned near the answer but is NOT the answer.",
    "paraphrase": "PARAPHRASE: nothing extra to give here; in the talk this will be said in different words from the form label.",
    "none": "PLAIN: a clear, plausible value; no extra requirement.",
}
# 姓名、地名題沒有陷阱時：錄音一樣會拼出來，但要選好拼的字（難拼的字留給 spelling 陷阱）
PLAN_NAME_NONE = ("PLAIN NAME: it will still be spelled out letter by letter in the talk, so choose an ordinary, easy-to-spell, real-sounding word "
                  "(no double letters or silent letters needed). Not a famous name.")


def trap_requirement(s):
    if s.get("value"):                                       # 程式抽好的值（#406）：陷阱要的條件抽值時就滿足了
        wrong = f'; wrong_value must be exactly "{s["wrong_value"]}"' if s.get("wrong_value") else ""
        date = " Do not add a day of the week to this date." if s["type"] == "date" else ""
        return f'FIXED VALUE: the program has already chosen this. answer must be exactly "{s["value"]}"{wrong}.{date}'
    text = PLAN_NAME_NONE if s["type"] in NAME_TYPES and s["trap"] == "none" else PLAN_TRAP[s["trap"]]
    return f"{text} The answer must be a whole number from 1 to {s['max_value']}." if s.get("max_value") else text


# 單選、配對題每種陷阱在「出題」階段的要求
CHOICE_PLAN_TRAP = {
    "distractor": "DISTRACTOR: ONE wrong option (the tempting one) will be explicitly mentioned close to the answer, in words close to the option, and clearly ruled out; any other wrong option is excluded by what is said, without being named. Design a wrong option that can be mentioned this way.",
    "paraphrase": "PARAPHRASE: the correct option will be expressed with completely different vocabulary, so write a correct option that has a natural paraphrase; wrong options are excluded by what is said.",
}


def build_choice_plan_prompt(topic, skeleton, profile):
    variant = next(v for v in topic["variants"] if v["id"] == skeleton["variant"])
    slots = "\n".join(["| question_id | type | trap requirement |", "|---|---|---|",
                       *[f"| {s['question_id']} | {'multiple choice' if s['type'] == 'choice' else 'matching item'} | {CHOICE_PLAN_TRAP[s['trap']]} |" for s in skeleton["slots"]]])
    return fill(read_step_prompt("plan", section_of(skeleton)), {
        "TOPIC_TITLE": f"{topic['title']} ({topic['id']}): {topic['about']}",
        "VARIANT_SETTING": variant["setting"],
        "SPEAKERS": speakers_text(topic, skeleton.get("cast"), locale_of(skeleton)),
        "PAPER_TITLE": topic["paper_title"],
        "SLOTS": slots,
        "BLACKLIST": ", ".join(profile["fiction"]["name_blacklist"]),
    })


def _texts(options):
    return options if isinstance(options, dict) else {}


def choice_plan_problems(skeleton, values):
    """單選、配對的 plan 回覆裡程式抓得到的問題（英文，會附在重寫的 prompt 後面）。"""
    out = []
    choice = {c.get("question_id"): c for c in values.get("choice") or [] if isinstance(c, dict)}
    matching = values.get("matching") if isinstance(values.get("matching"), dict) else {}
    items = {i.get("question_id"): i for i in matching.get("items") or [] if isinstance(i, dict)}
    box = _texts(matching.get("options"))
    want_items = [s["question_id"] for s in skeleton["slots"] if s["type"] == "matching"]
    for s in skeleton["slots"]:
        q = s["question_id"]
        if s["type"] == "choice":
            c = choice.get(q)
            if not c:
                out.append(f"{q}: missing from `choice`.")
                continue
            opts = _texts(c.get("options"))
            if not str(c.get("stem") or "").strip() or list(opts) != CHOICE_KEYS or not all(str(opts[k]).strip() for k in opts):
                out.append(f"{q}: needs a `stem` and exactly three non-empty options with the keys A, B, C in that order.")
            elif len({str(v).strip().lower() for v in opts.values()}) != len(opts):
                out.append(f"{q}: two options have the same text.")
            if str(c.get("answer") or "").strip().upper() not in opts:
                out.append(f"{q}: `answer` must be the letter of one of its options.")
        else:
            i = items.get(q)
            if not i or not str(i.get("text") or "").strip():
                out.append(f"{q}: missing from `matching.items`, or has no `text`.")
            elif str(i.get("answer") or "").strip().upper() not in box:
                out.append(f"{q}: `answer` must be the letter of one of the options in the box.")
    if want_items:
        keys = list(box)
        if not str(matching.get("question") or "").strip():
            out.append("matching: `question` is missing.")
        if len(keys) < len(want_items) + MATCHING_EXTRA or any(not (len(k) == 1 and "A" <= k <= "Z") for k in keys) or keys != sorted(keys):
            out.append(f"matching: the box needs at least {len(want_items) + MATCHING_EXTRA} options with single capital letters as keys, in alphabetical order.")
        if len({str(v).strip().lower() for v in box.values()}) != len(box):
            out.append("matching: two options in the box have the same text.")
        used = [str(items[q].get("answer") or "").strip().upper() for q in want_items if q in items]
        for k in sorted({k for k in used if k and used.count(k) > 1}):
            out.append(f"matching: option {k} is the answer to more than one item; each option may be used at most once.")
    country = (skeleton.get("locale") or {}).get("country")
    if country:                                            # 題目卷是這一步寫的：拼法對不上，重寫稿子修不到，要在這裡擋（V23 的同一張表）
        texts = [*[(c.get("question_id"), " ".join([str(c.get("stem") or ""), *map(str, _texts(c.get("options")).values())])) for c in choice.values()],
                 ("matching", " ".join([str(matching.get("question") or ""), *map(str, box.values()), *[str(i.get("text") or "") for i in items.values()]]))]
        for where, word, fix in spelling_problems(texts, country):
            out.append(f"{where}: \"{word}\" is not {'British' if country == 'GB' else 'American'} spelling; this set uses {'British' if country == 'GB' else 'American'} spelling"
                       + (f" (write \"{fix}\")." if fix else " (use another word)."))
    extra = [q for q in [*choice, *items] if q not in {s["question_id"] for s in skeleton["slots"]}]
    if extra:
        out.append(f"These question ids are not in the list: {', '.join(map(str, extra))}.")
    return out


def assemble_choice_plan(skeleton, values, set_id):
    """單選、配對：AI 出題目、選項、正確字母；題號、題型、陷阱、比對規則由骨架決定。
    plan.json 多兩項：blocks（題目卷的區塊，paper 那一步直接取用）、design（每題選項怎麼安排，只給寫稿的人看）。"""
    problems = choice_plan_problems(skeleton, values)
    if problems:
        raise AssembleError("plan 回覆有問題：" + " ".join(problems))
    choice = {c["question_id"]: c for c in values["choice"]}
    matching = values["matching"]
    items = {i["question_id"]: i for i in matching["items"]}
    answers, blocks, design = [], [], {}
    for s in skeleton["slots"]:
        q = s["question_id"]
        src = choice[q] if s["type"] == "choice" else items[q]
        answers.append({"question_id": q, "field_id": s["field_id"], "answer": src["answer"].strip().upper(), "accepted": [],
                        "type": s["type"], "trap": s["trap"], "answer_policy": s["answer_policy"]})
        design[q] = str(src.get("plan") or "").strip()
        if not blocks or blocks[-1]["type"] != s["type"]:
            if s["type"] == "choice":
                blocks.append({"type": "choice", "instruction": CHOICE_INSTRUCTION, "questions": []})
            else:
                n = sum(1 for x in skeleton["slots"] if x["type"] == "matching")
                blocks.append({"type": "matching", "instruction": matching_instruction(matching["question"], n, list(matching["options"])),
                               "options": [{"key": k, "text": str(v).strip()} for k, v in matching["options"].items()], "items": []})
        if s["type"] == "choice":
            blocks[-1]["questions"].append({"question_id": q, "stem": src["stem"].strip(),
                                            "options": [{"key": k, "text": str(v).strip()} for k, v in src["options"].items()]})
        else:
            blocks[-1]["items"].append({"question_id": q, "text": src["text"].strip()})
    plan = {"set_id": set_id, "topic": skeleton["topic"], "variant": skeleton["variant"], "recipe": skeleton["recipe"], "seed": skeleton["seed"],
            "scenario": values["scenario"] if values.get("scenario") is not None else {}, "answers": answers, "blocks": blocks, "design": design}
    if skeleton.get("cast"):
        plan["cast"] = skeleton["cast"]
    if skeleton.get("locale"):
        plan["locale"] = skeleton["locale"]                 # 國家和 Host（#284）：寫稿和驗證拼法用，不打包
    return plan


def _asked_line(x):
    return f"- {x['note']}" + (f"   (answer: {' / '.join(x['answers'])})" if x["answers"] else "")


def build_notes_plan_prompt(topic, skeleton, profile):
    """筆記表由 AI 寫（#405）：給情境、每題的陷阱，和這個情境已經問過的句子（骨架凍結的 notes.asked）。"""
    variant = next(v for v in topic["variants"] if v["id"] == skeleton["variant"])
    return fill(read_step_prompt("plan", prompt_key(skeleton)), {
        "TOPIC_TITLE": f"{topic['title']} ({topic['id']}): {topic['about']}",
        "VARIANT_SETTING": variant["setting"],
        "ANNOUNCE": variant.get("announce") or f"You will hear a lecture about {topic['about']}.",
        "SPEAKERS": speakers_text(topic, skeleton.get("cast"), locale_of(skeleton)),
        "FORM_TITLE": skeleton["notes"]["title"],
        "FORM_INSTRUCTION": skeleton["notes"]["instruction"],
        "SLOTS": "\n".join(["| question_id | trap requirement |", "|---|---|", *[f"| {s['question_id']} | {trap_requirement(s)} |" for s in skeleton["slots"]]]),
        "ASKED": "\n".join(_asked_line(x) for x in skeleton["notes"]["asked"]) or "(none)",
        "BLACKLIST": ", ".join(profile["fiction"]["name_blacklist"]),
    })


def build_plan_prompt(topic, skeleton, profile):
    if is_choice(skeleton["slots"]):
        return build_choice_plan_prompt(topic, skeleton, profile)
    if ai_notes(skeleton):
        return build_notes_plan_prompt(topic, skeleton, profile)
    variant = next(v for v in topic["variants"] if v["id"] == skeleton["variant"])
    slots = "\n".join([
        "| question_id | form label | type | answer_policy | max words | trap requirement |",
        "|---|---|---|---|---|---|",
        *[f"| {s['question_id']} | {label_of(topic, s['field_id'])}{' (group: ' + s['group'] + ')' if s.get('group') else ''} | {s['type']} | {s['answer_policy']} | {s['max_words']} | {trap_requirement(s)} |"
          for s in skeleton["slots"]],
    ])
    return fill(read_step_prompt("plan", section_of(skeleton)), {
        "TOPIC_TITLE": f"{topic['title']} ({topic['id']})",
        "VARIANT_SETTING": variant["setting"],
        "SPEAKERS": speakers_text(topic, skeleton.get("cast"), locale_of(skeleton)),
        "FORM_TITLE": topic["form"]["title"],
        "FORM_INSTRUCTION": topic["form"]["instruction"],
        "PRINTED_ROWS": printed_text(topic),
        "SLOTS": slots,
        "PHONE_PREFIX": spaced_prefix(profile),
        "EMAIL_DOMAIN": profile["fiction"]["email_domain"],
        "BLACKLIST": ", ".join(profile["fiction"]["name_blacklist"]),
    })


NEEDS_WRONG_VALUE = {"self_correction", "distractor"}


def missing_wrong_values(skeleton, values):
    """self_correction、distractor 題沒填 wrong_value 的題號。"""
    given = {v.get("question_id"): v for v in values.get("values") or []}
    return [s["question_id"] for s in skeleton["slots"]
            if s["trap"] in NEEDS_WRONG_VALUE and not (given.get(s["question_id"]) or {}).get("wrong_value")]


def early_dates(skeleton, values):
    """日期答案的日小於等於 12 的題號。這種日期寫成 5/6 有兩種讀法。"""
    given = {v.get("question_id"): v for v in values.get("values") or []}
    dates = [(s["question_id"], parse_date((given.get(s["question_id"]) or {}).get("answer") or "")) for s in skeleton["slots"] if s["answer_policy"] == "date_equivalence"]
    return [q for q, d in dates if d and d["day"] <= 12]


def too_big(skeleton, values):
    """答案超過欄位上限的題：例如整點時間只能是 1 到 12。"""
    given = {v.get("question_id"): v for v in values.get("values") or []}
    out = []
    for s in skeleton["slots"]:
        n = number_word_to_digits((given.get(s["question_id"]) or {}).get("answer") or "")
        if s.get("max_value") and n is not None and not 1 <= int(n) <= s["max_value"]:
            out.append((s["question_id"], s["max_value"]))
    return out


def not_as_drawn(skeleton, values):
    """沒照用程式抽好的值的題：[(題號, 鍵, 該有的值)]（#406）。"""
    given = {v.get("question_id"): v for v in values.get("values") or []}
    return [(s["question_id"], k, want) for s in skeleton["slots"] if s["question_id"] in given for k, want in changed_values(s, given[s["question_id"]])]


def limit_of(load):
    """這套題說明的字數上限：題組的內容快照（主題說明）優先，沒有快照的舊題組看題目卷，都沒有就是沒有上限。
    不能只看題目卷：plan 跑的時候題目卷可能還沒產生。"""
    for name, pick in (("content.json", lambda c: (c.get("topic") or {}).get("form") or {}), ("paper.json", lambda p: p)):
        try:
            return instruction_limit(pick(load(name)))
        except FileNotFoundError:
            continue
    return float("inf")


def long_answers(skeleton, values, limit):
    """標準答案本身就超過說明字數上限的題：[(題號, 答案)]。這種題剔除可接受答案也救不回來，要重寫 plan（#309）。"""
    slots = {s["question_id"]: s for s in skeleton["slots"]}
    return [(v["question_id"], v["answer"]) for v in values.get("values") or []
            if v.get("question_id") in slots and isinstance(v.get("answer"), str)
            and answer_words(v["answer"], slots[v["question_id"]]["answer_policy"]) > limit]


def written_notes_problems(skeleton, values):
    """AI 寫的筆記表的問題（#405，規則見 core/notes.py），含和這個情境問過的重複；筆記表不是 AI 寫的就沒有。"""
    if not ai_notes(skeleton):
        return []
    n = skeleton["notes"]
    return notes_problems([v for v in values.get("values") or [] if isinstance(v, dict)], [s["question_id"] for s in skeleton["slots"]],
                          [n["title"], n["instruction"]], (skeleton.get("locale") or {}).get("country"), n["asked"])


def _words_text(n):
    return f"{n} word" + ("" if n == 1 else "s")


def plan_problems(skeleton, values, limit=float("inf")):
    """回覆裡程式能抓出來、要 AI 重寫的問題（英文，會附在重寫的 prompt 後面）。limit：說明的字數上限（見 limit_of）。"""
    if is_choice(skeleton["slots"]):
        return choice_plan_problems(skeleton, values)
    return [*[f"{q}: this question's trap needs `wrong_value`. Put the wrong value in the `wrong_value` key." for q in missing_wrong_values(skeleton, values)],
            *[f"{q}: the day of a date answer must be 13 or later, so that a date such as 23/5 can only be read one way." for q in early_dates(skeleton, values)],
            *[f"{q}: the answer must be a whole number from 1 to {top}." for q, top in too_big(skeleton, values)],
            *[f'{q}: the program has already chosen this value; `{k}` must be exactly "{want}".' for q, k, want in not_as_drawn(skeleton, values)],
            *[f"{q}: the answer \"{x}\" has {_words_text(answer_words(x, _policy_of(skeleton, q)))}, but the form allows at most {_words_text(limit)} "
              "(a/an/the and prepositions count; a number does not). Choose an answer within the limit." for q, x in long_answers(skeleton, values, limit)],
            *written_notes_problems(skeleton, values)]


def _policy_of(skeleton, qid):
    return next(s["answer_policy"] for s in skeleton["slots"] if s["question_id"] == qid)


def assemble_plan(skeleton, values, set_id, limit=float("inf")):
    if is_choice(skeleton["slots"]):
        return assemble_choice_plan(skeleton, values, set_id)
    given = {}
    for v in values.get("values") or []:
        if v["question_id"] in given:
            raise AssembleError(f"values 裡 {v['question_id']} 重複")
        given[v["question_id"]] = v
    known = {s["question_id"] for s in skeleton["slots"]}
    for qid in given:
        if qid not in known:
            raise AssembleError(f"values 有骨架沒有的題號：{qid}")
    answers = []
    for s in skeleton["slots"]:
        v = given.get(s["question_id"])
        if not v:
            raise AssembleError(f"values 缺少 {s['question_id']}")
        if not isinstance(v.get("answer"), str) or not v["answer"].strip():
            raise AssembleError(f"{s['question_id']} 沒有 answer")
        a = {"question_id": s["question_id"], "field_id": s["field_id"], "answer": v["answer"].strip(),
             "accepted": v["accepted"] if v.get("accepted") is not None else [],
             "type": s["type"], "trap": s["trap"], "answer_policy": s["answer_policy"]}
        if v.get("wrong_value"):
            a["wrong_value"] = v["wrong_value"]
        answers.append(a)
    missing = missing_wrong_values(skeleton, values)
    if missing:
        raise AssembleError(f"{'、'.join(missing)} 的陷阱需要 wrong_value，回覆沒填")
    early = early_dates(skeleton, values)
    if early:
        raise AssembleError(f"{'、'.join(early)} 的日期答案，日要大於 12")
    big = too_big(skeleton, values)
    if big:
        raise AssembleError("、".join(f"{q} 的答案要在 1 到 {top} 之間" for q, top in big))
    changed = not_as_drawn(skeleton, values)
    if changed:
        raise AssembleError("、".join(f"{q} 的 {k} 要照用程式抽好的「{want}」" for q, k, want in changed))
    long = long_answers(skeleton, values, limit)
    if long:
        raise AssembleError("、".join(f"{q} 的答案「{x}」超過說明的字數上限 {limit} 字" for q, x in long))
    problems = written_notes_problems(skeleton, values)
    if problems:
        raise AssembleError("筆記表有問題：" + " ".join(problems))
    # 可接受答案超字數（#309）：標準答案在上限內，剔除那個寫法還有合格的答案，直接剔除並記在 plan.json 的 dropped_accepted
    key, dropped, _ = drop_over_limit({"answers": answers}, limit)
    answers = key["answers"]
    plan = {"set_id": set_id, "topic": skeleton["topic"], "variant": skeleton["variant"], "recipe": skeleton["recipe"], "seed": skeleton["seed"],
            "scenario": values["scenario"] if values.get("scenario") is not None else {}, "answers": answers}
    if skeleton.get("cast"):
        plan["cast"] = skeleton["cast"]
    if skeleton.get("locale"):
        plan["locale"] = skeleton["locale"]                 # 國家和 Host（#284）：寫稿和驗證拼法用，不打包
    if ai_notes(skeleton):                                  # 筆記表（#405）：paper、script 用 with_notes 套回主題；打包時不放進答案
        plan["form"] = notes_form([{"field_id": s["field_id"], "section": given[s["question_id"]]["section"].strip(),
                                    "note": given[s["question_id"]]["note"].strip()} for s in skeleton["slots"]])
    if dropped:
        plan["dropped_accepted"] = dropped
    return plan


STEP = Step(
    name="plan", kind="ai", needs=["skeleton.json"], produces="plan.json", stage="plan", chain="plan", response="plan", retries=True,
    prompt=lambda load, topic, profile: build_plan_prompt(topic, load("skeleton.json"), profile),
    assemble=lambda load, input, set_id: assemble_plan(load("skeleton.json"), input, set_id, limit_of(load)),
)
