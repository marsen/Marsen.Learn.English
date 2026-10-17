"""每套題一個 meta.json：狀態、輸入雜湊、各階段產物的指紋、重寫次數。
規格第 12.1 節：上游改了，下游自動標為過期。"""
import hashlib
from datetime import datetime, timezone
from pathlib import Path

from .artifact import GENERATOR_VERSION, SCHEMA_VERSION, hash_of, make_artifact_info, stale_inputs
from .jsonio import dumps, read_json, read_text

MAX_RETRIES = 2
STATUS_ORDER = ["drawn", "planned", "scripted", "papered", "validated", "blind_passed", "reviewed", "voiced", "published"]
STEPS_DIR = Path(__file__).resolve().parent.parent / "steps"
FILES = {"skeleton": "skeleton.json", "plan": "plan.json", "script": "script.json", "paper": "paper.json", "check": "check.json", "ai_review": "ai_review.json"}


def iso(now=None):
    """ISO 8601 UTC，毫秒三位，結尾 Z。"""
    now = now or datetime.now(timezone.utc)
    return now.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{now.microsecond // 1000:03d}Z"


def prompt_hash(name):
    return hash_of(read_text(STEPS_DIR / name / "prompt.md"))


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
    at = iso(now)
    prev = meta["stages"].get(stage)
    base = {
        "skeleton": lambda: {"hash": c["skeleton"]},
        "plan": lambda: {"hash": c["plan"], "from": {"skeleton": c["skeleton"]}, "prompt": prompt_hash("plan")},
        "script": lambda: {"hash": c["script"], "from": {"plan": c["plan"]}, "prompt": prompt_hash("script")},
        "paper": lambda: {"hash": c["paper"], "from": {"skeleton": c["skeleton"]}},
        "validate": lambda: {"from": {"plan": c["plan"], "script": c["script"], "paper": c["paper"]}},
        "blind": lambda: {"from": {"plan": c["plan"], "script": c["script"], "paper": c["paper"], "check": c["check"]}, "prompt": prompt_hash("blind")},
        "ai_review": lambda: {"hash": c["ai_review"], "from": {"plan": c["plan"], "script": c["script"], "paper": c["paper"], "check": c["check"]}, "prompt": prompt_hash("ai_review")},
        "review": lambda: {"from": {"script": c["script"]}},
        "speak": lambda: {"from": {"script": c["script"], "paper": c["paper"]}, "audio": c["audio"]},
    }[stage]()
    v = meta["stages"].get("validate")
    # 驗證沒過、而被換掉的正是失敗當時的產物，才算一次「重寫」
    if stage in ("plan", "script") and prev and v and not v.get("ok") and (v.get("from") or {}).get(stage) == prev.get("hash"):
        meta["retries"][stage] += 1
    meta["stages"][stage] = {**base, **extra, "at": at, **({"edits": prev["edits"]} if prev and prev.get("edits") else {})}
    return meta


def retry_allowed(meta, stage):
    """這個階段還能不能再重寫？驗證失敗且已重寫滿 MAX_RETRIES 次就不行（要人工處理）。"""
    v = meta["stages"].get("validate")
    prev = meta["stages"].get(stage)
    failing = bool(v and not v.get("ok") and prev and (v.get("from") or {}).get(stage) == prev.get("hash"))
    return not (failing and meta["retries"][stage] >= MAX_RETRIES)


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
    s["at"] = iso(now)
    return meta


def check_chain(meta, set_, content):
    """逐階段檢查：ok / stale / missing / failed / warned。"""
    c = current_hashes(set_)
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
        if prompt_name and s.get("prompt") and s["prompt"] != prompt_hash(prompt_name):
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
    elif b.get("prompt") and b["prompt"] != prompt_hash("blind"):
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
    elif a.get("prompt") and a["prompt"] != prompt_hash("ai_review"):
        add("ai_review", "stale", "ai_review prompt 已改")
    else:
        add("ai_review", "ok")

    r = S.get("review")
    if not r:
        add("review", "missing")
    elif diff(r.get("from"), c):
        add("review", "stale", "逐字稿在審核後改過")
    else:
        add("review", "ok", (f"審核人 {r['by']}" + ("（AI 放行）" if r.get("kind") == "ai" else "")) if r.get("by") else "")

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
    deps = {"plan": ["skeleton"], "script": ["plan"], "paper": ["skeleton"], "validate": ["plan", "script", "paper"], "blind": ["validate"], "ai_review": ["validate"], "review": ["validate"], "speak": ["script", "paper"]}
    for o in out:
        if o["state"] not in ("ok", "warned"):
            continue
        bad = [u for u in deps.get(o["stage"], []) if by_stage[u]["state"] not in ("ok", "warned")]
        if bad:
            o["state"] = "stale"
            o["reason"] = f"上游 {'、'.join(bad)} 有問題"
    return out


def derive_status(chain):
    st = {o["stage"]: o["state"] for o in chain}
    status = "none"
    seq = [("drawn", st.get("skeleton") == "ok"), ("planned", st.get("plan") == "ok"), ("scripted", st.get("script") == "ok"),
           ("papered", st.get("paper") == "ok"), ("validated", st.get("validate") == "ok")]
    for name, ok in seq:
        if not ok:
            return status
        status = name
    if st.get("blind") == "ok":
        status = "blind_passed"
    if st.get("review") == "ok" and st.get("blind") in ("ok", "warned"):
        status = "reviewed"
        if st.get("speak") == "ok":
            status = "voiced"
    return status
