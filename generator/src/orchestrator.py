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
import re
import sys
from datetime import datetime
from pathlib import Path

from .commands import generate as generate_cmd
from .content import content_for
from .core.artifact import hash_of
from .core.blocked import open_items, same
from .core.choice import is_choice
from .core.jsonio import dumps, loads, read_json
from .core.notes import paper_from_plan
from .core.report import VERDICT_LABEL, build_report, gate_line, write_report
from .core.events import REVIEW_REDO, log_event
from .core.meta import MAX_RETRIES, REVIEW_REDO_LIMIT, audio_fingerprint, check_chain, count_rewrite, drop_blocked, drop_unjudged, has_meta, load_meta, read_set, record_over_limit, record_unsure, reset_retries, retry_allowed
from .errors import ProviderError, StepError
from .runner import run_step
from .steps import STEPS, step_by_name
from .steps.answer_fix import fix_answers, unlisted, unsure_text
from .steps.base import Step
from .steps.choice_fix import QUESTIONS, TRANSCRIPT, problem_line
from .steps.choice_fix import locate as locate_choice
from .steps.plan import limit_of, plan_problems

# 流程順序來自 steps.STEPS（順序只在那裡定義）；run 不在流程裡，bundle 以外的指令也不是。
STAGES = [{"name": s.alias or s.name, "kind": s.kind, "chain": s.chain, "response": s.response, "step": s.name} for s in STEPS]
NAMES = [s["name"] for s in STAGES]
QUIET = {"draw", "paper"}
SPEAK_FLAGS = ["speech", "pause", "check", "scenario", "asr"]
LABEL = {"skip": "略過", "run": "要跑", "apply": "要套用", "stale": "過期", "blocked": "卡住", "human": "等人"}

USAGE = f"""用法：run <set 資料夾> [--from 步驟] [--until 步驟] [--dry-run] [--force]
  步驟順序：{' → '.join(NAMES)}
  第一次要抽籤：run results/sets/<id> --seed 42 [--topic 主題] [--variant 情境] [--section 4]
  不想自己取名：run --new [--section 4] [--topic 主題] [--seed 42]   抽一套新題、自動取名（s<section>-<主題簡稱>-NNNN），接著一路跑
  AI 回覆：預設手動（停下來等你放 responses/*.json）；--text claude 自動呼叫 claude -p（--model 指定模型），驗證沒過自動重寫最多 2 次
  沒有人工審稿：AI 審稿（--text claude 時預設會做，--no-ai-review 關掉）的結論隨成品帶走；AI 審稿後另一個 AI 篩選意見（review_filter），
    只帶值得老師看的意見和 AI 認為是真問題的示警，篩掉的留在 review-report.md
  AI 審稿報出答案不唯一或對話矛盾時：答案清單的問題自動補答案，對話的問題自動重寫 1 次，還是有問題就不打包，停下來等你處理（accept ai_review 可放行）；其他疑慮照樣打包
    曾被擋下的意見，修完重審沒再報也會停下來等你 accept ai_review，不會自己往下錄音、打包
    單選、配對：先判斷問題在選項還是稿子，選項的問題退回 plan 重抽、稿子的問題重寫，各最多 1 次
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


def _is_choice_set(d):
    f = Path(d) / "skeleton.json"
    return f.exists() and is_choice(read_json(f)["slots"])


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
        if name == "ai_review" and not _ai_review_on(flags):
            return "skip", "手動模式不做 AI 審稿（用 --text claude 預設會做；或加 --ai-review）"
        if name == "review_filter":                    # 篩選 AI 審稿的意見（#278）：跟著 AI 審稿走
            if not _ai_review_on(flags):
                return "skip", "沒做 AI 審稿，也不篩選它的意見"
            review = st.get("ai_review", (None, ""))[0]
            if review == "missing":
                return "skip", "沒有 AI 審稿，不用篩選"
            if review != "ok":
                return "blocked", "AI 審稿不是最新，先重做 ai_review 再篩選"
        if force:
            return "run", "--force"
        if name == "ai_review" and state == "ok" and open_items(meta):
            return "blocked", f"曾被擋的 {len(open_items(meta))} 條意見還沒有人確認"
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
    if name == "paper" and state != "ok" and paper_from_plan(read_json(d / "skeleton.json")):
        return "run", "照 plan 重組題目卷"                  # 單選、配對和 AI 寫的筆記表取自 plan，plan 出來或重寫之後都要重組
    if name == "bundle":
        if _is_choice_set(d):
            return "skip", "單選、配對的題組不單獨打包（網站還不能收），用 exam 指令合成完整考卷"
        return "run", "打包"
    if force:
        return "run", "--force"
    if state == "ok" or (name == "compare" and state == "warned"):
        return "skip", "已是最新"
    return ("stale", reason) if state == "stale" else ("run", "還沒做" if state == "missing" else reason)


def _step_ctx(name, d, flags):
    if name == "draw":
        f = {k: flags[k] for k in ("seed", "topic", "variant", "previous-recipe", "section") if k in flags}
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


def _ai_review_on(flags):
    """這次 run 要不要做 AI 審稿（和篩選它的意見）：自動模式預設做（--no-ai-review 關掉），手動模式要加 --ai-review。"""
    return flags.get("ai-review") is True or (is_auto(flags) and flags.get("no-ai-review") is not True)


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


def _rewrite_script(d, content, flags, out, feedback, message):
    """把回饋附在 prompt 後面重寫對話，舊回覆留底。寫好就刪掉回饋檔，不然之後重跑還會帶著舊對話。回傳結束碼。"""
    script = next(s for s in STAGES if s["name"] == "script")
    fb = d / "prompts" / "script.feedback.md"
    fb.parent.mkdir(parents=True, exist_ok=True)
    previous = (d / "script.json").read_text(encoding="utf-8")
    if "lead_forms" in (old := loads(previous)):               # 程式加的欄位（#415），不是 AI 寫的，不給它看
        previous = dumps({k: v for k, v in old.items() if k != "lead_forms"}) + "\n"
    fb.write_text(f"{feedback}\n\nYour previous output was:\n{previous}", encoding="utf-8")
    out(message)
    bak = _archive_response(d, script)
    if bak:
        out(f"    舊回覆改名為 {bak.name}")
    code = run_step(generate_cmd, {"args": ["script", str(d)], "flags": _gen_flags(flags), "content": content})
    if code == 0:
        fb.unlink()
    return code


PLAN_SIDE_RULE = re.compile(r"^擋\s+V(?:25|27)\b", re.MULTILINE)       # 驗證輸出裡 plan 那邊的規則（#309、#405）


def _auto_rewrite(d, content, flags, out, validate_text):
    """自動模式下驗證沒過：把問題清單附在 prompt 後面，自動重寫逐字稿，最多 MAX_RETRIES 次。回傳結束碼。"""
    validate = step_by_name("validate")
    while True:
        if PLAN_SIDE_RULE.search(validate_text):
            out("    可接受答案超過字數上限（V25）、筆記表不合規則（V27）是 plan 的問題，重寫對話修不好，停下來等你處理：")
            out(f"      重做 plan：python -m src run {d} --from plan --force --text claude")
            out("      或手改 plan.json（V25 刪掉那個寫法、V27 改 form 的句子），再 accept plan")
            return 1
        meta = load_meta(d)
        if not retry_allowed(meta, "script"):
            out(f"    script 已重寫 {MAX_RETRIES} 次仍未通過驗證，停下來等你處理（手動修改後 accept，或換一套題）")
            return 1
        code = _rewrite_script(d, content, flags, out,
                               "## Your previous attempt was rejected by the automatic checker\n"
                               "Fix every problem below and return the complete corrected JSON (same format, JSON only).\n\n"
                               f"Problems:\n{validate_text.strip()}",
                               f"▶ script  驗證沒過，自動重寫（第 {meta['retries']['script'] + 1} 次）")
        if code != 0:
            return code
        out("▶ validate  重寫後再驗證")
        captured = [""]
        code = _run_capturing(validate, {"args": [str(d)], "flags": {}, "content": content}, captured)
        if code == 0:
            return 0
        validate_text = captured[-1]


REDO_FLAG = {"plan": "review-replans", "script": "review-rewrites"}      # 選擇題這次 run 已經自動重抽、重寫幾次（#302）


def _log_redo(d, redo, located, **extra):
    """審稿擋下後的自動處理記一行 events.jsonl（#302）：redo 是 plan 重抽｜script 重寫｜stop 到上限停下；findings 記每條意見判在哪一邊和原因。"""
    findings = [{"question_id": x["finding"].get("question_id"), "category": x["finding"].get("category"), "fix_in": x["fix_in"], "reason": x["reason"]} for x in located]
    log_event(d, REVIEW_REDO, 1 if redo == "stop" else 0, 0, redo=redo, findings=findings, **extra)


def _rule_out_over_limit(d, ruled, out):
    """被擋的意見全部是「建議的寫法超過字數上限」（#309）：照規則本來就不算對，不重寫對話也不重審。
    記在 meta.json 的 ai_review（報告的 gate 依此排除，重新審稿就失效，跟 accept 一樣）和 events.jsonl 的 review_redo。
    更早就被擋、還沒有人確認的意見不受影響，由呼叫的人決定往下走還是停。"""
    record_over_limit(d, [{"question_id": x["finding"].get("question_id"), "category": x["finding"].get("category"),
                           "message": x["finding"].get("message"), "forms": x["forms"], "limit": x["limit"]} for x in ruled])
    _log_redo(d, "over_limit", [{"finding": x["finding"], "fix_in": "over_limit", "reason": f"over the {x['limit']}-word limit: {', '.join(x['forms'])}"} for x in ruled])
    out(f"    {len(ruled)} 條意見只是建議了超過字數上限的寫法，照規則不收，不擋")


def _accept_hint(d, out):
    out(f"    確認沒問題的話：python -m src accept {d} ai_review --note \"理由\"（一次放行全部）")
    out(f"    確認後再跑同一行 run 會接著往下（當初用 --new 或 --force 的，改跑：python -m src run {d} --text claude）")


def _stop_for_waiting(d, content, out):
    """這次審稿沒有新的問題，只剩曾被擋、還沒有人確認的意見（#309）：先寫報告，逐條列出，停下來等人。不呼叫 AI。"""
    waiting = build_report(d, content)["pending"]
    kind = "曾被擋或拿不準的" if any(x.get("severity") == "info" for x in waiting) else "曾被擋的"
    out(f"    這次審稿沒有再擋，但{kind} {len(waiting)} 條等你確認：")
    for x in waiting:
        out(f"      {gate_line(x)}")
    _announce_report(d, content, out)
    _accept_hint(d, out)
    return 1


def _list_open(d, content, out):
    """停下後沒確認就再跑 run：不重審、不修，把還沒確認的意見再列一次（含這次還在擋的）。"""
    for x in build_report(d, content)["blocked"]:
        if not x.get("released"):
            out(f"      {gate_line(x)}")
    _announce_report(d, content, out)
    _accept_hint(d, out)


def _rewrite_for_review(d, content, flags, out, talk, next_flags, located):
    """照審稿意見重寫對話（答案不動），再從驗證跑到審稿。回傳結束碼。"""
    problems = "\n".join(f"- {f.get('question_id') or 'whole talk'}: {f.get('message', '')}" + (f" Suggestion: {f['suggestion']}" if f.get("suggestion") else "") for f in talk)
    code = _rewrite_script(d, content, flags, out,
                           "## A reviewer found problems in your previous attempt\n"
                           "Rewrite the talk to fix every problem below and return the complete corrected JSON (same format, JSON only). "
                           "Keep every answer exactly as given, and keep meeting all the requirements above.\n\n"
                           f"Problems:\n{problems}",
                           f"▶ script  AI 審稿報出 {len(talk)} 個對話問題，重寫對話")
    if code != 0:
        return code
    count_rewrite(d, "script")
    _log_redo(d, "script", located)
    return run_stages(d, content, "validate", "ai_review", next_flags, out=out)


def _replan_for_review(d, content, flags, out, located, next_flags):
    """選擇題的選項有問題：把審稿意見（兩邊都附）和上一次的 plan 回覆附在 prompt 後面重出 plan，再從題目卷跑到審稿（#302）。回傳結束碼。"""
    plan = next(s for s in STAGES if s["name"] == "plan")
    prev = d / "responses" / "plan.json"
    prev = prev if prev.exists() else d / "plan.json"
    fb = d / "prompts" / "plan.feedback.md"
    fb.parent.mkdir(parents=True, exist_ok=True)
    fb.write_text(
        "## A reviewer blocked the test you planned\n"
        "An independent reviewer found the problems below. Some of them are in the questions themselves (the stems, the options, the matching box or the letters), "
        "so the questions must change. Write the questions again so that every problem below is fixed, keep meeting all the requirements above, "
        "and return the complete JSON (same format, JSON only). A new transcript will be written from your new plan.\n\n"
        "Problems:\n" + "\n".join(f"- {problem_line(x['finding'])}" for x in located) + "\n\n"
        f"Your previous output was:\n{prev.read_text(encoding='utf-8')}", encoding="utf-8")
    options = [x["finding"].get("question_id") or "整份" for x in located if x["fix_in"] == QUESTIONS]
    out(f"▶ plan  AI 審稿報出 {len(options)} 個選項的問題（{'、'.join(options)}），退回 plan 重抽（第 {next_flags[REDO_FLAG['plan']]} 次）")
    bak = _archive_response(d, plan)
    if bak:
        out(f"    舊回覆改名為 {bak.name}")
    code = run_step(generate_cmd, {"args": ["plan", str(d)], "flags": _gen_flags(flags, True), "content": content})
    if code == 1 and is_auto(flags):
        code = _auto_replan(d, content, flags, out)
    fb.unlink(missing_ok=True)                             # 成功或失敗都刪：之後重跑 plan 不要再附上這段審稿回饋
    if code != 0:
        return code
    count_rewrite(d, "plan")
    _log_redo(d, "plan", located)
    return run_stages(d, content, "paper", "ai_review", next_flags, out=out)


def _choice_gate(d, content, flags, out, gate, stop):
    """選擇題被擋下（#302）：先問 AI 每條意見在選項還是稿子；有選項的問題就退回 plan 重抽，全是稿子的問題就重寫稿子。
    重抽、重寫各最多 REVIEW_REDO_LIMIT 次（這次 run 裡算），到上限就停。回傳結束碼。"""
    used = {k: int(flags.get(v) or 0) for k, v in REDO_FLAG.items()}
    left = {k: used[k] < REVIEW_REDO_LIMIT[k] for k in used}
    redo_plan = f"重出題：python -m src run {d} --from plan --force --text claude"
    redo_script = f"重寫稿子：python -m src run {d} --from script --force --text claude"
    if not any(left.values()):
        _log_redo(d, "stop", [{"finding": f, "fix_in": None, "reason": ""} for f in gate], limit="all")
        return stop(f"已重抽 {used['plan']} 次、重寫 {used['script']} 次，都到上限", redo_plan, redo_script)
    try:
        located = locate_choice(d, gate, flags, out)
    except ProviderError as e:
        out(f"    判斷問題在哪一邊時失敗：{e}")
        return 1
    if any(x["fix_in"] == QUESTIONS for x in located):
        if not left["plan"]:
            _log_redo(d, "stop", located, limit="plan")
            return stop(f"選項的問題已重抽 {used['plan']} 次（上限 {REVIEW_REDO_LIMIT['plan']} 次），重寫稿子修不到", redo_plan)
        return _replan_for_review(d, content, flags, out, located, {**flags, "force": True, REDO_FLAG["plan"]: used["plan"] + 1})
    if not left["script"]:
        _log_redo(d, "stop", located, limit="script")
        return stop(f"稿子的問題已重寫 {used['script']} 次（上限 {REVIEW_REDO_LIMIT['script']} 次）", redo_script, redo_plan)
    return _rewrite_for_review(d, content, flags, out, gate, {**flags, "force": True, REDO_FLAG["script"]: used["script"] + 1}, located)


def _recorded(d, content):
    """題組是不是已經錄好音、錄音還對得上稿子（#375）：有錄音檔，而且指紋鏈的 speak 不是過期。
    speak 沒登記（舊題組）也算已錄音；稿子已經被人重寫、錄音本來就過期的不算，照舊自動處理。"""
    if audio_fingerprint(d) is None:
        return False
    st, _ = _state(d, content)
    return not st or st["speak"][0] != "stale"


def _review_gate(d, content, flags, out):
    """AI 審稿完：報出答案或對話問題就不往下走。自動模式先處理再審。
    填空題：答案清單的問題補答案，對話的問題重寫對話。對話只重寫 1 次；重寫後再審報出的答案清單問題還能補 1 次，補完一定要再審過。
    選擇題：見 _choice_gate（#302）。
    審稿 info 級和盲答寫出、清單沒收的寫法（unlisted，#421）也在同一次問 AI：能收就補、重審；不是同一個答案就維持原樣；其他記下來等人。每次審稿後都問，但只自動補一次。
    已錄音的題組（_recorded）不自動處理，停下來只印意見和 accept 指令（#375）。
    更早被擋、還沒確認的舊意見（pending，#309；內容和這次擋的一字不差的算這次的）不送去自動處理；這次沒有新的問題時，還有舊意見就停下來等人確認。回傳結束碼。"""
    report = build_report(d, content)
    pending = report.get("pending") or []
    gate = [f for f in report["gate"] if f not in pending]     # 這次審稿擋的，只有這些會自動處理
    rewritten = flags.get("review-rewritten") is True or any(flags.get(v) for v in REDO_FLAG.values())
    can_ask = is_auto(flags) and not _is_choice_set(d) and not _recorded(d, content)
    extra = unlisted(d, (report.get("ai") or {}).get("findings") or []) if can_ask else []
    waiting = [x for x in pending if not x.get("unjudged")]
    extra = [f for f in extra if not any(x.get("question_id") == f["question_id"] and str(x.get("message")).startswith(f"{f['message']}　") for x in waiting)]   # 已經在等人的不再問
    if can_ask and not extra:
        drop_unjudged(d)
        pending = build_report(d, content).get("pending") or []
    if not gate and not extra:
        return _stop_for_waiting(d, content, out) if pending else 0

    def stop(*notes):
        report = build_report(d, content)                  # 這一輪可能又記下照規則不收、拿不準的
        pending = report.get("pending") or []
        gate = [f for f in report["gate"] if f not in pending]
        out("    自動處理後 AI 審稿還是有問題，不能打包，停下來等你處理：" if rewritten else "    AI 審稿有問題，不能打包，停下來等你處理：")
        for f in gate:                                     # 有紀錄的寫出是「這次擋下」還是「這次還是擋」
            out(f"      {gate_line(next((x for x in report.get('blocked') or [] if not x.get('released') and same(x, f)), f))}")
        if pending:
            out(f"    另外，更早被擋的 {len(pending)} 條也等你確認（這次審稿的狀態寫在每條後面）：")
            for x in pending:
                out(f"      {gate_line(x)}")
        for n in notes:
            out(f"    {n}")
        _announce_report(d, content, out)
        _accept_hint(d, out)
        return 1

    if not is_auto(flags):
        return stop()                                      # 手動模式本來就不自動處理，不算到上限
    if _recorded(d, content):                              # 已錄音：自動補答案、改稿、重抽都會讓成品和錄音／考卷對不上（#375）
        return stop("題組已錄音，不自動補答案、改稿或重抽",
                    f"真的要改稿：python -m src run {d} --from script --force --text claude（錄音會過期，要重錄）")
    if _is_choice_set(d):
        if flags.get("review-final") is True:
            _log_redo(d, "stop", [{"finding": f, "fix_in": None, "reason": ""} for f in gate], limit="all")
            return stop()
        return _choice_gate(d, content, flags, out, gate, stop)
    final = flags.get("review-final") is True              # 填空題補完答案的最後一次審稿：只認照規則不收的，不再補、不再重寫
    if extra:                                              # 先記再問：問到一半中斷的話，再跑同一行會略過審稿，沒收的寫法就沒人看
        drop_unjudged(d)
        record_unsure(d, [{**f, "unjudged": True, "message": f"{f.get('message', '')}　還沒判斷能不能收，重審（run --from ai_review --force）會再判斷"} for f in extra])
    try:
        talk, ruled, unsure, added = fix_answers(d, gate, flags, out, add=not final, can_rewrite=flags.get("review-rewritten") is not True,
                                                  extra=extra, add_extra=not final and flags.get("review-extra") is not True)
    except ProviderError as e:
        out(f"    判斷問題在哪一邊時失敗：{e}")
        if extra:
            out(f"    要再判斷一次：python -m src run {d} --from ai_review --force --text claude")
        return 1
    if unsure:
        _log_redo(d, "unsure", [{"finding": x["finding"], "fix_in": "unsure", "reason": unsure_text(x)} for x in unsure])
        record_unsure(d, [{**x["finding"], "message": f"{x['finding'].get('message', '')}　拿不準：{unsure_text(x)}"} for x in unsure if x["extra"]])
    if extra:
        drop_unjudged(d)
    if gate and len(ruled) == len(gate) and not added:
        _rule_out_over_limit(d, ruled, out)
        if build_report(d, content).get("pending"):
            return _stop_for_waiting(d, content, out)
        _announce_report(d, content, out)
        return 0
    drop_blocked(d, [x["finding"] for x in ruled])         # 混著其他意見時，照規則不收的也不留成曾被擋的意見
    if final and talk:
        _log_redo(d, "stop", [{"finding": f, "fix_in": None, "reason": ""} for f in gate], limit="all")
        return stop()
    flags = {**flags, "force": True, **({"review-extra": True} if "extra" in added else {})}
    if added and not talk:                                 # 只補了 extra：不佔被擋時的那一輪
        once = {"review-rewritten": True, "review-final": flags.get("review-rewritten") is True} if gate else {}
        return run_stages(d, content, "ai_review", "ai_review", {**flags, **once}, out=out)
    if not talk:
        if gate:                                           # 被擋的意見只剩拿不準的（和照規則不收的）
            if ruled:
                _rule_out_over_limit(d, ruled, out)
            return stop()
        return _stop_for_waiting(d, content, out) if build_report(d, content).get("pending") else 0
    located = [{"finding": f, "fix_in": TRANSCRIPT, "reason": ""} for f in talk]
    if flags.get("review-rewritten") is True:
        _log_redo(d, "stop", located, limit="script")      # 對話已經重寫過 1 次（#302 review 建議 2：填空題停下也記）
        return stop()
    return _rewrite_for_review(d, content, flags, out, talk, {**flags, "review-rewritten": True}, located)


def _auto_replan(d, content, flags, out):
    """自動模式下 plan 回覆有程式抓得到的問題：把問題附在 prompt 後面，自動重寫 plan，最多 MAX_RETRIES 次。回傳結束碼。"""
    plan = next(s for s in STAGES if s["name"] == "plan")
    skeleton = read_json(d / "skeleton.json")
    fb = d / "prompts" / "plan.feedback.md"
    for n in range(1, MAX_RETRIES + 1):
        res = d / "responses" / "plan.json"
        problems = plan_problems(skeleton, read_json(res), limit_of(lambda n: read_json(d / n))) if res.exists() else []
        if not problems:
            return 1                                       # 不是這類問題，照原本的失敗處理
        fb.parent.mkdir(parents=True, exist_ok=True)
        fb.write_text(
            "## Your previous attempt was rejected by the automatic checker\n"
            "Return the complete corrected JSON (same format, JSON only).\n\n"
            "Problems:\n" + "\n".join(f"- {p}" for p in problems) + "\n\n"
            f"Your previous output was:\n{res.read_text(encoding='utf-8')}", encoding="utf-8")
        out(f"▶ plan  回覆有 {len(problems)} 個問題，自動重寫（第 {n} 次）")
        bak = _archive_response(d, plan)
        if bak:
            out(f"    舊回覆改名為 {bak.name}")
        code = run_step(generate_cmd, {"args": ["plan", str(d)], "flags": _gen_flags(flags, True), "content": content})
        if code == 0:
            fb.unlink()                                    # 已經改好，下次重跑 plan 不要再附上這段
            return 0
    out(f"    plan 已重寫 {MAX_RETRIES} 次還是有問題，停下來等你處理")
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
            if action == "blocked" and name == "ai_review":
                _list_open(d, content, out)
            if action == "stale":
                out(f"    要重做：python -m src run {d} --from {name} --until {name} --force")
            return 3 if action == "human" else 1
        out(f"▶ {name}  {reason}")
        if stage["kind"] == "ai":
            if action == "run" and force:
                bak = _archive_response(d, stage)
                if bak:
                    out(f"    舊回覆改名為 {bak.name}")
                (d / "prompts" / f"{stage['response']}.feedback.md").unlink(missing_ok=True)   # 重新來過，不要帶著上次的回饋
                reset_retries(d, stage["step"])            # 重寫次數重新算，登記新回覆時這一次也不算重寫（#297）
            code = run_step(generate_cmd, {"args": [stage["response"], str(d)], "flags": _gen_flags(flags, force), "content": content})
            if name == "plan" and code == 1 and is_auto(flags):
                code = _auto_replan(d, content, flags, out)
            if name == "ai_review" and code == 0:
                code = _review_gate(d, content, flags, out)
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


def _new_set(ctx):
    """run --new：抽一套新題並自動取名，回傳 (題組資料夾, 剩下要帶給流程的旗標)。"""
    from .nb_state import new_set
    from .paths import ref, sets_dir
    flags = ctx["flags"]
    given = {k: flags[k] for k in ("topic", "seed", "section", "variant") if isinstance(flags.get(k), str)}
    try:
        name = new_set(content=ctx["content"], select=False, **given)
    except (ValueError, RuntimeError) as e:
        raise StepError(str(e), 2)
    d = sets_dir() / name
    print(f"新題組：{ref(d)}", file=sys.stderr)
    return str(d), {k: v for k, v in flags.items() if k not in ("new", "topic", "seed", "section", "variant")}


def _run(ctx):
    args, flags = ctx["args"], ctx["flags"]
    if flags.get("new") is True and not args:
        d, flags = _new_set(ctx)
        args = [d]
    if not args:
        raise StepError(USAGE, 2)
    for k in ("from", "until"):
        if flags.get(k) is True:
            raise StepError(f"--{k} 需要步驟名稱（可用：{'、'.join(NAMES)}）", 2)
    code = run_stages(args[0], ctx["content"], flags.get("from"), flags.get("until"), flags, dry_run=flags.get("dry-run") is True, out=lambda m: print(m, file=sys.stderr))
    return {"exit_code": code}


run = Step(name="run", kind="command", needs=[], produces=[], run=_run)
