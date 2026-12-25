"""AI 每套自己寫的筆記表（Section 4，#405）：認得出這種題組、把筆記套回主題、列出這個情境問過的句子、檢查規則。

一套題是不是這種，只看骨架有沒有 notes（{title, instruction, asked}，抽題時寫）；沒有的（舊題組、Section 1–3）全部走原路。
筆記存在 plan.json 的 form（rows、section_styles，格式和主題檔的 form 一樣）。
"""
import re
from pathlib import Path

from .choice import is_choice
from .jsonio import read_json
from .spelling import PAIRS, spelling_problems
from .template import show_template

BLANK = "____"
WORDS = (6, 16)            # 一句筆記幾個字（空格算一個字）
SECTIONS = (3, 4)          # 分幾段
MIN_IN_SECTION = 2         # 每段至少幾句
OVERLAP = 0.6              # 和問過的句子：共同實詞 ÷ 較短句的實詞，到這個比例而且至少 OVERLAP_MIN 個就算重複
OVERLAP_MIN = 2

_US = {gb: us for gb, us in PAIRS if us}
_IRREGULAR = {"children": "child", "people": "person", "men": "man", "women": "woman", "teeth": "tooth", "feet": "foot", "mice": "mouse"}
_STOP = set("a an the and or but nor so if as than then that this these those there here it its they their them he his him she her we our us you your i my "
            "who whom whose which what when where why how is are was were be been being am do does did done has have had having can could may might must "
            "shall should will would not no of in on at to from by for with into onto over under about around between among through during before after "
            "up down out off each every some any all most more much many very also only just such other another one".split())


def ai_notes(skeleton):
    """這套的筆記表是不是 AI 寫的（骨架有 notes）。"""
    return bool((skeleton or {}).get("notes"))


def paper_from_plan(skeleton):
    """題目卷是不是從 plan 組出來的：單選、配對（題目和選項），或 AI 寫的筆記表。plan 變了題目卷就要重組。"""
    return is_choice((skeleton or {}).get("slots")) or ai_notes(skeleton)


def notes_form(entries):
    """筆記 [{field_id, section, note}] → form 的 rows 和 section_styles（格式和主題檔一樣，後面的步驟不用分新舊）。"""
    return {"rows": [{"label": e["section"], "field_id": e["field_id"], "section": e["section"], "template": e["note"].replace(BLANK, "{}")} for e in entries],
            "section_styles": {e["section"]: "list" for e in entries if e["section"]}}


def with_notes(topic, plan):
    """plan 有自己的筆記表就回傳換過 form 的主題；沒有（舊題組、單選配對）就原樣回傳。"""
    form = (plan or {}).get("form")
    return {**topic, "form": {**topic["form"], **form}} if form else topic


# ---------------------------------------------------------------- 讀一套題的筆記

def _tidy(text):
    """片段接回一句：標點前面不留空白。"""
    return re.sub(r"\s+([.,;:?!])", r"\1", " ".join(text.split()))


def notes_of(plan, paper):
    """一套填空題的筆記：[{question_id, section, note, answer}]，空格寫 ____。有 plan.form 用它，沒有（舊題組）看題目卷；還沒有 plan 的 answer 是 None。"""
    answers = {a["question_id"]: a["answer"] for a in (plan or {}).get("answers", [])}
    if (plan or {}).get("form"):
        by_field = {a["field_id"]: a["question_id"] for a in plan["answers"]}
        return [{"question_id": by_field.get(r["field_id"]), "section": r["section"], "note": r["template"].replace("{}", BLANK),
                 "answer": answers.get(by_field.get(r["field_id"]))} for r in plan["form"]["rows"]]
    out = []
    for r in (paper or {}).get("rows", []):
        qid = next((p["blank"] for p in r["parts"] if p.get("blank")), None)
        if qid:
            out.append({"question_id": qid, "section": r.get("section", ""), "note": _tidy(" ".join(p.get("text") or BLANK for p in r["parts"])),
                        "answer": answers.get(qid)})
    return out


def _load(d, name):
    f = Path(d) / name
    return read_json(f) if f.exists() else None


def notes_in(d):
    """題組資料夾 → notes_of 的結果。"""
    return notes_of(_load(d, "plan.json"), _load(d, "paper.json"))


def same_variant_sets(sets_dir, topic_id, variant, skip=None):
    """sets_dir 底下同主題、同情境的題組資料夾（只讀）；skip 是不要算進來的那一套。"""
    out = []
    for f in sorted(Path(sets_dir).glob("*/skeleton.json")):
        sk = read_json(f)
        if (sk.get("topic"), sk.get("variant")) == (topic_id, variant) and (skip is None or f.parent.resolve() != Path(skip).resolve()):
            out.append(f.parent)
    return out


def asked_notes(topic, variant, sets_dir=None, skip=None):
    """這個情境問過的：主題檔寫的句子，加上同一個資料夾裡同情境各套的句子和答案。同一句合併成一筆 {note, answers}。"""
    pool = {f["field_id"]: f for f in topic.get("fields_pool", [])}
    found = {}

    def add(note, answer=None):
        item = found.setdefault(note.lower(), {"note": note, "answers": []})
        if answer and answer not in item["answers"]:
            item["answers"].append(answer)

    for r in topic["form"].get("rows", []):
        only = (pool.get(r.get("field_id")) or {}).get("only_variants")
        if r.get("template") and (not only or variant in only):
            add(_tidy(show_template(r)))
    for d in same_variant_sets(sets_dir, topic["id"], variant, skip) if sets_dir else []:
        for n in notes_in(d):
            if n["note"] != BLANK:                         # 只抽了籤、還沒寫筆記的空列
                add(n["note"], n["answer"])
    return list(found.values())


# ---------------------------------------------------------------- 比對

def _bases(word):
    """一個字可能的原形：小寫、美式拼法、去掉複數字尾。只用來比兩個字是不是同一個，不求是真的單字。"""
    w = str(word).lower()
    w = _US.get(w, w)
    out = {w, _IRREGULAR.get(w, w)}
    if len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        out.add(w[:-1])
        if w.endswith("es"):
            out.add(w[:-2])
        if w.endswith("ies"):
            out.add(w[:-3] + "y")
        if w.endswith("ves"):
            out |= {w[:-3] + "f", w[:-3] + "fe"}
    return out


def same_word(a, b):
    """同一個字：忽略大小寫、單複數、英美拼法。"""
    return bool(_bases(a) & _bases(b))


def _tokens(text):
    return re.findall(r"[a-z]+", re.sub(r"['’]s\b", "", str(text).lower()))


def content_words(note):
    """一句筆記的實詞（去掉虛詞和空格，同一個字只留一次）。"""
    out = []
    for w in _tokens(note):
        if w not in _STOP and not any(same_word(w, x) for x in out):
            out.append(w)
    return out


def overlap(a, b):
    """兩句筆記的實詞重疊：(共同幾個, 佔較短那句的比例)。"""
    x, y = content_words(a), content_words(b)
    common = sum(1 for w in x if any(same_word(w, v) for v in y))
    return common, common / min(len(x), len(y)) if x and y else 0.0


def is_repeat(a, b):
    n, ratio = overlap(a, b)
    return n >= OVERLAP_MIN and ratio >= OVERLAP


# ---------------------------------------------------------------- 規則

def notes_problems(notes, question_ids, titles, country=None, asked=()):
    """筆記表程式查得出來的問題（英文，會附在重寫的 prompt 後面）。plan 收回覆時查；驗證 V27 再查一次，但不給 asked（不查重複）。
    notes：[{question_id, section, note, answer}]，照回覆的順序；titles：題目卷上另外印的字（標題、說明）。"""
    out = []
    ids = [n.get("question_id") for n in notes]
    if ids != list(question_ids):
        out.append(f"The notes must have exactly one entry for each of {', '.join(question_ids)}, in that order.")
    rows = [{"q": n.get("question_id"), "note": str(n.get("note") or "").strip(), "section": str(n.get("section") or "").strip(),
             "answer": str(n.get("answer") or "").strip()} for n in notes]
    for r in rows:
        q, note = r["q"], r["note"]
        if len(re.findall(r"_+", note)) != 1 or BLANK not in note or "_____" in note:
            out.append(f"{q}: `note` must contain exactly one blank, written as {BLANK}.")
        elif note.startswith(BLANK):
            out.append(f"{q}: the blank must not be the first word of the note.")
        if "{" in note or "}" in note:
            out.append(f"{q}: `note` must not contain curly brackets.")
        n = len(note.split())
        if not WORDS[0] <= n <= WORDS[1]:
            out.append(f"{q}: the note has {n} words; it must have {WORDS[0]} to {WORDS[1]} (the blank counts as one).")
        if not r["section"]:
            out.append(f"{q}: `section` (the heading above the note) is missing.")
        if not re.fullmatch(r"[a-z]+", r["answer"]):
            out.append(f"{q}: the answer \"{r['answer']}\" must be exactly one lower-case English word, with no number and no hyphen.")
    out += _section_problems(rows)
    out += _answer_problems(rows, titles)
    if country:
        name = "British" if country == "GB" else "American"
        for where, word, fix in spelling_problems([(r["q"], " ".join([r["section"], r["note"], r["answer"]])) for r in rows], country):
            out.append(f"{where}: \"{word}\" is not {name} spelling" + (f" (write \"{fix}\")." if fix else " (use another word)."))
    return out + _repeat_problems(rows, asked)


def _section_problems(rows):
    out, runs = [], []
    for r in rows:
        if runs and runs[-1][0] == r["section"]:
            runs[-1][1] += 1
        else:
            runs.append([r["section"], 1])
    names = [name for name, _ in runs]
    if len(set(names)) != len(names):
        out.append("Notes with the same section heading must be next to each other.")
    if not SECTIONS[0] <= len(set(names)) <= SECTIONS[1]:
        out.append(f"The notes must be divided into {SECTIONS[0]} or {SECTIONS[1]} sections; there are {len(set(names))}.")
    return out + [f"Section \"{name}\" has only {n} note; each section needs at least {MIN_IN_SECTION}." for name, n in runs if n < MIN_IN_SECTION]


def _answer_problems(rows, titles):
    out = []
    printed = [*[(f"the note of {r['q']}", r["note"]) for r in rows], *[(f"the heading \"{s}\"", s) for s in dict.fromkeys(r["section"] for r in rows)],
               *[(f"the printed text \"{t}\"", t) for t in titles]]
    for i, r in enumerate(rows):
        if not r["answer"]:
            continue
        for other in rows[:i]:
            if other["answer"] and same_word(r["answer"], other["answer"]):
                out.append(f"{r['q']}: the answer \"{r['answer']}\" is the same word as the answer of {other['q']}; all answers must be different.")
        where = [name for name, text in printed if any(same_word(r["answer"], w) for w in _tokens(text))]
        if where:
            out.append(f"{r['q']}: the answer \"{r['answer']}\" (or its singular/plural) is already printed in {' and '.join(where)}.")
    return out


def _repeat_problems(rows, asked):
    out = []
    for r in rows:
        for x in asked:
            if r["answer"] and any(same_word(r["answer"], a) for a in x["answers"]):
                out.append(f"{r['q']}: the answer \"{r['answer']}\" was already used in \"{x['note']}\". Ask about a different fact with a different answer.")
                break
        for x in asked:
            if is_repeat(r["note"], x["note"]):
                out.append(f"{r['q']}: this note repeats one that was already asked: \"{x['note']}\". Ask about a different fact.")
                break
    return out
