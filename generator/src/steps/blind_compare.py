"""步驟：blind-compare（程式）— 盲答比對
讀：plan.json、check.json　寫：警示數登記進 meta.json
規則 B1：盲答與標準答案不符或沒答；B2：列出備選且備選不是同義寫法；B3：信心 low。盲答只當警示。
每條警示有中文 message（命令列、審稿報告給出題的人看）與英文 message_en（打包進 set.json，給網站上的老師看）。
"""
from pathlib import Path

from ..core.answer import matches_answer
from ..core.jsonio import read_json
from ..core.meta import read_set
from .base import Step


def compare_blind(plan, check):
    """盲答只是警示，不是裁決：不一致或有備選答案，都要人工判斷。"""
    issues = []
    by_id = {a["question_id"]: a for a in (check.get("answers") or [])}
    for a in plan["answers"]:
        b = by_id.get(a["question_id"])
        qid = a["question_id"]
        if not b:
            issues.append({"rule": "B1", "level": "warn", "question_id": qid, "message": "盲答沒有回答這一題",
                           "message_en": "The blind answerer left this question blank."})
            continue
        given = b["answer"] if b.get("answer") is not None else ""
        if not matches_answer(a["answer_policy"], given, a):
            wrote = "undefined" if "answer" not in b else b["answer"]
            issues.append({"rule": "B1", "level": "warn", "question_id": qid,
                           "message": f"盲答寫「{wrote}」，標準答案是「{a['answer']}」（{a['trap']}）",
                           "message_en": f"The blind answerer wrote \"{wrote}\", but the key says \"{a['answer']}\" (trap: {a['trap']})."})
        # 只是寫法不同、比對規則本來就判對的備選，不算歧義
        real = [x for x in (b.get("alternatives") or []) if not matches_answer(a["answer_policy"], x, a)]
        if real:
            issues.append({"rule": "B2", "level": "warn", "question_id": qid, "message": f"盲答認為還有可能的答案：{'、'.join(real)}",
                           "message_en": f"The blind answerer thinks another answer is possible: {', '.join(real)}."})
        if b.get("confidence") == "low":
            issues.append({"rule": "B3", "level": "warn", "question_id": qid, "message": "盲答信心低",
                           "message_en": "The blind answerer was not confident about this answer."})
    return {"ok": len(issues) == 0, "issues": issues}


def _run(ctx):
    d = Path(ctx["args"][0]).resolve()
    result = compare_blind(read_json(d / "plan.json"), read_json(d / "check.json"))
    lines = [f"警示  {i['rule']} {i['question_id']}  {i['message']}" for i in result["issues"]]
    lines.append("盲答與標準答案完全一致，沒有警示" if result["ok"] else f"共 {len(result['issues'])} 項警示，需要人工判斷")

    def patch(meta, set_):
        # 把警示數記進盲答階段；check 檔不存在時不保留 check 指紋
        if not meta["stages"].get("blind"):
            return
        meta["stages"]["blind"]["warnings"] = len(result["issues"])
        frm = meta["stages"]["blind"].get("from") or {}
        meta["stages"]["blind"]["from"] = {**frm, "check": frm.get("check") if read_set(d)["check"] else None}

    return {"dir": d, "stdout": "\n".join(lines), "patch": patch, "event": {"warnings": len(result["issues"])}}


STEP = Step(name="blind-compare", kind="program", needs=["plan.json", "check.json"], produces=[], alias="compare", chain="blind", run=_run)
