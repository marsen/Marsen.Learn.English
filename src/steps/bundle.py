"""打包：把一套有錄音的題組變成兩個檔案，交給下游（網站的發佈工具）使用：
  <out>/<set_id>/set.json    結構檔：題目卷、標準答案、時間軸（不含逐字稿）、來源紀錄
  <out>/<set_id>/audio.mp3   錄音
規則：驗證要是最新且通過；有 audio/full.mp3 與 timing.json，且時間軸的每一輪都對得上逐字稿；
      不經人工審稿：AI 審稿的結論（provenance.ai_review.verdict）、AI 的其他發現（provenance.ai_review.findings）
      與程式的所有示警（provenance.warnings，附 AI 的裁決）隨成品帶走，有疑慮的題組照樣打包，由下游決定。
版本：schema_version 2 起 ai_review 帶 findings（1 沒有）。下游只支援 2，舊題組重新打包即可，不用重新出題。
"""
import hashlib
from pathlib import Path

from ..core.artifact import GENERATOR_VERSION
from ..core.jsonio import dumps, read_json
from ..core.meta import check_chain, load_meta, read_set
from ..core.report import build_report
from ..errors import StepError
from ..paths import out_dir
from .base import Step

BUNDLE_SCHEMA_VERSION = 2


def _ruling(report, wid):
    """AI 審稿對這條示警的裁決：ok／problem；沒有有效的 AI 審稿就是 None。"""
    if report["verdict"] == "not_run" or not report["ai"]:
        return None
    r = next((x for x in report["ai"].get("warning_resolutions", []) if x.get("id") == wid), None)
    return r["ruling"] if r else None


def _findings(report):
    """AI 審稿的其他發現（例如答案卡缺少可接受寫法），原樣保留給下游的老師看。"""
    keys = ["question_id", "category", "severity", "message", "suggestion"]
    return [{k: f.get(k) for k in keys} for f in (report["ai"] or {}).get("findings", [])]


def _pick(obj, keys):
    return {k: obj[k] for k in keys if obj and k in obj}


def sanitize_timing(timing):
    """時間軸只留頁面需要的欄位：不帶逐字稿文字與說話者。"""
    return {
        "set_id": timing.get("set_id"),
        "total_seconds": timing.get("total_seconds"),
        "events": [_pick(e, ["type", "id", "start", "end", "questions", "seconds", "group"]) for e in timing["events"]],
    }


def prepare_bundle(d, content):
    d = Path(d)
    problems, warnings = [], []
    for f in ["meta.json", "paper.json", "plan.json", "script.json", "audio/full.mp3", "audio/timing.json"]:
        if not (d / f).exists():
            problems.append(f"缺少 {f}")
    if problems:
        return {"ok": False, "problems": problems, "warnings": warnings}

    meta = load_meta(d)
    chain = check_chain(meta, read_set(d), content)
    st = {o["stage"]: o for o in chain}
    if st["validate"]["state"] != "ok":
        problems.append(f"驗證不是最新且通過（{st['validate']['state']}{'：' + st['validate']['reason'] if st['validate']['reason'] else ''}）")
    if "speak" in meta["stages"] and st["speak"]["state"] != "ok":
        problems.append(f"錄音不是最新（{st['speak']['reason']}），重新跑 speak")

    script = read_json(d / "script.json")
    timing = read_json(d / "audio/timing.json")
    if timing.get("set_id") != meta["set_id"]:
        problems.append(f"時間軸的題組是 {timing.get('set_id')}，不是 {meta['set_id']}")
    spoken = [e.get("text") for e in timing["events"] if e.get("type") == "turn"]
    wanted = [t["text"] for t in script["turns"]]
    if len(spoken) != len(wanted) or any(t != wanted[i] for i, t in enumerate(spoken)):
        problems.append("錄音與逐字稿對不上（逐字稿改過就要重做錄音）")
    audio = (d / "audio/full.mp3").read_bytes()
    if len(audio) < 10_000:
        problems.append("錄音檔太小，可能是壞的")
    if problems:
        return {"ok": False, "problems": problems, "warnings": warnings}

    paper = read_json(d / "paper.json")
    plan = read_json(d / "plan.json")
    stages = meta.get("stages") or {}
    report = build_report(d, content)
    set_json = {
        "schema_version": BUNDLE_SCHEMA_VERSION,
        "set_id": meta["set_id"],
        "title": paper["title"],
        "topic": plan["topic"],
        "question_count": len(plan["answers"]),
        "paper": paper,
        "answers": plan,
        "timing": sanitize_timing(timing),
        "audio": {"file": "audio.mp3", "bytes": len(audio), "sha256": hashlib.sha256(audio).hexdigest(), "seconds": timing.get("total_seconds")},
        "provenance": {
            "generator_version": GENERATOR_VERSION,
            "plan": _pick(stages.get("plan"), ["model", "mode", "at"]),
            "script": _pick(stages.get("script"), ["model", "mode", "at"]),
            "blind": _pick(stages.get("blind"), ["model", "mode", "warnings", "at"]),
            "validate": _pick(stages.get("validate"), ["ok", "block", "warn", "at"]),
            "ai_review": (
                {**_pick(stages.get("ai_review"), ["model", "mode", "at"]), "verdict": report["verdict"], "findings": _findings(report)}
                if st["ai_review"]["state"] == "ok"
                else None
            ),
            # 示警給網站上的老師看，用英文
            "warnings": [{**_pick(w, ["id", "source", "rule", "question_id"]), "message": w["message_en"], "ai_ruling": _ruling(report, w["id"])}
                         for w in report["warnings"]],
        },
    }
    return {"ok": True, "problems": problems, "warnings": warnings, "set_json": set_json, "audio": audio}


def write_bundle(prep, out_dir):
    d = Path(out_dir) / prep["set_json"]["set_id"]
    d.mkdir(parents=True, exist_ok=True)
    (d / "set.json").write_text(dumps(prep["set_json"]) + "\n", encoding="utf-8")
    (d / "audio.mp3").write_bytes(prep["audio"])
    return {"dir": d, "set_json": d / "set.json", "audio": d / "audio.mp3"}


def read_bundle(d):
    """讀回打包好的題組並檢查完整性（給下游發佈工具用）：兩個檔案都在、錄音的雜湊與大小對得上。"""
    d = Path(d)
    set_path = d / "set.json"
    if not set_path.exists():
        raise ValueError(f"缺少 {set_path}")
    set_json = read_json(set_path)
    if set_json.get("schema_version") != BUNDLE_SCHEMA_VERSION:
        raise ValueError(f"不支援的 schema_version：{set_json.get('schema_version')}")
    audio_path = d / set_json["audio"]["file"]
    if not audio_path.exists():
        raise ValueError(f"缺少 {audio_path}")
    audio = audio_path.read_bytes()
    if len(audio) != set_json["audio"]["bytes"] or hashlib.sha256(audio).hexdigest() != set_json["audio"]["sha256"]:
        raise ValueError("錄音檔與 set.json 記載的不一致")
    return {"set_json": set_json, "audio": audio}


def _run(ctx):
    flags = ctx["flags"]
    d = Path(ctx["args"][0] if ctx["args"] else ".").resolve()
    out = flags["out"] if isinstance(flags.get("out"), str) else out_dir()      # 不給 --out 就放 results/out
    prep = prepare_bundle(d, ctx["content"])
    if not prep["ok"]:
        raise StepError("\n".join([*[f"注意：{w}" for w in prep["warnings"]], *[f"不能打包：{p}" for p in prep["problems"]]]), 1)
    w = write_bundle(prep, Path(out).resolve())
    sj = prep["set_json"]
    return {
        "stderr": [f"注意：{x}" for x in prep["warnings"]],
        "stdout": f"{sj['set_id']}「{sj['title']}」{sj['question_count']} 題，錄音 {len(prep['audio']) / 1e6:.1f} MB\n  {w['set_json']}\n  {w['audio']}",
    }


STEP = Step(name="bundle", kind="program", needs=["meta.json", "paper.json", "plan.json", "script.json", "audio/full.mp3", "audio/timing.json"],
            produces=["<out>/<set_id>/set.json", "<out>/<set_id>/audio.mp3"], run=_run)
