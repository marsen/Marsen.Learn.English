"""run：照順序跑流程的某一段（像 Jupyter 的「全部執行／從這格開始／跑到這格」）。

只靠檔案與指紋鏈判斷狀態，不記任何記憶體裡的東西：
  - 這一步的產物已是最新 → 略過
  - 還沒做、或有新放進來的 AI 回覆還沒套用 → 執行
  - 過期（上游變了、檔案被手動改過、prompt 改了）→ 停下來說明，不自動重做；要重做加 --force
  - 要人做的（AI 回覆、審稿）→ 停下來，結束碼 3，補完再跑同一行會接著往下

順序只在 steps/__init__.py 的 STEPS 定義，STAGES 由它衍生。
"""
import contextlib
import io
import sys
from datetime import datetime
from pathlib import Path

from .commands import generate as generate_cmd
from .content import content_for
from .core.artifact import hash_of
from .core.jsonio import read_json
from .core.report import VERDICT_LABEL, write_report
from .core.meta import MAX_RETRIES, check_chain, has_meta, load_meta, read_set, retry_allowed
from .errors import StepError
from .runner import run_step
from .steps import STEPS, step_by_name
from .steps.base import Step
from .steps.plan import missing_wrong_values

# 流程順序來自 steps.STEPS（順序只在那裡定義）；run 不在流程裡，bundle 以外的指令也不是。
STAGES = [{"name": s.alias or s.name, "kind": s.kind, "chain": s.chain, "response": s.response, "step": s.name} for s in STEPS]
NAMES = [s["name"] for s in STAGES]
QUIET = {"draw", "paper"}
SPEAK_FLAGS = ["speech", "pause", "check", "scenario", "asr"]
LABEL = {"skip": "略過", "run": "要跑", "apply": "要套用", "stale": "過期", "blocked": "卡住", "human": "等人"}

USAGE = f"""用法：run <set 資料夾> [--from 步驟] [--until 步驟] [--dry-run] [--force]
  步驟順序：{' → '.join(NAMES)}
  第一次要抽籤：run results/sets/<id> --seed 42 [--topic 主題] [--variant 情境]
  AI 回覆：預設手動（停下來等你放 responses/*.json）；--text claude 自動呼叫 claude -p（--model 指定模型），驗證沒過自動重寫最多 2 次
  沒有人工審稿：AI 審稿（--text claude 時預設會做，--no-ai-review 關掉）的結論與所有示警隨成品帶走，有疑慮的題組照樣打包，由下游決定
  打包：預設放 results/out，--out 指定別處
  --dry-run 只列出每一步會怎麼處理，不執行；--force 重做範圍內的步驟（AI 的舊回覆改名保留）"""


def _ts(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()


def _state(d, content):
    if not has_meta(d):
        return None, None
    meta = load_meta(d)
    return {o["stage"]: (o["state"], o["reason"]) for o in check_chain(meta, read_set(d), content)}, meta


def _unapplied_response(d, stage, meta):
    """回覆檔是不是還沒套用？有記錄就比內容（meta.json 的 applied）；沒記錄（舊題組）就看這階段登記過沒有。"""
    f = d / "responses" / f"{stage['response']}.json"
    if not f.exists():
        return False
    applied = ((meta or {}).get("applied") or {}).get(stage["response"])
    if applied:
        return applied != hash_of(read_json(f))
    return stage["chain"] not in (meta or {}).get("stages", {})


def decide(d, stage, content, flags):
    """回傳 (動作, 原因)。動作：skip｜run｜apply｜stale 過期要處理｜blocked 卡住｜human 等人。"""
    name = stage["name"]
    st, meta = _state(d, content)
    if st is None:
        return ("run", "還沒有這套題") if name == "draw" else ("blocked", "還沒有這套題（先抽籤：加 --seed）")
    state, reason = st.get(stage["chain"], (None, "")) if stage.get("chain") else (None, "")
    if name == "draw":
        return ("skip", "已抽籤") if state == "ok" else ("stale", f"骨架{reason or '有問題'}")
    force = flags.get("force") is True
    if stage["kind"] == "ai":
        if _unapplied_response(d, stage, meta):
            return "apply", "有新的回覆檔"
        if name == "ai_review" and not (flags.get("ai-review") is True or (is_auto(flags) and flags.get("no-ai-review") is not True)):
            return "skip", "手動模式不做 AI 審稿（用 --text claude 預設會做；或加 --ai-review）"
        if force:
            return "run", "--force"
        if name == "blind":
            if (d / "check.json").exists() and meta["stages"].get("blind") and state != "stale":
                return "skip", "已有盲答"
            return ("stale", reason) if state == "stale" else ("run", "還沒做")
        return {"ok": ("skip", "已是最新"), "stale": ("stale", reason)}.get(state, ("run", "還沒做"))
    if name == "validate" and state == "failed" and not force:
        return "blocked", f"驗證沒過（{reason}）：重寫 script，或手動修改後 accept"
    if name == "speak":
        if force:
            return "run", "--force"
        if state == "ok":
            return "skip", "錄音已是最新"
        return "run", reason or "還沒錄音"
    if name == "bundle":
        return "run", "打包"
    if force:
        return "run", "--force"
    if state == "ok" or (name == "compare" and state == "warned"):
        return "skip", "已是最新"
    return ("stale", reason) if state == "stale" else ("run", "還沒做" if state == "missing" else reason)


def _step_ctx(name, d, flags):
    if name == "draw":
        f = {k: flags[k] for k in ("seed", "topic", "variant", "previous-recipe") if k in flags}
        return [], {**f, "out": str(d)}
    if name == "speak":
        return [str(d)], {k: flags[k] for k in SPEAK_FLAGS if k in flags}
    if name == "bundle":
        return [str(d)], {k: flags[k] for k in ("out",) if k in flags}
    return [str(d)], {}


def _archive_response(d, stage):
    """要重做某個 AI 階段時，舊回覆改名留著（不刪），下一次重新要回覆。"""
    f = d / "responses" / f"{stage['response']}.json"
    if not f.exists():
        return None
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    bak, n = f.with_name(f"{stage['response']}.{stamp}.bak.json"), 1
    while bak.exists():          # 同一秒內重做多次也不能蓋掉前一份備份
        n += 1
        bak = f.with_name(f"{stage['response']}.{stamp}-{n}.bak.json")
    f.rename(bak)
    return bak


def is_auto(flags):
    """是不是自動模式（用 claude 之類的提供者，不用人貼回覆）。"""
    return flags.get("text") not in (None, True, "manual")


def _run_capturing(step, ctx, captured):
    """跑一個步驟，輸出照常印出，同時留一份給後面用（驗證的問題清單）。"""
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        code = run_step(step, ctx)
    captured[-1] = buf.getvalue()
    sys.stdout.write(buf.getvalue())
    return code


def _gen_flags(flags, force=False):
    f = {k: flags[k] for k in ("text", "model") if k in flags}
    if force:
        f["force"] = True
    return f


def _auto_rewrite(d, content, flags, out, validate_text):
    """自動模式下驗證沒過：把問題清單附在 prompt 後面，自動重寫逐字稿，最多 MAX_RETRIES 次。回傳結束碼。"""
    script = next(s for s in STAGES if s["name"] == "script")
    validate = step_by_name("validate")
    while True:
        meta = load_meta(d)
        if not retry_allowed(meta, "script"):
            out(f"    script 已重寫 {MAX_RETRIES} 次仍未通過驗證，停下來等你處理（手動修改後 accept，或換一套題）")
            return 1
        old = (d / "script.json").read_text(encoding="utf-8")
        fb = d / "prompts" / "script.feedback.md"
        fb.parent.mkdir(parents=True, exist_ok=True)
        fb.write_text(
            "## Your previous attempt was rejected by the automatic checker\n"
            "Fix every problem below and return the complete corrected JSON (same format, JSON only).\n\n"
            f"Problems:\n{validate_text.strip()}\n\nYour previous output was:\n{old}", encoding="utf-8")
        out(f"▶ script  驗證沒過，自動重寫（第 {meta['retries']['script'] + 1} 次）")
        bak = _archive_response(d, script)
        if bak:
            out(f"    舊回覆改名為 {bak.name}")
        code = run_step(generate_cmd, {"args": ["script", str(d)], "flags": _gen_flags(flags), "content": content})
        if code != 0:
            return code
        out("▶ validate  重寫後再驗證")
        captured = [""]
        code = _run_capturing(validate, {"args": [str(d)], "flags": {}, "content": content}, captured)
        if code == 0:
            return 0
        validate_text = captured[-1]


def _auto_replan(d, content, flags, out):
    """自動模式下 plan 回覆漏了 wrong_value：把缺的題號附在 prompt 後面，自動重寫 plan，最多 MAX_RETRIES 次。回傳結束碼。"""
    plan = next(s for s in STAGES if s["name"] == "plan")
    skeleton = read_json(d / "skeleton.json")
    fb = d / "prompts" / "plan.feedback.md"
    for n in range(1, MAX_RETRIES + 1):
        res = d / "responses" / "plan.json"
        missing = missing_wrong_values(skeleton, read_json(res)) if res.exists() else []
        if not missing:
            return 1                                       # 不是漏 wrong_value，照原本的失敗處理
        fb.parent.mkdir(parents=True, exist_ok=True)
        fb.write_text(
            "## Your previous attempt was rejected by the automatic checker\n"
            "Return the complete corrected JSON (same format, JSON only).\n\n"
            f"Problems:\n- {', '.join(missing)}: this question's trap needs `wrong_value`. "
            "Put the wrong value in the `wrong_value` key; writing it only in `note` does not count.\n\n"
            f"Your previous output was:\n{res.read_text(encoding='utf-8')}", encoding="utf-8")
        out(f"▶ plan  {'、'.join(missing)} 沒填 wrong_value，自動重寫（第 {n} 次）")
        bak = _archive_response(d, plan)
        if bak:
            out(f"    舊回覆改名為 {bak.name}")
        code = run_step(generate_cmd, {"args": ["plan", str(d)], "flags": _gen_flags(flags, True), "content": content})
        if code == 0:
            fb.unlink()                                    # 已經改好，下次重跑 plan 不要再附上這段
            return 0
    out(f"    plan 已重寫 {MAX_RETRIES} 次仍沒填 wrong_value，停下來等你處理")
    return 1


def _announce_report(d, content, out):
    """審稿前一定先產出報告，並把示警數講出來（示警不能只躺在 validate／compare 的輸出裡沒人看）。"""
    r = write_report(d, content)
    if r:
        out(f"  審稿報告：{d / 'review-report.md'}　示警 {len(r['warnings'])} 條　結論：{VERDICT_LABEL[r['verdict']]}")


def run_stages(set_dir, content, frm=None, until=None, flags=None, dry_run=False, out=print, info=None):
    """回傳結束碼：0 跑完；1 某步失敗或卡住；2 用法錯誤；3 停下來等人（AI 回覆或審稿）。
    info（可選的 dict）：停下來時填入原因，給 notebook 畫面用。
      {"kind": "ai", "stage", "response", "prompt_file", "response_file"}｜{"kind": "blocked"|"stale", "stage", "reason"}"""
    flags = flags or {}
    info = info if info is not None else {}
    d = Path(set_dir).resolve()
    content = content_for(d, content)
    frm, until = frm or NAMES[0], until or NAMES[-1]
    for n in (frm, until):
        if n not in NAMES:
            raise StepError(f"沒有這一步：{n}（可用：{'、'.join(NAMES)}）", 2)
    if NAMES.index(frm) > NAMES.index(until):
        raise StepError(f"--from {frm} 在 --until {until} 之後", 2)
    force = flags.get("force") is True
    captured = [""]
    for stage in STAGES[NAMES.index(frm): NAMES.index(until) + 1]:
        name = stage["name"]
        action, reason = decide(d, stage, content, flags)
        if dry_run:
            out(f"  {name.ljust(9)} {LABEL[action]}  {reason}")
            continue
        if name == "bundle":
            _announce_report(d, content, out)
        if action == "skip":
            out(f"  {name.ljust(9)} 略過  {reason}")
            continue
        if action in ("stale", "blocked", "human"):
            out(f"  {name.ljust(9)} {LABEL[action]}  {reason}")
            info.update(kind=action, stage=name, reason=reason)
            if action == "stale":
                out(f"    要重做：python -m src run {d} --from {name} --until {name} --force")
            return 3 if action == "human" else 1
        out(f"▶ {name}  {reason}")
        if stage["kind"] == "ai":
            if action == "run" and force:
                bak = _archive_response(d, stage)
                if bak:
                    out(f"    舊回覆改名為 {bak.name}")
            code = run_step(generate_cmd, {"args": [stage["response"], str(d)], "flags": _gen_flags(flags, force), "content": content})
            if name == "plan" and code == 1 and is_auto(flags):
                code = _auto_replan(d, content, flags, out)
        else:
            args, f = _step_ctx(name, d, flags)
            quiet = contextlib.redirect_stdout(io.StringIO()) if name in QUIET else contextlib.nullcontext()   # 這幾步會把整份 JSON 印出來，run 不需要
            with quiet:
                code = _run_capturing(step_by_name(stage["step"]), {"args": args, "flags": f, "content": content}, captured)
            if name == "validate" and code == 1 and is_auto(flags):
                code = _auto_rewrite(d, content, flags, out, captured[-1])
        if code == 3 and stage["kind"] == "ai":
            info.update(kind="ai", stage=name, response=stage["response"], prompt_file=str(d / "prompts" / f"{stage['response']}.md"),
                        response_file=str(d / "responses" / f"{stage['response']}.json"))
        if code != 0:
            return code
    return 0


def _run(ctx):
    args, flags = ctx["args"], ctx["flags"]
    if not args:
        raise StepError(USAGE, 2)
    for k in ("from", "until"):
        if flags.get(k) is True:
            raise StepError(f"--{k} 需要步驟名稱（可用：{'、'.join(NAMES)}）", 2)
    code = run_stages(args[0], ctx["content"], flags.get("from"), flags.get("until"), flags, dry_run=flags.get("dry-run") is True, out=lambda m: print(m, file=sys.stderr))
    return {"exit_code": code}


run = Step(name="run", kind="command", needs=[], produces=[], run=_run)
