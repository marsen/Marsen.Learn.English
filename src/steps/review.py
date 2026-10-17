"""步驟：review（人）— 人工審稿放行
讀：meta.json 的指紋鏈　寫：審稿記錄（誰、何時）登記進 meta.json
放行要求：驗證與盲答都是最新且通過（盲答可有警示）。審稿後再改逐字稿，審稿就標「過期」。
"""
from pathlib import Path

from ..core.meta import check_chain, load_meta, read_set
from ..core.report import write_report
from ..errors import StepError
from .base import Step


def _run(ctx):
    d = Path(ctx["args"][0]).resolve()
    flags = ctx["flags"]
    by = flags.get("by", "")
    ai = flags.get("accept-ai-review") is True
    if not ai and (not by or by is True):
        raise StepError("用法：review <set 資料夾> --by 姓名　（或 --accept-ai-review：由 AI 審稿通過的題組放行）", 2)
    meta = load_meta(d)
    state = {o["stage"]: o["state"] for o in check_chain(meta, read_set(d), ctx["content"])}
    if state["validate"] != "ok" or state["blind"] not in ("ok", "warned"):
        raise StepError("驗證與盲答必須是最新且通過（盲答可有警示）才能審核，先跑 status 看哪裡過期", 1)
    if not ai:
        return {"dir": d, "stamps": [{"stage": "review", "extra": {"by": by, "kind": "human"}}], "stdout": f"已登記 {by} 審核"}
    r = write_report(d, ctx["content"])
    if r["verdict"] != "pass":
        raise StepError("AI 審稿沒有通過，不能由 AI 放行，要人看 review-report.md：\n" + "\n".join(f"  - {x}" for x in r["reasons"]), 1)
    model = (meta["stages"].get("ai_review") or {}).get("model") or "unspecified"
    return {"dir": d, "stamps": [{"stage": "review", "extra": {"by": f"ai:{model}", "kind": "ai", "ai_review": meta["stages"]["ai_review"]["hash"]}}],
            "stdout": f"AI 審稿通過（{len(r['warnings'])} 條示警都已裁決為沒問題），已登記為 AI 放行（kind: ai，不是人工審核）"}


STEP = Step(name="review", kind="human", needs=["meta.json"], produces=[], chain="review", run=_run)
