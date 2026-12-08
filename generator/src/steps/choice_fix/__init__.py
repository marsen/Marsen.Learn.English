"""選擇題（Section 2、3）被 AI 審稿擋下時：判斷每條意見要改選項（退回 plan 重抽）還是稿子（重寫對話）（#302）。
讀：題目卷、逐字稿、plan、被擋的意見　寫：prompts/choice_fix.md、responses/choice_fix.json（AI 的回覆）。
不寫題組的 json、不進指紋鏈：判斷的結果由 run 記在 events.jsonl（review_redo）。
AI 只提建議；拿不準、沒回、格式不對一律當稿子的問題（重寫比重抽便宜，判錯了下一輪還能重抽）。
"""
from pathlib import Path

from ...core.choice import option_text, questions_of
from ...core.events import logged_generate
from ...core.jsonio import read_json
from ...core.prompt_kit import fill, read_step_prompt
from ...providers.text import get_text_provider
from ..ai_review import _form

QUESTIONS, TRANSCRIPT = "questions", "transcript"
SIDE_LABEL = {QUESTIONS: "選項", TRANSCRIPT: "稿子"}


def problem_line(f):
    return (f"{f.get('question_id') or 'whole test'} [{f.get('category', '')}]: {f.get('message', '')}"
            + (f" Suggestion: {f['suggestion']}" if f.get("suggestion") else ""))


def build_prompt(problems, plan, script, paper):
    on_paper = {q["question_id"]: q for q in questions_of(paper)}
    answers = "\n".join(f"- {a['question_id']}: answer={a['answer']!r} ({option_text(on_paper[a['question_id']], a['answer'])!r})"
                        for a in plan["answers"] if a["question_id"] in on_paper)
    listed = "\n".join(f"{n}. {problem_line(f)}" for n, f in enumerate(problems, 1))
    transcript = "\n".join(f"{t['id']} {t['speaker']}: {t['text']}" for t in script["turns"])
    return fill(read_step_prompt("choice_fix"), {"FORM": _form(paper), "TRANSCRIPT": transcript, "ANSWERS": answers, "PROBLEMS": listed})


def _replies(data):
    fixes = data.get("fixes") if isinstance(data, dict) else None
    if not isinstance(fixes, list):
        return {}
    # 題號只收整數：清單、物件不能當 key，字串、true 也不算；其他的當 AI 沒回這一條（#302 review 建議 1）
    return {x["problem"]: x for x in fixes if isinstance(x, dict) and type(x.get("problem")) is int}


def locate(d, gate, flags, out):
    """每條被擋的意見判在哪一邊：[{finding, fix_in, reason}]，照 gate 的順序。呼叫 AI 失敗時丟 ProviderError。"""
    d = Path(d)
    plan, script, paper = (read_json(d / f"{n}.json") for n in ("plan", "script", "paper"))
    prompt = build_prompt(gate, plan, script, paper)
    (d / "prompts").mkdir(exist_ok=True)
    (d / "prompts" / "choice_fix.md").write_text(prompt, encoding="utf-8")
    (d / "responses" / "choice_fix.json").unlink(missing_ok=True)       # 每次都要重新判斷
    provider = get_text_provider(flags["text"], model=flags.get("model"))
    replies = _replies(logged_generate(provider, "choice_fix", prompt, d, flags).get("data"))
    located = []
    for n, f in enumerate(gate, 1):
        r = replies.get(n) or {}
        side = r.get("fix_in") if r.get("fix_in") in (QUESTIONS, TRANSCRIPT) else TRANSCRIPT
        reason = r.get("reason") if isinstance(r.get("reason"), str) else ""
        located.append({"finding": f, "fix_in": side, "reason": reason})
        out(f"    {f.get('question_id') or '整份'} 問題在{SIDE_LABEL[side]}" + (f"：{reason}" if reason else ""))
    return located
