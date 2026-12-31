"""AI 審稿擋下題組時的處理：判斷問題在答案清單還是對話，答案清單的問題補可接受答案。
讀：題目卷、逐字稿、標準答案、被擋的意見　寫：answer_fix.json
補上的答案不寫進 plan.json：plan 一改，對話和錄音都會過期。
AI 只判意思；錄音有沒有說過、能不能自動補由程式判（_rule）。錄音沒說過的不收、不停，只列報告；有說但拿不準的等人（#421）。
"""
import re
from pathlib import Path
from typing import NamedTuple

from ...core.blocked import same
from ...core.events import logged_generate
from ...core.answer import ARTICLE_RULE, TIMES_RULE, count_words, find_spelled, full_key, instruction_limit, matches_answer, number_word_to_digits, read_added, read_fixes, takes_article, times_variants
from ...core.jsonio import dumps, read_json
from ...core.normalize import normalize
from ...core.prompt_kit import fill, read_step_prompt, section_of
from ...core.spelling import same_word, spellings
from ...providers.text import get_text_provider
from ..ai_review import _form

FIXABLE = "ambiguity"
ORDINALS = ("first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth", "tenth", "eleventh", "twelfth")
SENTENCE_END = re.compile(r"[.!?…]+[\"”'’)]*(?:\s|\Z)")
PAUSE = re.compile(r"[^\w\s'’-]|\s-+\s")
NEGATION = re.compile(r"\b(?:no|not|never|nor|non|neither|none|cannot|without)\b|n't\b")
UNSAID = "錄音沒說過"
LONGEST_NUMBER = 5      # nine hundred and ninety nine；不設上限的話，整段對話拆字會慢到好幾秒


class Fixed(NamedTuple):
    talk: list      # 還要重寫對話的意見
    declined: list  # 照規則不收的寫法，見 _declined
    unsure: list    # 等人決定的：[{finding, forms, reason, extra}]
    added: set      # 這次補了哪一邊的答案："gate"、"extra"


def _tokens(s):
    return re.findall(r"[^\W_]+", normalize(s).replace("'", ""))


def _rule(form, answer, script, limit):
    """程式怎麼看一個寫法：(結果, 原因)。answer 的 accepted 是完整清單。
    ok 可以自動補｜declined 照規則不收，只列報告｜known 已經收了｜never 補了沒用或是陷阱答案｜doubt 要人決定。"""
    if not _tokens(form):
        return "never", "不是文字"
    if answer["answer_policy"] != "exact_word":
        return "never", "這題不是逐字比對，補寫法沒有用"
    if answer.get("wrong_value") and "".join(_units(form, _strict)) == "".join(_units(answer["wrong_value"], _strict)):
        return "never", "是陷阱答案"
    heard = _heard(form, answer, script)
    refuse = "declined" if heard or takes_article(answer) else "doubt"
    if count_words(form) > limit:
        return refuse, f"超過字數上限（{limit} 字）"
    if matches_answer("exact_word", form, answer):
        return "known", "已經在答案清單裡"
    if not takes_article(answer) and (other := _other_name(form, answer, script)):
        return other
    if not heard:
        return refuse, UNSAID
    doubts = _doubts(form, answer)
    return ("doubt", "、".join(doubts)) if doubts else ("ok", "")


def _other_name(form, answer, script):
    """人名、地名換了拼法：沒寫對的字，錄音都逐字母拼過就不收，不然等人。只是多寫、少寫、分開寫的不算，回傳 None。"""
    words, known = _tokens(form), [_tokens(x) for x in (answer["answer"], *answer["accepted"])]
    new, missing = set(words) - {w for k in known for w in k}, set(known[0]) - set(words)
    if not new or not missing or "".join(words) in ["".join(k) for k in known]:
        return None
    text = " ".join(t["text"] for t in script["turns"])
    if new <= set(_tokens(text)):                          # 對話裡的另一個名字，不是拼錯
        return "doubt", "是錄音說的另一個名字"
    if missing <= {x["letters"] for x in find_spelled(text)}:
        return "declined", "錄音有拼出來，拼法不同"
    return "doubt", "錄音沒有逐字母拼出來，可能是另一種拼法"


def _doubts(form, answer):
    """錄音有說，但不能自動補、要人決定的原因。"""
    return [why for why, hit in (
        ("和已收的寫法用字或數字對不上", not _same_answer(form, answer)),
        ("只剩數字，少了單位", _only_number(form) and not _only_number(answer["answer"])),
        ("陷阱答案也可以這樣寫", answer.get("wrong_value") and _contains(_units(answer["wrong_value"]), _units(form))),
        ("多了否定的字", NEGATION.search(normalize(form)) and not NEGATION.search(normalize(answer["answer"]))),
    ) if hit]


def _heard(form, answer, script):
    """錄音有沒有說過這個寫法（#421）：字都在同一輪裡，而且是已收的寫法多寫或少寫幾個字；或整個寫法在同一句連著說出來。
    只看字在不在整段對話裡不行：one、time 各在別句出現，不算說過 one time。"""
    same, spelled = _same_answer(form, answer), not _only_number(form)
    return any(same and _said(form, t["text"]) or spelled and _in_a_row(form, t["text"]) for t in script["turns"])


def _in_a_row(form, text):
    """整個寫法在同一句裡連著說；合寫、分寫的中間不能有標點。"""
    return any(any(words[i:i + len(want)] == want for words in map(split, SENTENCE_END.split(text)) for i in range(len(words)))
               or any(_joined_in(words, want) for words in map(split, PAUSE.split(text)))
               for split, want in ((_canon, _canon(form)), (_units, _units(form))))


def _pairs(words):
    """緊鄰的兩個字合寫成一個字；有數字的不合（1 4 不是 14）。"""
    return [same_word(a + b) if (a + b).isalpha() else None for a, b in zip(words, words[1:])]


def _said(form, text):
    """每個字這一輪裡都有；合寫、分寫都算（voice mail、voicemail），中間有標點的不合。"""
    spoken = {*_canon(text), *_units(text), *(p for c in PAUSE.split(text) for p in _pairs(_canon(c)) if p)}

    def all_in(words):
        joined = [False, *(p in spoken for p in _pairs(words)), False]
        return all(w in spoken or joined[i] or joined[i + 1] for i, w in enumerate(words))
    return all_in(_units(form)) or all_in(_canon(form))


def _strict(word):
    return spellings(word)[0]


def _canon(s):
    """拆成字，英美拼法算同一個。"""
    return [same_word(w) for w in _tokens(s)]


def _units(s, fold=same_word):
    """拆成字，英美拼法、數字的英文和阿拉伯數字都算同一個；序數不算，third 不是 3。"""
    words, out, i = _tokens(s), [], 0
    while i < len(words):
        end = next((j for j in range(min(len(words), i + LONGEST_NUMBER), i, -1) if number_word_to_digits(" ".join(words[i:j])) is not None), None)
        out.append(number_word_to_digits(" ".join(words[i:end])) if end else fold(words[i]))
        i = end or i + 1
    return out


def _numbers(s):
    """寫法裡的數字；序數另外算，third 不是 three。"""
    return [w for w in _units(s) if w in ORDINALS or re.search(r"[0-9]", w)]


def _only_number(s):
    return _units(s) == _numbers(s)


def _contains(long, short):
    """long 的字包不包含 short 的字；合寫、分寫算同一個（lunchtime、lunch time）。"""
    return set(short) <= set(long) or _joined_in(long, short)


def _joined_in(long, short):
    joined = "".join(short)
    return any("".join(long[i:j]) == joined for i in range(len(long)) for j in range(i + 1, len(long) + 1))


def _same_answer(form, answer):
    """像不像同一個答案多寫或少寫幾個字：和某個已收的寫法一方包含另一方，數字也和標準答案一樣（#421）。
    已收的寫法只剩數字（three）時不拿來比，不然 three weeks 也算包含它；標準答案本身就是數字才比。"""
    if _numbers(form) != _numbers(answer["answer"]):
        return False
    known = [answer["answer"], *(x for x in answer["accepted"] if not _only_number(x))]
    return any(_contains(split(form), split(k)) or _contains(split(k), split(form)) for k in known for split in (_canon, _units))


def unlisted(d, findings):
    """審稿 info 級的意見，和盲答寫出、清單沒收的寫法（一個寫法一條），整理成跟審稿意見一樣的格式（#421）。只看 exact_word 的題。
    回傳 (要問 AI 的, 照規則不收的)：盲答的寫法不用等 AI，程式先判。"""
    d = Path(d)
    info = [f for f in findings if f.get("category") == FIXABLE and f.get("severity") == "info"]
    blind = (read_json(d / "check.json").get("answers") or []) if (d / "check.json").exists() else []
    if not info and not blind:
        return [], []
    paper, script = read_json(d / "paper.json"), read_json(d / "script.json")
    key, limit = full_key(read_json(d / "plan.json"), paper, read_added(d)), instruction_limit(paper)
    by_id = {a["question_id"]: a for a in key["answers"] if a["answer_policy"] == "exact_word"}
    ask, declined = [f for f in info if f.get("question_id") in by_id], []
    for b in blind:
        a = by_id.get(b.get("question_id"))
        for x in _strings([b.get("answer"), *(b.get("alternatives") or [])]) if a else []:
            result, why = _rule(x, a, script, limit)
            f = {"question_id": a["question_id"], "category": FIXABLE, "severity": "info", "form": x,
                 "message": f"A test taker who had not seen the key wrote {x!r}, which the key does not accept."}
            if result == "declined":
                declined += _declined(f, {x: why})
            elif result in ("ok", "doubt"):
                ask.append(f)
    return ask, declined


def _declined(f, whys, note=""):
    """照規則不收的紀錄，一個原因一筆。whys：{寫法: 原因}；note：AI 拿不準的理由。"""
    return [{"question_id": f.get("question_id"), "category": f.get("category"), "message": f.get("message"),
             "forms": [x for x in whys if whys[x] == why], "why": why, "note": note} for why in dict.fromkeys(whys.values())]


def _strings(xs):
    return list(dict.fromkeys(x.strip() for x in xs if isinstance(x, str) and x.strip()))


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
    AI 判成對話問題的，程式不能用「沒說過」推翻：gate 重寫對話，extra 維持原樣。
    add、add_extra=False：不能再自動補，gate 能補的當對話問題，extra 能補的等人。
    沒有要補、要重寫的，或 can_rewrite=False 又有對話問題（馬上要停下）時，不寫 answer_fix.json：
    寫了剛做完的審稿會過期，人 accept 之後走不下去（#309）。"""
    d = Path(d)
    paper, script = read_json(d / "paper.json"), read_json(d / "script.json")
    fixes = read_fixes(d)                                   # 存檔只存 AI 補的；給 AI 看的清單另含對話說了前導字的（#415）
    source, added_before = read_json(d / "plan.json"), read_added(d)
    by_id = {a["question_id"]: a for a in full_key(source, paper, added_before)["answers"]}
    problems = [*[f for f in gate if f.get("category") == FIXABLE and f.get("question_id") in by_id], *extra]
    replies = {}
    if problems:
        sk = d / "skeleton.json"
        prompt = build_prompt(problems, full_key(source, paper, added_before, articles=False), script, paper, section_of(read_json(sk) if sk.exists() else None))
        (d / "prompts").mkdir(exist_ok=True)
        (d / "prompts" / "answer_fix.md").write_text(prompt, encoding="utf-8")
        (d / "responses" / "answer_fix.json").unlink(missing_ok=True)      # 每次都要重新判斷
        provider = get_text_provider(flags["text"], model=flags.get("model"))
        replies = _fixes_of(logged_generate(provider, "answer_fix", prompt, d, flags).get("data"))

    limit = instruction_limit(paper)
    talk, declined, unsure, findings, fillable = [], [], [], [], []

    def hold(f, forms, reason, is_extra):
        unsure.append({"finding": f, "forms": forms, "reason": reason, "extra": is_extra})

    for f, is_extra in [*((f, False) for f in gate), *((f, True) for f in extra)]:
        reply = replies.get(problems.index(f) + 1 if f in problems else None) or {}
        q, side = f.get("question_id"), reply.get("fix_in")
        said = reply["reason"].strip() if isinstance(reply.get("reason"), str) else ""
        forms = _strings(reply["add"]) if isinstance(reply.get("add"), list) else []
        if is_extra and side == "transcript":
            declined.append({"question_id": q, "category": f.get("category"), "message": f.get("form") or f.get("message"), "forms": [],
                             "why": "AI 判成另一個答案，沒收" + (f"：{said}" if said else "")})
            continue
        if f.get("form") and normalize(f["form"]) not in map(normalize, forms):      # 問的是這個寫法，AI 沒回到它
            forms, side = [f["form"]], None
        judged = side in ("answers", "unsure")
        rules = {x: _rule(x, by_id[q], script, limit) for x in forms} if judged or is_extra else {}
        good = [x for x in forms if side == "answers" and rules[x][0] == "ok"]
        if not is_extra and (not judged or good and not add):
            talk.append(f)
            out(f"    {q or '整段對話'} 問題在對話")
            findings.append({"question_id": q, "fix_in": "transcript"})
        refused = [x for x in rules if judged and rules[x][0] == "declined"]
        if refused:
            declined += _declined(f, {x: rules[x][1] for x in refused}, said if side == "unsure" else "")
            findings.append({"question_id": q, "fix_in": "declined", "forms": refused})
        ignored = ("known", "never") if is_extra else ("known",) if side == "answers" and (refused or good) else ()
        rest = [x for x in rules if x not in refused and rules[x][0] not in ignored]
        if f in talk or forms and not rest:
            continue
        if good and is_extra and not add_extra:
            hold(f, good, "已自動補過一次", is_extra)
        elif good:
            fillable.append((f, good, is_extra))
        left = [x for x in rest if x not in good]
        if left or not good:
            why = {"answers": [], "unsure": [said or "AI 沒寫原因"]}.get(side, ["AI 沒有給有效的判斷"])
            why += [f"程式不補 {x}：{rules[x][1]}" for x in left if rules[x][1]]
            hold(f, left, "；".join(why) or "AI 說能收，但沒列出寫法", is_extra)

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
    kept = [*talk, *(x["finding"] for x in unsure), *(f for f, _, _ in fillable)]
    declined = [{**x, "whole": not any(same(x, f) for f in kept)} for x in declined]      # 還有別的寫法要處理的意見，不能整條當成不收
    if write:
        record = {"set_id": d.name, "added": [{"question_id": q, "accepted": v} for q, v in sorted(fixes.items())], "findings": findings}
        (d / "answer_fix.json").write_text(dumps(record) + "\n", encoding="utf-8")
    return Fixed(talk, declined, unsure, {"extra" if x else "gate" for _, _, x in fillable} if write else set())


def unsure_text(x):
    """給人看的：哪個寫法、為什麼拿不準。"""
    return (f"「{'、'.join(x['forms'])}」" if x["forms"] else "") + f"（{x['reason']}）"
