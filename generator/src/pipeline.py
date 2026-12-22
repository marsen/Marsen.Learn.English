"""AI 步驟（plan、script、blind）的共用流程：組 prompt、把回覆組回檔案並登記指紋、用文字提供者跑一步。
各步驟自己的 prompt 與組裝規則在 steps/<名稱>/ 底下；這裡只做通用的部分。"""
from pathlib import Path

from .core import blocked
from .core.artifact import hash_of
from .core.jsonio import read_json, write_json
from .core.events import usage_event
from .core.meta import MAX_RETRIES, current_hashes, has_meta, load_meta, read_set, retry_allowed, save_meta, stamp
from .core.report import gate_findings
from .errors import AssembleError, ProviderError, RetryLimitError
from .steps import AI_STEPS

# prompt 的種類（給 AI 的）與組回檔案的種類（盲答的回覆存成 check）
PROMPT_KINDS = list(AI_STEPS)
ASSEMBLE_KINDS = ["plan", "script", "check", "ai_review", "review_filter"]


def assemble_kind_of(prompt_kind):
    return "check" if prompt_kind == "blind" else prompt_kind


def _step_of_kind(kind):
    return AI_STEPS.get("blind" if kind == "check" else kind)


def build_prompt(kind, d, content):
    step = AI_STEPS.get(kind)
    if not step:
        raise ValueError(f"不認得的 prompt 種類：{kind}（可用：{'、'.join(PROMPT_KINDS)}）")
    d = Path(d)

    def load(n):
        return read_json(d / n)

    topic = next((t for t in content["topics"] if t["id"] == load("skeleton.json")["topic"]), None)
    if step.with_content:
        return step.prompt(load, topic, content["profile"], content=content, d=d)
    return step.prompt(load, topic, content["profile"])


def apply_response(d, kind, input, model="unspecified", mode="manual", force=False):
    """把 AI 的回覆（已解析的 JSON）組成題組檔案並登記。kind：plan | script | check。回傳寫入的檔案路徑。"""
    d = Path(d)
    step = _step_of_kind(kind)
    if not step:
        raise ValueError(f"不認得的種類：{kind}（可用：{'、'.join(ASSEMBLE_KINDS)}）")
    if step.retries and has_meta(d) and not retry_allowed(load_meta(d), step.name) and not force:
        raise RetryLimitError(f"已重寫 {MAX_RETRIES} 次仍未通過驗證，請人工處理（或加 --force）")

    def load(n):
        return read_json(d / n)

    data = step.assemble(load, input, d.name)
    file = d / step.produces
    write_json(file, data)
    if has_meta(d):
        meta = load_meta(d)
        set_ = read_set(d)
        stamp(meta, set_, step.stage, {"model": model, "mode": mode, **step.stage_extra})
        if kind == "ai_review":                    # 被擋的意見留下紀錄，之後重審沒報也要人確認（#309）
            s = meta["stages"]["ai_review"]
            blocked.record(meta, gate_findings(data), s["hash"], current_hashes(set_), s["at"])
        save_meta(d, meta, set_)
    return file


def mark_applied(d, kind, data):
    """記下「這份回覆已經套用過了」（回覆內容的雜湊，存在 meta.json 的 applied），run 用它判斷回覆檔是不是新放進來的。"""
    if not has_meta(d):
        return
    meta = load_meta(d)
    meta.setdefault("applied", {})[kind] = hash_of(data)
    save_meta(d, meta, read_set(d))


def run_text_step(provider, kind, d, content, model=None, force=False):
    """用「文字提供者」跑一步：組 prompt → 交給提供者 → 有回覆就組回檔案；還在等（人工模式）就回報要做什麼。
    回傳的 event 是這次的用量（見 usage_event）；失敗時掛在例外的 event 上，一樣會記下來（失敗也花了 token）。"""
    step = AI_STEPS.get(kind)
    reply = step.local(lambda n: read_json(Path(d) / n)) if step and step.local else None
    if reply is not None:                     # 不用問 AI（例如篩選時沒有 info 級的意見）：不呼叫、不花 token，照樣登記
        file = apply_response(d, assemble_kind_of(kind), reply, model="none", mode="program", force=force)
        return {"status": "done", "file": file, "provider": "program", "event": {"usage": None, "local": True}}
    prompt = build_prompt(kind, d, content)
    try:
        out = provider["generate"](kind, prompt, d)
    except ProviderError as e:
        e.event = usage_event(kind, d, e.event) if e.event else None
        raise
    event = usage_event(kind, d, out.get("event"))
    if out["status"] == "pending":
        return {**out, "event": event}
    try:
        file = apply_response(d, assemble_kind_of(kind), out["data"], model=out.get("model") or model or provider["name"], mode=provider["name"], force=force)
    except (AssembleError, RetryLimitError) as e:
        e.event = event
        raise
    mark_applied(d, kind, out["data"])
    return {"status": "done", "file": file, "provider": provider["name"], "event": event}
