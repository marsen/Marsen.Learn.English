"""AI 審稿擋下題組時的處理：判斷問題在答案清單還是對話，答案清單的問題補可接受答案。
讀：題目卷、逐字稿、標準答案、被擋的意見　寫：answer_fix.json
補上的答案不寫進 plan.json：plan 一改，對話和錄音都會過期。
AI 只提建議，能不能補由 _allowed 決定。有疑慮一律當對話問題。
例外（#309）：AI 建議的寫法全部只因為超過字數上限不能補（其他條件都符合），照規則本來就不算對，
不是對話的問題：記成 over_limit（照規則不收），不送去重寫對話。
"""
import re
from pathlib import Path

from ...core.events import logged_generate
from ...core.answer import ARTICLE_RULE, count_words, full_key, instruction_limit, read_added, read_fixes, takes_article
from ...core.jsonio import dumps, read_json
from ...core.normalize import normalize
from ...core.prompt_kit import fill, read_step_prompt, section_of
from ...providers.text import get_text_provider
from ..ai_review import _form

FIXABLE = "ambiguity"


def _tokens(s):
    return re.findall(r"[^\W_]+", normalize(s).replace("'", ""))


def _allowed(form, answer, spoken, limit):
    """AI 建議的寫法能不能補：要是文字題，字都在對話裡，沒超過字數，也不是陷阱答案。"""
    if not isinstance(form, str) or not _tokens(form) or answer["answer_policy"] != "exact_word":
        return False
    if answer.get("wrong_value") and _tokens(form) == _tokens(answer["wrong_value"]):
        return False
    return count_words(form) <= limit and set(_tokens(form)) <= spoken


def _over_limit_only(forms, answer, spoken, limit):
    """AI 建議的寫法全部只因為超過字數上限不能補（不看字數的話都能補）：照規則不收（#309）。"""
    return bool(forms) and all(isinstance(x, str) and count_words(x) > limit and _allowed(x, answer, spoken, float("inf")) for x in forms)


def build_prompt(problems, plan, script, paper, section=1):
    answers = "\n".join(f"- {a['question_id']}: answer={a['answer']!r}; also accepted={a['accepted']}; marking={a['answer_policy']}"
                        + (f"; {ARTICLE_RULE}" if takes_article(a) else "")
                        + (f"; wrong value spoken first={a['wrong_value']!r}" if a.get("wrong_value") else "") for a in plan["answers"])
    listed = "\n".join(f"{n}. {f['question_id']}: {f.get('message', '')}" for n, f in enumerate(problems, 1))
    transcript = "\n".join(f"{t['id']} {t['speaker']}: {t['text']}" for t in script["turns"])
    return fill(read_step_prompt("answer_fix", section), {"FORM": _form(paper), "TRANSCRIPT": transcript, "ANSWERS": answers, "PROBLEMS": listed})


def _fixes_of(data):
    fixes = data.get("fixes") if isinstance(data, dict) else None
    if not isinstance(fixes, list):
        return {}
    # 題號只收整數：清單、物件不能當 key，字串、true 也不算；其他的當 AI 沒回這一條（#302 review 建議 1）
    return {x["problem"]: x for x in fixes if isinstance(x, dict) and type(x.get("problem")) is int}


def fix_answers(d, gate, flags, out, add=True, can_rewrite=True):
    """處理被擋的意見，回傳 (還要重寫對話的意見, 照規則不收的意見)。矛盾和不針對某一題的意見不用問 AI，一定是對話問題。
    照規則不收（#309）：AI 建議的寫法全部只因為超字數不能補，回傳 [{finding, forms, limit}]，由呼叫的人記錄、放行。
    add=False（最後一次審稿）：只判斷照規則不收，不補答案、不寫 answer_fix.json，能補的也當對話問題。
    這一輪的意見全部照規則不收時也不寫 answer_fix.json：答案沒變，審稿不必過期。
    can_rewrite=False（對話已經重寫過）：這一輪還有對話問題就是馬上要停下，一樣不寫，能補的也不補；
    不然剛做完的審稿會過期，人 accept 之後走不下去（#309）。"""
    d = Path(d)
    paper, script = read_json(d / "paper.json"), read_json(d / "script.json")
    fixes = read_fixes(d)                                   # 存檔只存 AI 補的；給 AI 看的清單另含對話說了前導字的（#415）
    plan = full_key(read_json(d / "plan.json"), paper, read_added(d), articles=False)
    by_id = {a["question_id"]: a for a in plan["answers"]}
    problems = [f for f in gate if f.get("category") == FIXABLE and f.get("question_id") in by_id]
    replies = {}
    if problems:
        sk = d / "skeleton.json"
        prompt = build_prompt(problems, plan, script, paper, section_of(read_json(sk) if sk.exists() else None))
        (d / "prompts").mkdir(exist_ok=True)
        (d / "prompts" / "answer_fix.md").write_text(prompt, encoding="utf-8")
        (d / "responses" / "answer_fix.json").unlink(missing_ok=True)      # 每次都要重新判斷
        provider = get_text_provider(flags["text"], model=flags.get("model"))
        replies = _fixes_of(logged_generate(provider, "answer_fix", prompt, d, flags).get("data"))

    spoken = set(_tokens(" ".join(t["text"] for t in script["turns"])))
    limit = instruction_limit(paper)
    talk, ruled, findings, fillable = [], [], [], []
    for f in gate:
        n = problems.index(f) + 1 if f in problems else None
        reply = replies.get(n) or {}
        q = f.get("question_id")
        add_ = reply.get("add") if reply.get("fix_in") == "answers" and isinstance(reply.get("add"), list) else []
        forms = [x.strip() if isinstance(x, str) else x for x in add_]
        good = [x for x in forms if q in by_id and _allowed(x, by_id[q], spoken, limit)] if add else []
        if good:
            fixes[q] = [*fixes.get(q, []), *[x for x in good if x not in fixes.get(q, [])]]
            fillable.append((q, "、".join(good)))
            findings.append({"question_id": q, "fix_in": "answers"})
        elif q in by_id and _over_limit_only(forms, by_id[q], spoken, limit):
            ruled.append({"finding": f, "forms": forms, "limit": limit})
            out(f"    {q} 建議的寫法超過字數上限（{limit} 字），照規則不收：{'、'.join(forms)}")
            findings.append({"question_id": q, "fix_in": "over_limit", "forms": forms})
        else:
            talk.append(f)
            out(f"    {q or '整段對話'} 問題在對話")
            findings.append({"question_id": q, "fix_in": "transcript"})
    write = add and len(ruled) < len(gate) and (can_rewrite or not talk)
    for q, forms in fillable:                              # 確定會不會寫才印，不寫的不能說「補上」
        out(f"    {q} 問題在答案清單，補上：{forms}" if write else f"    {q} 可以補：{forms}（還有對話問題要停下，這次沒補；要補就重審）")
    if fillable and not write:
        out(f"    重審：python -m src run {d} --from ai_review --force --text claude")
    if write:
        record = {"set_id": d.name, "added": [{"question_id": q, "accepted": v} for q, v in sorted(fixes.items())], "findings": findings}
        (d / "answer_fix.json").write_text(dumps(record) + "\n", encoding="utf-8")
    return talk, ruled
