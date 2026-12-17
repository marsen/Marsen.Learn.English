"""出題花了多少：從 events.jsonl 的 generate 事件（每次呼叫 AI 一行）算 token 與估計費用。
一套題組、完整考卷（各段分開列再加總）、或 CSV（一行一次呼叫）。
舊的事件沒有 usage 欄位、手動模式記 usage: null：算「沒有記錄」，不當成 0。
只算真的呼叫 AI 的事件：手動模式等人貼回覆（code 3）不算；沿用 responses/<kind>.json 的（reused: true）沒呼叫 AI，另列「沿用」。
估計費用是 claude 照牌價算的；訂閱方案實際扣的是用量額度。
"""
import csv
import io
import shlex
import unicodedata
from pathlib import Path

from .events import read_events
from .jsonio import read_json
from .meta import read_set, section_of_set

TOKENS = ("input", "cache_write", "cache_read", "output")
ORDER = ("plan", "script", "blind", "ai_review", "review_filter", "answer_fix", "choice_fix", "listen")
NO_RECORD = "沒有記錄"
CSV_FIELDS = ["at", "set_id", "section", "kind", "attempt", "code", "reused", *TOKENS, "cost_usd", "seconds", "api_seconds", "model", "prompt_hash", "claude_version", "claude_args",
              "cache_write_5m", "cache_write_1h", "claude_env"]


def _section(d):
    try:
        return section_of_set(read_set(d))
    except (OSError, ValueError, KeyError, TypeError):
        return None


PENDING = 3          # 手動模式：prompt 寫好了，等人貼回覆（還沒有 AI 回覆）


def calls(d):
    """題組裡每次呼叫 AI（generate 事件）一筆，照時間順序；attempt 是同一步真的呼叫的第幾次。usage 是 None 表示沒有記錄。
    等人貼回覆的事件不列；沿用舊回覆的列出來但 reused 為 True、attempt 為 None（沒呼叫 AI）。"""
    d = Path(d)
    seen, out = {}, []
    for e in read_events(d):
        if e.get("step") != "generate" or not e.get("kind") or e.get("code") == PENDING or e.get("local") is True:   # local：不用問 AI 就有答案（#278 篩選沒有 info 級意見），沒呼叫
            continue
        kind, reused = e["kind"], e.get("reused") is True
        if not reused:
            seen[kind] = seen.get(kind, 0) + 1
        u = e.get("usage") if isinstance(e.get("usage"), dict) else None
        out.append({"at": e.get("at"), "set_id": d.name, "kind": kind, "attempt": None if reused else seen[kind], "reused": reused,
                    "code": e.get("code"), "seconds": e.get("seconds"),
                    "usage": u, "mode": e.get("mode"), "prompt_hash": e.get("prompt_hash"), "claude_version": e.get("claude_version"),
                    "claude_args": e.get("claude_args"), "claude_env": e.get("claude_env")})
    return out


def _empty():
    return {"runs": 0, "reused": 0, "recorded": 0, "failed": 0, "seconds": 0.0, **{k: 0 for k in TOKENS}, "cost_usd": 0.0}


def _add(rows, c):
    r = rows.setdefault(c["kind"], _empty())
    if c["reused"]:
        r["reused"] += 1
        return
    r["runs"] += 1
    r["failed"] += 1 if c["code"] not in (0, 3, None) else 0
    r["seconds"] += c["seconds"] or 0
    if c["usage"]:
        r["recorded"] += 1
        for k in (*TOKENS, "cost_usd"):
            r[k] += c["usage"].get(k) or 0


def tally(cs):
    """一串呼叫 → 每一步的加總（dict，照流程順序）＋合計。"""
    rows = {}
    for c in cs:
        _add(rows, c)
    rows = {k: rows[k] for k in sorted(rows, key=lambda k: (ORDER.index(k) if k in ORDER else len(ORDER), k))}
    total = _empty()
    for r in rows.values():
        for k in total:
            total[k] += r[k]
    return {"steps": rows, "total": total}


def _num(n):
    return f"{n:,}"


def _ljust(text, width):
    """照畫面寬度補空白：中文字佔兩格。"""
    w = sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in text)
    return text + " " * max(0, width - w)


def _line(name, r, total=False):
    cells = [_ljust(name, 12), str(r["runs"]).rjust(4)]
    if r["recorded"]:
        cells += [_num(r[k]).rjust(10) for k in TOKENS] + [f"${r['cost_usd']:.3f}".rjust(9)]
    else:
        cells += ["-".rjust(10)] * len(TOKENS) + ["-".rjust(9)]
    cells.append(str(round(r["seconds"])).rjust(6))
    notes = [NO_RECORD] if r["runs"] and not r["recorded"] else []
    if r["runs"] > 1 and not total:
        notes.append(f"含 {r['runs'] - 1} 次重做")
    if r["failed"]:
        notes.append(f"{r['failed']} 次失敗")
    if r["recorded"] and r["recorded"] < r["runs"]:
        notes.append(f"{r['runs'] - r['recorded']} 次{NO_RECORD}")
    if r["reused"]:
        notes.append(f"{r['reused']} 次沿用舊回覆，沒呼叫 AI")
    return " ".join(cells) + (f"  （{'，'.join(notes)}）" if notes else "")


HEADER = "步驟         次數       輸入     快取寫     快取讀       輸出  估計費用   秒數"


def format_table(t):
    if not t["steps"]:
        return f"還沒有呼叫 AI 的記錄（{NO_RECORD}）"
    return "\n".join([HEADER, *(_line(k, r) for k, r in t["steps"].items()), _line("合計", t["total"], total=True)])


FOOTNOTE = "（估計費用是 claude 照牌價算的估計值；訂閱方案實際扣的是用量額度。輸入 = 沒吃到快取的部分）"


def format_set(d):
    d = Path(d)
    sec = _section(d)
    return f"{d.name}" + (f"（Section {sec}）" if sec else "") + "\n" + format_table(tally(calls(d))) + "\n\n" + FOOTNOTE


def exam_sets(path):
    """完整考卷的四段題組資料夾：讀考卷檔裡記的各段來源，不看考卷編號的格式。
    合成的工作資料夾（results/exams/<id>/exam.json 的 sections[].set_dir），或成品（set.json 的 sections[].source_set_id，到 sets_dir 找）。
    不是完整考卷回傳 None。"""
    from ..paths import sets_dir
    p = Path(path)
    manifest, out = p / "exam.json", p / "set.json"
    if manifest.exists():
        secs = read_json(manifest).get("sections") or []
        if secs and all(s.get("set_dir") for s in secs):
            return [(s.get("section"), _local(Path(s["set_dir"]), sets_dir())) for s in secs]
    if out.exists():
        secs = read_json(out).get("sections")
        if isinstance(secs, list) and secs and all(s.get("source_set_id") for s in secs):
            return [(s.get("ielts_section"), sets_dir() / s["source_set_id"]) for s in secs]
    return None


def _local(d, sets):
    """exam.json 記的是合成當時的絕對路徑；在別的 worktree 合成、那邊清掉後就不在了，退回本機 sets 資料夾的同名題組。"""
    return d if d.exists() or not (sets / d.name).exists() else sets / d.name


def format_exam(path, sets):
    parts, every = [], []
    for sec, d in sets:
        cs = calls(d) if (d / "meta.json").exists() else None
        title = f"Section {sec}：{d.name}"
        if cs is None:
            parts.append(f"{title}\n  找不到題組資料夾 {d}（{NO_RECORD}）")
            continue
        every += cs
        parts.append(f"{title}\n{format_table(tally(cs))}")
    own = calls(path)              # 考卷工作資料夾自己的事件：聽錄音作答（#307）不寫進各段題組資料夾
    if own:
        every += own
        parts.append(f"完整考卷本身\n{format_table(tally(own))}")
    parts.append(f"整份考卷合計（{len(sets)} 段{'＋完整考卷本身' if own else ''}）\n{format_table(tally(every))}")
    return f"{Path(path).name}\n\n" + "\n\n".join(parts) + "\n\n" + FOOTNOTE


def _env_text(env):
    """事件記的 claude_env（這次特別帶給 claude 的環境變數）→ CSV 一格：A=1 B=2；沒帶是 "-"，舊事件沒記錄留空。"""
    if not isinstance(env, dict):
        return None
    return " ".join(f"{k}={v}" for k, v in sorted(env.items())) or "-"


def to_csv(dirs):
    """一行一次呼叫；沒有記錄的 token 欄留空。"""
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=CSV_FIELDS, lineterminator="\n")
    w.writeheader()
    for d in dirs:
        sec = _section(d)
        for c in calls(d):
            u = c["usage"] or {}
            args = c["claude_args"]
            w.writerow({"at": c["at"], "set_id": c["set_id"], "section": sec, "kind": c["kind"], "attempt": c["attempt"], "code": c["code"],
                        "reused": "yes" if c["reused"] else "",
                        **{k: u.get(k) for k in (*TOKENS, "cost_usd", "api_seconds", "model")}, "seconds": c["seconds"],
                        "prompt_hash": c["prompt_hash"], "claude_version": c["claude_version"],
                        "claude_args": shlex.join(args) if isinstance(args, list) else args,   # shlex：空字串參數（--tools ""）印成 ''，看得出來
                        "cache_write_5m": u.get("cache_write_5m"), "cache_write_1h": u.get("cache_write_1h"),
                        "claude_env": _env_text(c["claude_env"])})
    return buf.getvalue()
