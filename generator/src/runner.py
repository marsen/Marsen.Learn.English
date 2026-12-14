"""步驟的共通執行流程：呼叫步驟的 run，再統一做寫檔、登記指紋鏈、輸出訊息。結果物件的欄位見 steps/base.py。"""
import sys
import time
from pathlib import Path

from .content import content_for
from .core.events import SKIP, log_event
from .core.jsonio import dumps
from .core.meta import has_meta, load_meta, new_meta, read_set, save_meta, stamp
from .errors import StepError


def _set_dir(r, ctx):
    """這次執行屬於哪個題組：步驟回傳的 dir，或參數裡第一個有 meta.json 的資料夾。"""
    for c in [r.get("dir"), *ctx.get("args", [])]:
        if c and (Path(c) / "meta.json").exists():
            return Path(c)
    return None


def _record(step, ctx, r, code, t0):
    """追加事件記錄（見 core/events.py）。"""
    flags = ctx.get("flags") or {}
    if step.name in SKIP or "dry-run" in flags or "no-kokoro" in flags or "role" in flags:      # --dry-run 不留任何紀錄；revoice --no-kokoro 一次多套，每套各自記（no_kokoro.record）；revoice --role 自己記（role_voice.py）
        return
    d = _set_dir(r, ctx)
    if not d:
        return
    args, flags = ctx.get("args", []), ctx.get("flags", {})
    extra = dict(r.get("event") or {})
    if step.name == "generate" and args:
        extra["kind"] = args[0]
        extra["mode"] = flags.get("text", "manual") if isinstance(flags.get("text", "manual"), str) else "manual"
        extra["model"] = flags.get("model") if isinstance(flags.get("model"), str) else None
    for s in r.get("stamps") or []:
        for k in ("ok", "block", "warn", "by"):
            if k in (s.get("extra") or {}):
                extra[k] = s["extra"][k]
    log_event(d, step.name, code, time.time() - t0, **extra)


def run_step(step, ctx):
    """執行一個步驟，回傳結束碼。"""
    t0 = time.time()
    d0 = _set_dir({}, ctx)
    if d0 and ctx.get("content") is not None:
        ctx = {**ctx, "content": content_for(d0, ctx["content"])}       # 用題組自己的快照
    try:
        r = step.run(ctx) or {}
    except StepError as e:
        print(e, file=sys.stderr)
        _record(step, ctx, {"event": e.event}, e.exit_code, t0)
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
    code = r.get("exit_code", 0)
    _record(step, ctx, r, code, t0)
    return code
