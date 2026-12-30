"""AI 審稿擋下題組時的處理：判斷問題在答案清單還是對話，答案清單的問題補可接受答案。
讀：題目卷、逐字稿、標準答案、被擋的意見　寫：answer_fix.json
補上的答案不寫進 plan.json：plan 一改，對話和錄音都會過期。
AI 只提建議，能不能自動補由程式把關（_never、_doubts）。拿不準的不補、不重寫，等人（#421）。
AI 建議的寫法全部只因為超過字數上限不能補時，記成 over_limit，照規則不收，不重寫對話（#309）。
"""
import re
from pathlib import Path
from typing import NamedTuple

from ...core.events import logged_generate
from ...core.answer import ARTICLE_RULE, TIMES_RULE, count_words, full_key, instruction_limit, matches_answer, number_word_to_digits, read_added, read_fixes, takes_article, times_variants
from ...core.jsonio import dumps, read_json
from ...core.normalize import normalize
from ...core.prompt_kit import fill, read_step_prompt, section_of
from ...core.spelling import spellings
from ...providers.text import get_text_provider
from ..ai_review import _form

FIXABLE = "ambiguity"
ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "eleventh", "twelfth")
NEGATION = re.compile(r"\b(?:no|not|never|nor|non|neither|none|cannot|without)\b|n't\b")
LONGEST_NUMBER = 5      # nine hundred and ninety nine；不設上限的話，整段對話拆字會慢到好幾秒


class Fixed(NamedTuple):
    talk: list      # 還要重寫對話的意見
    ruled: list     # 照規則不收的意見：[{finding, forms, limit}]
    unsure: list    # 等人決定的：[{finding, forms, reason, extra}]
    added: set      # 這次補了哪一邊的答案："gate"、"extra"


def _tokens(s):
    return re.findall(r"[^\W_]+", normalize(s).replace("'", ""))


def _never(form, answer, limit):
    """照規則一定不收的原因；沒有就是 None。"""
    if not _tokens(form):
        return "不是文字"
    if answer["answer_policy"] != "exact_word":
        return "這題不是逐字比對，補寫法沒有用"
    if answer.get("wrong_value") and "".join(_units(form)) == "".join(_units(answer["wrong_value"])):
        return "是陷阱答案"
    return "超過字數上限" if count_words(form) > limit else None


def _doubts(form, answer, spoken):
    """不能自動補、要人決定的原因。"""
    return [why for why, hit in (
        ("字不在錄音裡", not _heard(form, spoken)),
        ("和已收的寫法用字或數字對不上", not _same_answer(form, answer)),
        ("只剩數字，少了單位", _units(form) == _numbers(form) and _units(answer["answer"]) != _numbers(answer["answer"])),
        ("陷阱答案也可以這樣寫", answer.get("wrong_value") and _contains(_units(answer["wrong_value"]), _units(form))),
        ("多了否定的字", NEGATION.search(normalize(form)) and not NEGATION.search(normalize(answer["answer"]))),
    ) if hit]


def _heard(form, spoken):
    return _said(_units(form), spoken) or _said(_canon(form), spoken)


def _pairs(words):
    """緊鄰的兩個字合寫成一個字；有數字的不合（1 4 不是 14）。"""
    return [spellings(a + b)[0] if (a + b).isalpha() else None for a, b in zip(words, words[1:])]


def _said(words, spoken):
    """每個字對話裡都有；分寫的兩個字，對話說的是合寫也算（voice mail、voicemail）。"""
    joined = [False, *(p in spoken for p in _pairs(words)), False]
    return all(w in spoken or joined[i] or joined[i + 1] for i, w in enumerate(words))


def _canon(s):
    """拆成字，英美拼法算同一個。"""
    return [spellings(w)[0] for w in _tokens(s)]


def _units(s):
    """拆成字，英美拼法、數字的英文和阿拉伯數字都算同一個；序數不算，third 不是 3。"""
    words, out, i = _canon(s), [], 0
    while i < len(words):
        end = next((j for j in range(min(len(words), i + LONGEST_NUMBER), i, -1) if number_word_to_digits(" ".join(words[i:j])) is not None), None)
        out.append(number_word_to_digits(" ".join(words[i:end])) if end else words[i])
        i = end or i + 1
    return out


def _numbers(s):
    """寫法裡的數字；序數另外算，third 不是 three。"""
    return [w for w in _units(s) if w in ORDINALS or re.search(r"[0-9]", w)]


def _contains(long, short):
    """long 的字包不包含 short 的字；合寫、分寫算同一個（lunchtime、lunch time）。"""
    joined = "".join(short)
    return set(short) <= set(long) or any("".join(long[i:j]) == joined for i in range(len(long)) for j in range(i + 1, len(long) + 1))


def _same_answer(form, answer):
    """像不像同一個答案多寫或少寫幾個字：和某個已收的寫法一方包含另一方，數字也和標準答案一樣（#421）。
    已收的寫法只剩數字（three）時不拿來比，不然 three weeks 也算包含它；標準答案本身就是數字才比。"""
    if _numbers(form) != _numbers(answer["answer"]):
        return False
    known = [answer["answer"], *(x for x in answer["accepted"] if _units(x) != _numbers(x))]
    return any(_contains(split(form), split(k)) or _contains(split(k), split(form)) for k in known for split in (_canon, _units))


def _spoken(script):
    """對話裡有的字，加上同一句裡緊鄰兩個字的合寫；中間有標點或換人說話的不合。"""
    text = " ".join(t["text"] for t in script["turns"])
    chunks = [c for t in script["turns"] for c in re.split(r"[^\w\s'’-]|\s-+\s", t["text"])]
    return {*_canon(text), *_units(text), *(p for c in chunks for p in _pairs(_canon(c)) if p)}


def unlisted(d, findings):
    """審稿 info 級的意見，和盲答寫出、清單沒收的寫法（一個寫法一條），整理成跟審稿意見一樣的格式（#421）。只看 exact_word 的題。"""
    d = Path(d)
    info = [f for f in findings if f.get("category") == FIXABLE and f.get("severity") == "info"]
    blind = (read_json(d / "check.json").get("answers") or []) if (d / "check.json").exists() else []
    if not info and not blind:
        return []
    paper = read_json(d / "paper.json")
    key, limit = full_key(read_json(d / "plan.json"), paper, read_added(d)), instruction_limit(paper)
    by_id = {a["question_id"]: a for a in key["answers"] if a["answer_policy"] == "exact_word"}
    out = [f for f in info if f.get("question_id") in by_id]
    for b in blind:
        a = by_id.get(b.get("question_id"))
        wrote = _strings([b.get("answer"), *(b.get("alternatives") or [])]) if a else []
        out += [{"question_id": a["question_id"], "category": FIXABLE, "severity": "info", "message": f"A test taker who had not seen the key wrote {x!r}, which the key does not accept."}
                for x in wrote if not matches_answer("exact_word", x, a) and not _never(x, a, limit)]
    return out


def _strings(xs):
    return list(dict.fromkeys(x.strip() for x in xs if isinstance(x, str) and x.strip()))


def _over_limit_only(forms, answer, spoken, limit):
    """AI 建議的寫法全部只因為超過字數上限不能補：照規則不收（#309）。"""
    return bool(forms) and all(count_words(x) > limit and not _never(x, answer, float("inf")) and _heard(x, spoken) for x in forms)


def build_prompt(problems, plan, script, paper, section=1):
    answers = "\n".join(f"- {a['question_id']}: answer={a['answer']!r}; also accepted={a['accepted']}; marking={a['answer_policy']}"
                        + (f"; {ARTICLE_RULE}" if takes_article(a) else "") + (f"; {TIMES_RULE}" if times_variants(a, paper) else "")
                        + (f"; wrong value spoken first={a['wrong_value']!r}" if a.get("wrong_value") else "") for a in plan["answers"])
    listed = "\n".join(f"{n}. {f['question_id']}: {f.get('message', '')}" for n, f in enumerate(problems, 1))
    transcript = "\n".join(f"{t['id']} {t['speaker']}: {t['text']}" for t in script["turns"])
    return fill(read_step_prompt("answer_fix", section), {"FORM": _form(paper), "TRANSCRIPT": transcript, "ANSWERS": answers, "PROBLEMS": listed})


def _fixes_of(data):
    fixes = data.get("fixes") if isinstance(data, dict) else None
    if not isinstance(fixes, list):
        return {}
    # 清單、物件不能當 key，true 也不是題號（#302 review 建議 1）
    return {int(x["problem"]): x for x in fixes if isinstance(x, dict) and (type(x.get("problem")) is int or isinstance(x.get("problem"), str) and x["problem"].isdecimal())}


def fix_answers(d, gate, flags, out, add=True, can_rewrite=True, extra=(), add_extra=True):
    """處理被擋的意見（gate）和沒收的寫法（extra，見 unlisted）。矛盾和不針對某一題的意見不用問 AI，一定是對話問題。
    extra 只有三種結果：判成別的答案（或寫法照規則一定不收、已經收了）維持原樣；過得了把關就補；其他一律等人。
    add、add_extra=False：不能再自動補，gate 能補的當對話問題，extra 能補的等人。
    沒有要補、要重寫的，或 can_rewrite=False 又有對話問題（馬上要停下）時，不寫 answer_fix.json：
    寫了剛做完的審稿會過期，人 accept 之後走不下去（#309）。"""
    d = Path(d)
    paper, script = read_json(d / "paper.json"), read_json(d / "script.json")
    fixes = read_fixes(d)                                   # 存檔只存 AI 補的；給 AI 看的清單另含對話說了前導字的（#415）
    source, added_before = read_json(d / "plan.json"), read_added(d)
    plan = full_key(source, paper, added_before, articles=False)
    by_id = {a["question_id"]: a for a in plan["answers"]}
    listed = {a["question_id"]: a for a in full_key(source, paper, added_before)["answers"]}
    problems = [*[f for f in gate if f.get("category") == FIXABLE and f.get("question_id") in by_id], *extra]
    replies = {}
    if problems:
        sk = d / "skeleton.json"
        prompt = build_prompt(problems, plan, script, paper, section_of(read_json(sk) if sk.exists() else None))
        (d / "prompts").mkdir(exist_ok=True)
        (d / "prompts" / "answer_fix.md").write_text(prompt, encoding="utf-8")
        (d / "responses" / "answer_fix.json").unlink(missing_ok=True)      # 每次都要重新判斷
        provider = get_text_provider(flags["text"], model=flags.get("model"))
        replies = _fixes_of(logged_generate(provider, "answer_fix", prompt, d, flags).get("data"))

    spoken, limit = _spoken(script), instruction_limit(paper)
    talk, ruled, unsure, findings, fillable = [], [], [], [], []

    def hold(f, forms, reason, is_extra):
        unsure.append({"finding": f, "forms": forms, "reason": reason, "extra": is_extra})

    for f, is_extra in [*((f, False) for f in gate), *((f, True) for f in extra)]:
        reply = replies.get(problems.index(f) + 1 if f in problems else None) or {}
        q, side = f.get("question_id"), reply.get("fix_in")
        a = by_id.get(q)
        forms = _strings(reply["add"]) if isinstance(reply.get("add"), list) else []
        fresh = [x for x in forms if not _never(x, a, limit) and not matches_answer(a["answer_policy"], x, listed[q])] if is_extra else forms
        good = [x for x in fresh if not _never(x, a, limit) and not _doubts(x, a, spoken)] if side == "answers" else []
        if is_extra:
            if side == "transcript" or forms and not fresh:
                continue
        elif side not in ("answers", "unsure") or good and not add:
            talk.append(f)
            out(f"    {q or '整段對話'} 問題在對話")
            findings.append({"question_id": q, "fix_in": "transcript"})
            continue
        elif _over_limit_only(forms, a, spoken, limit):
            ruled.append({"finding": f, "forms": forms, "limit": limit})
            out(f"    {q} 建議的寫法超過字數上限（{limit} 字），照規則不收：{'、'.join(forms)}")
            findings.append({"question_id": q, "fix_in": "over_limit", "forms": forms})
            continue
        if good and is_extra and not add_extra:
            hold(f, good, "已自動補過一次", is_extra)
        elif good:
            fillable.append((f, good, is_extra))
        rest = [x for x in fresh if x not in good]
        if rest or not good:
            hold(f, rest or forms, _why(reply, rest or forms, a, spoken, limit), is_extra)

    write = add and bool(fillable or talk) and (can_rewrite or not talk)
    for f, good, is_extra in fillable:                     # 確定會不會寫才印，不寫的不能說「補上」
        q, shown = f["question_id"], "、".join(good)
        if write:
            fixes[q] = [*fixes.get(q, []), *[x for x in good if x not in fixes.get(q, [])]]
            findings.append({"question_id": q, "fix_in": "answers"})
            out(f"    {q} 問題在答案清單，補上：{shown}")
        else:
            out(f"    {q} 可以補：{shown}（還有對話問題要停下，這次沒補；要補就重審）")
            if is_extra:
                hold(f, good, "還有對話問題要停下，這次沒補", is_extra)
    if fillable and not write:
        out(f"    重審：python -m src run {d} --from ai_review --force --text claude")
    unsure = [x for x in unsure if not (x["extra"] and x["forms"] and set(x["forms"]) <= set(fixes.get(x["finding"]["question_id"], [])))]
    for x in unsure:
        out(f"    {x['finding']['question_id']} 拿不準能不能收，等你確認：{unsure_text(x)}")
        findings.append({"question_id": x["finding"]["question_id"], "fix_in": "unsure", "forms": x["forms"]})
    if write:
        record = {"set_id": d.name, "added": [{"question_id": q, "accepted": v} for q, v in sorted(fixes.items())], "findings": findings}
        (d / "answer_fix.json").write_text(dumps(record) + "\n", encoding="utf-8")
    return Fixed(talk, ruled, unsure, {"extra" if x else "gate" for _, _, x in fillable} if write else set())


def _why(reply, forms, answer, spoken, limit):
    """要人決定的原因：AI 說的，加上每個寫法被程式哪一條擋下。"""
    side, said = reply.get("fix_in"), reply.get("reason")
    why = []
    if side == "unsure":
        why = [said.strip() if isinstance(said, str) and said.strip() else "AI 沒寫原因"]
    elif side != "answers":
        why = ["AI 沒有給有效的判斷"]
    for x in forms:
        never = _never(x, answer, limit)
        rules = [never] if never else _doubts(x, answer, spoken)
        why += [f"程式不補 {x}：{'、'.join(rules)}"] if rules else []
    return "；".join(why) or "AI 說能收，但沒列出寫法"


def unsure_text(x):
    """給人看的：哪個寫法、為什麼拿不準。"""
    return (f"「{'、'.join(x['forms'])}」" if x["forms"] else "") + f"（{x['reason']}）"
