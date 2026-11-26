"""AI 審稿擋下題組時的處理：判斷問題在答案清單還是對話，答案清單的問題補可接受答案。
讀：題目卷、逐字稿、標準答案、被擋的意見　寫：answer_fix.json
補上的答案不寫進 plan.json：plan 一改，對話和錄音都會過期。
AI 只提建議，能不能補由 _allowed 決定。有疑慮一律當對話問題。
"""
import re
import time
from pathlib import Path

from ...core.events import log_event, usage_event
from ...core.answer import ARTICLE_RULE, count_words, full_key, instruction_limit, read_fixes, takes_article
from ...core.jsonio import dumps, read_json
from ...core.normalize import normalize
from ...errors import ProviderError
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


def build_prompt(problems, plan, script, paper, section=1):
    answers = "\n".join(f"- {a['question_id']}: answer={a['answer']!r}; also accepted={a['accepted']}; marking={a['answer_policy']}"
                        + (f"; {ARTICLE_RULE}" if takes_article(a) else "")
                        + (f"; wrong value spoken first={a['wrong_value']!r}" if a.get("wrong_value") else "") for a in plan["answers"])
    listed = "\n".join(f"{n}. {f['question_id']}: {f.get('message', '')}" for n, f in enumerate(problems, 1))
    transcript = "\n".join(f"{t['id']} {t['speaker']}: {t['text']}" for t in script["turns"])
    return fill(read_step_prompt("answer_fix", section), {"FORM": _form(paper), "TRANSCRIPT": transcript, "ANSWERS": answers, "PROBLEMS": listed})


def _fixes_of(data):
    fixes = data.get("fixes") if isinstance(data, dict) else None
    return {x.get("problem"): x for x in fixes if isinstance(x, dict)} if isinstance(fixes, list) else {}


def _generate_logged(provider, prompt, d, flags):
    """問 AI，並像 generate 一樣在 events.jsonl 記一行（含用量）：這一步不經過 runner，不記就漏算這次呼叫。"""
    t0 = time.time()
    who = {"kind": "answer_fix", "mode": flags.get("text") if isinstance(flags.get("text"), str) else "manual", "model": flags.get("model") if isinstance(flags.get("model"), str) else None}
    try:
        r = provider["generate"]("answer_fix", prompt, d)
    except ProviderError as e:
        log_event(d, "generate", 1, time.time() - t0, **who, **(usage_event("answer_fix", d, e.event) if e.event else {}))
        raise
    log_event(d, "generate", 0 if r.get("status") == "done" else 3, time.time() - t0, **who, **usage_event("answer_fix", d, r.get("event")))
    return r


def fix_answers(d, gate, flags, out):
    """處理被擋的意見，回傳還要重寫對話的意見。矛盾和不針對某一題的意見不用問 AI，一定是對話問題。"""
    d = Path(d)
    paper, script = read_json(d / "paper.json"), read_json(d / "script.json")
    fixes = read_fixes(d)
    plan = full_key(read_json(d / "plan.json"), paper, fixes, articles=False)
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
        replies = _fixes_of(_generate_logged(provider, prompt, d, flags).get("data"))

    spoken = set(_tokens(" ".join(t["text"] for t in script["turns"])))
    limit = instruction_limit(paper)
    talk, findings = [], []
    for f in gate:
        n = problems.index(f) + 1 if f in problems else None
        reply = replies.get(n) or {}
        q = f.get("question_id")
        add = reply.get("add") if reply.get("fix_in") == "answers" and isinstance(reply.get("add"), list) else []
        good = [x.strip() for x in add if q in by_id and _allowed(x, by_id[q], spoken, limit)]
        if good:
            fixes[q] = [*fixes.get(q, []), *[x for x in good if x not in fixes.get(q, [])]]
            out(f"    {q} 問題在答案清單，補上：{'、'.join(good)}")
        else:
            talk.append(f)
            out(f"    {q or '整段對話'} 問題在對話")
        findings.append({"question_id": q, "fix_in": "answers" if good else "transcript"})
    record = {"set_id": d.name, "added": [{"question_id": q, "accepted": v} for q, v in sorted(fixes.items())], "findings": findings}
    (d / "answer_fix.json").write_text(dumps(record) + "\n", encoding="utf-8")
    return talk
