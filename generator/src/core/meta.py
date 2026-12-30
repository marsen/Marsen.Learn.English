"""每套題一個 meta.json：狀態、輸入雜湊、各階段產物的指紋、重寫次數。
規格第 12.1 節：上游改了，下游自動標為過期。"""
import hashlib
from datetime import datetime, timezone
from pathlib import Path

from . import blocked
from .artifact import GENERATOR_VERSION, SCHEMA_VERSION, hash_of, make_artifact_info, stale_inputs
from .jsonio import dumps, read_json, read_text
from .notes import paper_from_plan
from .prompt_kit import prompt_key, section_of, step_prompt_file

MAX_RETRIES = 2
# 選擇題被 AI 審稿擋下後，一次 run 最多自動重抽 plan、重寫稿子各幾次（#302，Marsen 2026-11-27 核可各 1 次）
REVIEW_REDO_LIMIT = {"plan": 1, "script": 1}
STATUS_ORDER = ["drawn", "planned", "scripted", "papered", "validated", "blind_passed", "ai_reviewed", "voiced", "bundled"]
FILES = {"skeleton": "skeleton.json", "plan": "plan.json", "script": "script.json", "paper": "paper.json", "check": "check.json", "ai_review": "ai_review.json", "review_filter": "review_filter.json", "answer_fix": "answer_fix.json", "voice": "voice.json"}


def iso(now=None):
    """ISO 8601 UTC，毫秒三位，結尾 Z。"""
    now = now or datetime.now(timezone.utc)
    return now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def prompt_hash(name, section=1):
    """指示檔的指紋；檔名由 step_prompt_file 決定，和步驟實際讀的是同一個檔。"""
    return hash_of(read_text(step_prompt_file(name, section)))


def section_of_set(set_):
    """這套題是雅思聽力的哪個 section（見 section_of）。"""
    return section_of(set_.get("skeleton"))


def audio_fingerprint(d):
    """錄音（full.mp3）與時間軸（timing.json）的指紋；少一個就是 None。用內容算，不看修改時間。"""
    mp3, timing = Path(d) / "audio" / "full.mp3", Path(d) / "audio" / "timing.json"
    if not (mp3.exists() and timing.exists()):
        return None
    return hash_of({"mp3": hashlib.sha256(mp3.read_bytes()).hexdigest()[:16], "timing": hash_of(read_json(timing))})


def read_set(d):
    d = Path(d)
    s = {k: (read_json(d / f) if (d / f).exists() else None) for k, f in FILES.items()}
    s["audio"] = audio_fingerprint(d)
    return s


def _h(obj):
    return None if obj is None else hash_of(obj)


def current_hashes(set_):
    return {**{k: _h(set_.get(k)) for k in FILES}, "audio": set_.get("audio")}


def meta_path(d):
    return Path(d) / "meta.json"


def has_meta(d):
    return meta_path(d).exists()


def load_meta(d):
    return read_json(meta_path(d))


def save_meta(d, meta, set_, now=None, content=None):
    meta["updated_at"] = iso(now)
    meta["status"] = derive_status(check_chain(meta, set_, content))
    meta_path(d).write_text(dumps(meta) + "\n", encoding="utf-8")
    return meta


def new_meta(d, skeleton, now=None):
    t = iso(now)
    return {
        "set_id": Path(d).name, "seed": skeleton["seed"], "status": "drawn",
        "created_at": t, "updated_at": t,
        "schema_version": SCHEMA_VERSION, "generator_version": GENERATOR_VERSION,
        "inputs": ((skeleton.get("artifact") or {}).get("inputs")) or {},
        "retries": {"plan": 0, "script": 0}, "stages": {},
    }


def stamp(meta, set_, stage, extra=None, now=None):
    """登記某個階段的產物。extra：model、mode、by、note 等；回傳 meta。"""
    extra = extra or {}
    c = current_hashes(set_)
    sec = prompt_key(set_.get("skeleton"))
    at = iso(now)
    prev = meta["stages"].get(stage)
    base = {
        "skeleton": lambda: {"hash": c["skeleton"]},
        "plan": lambda: {"hash": c["plan"], "from": {"skeleton": c["skeleton"]}, "prompt": prompt_hash("plan", sec)},
        "script": lambda: {"hash": c["script"], "from": {"plan": c["plan"]}, "prompt": prompt_hash("script", sec)},
        # 單選、配對和 AI 寫筆記表（#405）的題目卷是從 plan 組出來的，plan 變了題目卷就過期；其他填空的題目卷只看骨架
        "paper": lambda: {"hash": c["paper"], "from": {"skeleton": c["skeleton"], **({"plan": c["plan"]} if paper_from_plan(set_.get("skeleton")) else {})}},
        "validate": lambda: {"from": {"plan": c["plan"], "script": c["script"], "paper": c["paper"]}},
        "blind": lambda: {"from": {"plan": c["plan"], "script": c["script"], "paper": c["paper"], "check": c["check"]}, "prompt": prompt_hash("blind", sec)},
        "ai_review": lambda: {"hash": c["ai_review"], "from": {"plan": c["plan"], "script": c["script"], "paper": c["paper"], "check": c["check"], "answer_fix": c["answer_fix"]}, "prompt": prompt_hash("ai_review", sec)},
        # 篩選 AI 意見（#278）：只看審稿結果；計分規則讀的是 ai_review 的指示檔，那邊改了 ai_review 先過期，篩選再跟著過期
        "review_filter": lambda: {"hash": c["review_filter"], "from": {"ai_review": c["ai_review"]}, "prompt": prompt_hash("review_filter", sec)},
        "speak": lambda: {"from": {"script": c["script"], "paper": c["paper"], "voice": c["voice"]}, "audio": c["audio"]},
    }[stage]()
    v = meta["stages"].get("validate")
    redo = _take_redo(meta, stage)
    # 驗證沒過、而被換掉的正是失敗當時的產物，才算一次「重寫」；用 --force 重做的那一次不算（#297，見 reset_retries）
    if stage in ("plan", "script") and not redo and prev and v and not v.get("ok") and (v.get("from") or {}).get(stage) == prev.get("hash"):
        meta["retries"][stage] += 1
    meta["stages"][stage] = {**base, **extra, "at": at, **({"edits": prev["edits"]} if prev and prev.get("edits") else {})}
    return meta


def count_rewrite(d, stage):
    """AI 審稿擋下後自動重寫也算一次重寫（驗證沒過的重寫在 stamp 裡算）。只動次數，不重算進度。"""
    if not has_meta(d):
        return
    meta = load_meta(d)
    meta["retries"][stage] += 1
    meta.setdefault("review_rewrites", {}).setdefault(stage, 0)
    meta["review_rewrites"][stage] += 1                    # 另記一份：驗證沒過的重寫上限不扣這幾次
    meta_path(d).write_text(dumps(meta) + "\n", encoding="utf-8")


def record_over_limit(d, entries):
    """記下照規則不收的審稿意見（#309：AI 建議的寫法只因為超字數不能補）。報告的 gate 依此排除這幾條；
    記在這次審稿的紀錄裡，重新審稿時 stamp 會換掉這筆，跟 accept ai_review 的 released 一樣。不算曾被擋下。不重算進度。"""
    meta = load_meta(d)
    record = meta["stages"]["ai_review"]
    record["over_limit"] = entries
    blocked.drop(meta, entries, record.get("hash"))
    meta_path(d).write_text(dumps(meta) + "\n", encoding="utf-8")


def drop_blocked(d, findings):
    """混著其他意見時，照規則不收的那幾條也不留成曾被擋的意見（#309）。只動 review_blocked，不重算進度。"""
    if not findings or not has_meta(d):
        return
    meta = load_meta(d)
    blocked.drop(meta, findings, ((meta.get("stages") or {}).get("ai_review") or {}).get("hash"))
    meta_path(d).write_text(dumps(meta) + "\n", encoding="utf-8")


def record_unsure(d, findings):
    """審稿 info 級、盲答寫出的寫法拿不準能不能收：跟被擋的意見一樣記著等人確認（#421）。不重算進度。"""
    if not findings or not has_meta(d):
        return
    meta = load_meta(d)
    review = ((meta.get("stages") or {}).get("ai_review") or {}).get("hash")
    blocked.record(meta, findings, review, blocked.basis_of(read_set(d)), iso())
    meta_path(d).write_text(dumps(meta) + "\n", encoding="utf-8")


def drop_unjudged(d):
    """這次審稿的寫法都判斷過了，上次因為 AI 呼叫失敗記下的不用再等人（#421）。不重算進度。"""
    if not has_meta(d) or not any(x.get("unjudged") for x in blocked.open_items(load_meta(d))):
        return
    meta = load_meta(d)
    blocked.drop_unjudged(meta)
    meta_path(d).write_text(dumps(meta) + "\n", encoding="utf-8")


def reset_retries(d, stage):
    """用 --force 重做某一步時，這一步的重寫次數（含審稿擋下的那幾次）歸零，並記下「這一步在重做」：
    之後登記新產物時（自動模式馬上、手動模式等人貼完再 run）不把「換掉驗證沒過的舊稿」算成一次重寫。
    只動次數，不重算進度。"""
    if not has_meta(d):
        return
    meta = load_meta(d)
    if stage not in meta.get("retries", {}):
        return
    meta["retries"][stage] = 0
    (meta.get("review_rewrites") or {}).pop(stage, None)
    meta.setdefault("redo", {})[stage] = True
    meta_path(d).write_text(dumps(meta) + "\n", encoding="utf-8")


def _take_redo(meta, stage):
    """這一步是不是 --force 重做的那一次；看過就清掉，之後的重寫照常算。"""
    redo = meta.get("redo")
    if not isinstance(redo, dict) or stage not in redo:
        return False
    redo.pop(stage)
    if not redo:
        meta.pop("redo")
    return True


def retry_allowed(meta, stage):
    """這個階段還能不能再重寫？驗證失敗且已重寫滿 MAX_RETRIES 次就不行（要人工處理）。"""
    v = meta["stages"].get("validate")
    prev = meta["stages"].get(stage)
    failing = bool(v and not v.get("ok") and prev and (v.get("from") or {}).get(stage) == prev.get("hash"))
    used = meta["retries"][stage] - (meta.get("review_rewrites") or {}).get(stage, 0)
    return not (failing and used >= MAX_RETRIES)


def _current_inputs(set_, content):
    topic = next((t for t in content["topics"] if t["id"] == set_["skeleton"]["topic"]), None)
    return make_artifact_info(topic, content["recipes"], content["profile"])["inputs"]


def _stale_now(meta, set_, content):
    topic = next((t for t in content["topics"] if t["id"] == set_["skeleton"]["topic"]), None)
    return stale_inputs({"inputs": meta.get("inputs")}, topic, content["recipes"], content["profile"])


def accept(meta, set_, stage, note, now=None, content=None):
    """人工改了檔案之後，用這個重新認可，並留下紀錄；下游因指紋不符自動過期。"""
    s = meta["stages"].get(stage)
    if not s:
        raise ValueError(f"{stage} 還沒有登記過，不能 accept")
    c = current_hashes(set_)
    s["edits"] = [*(s.get("edits") or []), {"at": iso(now), "note": note, "from_hash": s.get("hash")}]
    s["hash"] = c[stage]
    if stage == "skeleton":
        if not content:
            raise ValueError("accept skeleton 需要目前的內容（主題、配方、設定）")
        meta["inputs"] = {**(meta.get("inputs") or {}), **_current_inputs(set_, content)}
    if stage == "plan":
        s["from"] = {"skeleton": c["skeleton"]}
    if stage == "script":
        s["from"] = {"plan": c["plan"]}
    if stage in ("plan", "script"):
        s["prompt"] = prompt_hash(stage, prompt_key(set_.get("skeleton")))   # 人認可的是「這份產物符合現在的指示」，指示改過也一併記下新指紋
    if stage == "ai_review":
        s["released"] = True                                   # 人看過，放行這次的審稿結果；重新審稿時 stamp 會換掉這筆
        blocked.release(meta, note, iso(now))                  # 曾被擋、還沒關的意見一起關掉（#309）
    _take_redo(meta, stage)                                    # 人認可的這份就是重做的結果，之後的重寫照常算（#297）
    s["at"] = iso(now)
    return meta


def check_chain(meta, set_, content):
    """逐階段檢查：ok / stale / missing / failed / warned。"""
    c = current_hashes(set_)
    sec = prompt_key(set_.get("skeleton"))
    out = []

    def add(stage, state, reason=""):
        out.append({"stage": stage, "state": state, "reason": reason})

    S = meta["stages"]

    def diff(frm, now):
        return [k for k in (frm or {}) if frm[k] != now.get(k)]

    # skeleton
    if c["skeleton"] is None:
        add("skeleton", "missing")
    elif S.get("skeleton") and S["skeleton"].get("hash") != c["skeleton"]:
        add("skeleton", "stale", "檔案被改過，未經 accept")
    elif content and _stale_now(meta, set_, content):
        add("skeleton", "stale", f"輸入已改：{'、'.join(_stale_now(meta, set_, content))}")
    else:
        add("skeleton", "ok")

    def simple(stage, prompt_name=None):
        s = S.get(stage)
        if not s or c[stage] is None:
            return add(stage, "missing")
        if s.get("hash") != c[stage]:
            return add(stage, "stale", "檔案被改過，未經 accept")
        d = diff(s.get("from"), c)
        if d:
            return add(stage, "stale", f"上游已變：{'、'.join(d)}")
        if prompt_name and s.get("prompt") and s["prompt"] != prompt_hash(prompt_name, sec):
            return add(stage, "stale", f"{prompt_name} prompt 已改")
        add(stage, "ok", "prompt 版本未記錄" if prompt_name and not s.get("prompt") else "")

    simple("plan", "plan")
    simple("script", "script")
    simple("paper")

    v = S.get("validate")
    if not v:
        add("validate", "missing")
    elif diff(v.get("from"), c):
        add("validate", "stale", f"上游已變：{'、'.join(diff(v.get('from'), c))}")
    elif not v.get("ok"):
        add("validate", "failed", f"擋 {v.get('block')} 項")
    else:
        add("validate", "ok", f"警示 {v['warn']} 項" if v.get("warn") else "")

    b = S.get("blind")
    if not b:
        add("blind", "missing")
    elif diff(b.get("from"), c):
        add("blind", "stale", f"上游已變：{'、'.join(diff(b.get('from'), c))}")
    elif b.get("prompt") and b["prompt"] != prompt_hash("blind", sec):
        add("blind", "stale", "blind prompt 已改")
    elif b.get("warnings") is None:
        add("blind", "missing", "尚未比對（跑 blind）")
    elif b["warnings"] > 0:
        add("blind", "warned", f"警示 {b['warnings']} 項")
    else:
        add("blind", "ok")

    a = S.get("ai_review")
    if not a or c["ai_review"] is None:
        add("ai_review", "missing")
    elif a.get("hash") != c["ai_review"]:
        add("ai_review", "stale", "檔案被改過")
    elif diff(a.get("from"), c):
        add("ai_review", "stale", f"上游已變：{'、'.join(diff(a.get('from'), c))}")
    elif a.get("prompt") and a["prompt"] != prompt_hash("ai_review", sec):
        add("ai_review", "stale", "ai_review prompt 已改")
    else:
        add("ai_review", "ok")

    simple("review_filter", "review_filter")         # 舊題組沒有這一步：missing，不影響進度（不在 STATUS_ORDER 裡）

    sp = S.get("speak")
    if not sp:
        add("speak", "missing", "有錄音但沒登記（舊題組，重錄即可）" if c["audio"] else "")
    elif diff(sp.get("from"), c):
        add("speak", "stale", f"上游已變：{'、'.join(diff(sp.get('from'), c))}")
    elif c["audio"] is None or sp.get("audio") != c["audio"]:
        add("speak", "stale", "錄音檔被改過或不見了")
    else:
        add("speak", "ok")

    # 上游不是 ok，下游即使指紋對得上也要標「上游過期」
    by_stage = {o["stage"]: o for o in out}
    deps = {"plan": ["skeleton"], "script": ["plan"], "paper": ["skeleton"], "validate": ["plan", "script", "paper"], "blind": ["validate"], "ai_review": ["validate"], "review_filter": ["ai_review"], "speak": ["script", "paper"]}
    for o in out:
        if o["state"] not in ("ok", "warned"):
            continue
        bad = [u for u in deps.get(o["stage"], []) if by_stage[u]["state"] not in ("ok", "warned")]
        if bad:
            o["state"] = "stale"
            o["reason"] = f"上游 {'、'.join(bad)} 有問題"
    return out


def derive_status(chain):
    """一條龍的進度：依序走，停在第一個還沒完成的階段之前（只回傳「走到哪一步」，不是一堆狀態）。"""
    st = {o["stage"]: o["state"] for o in chain}
    seq = [("drawn", ("ok",), "skeleton"), ("planned", ("ok",), "plan"), ("scripted", ("ok",), "script"),
           ("papered", ("ok",), "paper"), ("validated", ("ok", "warned"), "validate"),
           ("blind_passed", ("ok", "warned"), "blind"), ("ai_reviewed", ("ok",), "ai_review"), ("voiced", ("ok",), "speak")]
    status = "none"
    for name, good, stage in seq:
        if st.get(stage) not in good:
            break
        status = name
    return status