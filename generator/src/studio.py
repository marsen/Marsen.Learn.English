"""工作室（#291，網站 /admin/sets/<編號>/edit）要讀的資料：給程式讀的 JSON，只讀，不寫任何檔案、事件紀錄。
  studio <題組或考卷編號>  一套的草稿（和打包的 set.json 同格式，還沒打包也有）、片段、錄音檢查、聽錄音作答、打包狀態
格式有版本號 STUDIO_FORMAT（大版號）：不相容的改動才升，網站只收認得的大版號；加欄位不升。
設計見 docs/291-…/designs/studio.md。"""
import json
import tomllib
from pathlib import Path

from .content import content_for
from .core.answer import full_key, read_fixes
from .core.jsonio import read_json
from .core.meta import check_chain, has_meta, load_meta, read_set
from .core.report import build_report
from .errors import StepError
from .listen import listen_result
from .paths import exams_dir, out_dir, sets_dir
from .settings import CONFIG_FILE
from .steps.base import Step
from .steps.bundle import build_set_json, build_transcript, prepare_bundle
from .takes import take_file
from .topic_usage import last_step_at

STUDIO_FORMAT = 1
NEEDED = ["meta.json", "paper.json", "plan.json", "script.json", "audio/full.mp3", "audio/timing.json"]


def pace_settings(path=CONFIG_FILE):
    """語速門檻（qgen.toml 的 [studio]），不寫死在程式裡：
    pace_min_words 少於幾個字的片段不算語速；pace_tolerance 比同一位說話者的中位數快或慢超過幾成就標出來。"""
    data = tomllib.loads(Path(path).read_text(encoding="utf-8")) if Path(path).exists() else {}
    s = data.get("studio") or {}
    words, tol = s.get("pace_min_words"), s.get("pace_tolerance")
    if not isinstance(words, int) or not isinstance(tol, (int, float)):
        raise StepError(f"{path} 沒有設定 [studio] pace_min_words（整數）、pace_tolerance（小數，例如 0.2）", 2)
    return {"min_words": words, "tolerance": float(tol)}


def _iso(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ") if t else None


def _is_choice(d):
    f = Path(d) / "paper.json"
    return f.exists() and "blocks" in read_json(f)


def bundle_state(d, meta):
    """打包成品的狀態：none 還沒打包、fresh 最新、stale 比題組舊（例如重錄之後）、exam_only 單選配對只能組完整考卷。"""
    if _is_choice(d):
        return {"state": "exam_only"}
    f = out_dir() / Path(d).name / "set.json"
    if not f.exists():
        return {"state": "none"}
    from datetime import datetime, timezone
    at, last = datetime.fromtimestamp(f.stat().st_mtime, tz=timezone.utc), last_step_at(meta)
    return {"state": "stale" if last and at < last else "fresh", "at": _iso(at)}


def _slices(d):
    f = Path(d) / "audio" / "takes.json"
    if not f.exists():
        return None
    book = read_json(f)
    return [{**s, "takes": [{**t, "audio": take_file(d, t, s.get("kind")).exists()} for t in s["takes"]]} for s in book["slices"]]


def draft_of(d, content):
    """草稿：和打包的 set.json 同格式，但不擋（驗證沒過、AI 審稿擋下也照樣組，問題另外列）。
    少了必要的檔案、或是單選配對（只能組完整考卷）就是 None，附原因。"""
    d = Path(d)
    missing = [f for f in NEEDED if not (d / f).exists()]
    if missing:
        return None, {"code": "missing", "files": missing}
    if _is_choice(d):
        return None, {"code": "exam_only"}
    meta, set_ = load_meta(d), read_set(d)
    st = {o["stage"]: o for o in check_chain(meta, set_, content)}
    paper, plan, script, timing = (read_json(d / n) for n in ("paper.json", "plan.json", "script.json", "audio/timing.json"))
    transcript, _ = build_transcript(script, timing, [a["question_id"] for a in plan["answers"]])
    key = full_key(plan, paper, read_fixes(d))
    audio = (d / "audio/full.mp3").read_bytes()
    return build_set_json(meta, set_, st, paper, plan, script, timing, key, transcript, build_report(d, content), audio), None


def set_view(d, content):
    d = Path(d)
    if not has_meta(d):
        raise StepError(f"{d.name} 沒有 meta.json", 2)
    meta, set_ = load_meta(d), read_set(d)
    draft, why = draft_of(d, content)
    prep = prepare_bundle(d, content) if draft is not None else None
    check = d / "audio" / "speech_check.json"
    return {
        "format": STUDIO_FORMAT,
        "kind": "set",
        "id": d.name,
        "status": meta.get("status"),
        "stages": check_chain(meta, set_, content),
        "draft": draft,
        "draft_missing": why,
        "bundle": {**bundle_state(d, meta), "problems": prep["problems"] if prep and not prep["ok"] else []},
        "slices": _slices(d),
        "speech_check": read_json(check).get("log") if check.exists() else None,
        "listen": listen_result(d),
        "pace": pace_settings(),
        "roles": _roles(d, content["voices"], None),
    }


def _roles(d, voices, section):
    """角色聲音（#327，加欄位、格式版本不升）：每列多記是哪一段（單一題組是 None）。
    role_voice 經 no_kokoro 會 import 這個模組，所以在這裡才 import。"""
    from .role_voice import roles_view
    rows = roles_view(d, voices)
    return None if rows is None else [{**r, "section": section} for r in rows]


def exam_sections(d):
    """完整考卷用到的題組：[(段, 題組資料夾)]。只認 results/sets 底下同名的資料夾（exam.json 記的是絕對路徑，可能是別台電腦的）。"""
    exam = read_json(Path(d) / "exam.json")
    return [(sec["section"], sets_dir() / Path(sec["set_dir"]).name) for sec in exam.get("sections", []) if sec.get("set_dir")]


def exam_slices(d):
    """完整考卷的片段：各段題組的片段，編號、輪加上段的前綴（s2-t3-1、s2-t3），時間換成整份考卷的時間軸。
    整份考卷的 timing.json 和題組的事件編號一樣（只多 s{段}- 前綴），片段落在哪個事件就照那個事件平移。
    沒有任何一段有片段紀錄（一句一片之前錄的）就是 None。"""
    t = Path(d) / "audio" / "timing.json"
    if not t.exists():
        return None
    events = {e["id"]: e for e in read_json(t)["events"]}
    out, any_book = [], False
    for n, sd in exam_sections(d):
        sl = _slices(sd)
        if sl is None or not (sd / "audio" / "timing.json").exists():
            continue
        any_book = True
        own = {e["id"]: e for e in read_json(sd / "audio" / "timing.json")["events"]}
        for x in sl:
            base = x["id"].rsplit("-", 1)[0]
            src, dst = own.get(base), events.get(f"s{n}-{base}")
            off = dst["start"] - src["start"] if src and dst else None
            out.append({**x, "id": f"s{n}-{x['id']}", "turn": x["turn"] and f"s{n}-{x['turn']}", "section": n,
                        "start": round(x["start"] + off, 3) if off is not None else 0.0,
                        "end": round(x["end"] + off, 3) if off is not None else 0.0,
                        "gone": x.get("gone", False) or off is None})
    return out if any_book else None


def exam_bundle_state(d, product):
    """完整考卷的成品：none 還沒組、stale 有一段題組的錄音比成品新（重錄、換版本之後還沒重組）、fresh 最新。"""
    if not product.exists():
        return "none"
    at = product.stat().st_mtime
    newer = any((sd / "audio" / f).exists() and (sd / "audio" / f).stat().st_mtime > at
                for _, sd in exam_sections(d) for f in ("full.mp3", "takes.json"))
    return "stale" if newer else "fresh"


def exam_view(d, content):
    """完整考卷：exam 指令組好就同時打包（out/exams/<編號>/set.json，格式 3.0），草稿就是那一份。
    片段是四段題組的片段（見 exam_slices）；重錄、選版在題組上做，再用 exam 重組。"""
    d = Path(d)
    product = out_dir() / "exams" / d.name / "set.json"
    return {
        "format": STUDIO_FORMAT,
        "kind": "exam",
        "id": d.name,
        "draft": read_json(product) if product.exists() else None,
        "draft_missing": None if product.exists() else {"code": "missing", "files": [str(product)]},
        "bundle": {"state": exam_bundle_state(d, product), "problems": []},
        "slices": exam_slices(d),
        "speech_check": None,
        "listen": listen_result(d),
        "pace": pace_settings(),
        "roles": exam_roles(d, content["voices"]),
    }


def exam_roles(d, voices):
    """完整考卷各段的角色聲音（換的是那一段的題組）；沒有任何一段有片段紀錄是 None。"""
    rows = [r for n, sd in exam_sections(d) if sd.is_dir() for r in (_roles(sd, voices, n) or [])]
    return rows or None


def find(name):
    """題組或完整考卷的資料夾：只收 results 裡的編號（不收路徑），名字只能是小寫英數和 -。"""
    if not name or not all(c.isalnum() and (c.islower() or c.isdigit()) or c == "-" for c in name):
        raise StepError(f"編號只能是小寫英數和 -：{name}", 2)
    for root in (sets_dir(), exams_dir()):
        if (root / name).is_dir():
            return root / name
    raise StepError(f"找不到 {name}", 2)


def _run(ctx):
    args = ctx["args"]
    if not args:
        raise StepError("用法：studio <題組或考卷編號>", 2)
    d = find(args[0])
    view = exam_view(d, ctx["content"]) if d.parent == exams_dir() else set_view(d, content_for(d, ctx["content"]))
    return {"stdout": json.dumps(view, ensure_ascii=False)}


studio = Step(name="studio", kind="command", needs=[], produces=[], run=_run)
