"""步驟的共通執行流程：呼叫步驟的 run，再統一做寫檔、登記指紋鏈、輸出訊息。結果物件的欄位見 steps/base.py。"""
import sys
from pathlib import Path

from .core.jsonio import dumps
from .core.meta import has_meta, load_meta, new_meta, read_set, save_meta, stamp
from .errors import StepError


def run_step(step, ctx):
    """執行一個步驟，回傳結束碼。"""
    try:
        r = step.run(ctx) or {}
    except StepError as e:
        print(e, file=sys.stderr)
        return e.exit_code
    d = r.get("dir")
    if r.get("files"):
        d.mkdir(parents=True, exist_ok=True)
        for name, v in r["files"].items():
            (d / name).write_text(v if isinstance(v, str) else dumps(v) + "\n", encoding="utf-8")
    if r.get("create_meta"):
        set_ = read_set(d)
        meta = new_meta(d, r["create_meta"]["skeleton"])
        for stage in r["create_meta"]["stages"]:
            stamp(meta, set_, stage)
        save_meta(d, meta, set_)
    elif (r.get("stamps") or r.get("patch")) and has_meta(d):
        meta = load_meta(d)
        set_ = read_set(d)
        for s in r.get("stamps") or []:
            stamp(meta, set_, s["stage"], s.get("extra") or {})
        if r.get("patch"):
            r["patch"](meta, set_)
        save_meta(d, meta, set_)
    for m in r.get("stderr") or []:
        print(m, file=sys.stderr)
    if r.get("stdout"):
        print(r["stdout"])
    return r.get("exit_code", 0)
