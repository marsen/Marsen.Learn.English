"""recheck（#329、#331、#340、#356、#348）：照現在的錄音檢查規則重新判已錄好的片段。錄音不動、不重錄、不呼叫任何 AI（不花 token）。

錄音檢查的規則改過之後（#291 語速上限 215 → 260；#348 語速上限 260 → 285 → 310、下限 100 → 85；#331 英美拼法 licence／license 不算漏字；#340 引號、#356 OK／Okay、#348 alright、百分比、年代、號碼、email、同音字比發音、語氣詞不算字），之前錄好的片段還留著舊規則判的「沒過」。
這個指令用片段紀錄裡存的資料（聽到的字 heard、秒數 seconds、片段的稿子 text）以現在的規則重算一次
（speech/common/check.py 的 score，跟錄音時同一個函式），清掉過時的標記。舊名 recheck-pace 照樣能用。

只動這種版本：檢查沒過（ok 是 false），而且沒過的原因**只有語速、漏字**（見 check.recheckable；這兩項只靠存下來的資料就能重算），
文字和聲音沒變（版本的 key 和片段一樣）。照現在的規則重算後過了門檻、**而且一個漏字都沒有**才改成通過：
漏字還在（例如「漏字 10%、語速 229 字／分」語速現在沒問題、剩下的漏字單獨不到門檻）一律不動、列出來給人決定要不要重錄（#329 的規則）。
其他原因（大數字、字母不對）一律不動；重算還是沒過的也不動，只列出來。通過的版本、拼字一律不看。

改了哪些檔（--dry-run 只列出，不改任何檔）：
- 題組的 audio/takes.json：那一版的 score、why、ok 換成重算的結果，另記 rechecked（什麼時候、原本的 score、why），網站工作室的 ⚠ 就消失
- 題組的 audio/speech_check.json：同一個 key 的紀錄（selected、log）一起改，not_ok 重算
- 完整考卷的 audio/speech_check.json（results/exams/*）：同一個 key 的紀錄一起改，not_ok 重算
- 共用的錄音 speech/mixed/announce_cache/<key>.json（旁白）、#330 搬移前的舊共用池 slice_cache/<key>.json：同一個 key 的檢查紀錄一起改，
  之後重組、組完整考卷才不會把舊標記帶回來（題組自己的片段，檢查紀錄就是 takes.json）
這些檔的修改時間保持原樣：錄音沒變，完整考卷不該因此被判成「題組比成品新、要重組」（studio.exam_bundle_state 看 takes.json 的時間）。

要處理哪些題組：
  recheck                        results/sets 底下全部
  recheck <題組>…                題組資料夾或編號（s1-car-0002）
  recheck <完整考卷>…            考卷資料夾或編號：它用到的各段題組
  recheck <資料夾>               底下每個題組資料夾（例如 results/sets）
"""
import json
import os
from datetime import datetime, timezone
from pathlib import Path

from .core.jsonio import read_json
from .core.listen import speech_check
from .errors import StepError
from .paths import exams_dir, sets_dir
from .providers.speech.mixed import MIXED_DIR
from .steps.base import Step
from .studio import exam_sections

POOLS = (MIXED_DIR / "announce_cache", MIXED_DIR / "slice_cache")      # 旁白共用池（#330）、搬移前的舊共用池
USAGE = "用法：recheck [<題組或完整考卷（資料夾或編號）>…] [--dry-run]"


def rejudge(take, sl, check=speech_check):
    """一版的重新判定：不該動回傳 None；該動回傳 {"score", "why", "ok", "passes"}（照現在的規則重算）。
    passes 是過了門檻（用沒四捨五入的分數比）；ok 是「可以改回通過」：過了門檻而且沒有漏字（過了門檻但還有漏字的不動，見檔頭）。"""
    if take.get("ok") is not False or sl.get("kind") == "spell" or take.get("key") != sl.get("key"):
        return None
    if not check.recheckable(take.get("why")):
        return None                                   # 有大數字、字母不對：一律不動
    heard, sec = take.get("heard"), take.get("seconds")
    if not heard or not isinstance(sec, (int, float)) or sec <= 0:
        return None
    s, why = check.score("say", sl["text"], heard, sec, pace=(take.get("engine") or sl.get("engine")) != "kokoro")
    passes = s <= check.RETRY_AT
    return {"score": round(s, 2), "why": why, "ok": passes and not check.has_miss(why), "passes": passes}


def plan_set(d):
    """一套題組要怎麼改（不寫檔）。回傳 {"set", "book", "changed", "still", "mixed", "other", "flagged"}；沒有片段紀錄回傳 None。
    changed：改回通過的 [(片段編號, 第幾版, 原本的版本, 新的判定)]；still：重算還是沒過的 [(片段編號, 第幾版, 新的說明)]；
    mixed：重算過了門檻、但還有漏字、不動的 [(片段編號, 第幾版, 新的說明)]（例如「漏字 10%、語速 229 字／分」：語速現在沒問題，
    漏字單獨不到門檻，規則是有漏字就不動，列出來給人決定要不要重錄）；other：其他原因沒過、不動的版本數；flagged：選定版本沒過的片段數（改之前、改之後）。"""
    f = Path(d) / "audio" / "takes.json"
    if not f.exists():
        return None
    book = read_json(f)
    changed, still, mixed, other = [], [], [], 0
    for sl in book["slices"]:
        for t in sl["takes"]:
            if t.get("ok") is not False:
                continue
            v = rejudge(t, sl)
            if v is None:
                other += 1
            elif v["ok"]:
                changed.append((sl["id"], t["n"], t, v))
            elif v["passes"]:
                mixed.append((sl["id"], t["n"], v["why"]))
            else:
                still.append((sl["id"], t["n"], v["why"]))
    fixed = {(s, n) for s, n, _, _ in changed}
    live = [sl for sl in book["slices"] if not sl.get("gone")]
    before = sum(1 for sl in live if _chosen(sl).get("ok") is False)
    after = sum(1 for sl in live if _chosen(sl).get("ok") is False and (sl["id"], sl["selected"]) not in fixed)
    return {"set": Path(d).name, "dir": Path(d), "book": book, "changed": changed, "still": still, "mixed": mixed, "other": other, "flagged": (before, after)}


def _chosen(sl):
    return next((t for t in sl["takes"] if t["n"] == sl.get("selected")), {})


def _now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _write_keep_mtime(f, data, indent):
    """改內容、不改修改時間（錄音沒變，見檔頭）。"""
    st = os.stat(f)
    Path(f).write_text(json.dumps(data, ensure_ascii=False, indent=indent), encoding="utf-8")
    os.utime(f, ns=(st.st_atime_ns, st.st_mtime_ns))


def fix_entries(entries, fixes):
    """檢查紀錄（speech_check.json 的 selected、log，快取的 .json）裡同一段錄音（key 和種子都一樣）、同一個舊說明、還是沒過的，
    換成新的判定。只比 key 不夠：重錄的版本 key 一樣、種子不同，是另一段錄音。回傳改了幾筆。"""
    n = 0
    for e in entries:
        v = fixes.get((e.get("key"), e.get("seed"), e.get("why")))
        if v and e.get("ok") is False:
            e.update(score=v["score"], why=v["why"], ok=True)
            n += 1
    return n


def apply_set(p, at):
    """照 plan_set 的結果寫檔：takes.json、題組的 speech_check.json。回傳 {(key, 種子, 舊說明): 新的判定}，給完整考卷和快取用。"""
    fixes = {}
    for _, _, t, v in p["changed"]:
        fixes[(t["key"], t.get("seed"), t["why"])] = v
        t["rechecked"] = {"at": at, "was": {"score": t.get("score"), "why": t.get("why")}}
        t.update(score=v["score"], why=v["why"], ok=True)
    if not fixes:
        return fixes
    audio = p["dir"] / "audio"
    _write_keep_mtime(audio / "takes.json", p["book"], 1)
    check = audio / "speech_check.json"
    if check.exists():
        data = read_json(check)
        if fix_entries(data.get("selected") or [], fixes) + fix_entries(data.get("log") or [], fixes):
            if "selected" in data:
                data["not_ok"] = sum(1 for x in data["selected"] if x.get("ok") is False)
            _write_keep_mtime(check, data, 1)
    return fixes


def apply_elsewhere(fixes, pools=None):
    """同一個 key 的紀錄在完整考卷的 speech_check.json、共用池的 .json 裡也改。回傳 (改了幾份考卷, 幾個快取檔)。"""
    exams = 0
    if exams_dir().is_dir():
        for f in sorted(exams_dir().glob("*/audio/speech_check.json")):
            data = read_json(f)
            if fix_entries(data.get("log") or [], fixes):
                data["not_ok"] = sum(1 for x in data["log"] if not x.get("ok", True))
                _write_keep_mtime(f, data, 1)
                exams += 1
    cached = 0
    for key in sorted({k for k, _, _ in fixes}):
        for f in [Path(p) / f"{key}.json" for p in (pools or POOLS)]:
            if not f.exists():
                continue
            info = read_json(f)
            if fix_entries([info], fixes):
                _write_keep_mtime(f, info, None)
                cached += 1
    return exams, cached


def _find(name):
    p = Path(name).expanduser()
    if p.is_dir():
        return p.resolve()
    for root in (sets_dir(), exams_dir()):
        if (root / name).is_dir():
            return root / name
    raise StepError(f"找不到題組或完整考卷：{name}\n{USAGE}", 2)


def targets(args):
    """要處理的題組資料夾（照給的順序、不重複）。"""
    def expand(d, top):
        if (d / "exam.json").exists():
            return [sd for _, sd in exam_sections(d)]
        if (d / "audio").is_dir() or (d / "meta.json").exists() or not top:
            return [d]
        return [x for c in sorted(d.iterdir()) if c.is_dir() and not c.name.startswith(".") for x in expand(c, False)]   # results/sets、results/exams 這種
    out = []
    for a in args or [str(sets_dir())]:
        out += [x for x in expand(_find(a), True) if x not in out]
    return out


def format_plan(p):
    before, after = p["flagged"]
    counts = [("改回通過", len(p["changed"])), ("還是沒過", len(p["still"])), ("還有漏字（不動）", len(p["mixed"])),
              ("其他原因沒過（不動）", p["other"])]
    head = f"{p['set']}：" + ("、".join(f"{k} {n} 版" for k, n in counts if n) or "沒有沒過的版本")
    if before:
        head += f"；選定版本沒過的片段 {before} → {after}"
    lines = [head]
    lines += [f"  {s} 第 {n} 版：{t['why']} → 通過" + (f"（{v['why']}）" if v["why"] else "") for s, n, t, v in p["changed"]]
    lines += [f"  {s} 第 {n} 版：還是沒過（{why}）" for s, n, why in p["still"]]
    lines += [f"  {s} 第 {n} 版：還有漏字，不動（{why}）" for s, n, why in p["mixed"]]
    return "\n".join(lines)


def _run(ctx):
    flags = ctx["flags"]
    unknown = [k for k in flags if k != "dry-run"]
    if unknown:
        raise StepError(f"不認得的參數：{'、'.join('--' + k for k in unknown)}\n{USAGE}", 2)
    dry = "dry-run" in flags
    args = list(ctx["args"]) + ([flags["dry-run"]] if isinstance(flags.get("dry-run"), str) else [])   # --dry-run <位置>：parse_args 把位置當成值
    dirs = targets(args)
    plans, old = [], []
    for d in dirs:
        p = plan_set(d)
        (plans if p else old).append(p or d.name)
    lines = [format_plan(p) for p in plans if p["changed"] or p["still"] or p["mixed"] or p["flagged"][0]]
    total = sum(len(p["changed"]) for p in plans)
    flagged = [sum(p["flagged"][i] for p in plans) for i in (0, 1)]
    summary = (f"{len(plans)} 套題組：改回通過 {total} 版、還是沒過 {sum(len(p['still']) for p in plans)} 版、"
               f"還有漏字 {sum(len(p['mixed']) for p in plans)} 版（不動）、其他原因沒過 {sum(p['other'] for p in plans)} 版（不動）；選定版本沒過的片段 {flagged[0]} → {flagged[1]}")
    if old:
        summary += f"\n沒有片段紀錄（一句一片之前錄的，略過）：{'、'.join(old)}"
    if dry:
        summary += "\n--dry-run：只列出，沒有改任何檔"
    elif total:
        at, fixes = _now(), {}
        for p in plans:
            fixes.update(apply_set(p, at))
        exams, cached = apply_elsewhere(fixes)
        summary += f"\n已寫入：題組 {sum(1 for p in plans if p['changed'])} 套的 takes.json、speech_check.json；完整考卷 {exams} 份的 speech_check.json；錄音快取 {cached} 個檢查紀錄"
    return {"stdout": "\n".join([*lines, *([""] if lines else []), summary])}


recheck = Step(name="recheck", kind="command", needs=[], produces=[], run=_run)
