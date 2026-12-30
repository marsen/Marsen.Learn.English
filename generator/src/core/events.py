"""事件記錄：每個題組一個 events.jsonl，每次執行一步就追加一行（時間、步驟、結果、耗時、模式、模型）。
只追加、不改寫；用來統計「自動模式值不值得信任」：驗證重寫率、盲答警示率、審稿放行率、每步耗時。
"""
import json
import time
from collections import Counter, defaultdict
from pathlib import Path

from ..errors import ProviderError
from .jsonio import read_json
from .meta import iso, prompt_hash
from .prompt_kit import prompt_key

FILE = "events.jsonl"
REVIEW_REDO = "review_redo"      # AI 審稿擋下後的自動處理：redo 是 plan（重抽）｜script（重寫）｜stop（到上限停下）（#302）｜over_limit（超字數照規則不收，放行，#309）｜unsure（拿不準能不能收，等人，#421）
# 這些指令只是檢視或輔助，不記
SKIP = {"run", "status", "prompt", "assemble", "preview", "stamp", "exam", "stats", "topic-usage", "notes-compare", "slices", "studio", "recheck", "audition"}      # exam、stats、topic-usage 只讀題組資料夾，不在裡面留記錄；recheck 一次改很多套，紀錄寫在 takes.json 的 rechecked；audition（#327 試聽）不改題組


def log_event(d, step, code, seconds, need_meta=True, **extra):
    """追加一筆事件。題組還沒有 meta.json 就不記；寫不進去也不能影響流程。
    need_meta=False 給完整考卷的工作資料夾用（沒有 meta.json，聽錄音作答的用量記在那裡，#307）。"""
    d = Path(d)
    if need_meta and not (d / "meta.json").exists():
        return
    # usage 是 None 也要記（沒呼叫 AI、手動模式：報告寫「沒有記錄」），其他欄位是 None 就不記
    row = {"at": iso(), "step": step, "code": code, "seconds": round(seconds, 1), **{k: v for k, v in extra.items() if v is not None or k == "usage"}}
    try:
        with open(d / FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass


def usage_event(kind, d, event):
    """要記進 events.jsonl 的用量欄位：提供者給的（usage、claude_version、claude_args）加上這一步 prompt 的指紋。
    提供者沒給（手動模式）就是 usage: null。section 和步驟讀檔用同一個來源（骨架，prompt_key），記的才是實際讀的那個檔（#304）。"""
    event = {"usage": None, **(event or {})}
    try:
        sk = Path(d) / "skeleton.json"
        event["prompt_hash"] = prompt_hash(kind, prompt_key(read_json(sk) if sk.exists() else None))
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return event


def logged_generate(provider, kind, prompt, d, flags):
    """問 AI，並像 generate 一樣在 events.jsonl 記一行（含用量）。給不經過 runner 的呼叫用（answer_fix、choice_fix），不記就漏算這次呼叫。"""
    t0 = time.time()
    who = {"kind": kind, "mode": flags.get("text") if isinstance(flags.get("text"), str) else "manual", "model": flags.get("model") if isinstance(flags.get("model"), str) else None}
    try:
        r = provider["generate"](kind, prompt, d)
    except ProviderError as e:
        log_event(d, "generate", 1, time.time() - t0, **who, **(usage_event(kind, d, e.event) if e.event else {}))
        raise
    log_event(d, "generate", 0 if r.get("status") == "done" else 3, time.time() - t0, **who, **usage_event(kind, d, r.get("event")))
    return r


def read_events(d):
    f = Path(d) / FILE
    if not f.exists():
        return []
    rows = []
    for line in f.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue          # 壞掉的一行（例如寫到一半被中斷）略過
    return rows


def summarize(sets_dir):
    """掃過所有題組，回傳統計 dict。"""
    sets = [p.parent for p in sorted(Path(sets_dir).glob("*/meta.json"))]
    steps = defaultdict(lambda: {"runs": 0, "fail": 0, "seconds": 0.0})
    modes = Counter()
    rules = Counter()
    rewrites = blind_total = blind_warned = 0
    redo = Counter()
    reviewed = 0
    per_set = []
    for d in sets:
        ev = read_events(d)
        meta = read_json(d / "meta.json")
        for e in ev:
            if e["step"] == REVIEW_REDO:                   # 不是步驟，是審稿擋下後的處理（#302），另外算
                redo[e.get("redo")] += 1
                continue
            s = steps[e["step"]]
            s["runs"] += 1
            s["fail"] += 1 if e.get("code") not in (0, None) and not (e["step"] in ("generate", "blind") and e["code"] == 3) else 0
            s["seconds"] += e.get("seconds", 0)
            if e["step"] == "generate" and e.get("mode"):
                modes[f"{e['mode']} / {e.get('model') or '-'}"] += 1
            for r in e.get("rules") or []:
                rules[r] += 1
        gen_script = [e for e in ev if e["step"] == "generate" and e.get("kind") == "script" and e.get("code") == 0]
        rewrites += max(0, len(gen_script) - 1)
        b = (meta.get("stages") or {}).get("blind") or {}
        if b.get("warnings") is not None:
            blind_total += 1
            blind_warned += 1 if b["warnings"] else 0
        if "ai_review" in (meta.get("stages") or {}):
            reviewed += 1
        per_set.append({"id": d.name, "status": meta.get("status"), "events": len(ev), "seconds": round(sum(e.get("seconds", 0) for e in ev))})
    return {"sets": len(sets), "per_set": per_set, "steps": {k: v for k, v in steps.items()}, "modes": dict(modes), "rules": dict(rules),
            "script_rewrites": rewrites, "blind_compared": blind_total, "blind_warned": blind_warned, "reviewed": reviewed,
            "review_replans": redo["plan"], "review_rewrites": redo["script"], "review_stops": redo["stop"],
            "review_over_limit": redo["over_limit"]}


def format_summary(s):
    if not s["sets"]:
        return "還沒有題組。"
    lines = [f"題組 {s['sets']} 套；AI 審稿 {s['reviewed']} 套；逐字稿自動／手動重寫共 {s['script_rewrites']} 次",
             f"盲答比對 {s['blind_compared']} 套，有警示 {s['blind_warned']} 套" + (f"（{s['blind_warned'] * 100 // s['blind_compared']}%）" if s["blind_compared"] else "")]
    if s["review_replans"] or s["review_rewrites"] or s["review_stops"] or s["review_over_limit"]:
        lines.append(f"AI 審稿擋下後：重抽 plan {s['review_replans']} 次、重寫逐字稿 {s['review_rewrites']} 次、到上限停下 {s['review_stops']} 次、"
                     f"超字數照規則不收放行 {s['review_over_limit']} 次")
    if s["steps"]:
        lines += ["", "步驟            次數  失敗  平均秒數"]
        for k, v in sorted(s["steps"].items()):
            lines.append(f"{k.ljust(14)}{str(v['runs']).rjust(5)}{str(v['fail']).rjust(6)}{str(round(v['seconds'] / v['runs'])).rjust(9)}")
    if s["modes"]:
        lines += ["", "AI 回覆來源：" + "、".join(f"{k} {n} 次" for k, n in sorted(s["modes"].items()))]
    if s["rules"]:
        lines += ["", "驗證最常觸發的規則：" + "、".join(f"{k} ×{n}" for k, n in sorted(s["rules"].items(), key=lambda kv: -kv[1])[:8])]
    lines += ["", "（只統計開始記錄之後的執行；舊題組沒有事件）"]
    return "\n".join(lines)
