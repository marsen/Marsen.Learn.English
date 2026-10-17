"""步驟：review（人）— 人工審稿放行
讀：meta.json 的指紋鏈　寫：審稿記錄（誰、何時）登記進 meta.json
放行要求：驗證與盲答都是最新且通過（盲答可有警示）。審稿後再改逐字稿，審稿就標「過期」。
"""
from pathlib import Path

from ..core.meta import check_chain, load_meta, read_set
from ..errors import StepError
from .base import Step


def _run(ctx):
    d = Path(ctx["args"][0]).resolve()
    by = ctx["flags"].get("by", "")
    if not by or by is True:
        raise StepError("用法：review <set 資料夾> --by 姓名", 2)
    state = {o["stage"]: o["state"] for o in check_chain(load_meta(d), read_set(d), ctx["content"])}
    if state["validate"] != "ok" or state["blind"] not in ("ok", "warned"):
        raise StepError("驗證與盲答必須是最新且通過（盲答可有警示）才能審核，先跑 status 看哪裡過期", 1)
    return {"dir": d, "stamps": [{"stage": "review", "extra": {"by": by}}], "stdout": f"已登記 {by} 審核"}


STEP = Step(name="review", kind="human", needs=["meta.json"], produces=[], chain="review", run=_run)
