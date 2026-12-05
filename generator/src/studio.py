"""工作室（#291，網站 /studio）要讀的資料：給程式讀的 JSON，只讀，不寫任何檔案、事件紀錄。
  studio                列出 results 裡的題組和完整考卷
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
from .providers.speech.mixed import MIXED_DIR
from .settings import CONFIG_FILE
from .steps.base import Step
from .steps.bundle import build_set_json, build_transcript, prepare_bundle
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


def _mtime_iso(f):
    from datetime import datetime, timezone
    return _iso(datetime.fromtimestamp(Path(f).stat().st_mtime, tz=timezone.utc)) if Path(f).exists() else None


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


def _take_file(d, take):
    """這一版的錄音檔：重錄過的在題組資料夾（wav），第 1 版在錄音快取（npy）。"""
    if take.get("file"):
        return Path(d) / "audio" / take["file"]
    return MIXED_DIR / "slice_cache" / f"{take['key']}.npy"


def _slices(d):
    f = Path(d) / "audio" / "takes.json"
    if not f.exists():
        return None
    book = read_json(f)
    return [{**s, "takes": [{**t, "audio": _take_file(d, t).exists()} for t in s["takes"]]} for s in book["slices"]]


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
    }


def exam_view(d):
    """完整考卷：exam 指令組好就同時打包（out/exams/<編號>/set.json，格式 3.0），草稿就是那一份。片段第一版不支援。"""
    d = Path(d)
    product = out_dir() / "exams" / d.name / "set.json"
    return {
        "format": STUDIO_FORMAT,
        "kind": "exam",
        "id": d.name,
        "draft": read_json(product) if product.exists() else None,
        "draft_missing": None if product.exists() else {"code": "missing", "files": [str(product)]},
        "bundle": {"state": "fresh" if product.exists() else "none", "problems": []},
        "slices": None,
        "speech_check": None,
        "listen": listen_result(d),
        "pace": pace_settings(),
    }


def _summary_set(d):
    meta = read_json(d / "meta.json") if (d / "meta.json").exists() else None
    last = last_step_at(meta)
    return {"kind": "set", "id": d.name, "status": (meta or {}).get("status"), "updated_at": _iso(last) or _mtime_iso(d),
            "slices": (d / "audio" / "takes.json").exists(), "bundle": bundle_state(d, meta)["state"] if meta else "none"}


def _summary_exam(d):
    exam = read_json(d / "exam.json")
    bundled = read_json(out_dir() / "exams" / d.name / "set.json") if (out_dir() / "exams" / d.name / "set.json").exists() else {}
    return {"kind": "exam", "id": d.name, "title": bundled.get("title") or d.name,
            "question_count": bundled.get("question_count"), "status": None, "updated_at": _mtime_iso(d / "exam.json"),
            "sections": [s.get("set_dir") and Path(s["set_dir"]).name for s in exam.get("sections", [])],
            "slices": False, "bundle": "fresh" if (out_dir() / "exams" / d.name / "set.json").exists() else "none"}


def list_all():
    sets = sorted(p for p in sets_dir().iterdir() if (p / "skeleton.json").exists()) if sets_dir().exists() else []
    exams = sorted(p for p in exams_dir().iterdir() if (p / "exam.json").exists()) if exams_dir().exists() else []
    return {"format": STUDIO_FORMAT, "items": [*map(_summary_set, sets), *map(_summary_exam, exams)]}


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
        return {"stdout": json.dumps(list_all(), ensure_ascii=False)}
    d = find(args[0])
    view = exam_view(d) if d.parent == exams_dir() else set_view(d, content_for(d, ctx["content"]))
    return {"stdout": json.dumps(view, ensure_ascii=False)}


studio = Step(name="studio", kind="command", needs=[], produces=[], run=_run)
