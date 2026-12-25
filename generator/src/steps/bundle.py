"""打包：把一套有錄音的題組變成兩個檔案，交給下游（網站的發佈工具）使用：
  <out>/<set_id>/set.json    結構檔：題目卷、標準答案、時間軸（不含逐字稿）、來源紀錄
  <out>/<set_id>/audio.mp3   錄音
規則：驗證要是最新且通過；有 audio/full.mp3 與 timing.json，且時間軸的每一輪都對得上逐字稿；
      完整答案清單（要寫進 set.json 的那一份）沒有超過說明字數上限的可接受答案（#312，最後一道關卡）；
      不經人工審稿：AI 審稿的結論（provenance.ai_review.verdict）、AI 的其他發現（provenance.ai_review.findings）
      與程式的示警（provenance.warnings，附 AI 的裁決）隨成品帶走，有疑慮的題組照樣打包，由下游決定。
      給老師看的只帶值得看的（#278）：AI 的發現篩選過（review_filter）就只帶留下的；示警不帶 AI 裁決為誤報（ok）的。
      篩掉的留在題組資料夾（review_filter.json、review-report.md）。結論照篩選前的全部意見算，篩選不改變結論。
版本：大版號 schema_version ＋ 小版號 schema_minor，合起來寫成 2.2。
  - 大版號：不相容的改動（改名、刪除、改變意思）才升；下游要先能收新的大版號，才開始產出
  - 小版號：相容的改動（加欄位）才升；讀的一方不認得的欄位略過，新欄位當作可有可無
  - 2.0：ai_review 帶 findings（1 沒有）
  - 2.1：加 transcript（逐字稿與每題答案的出處），給老師審稿用；timing 照舊不含逐字稿
  - 2.2：加 ielts_section（雅思聽力的第幾個 section，1–4）；讀的一方遇到沒有這個欄位的舊檔當成 1
舊題組重新打包即可，不用重新出題。
"""
import hashlib
from pathlib import Path

from ..core.answer import drop_over_limit, dropped_text, full_key, instruction_limit, note_of, read_fixes
from ..core.artifact import GENERATOR_VERSION
from ..core.jsonio import dumps, read_json
from ..core.meta import check_chain, load_meta, read_set, section_of_set
from ..core.report import build_report, gate_line
from ..errors import StepError
from ..paths import out_dir
from .base import Step
from .review_filter import kept

BUNDLE_SCHEMA_VERSION = 2
BUNDLE_SCHEMA_MINOR = 2


def _ruling(report, wid):
    """AI 審稿對這條示警的裁決：ok／problem；沒有有效的 AI 審稿就是 None。"""
    if report["verdict"] == "not_run" or not report["ai"]:
        return None
    r = next((x for x in report["ai"].get("warning_resolutions", []) if x.get("id") == wid), None)
    return r["ruling"] if r else None


def _findings(report):
    """AI 審稿的其他發現（例如答案卡缺少可接受寫法），給下游的老師看。
    篩選過（review_filter 是最新的，#278）就只帶留下的；沒篩選過的舊題組全部帶走（prepare_bundle 會提醒）。"""
    keys = ["question_id", "category", "severity", "message", "suggestion"]
    findings = (report["ai"] or {}).get("findings", [])
    f = report.get("filter") or {}
    if f.get("state") == "ok" and f.get("items") is not None:
        findings = kept(findings, f["items"])
    return [{k: x.get(k) for k in keys} for x in findings]


def _warnings(report):
    """程式示警（給網站上的老師看，用英文）。AI 審稿已裁決為沒問題（誤報）的不帶（#278），留在本機的 review-report.md；
    AI 認為是真問題的、還沒裁決的、沒做 AI 審稿的照樣帶走。"""
    out = [{**_pick(w, ["id", "source", "rule", "question_id"]), "message": w["message_en"], "ai_ruling": _ruling(report, w["id"])} for w in report["warnings"]]
    return [w for w in out if w["ai_ruling"] != "ok"]


def _pick(obj, keys):
    return {k: obj[k] for k in keys if obj and k in obj}


def sanitize_timing(timing):
    """時間軸只留頁面需要的欄位：不帶逐字稿文字與說話者。"""
    return {
        "set_id": timing.get("set_id"),
        "total_seconds": timing.get("total_seconds"),
        "events": [_pick(e, ["type", "id", "start", "end", "questions", "seconds", "group"]) for e in timing["events"]],
    }


def answers_with_notes(plan, script):
    """成品的 answers：備註放回每題的 note，格式跟舊題組一樣。不改動傳進來的 plan。"""
    evidence = {e.get("question_id"): e for e in script.get("evidence", [])}
    answers = []
    for a in plan["answers"]:
        note = note_of(a, evidence.get(a["question_id"]))
        answers.append({**{k: v for k, v in a.items() if k != "note"}, **({"note": note} if note else {})})
    # 單選、配對的 plan 另外帶著題目卷的區塊和出題的安排：題目卷已經在 paper，出題的安排只給寫稿的人看，都不放進答案
    # locale（國家、Host，#284）只給出題流程用，不進成品：set.json 2.2／完整考卷 3.0 的欄位不變
    # dropped_accepted（plan 剔除的超字數寫法，#309）是出題紀錄，也不進成品（schema 不收多的欄位）
    # form（AI 寫的筆記表，#405）已經在題目卷裡，也不放進答案
    return {**{k: v for k, v in plan.items() if k not in ("blocks", "design", "locale", "dropped_accepted", "form")}, "answers": answers}


def build_transcript(script, timing, question_ids):
    """逐字稿與每題答案的出處（2.1 起）。回傳 (transcript, problems)。
    turns 要跟時間軸的每一輪一一對應（id 與順序），每一題都要有出處、出處要指到存在的一輪。"""
    problems = []
    turns = [{"id": t.get("id"), "speaker": t.get("speaker"), "text": t.get("text")} for t in script["turns"]]
    timing_ids = [e.get("id") for e in timing["events"] if e.get("type") == "turn"]
    turn_ids = [t["id"] for t in turns]
    if turn_ids != timing_ids:
        problems.append("逐字稿的句子編號和時間軸對不上（句數或順序不同）")
    evidence = [{"question_id": e.get("question_id"), "turn": e.get("turn"), "quote": e.get("quote")} for e in script.get("evidence", [])]
    for e in evidence:
        if e["question_id"] not in question_ids:
            problems.append(f"出處有答案卡沒有的題目：{e['question_id']}")
        if e["turn"] not in turn_ids:
            problems.append(f"{e['question_id']} 的出處指到不存在的句子：{e['turn']}")
    for q in question_ids:
        if not any(e["question_id"] == q for e in evidence):
            problems.append(f"{q} 沒有出處（script.json 的 evidence）")
    return {"turns": turns, "evidence": evidence}, problems


def build_set_json(meta, set_, st, paper, plan, script, timing, key, transcript, report, audio):
    """組成品 set.json 的內容（不檢查能不能打包）：打包和工作室的草稿（#291，src/studio.py）用同一份。"""
    stages = meta.get("stages") or {}
    return {
        "schema_version": BUNDLE_SCHEMA_VERSION,
        "schema_minor": BUNDLE_SCHEMA_MINOR,
        "set_id": meta["set_id"],
        "ielts_section": section_of_set(set_),
        "title": paper["title"],
        "topic": plan["topic"],
        "question_count": len(plan["answers"]),
        "paper": paper,
        "answers": answers_with_notes(key, script),
        "timing": sanitize_timing(timing),
        # 逐字稿只給老師審稿用（網站存在考生拿不到的地方）；timing 照舊不含文字
        "transcript": transcript,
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
            "warnings": _warnings(report),
        },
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
    set_ = read_set(d)
    chain = check_chain(meta, set_, content)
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
    transcript, tproblems = build_transcript(script, timing, [a["question_id"] for a in plan["answers"]])
    if tproblems:
        return {"ok": False, "problems": tproblems, "warnings": warnings}
    # 最後一道關卡（#312、#309）：驗證登記的是當時的規則，舊題組重新打包不會再驗一次；
    # 所以照要寫進 set.json 的完整答案清單（含 answer_fix 補的）再算一次字數。
    # 標準答案在上限內：超字數的寫法直接從 set.json 剔除、列在 warnings（不改工作資料夾，指紋鏈不受影響）；
    # 標準答案本身超過上限才不打包
    limit = instruction_limit(paper)
    key, dropped, stuck = drop_over_limit(full_key(plan, paper, read_fixes(d)), limit)
    if stuck:
        return {"ok": False, "warnings": warnings, "problems": [
            *[f"{q} 可接受答案「{x}」超過說明的字數上限（{limit} 字，冠詞也算），標準答案本身也超過上限" for q, x in stuck],
            "標準答案要改成上限內的寫法：重做 plan（run <set> --from plan --force）"]}
    warnings += [dropped_text(x) for x in dropped]
    report = build_report(d, content)
    if report["gate"]:
        return {"ok": False, "warnings": warnings, "problems": [
            *[f"AI 審稿擋下：{gate_line(f)}" for f in report["gate"]],
            f"確認沒問題的話：python -m src accept {d} ai_review --note \"理由\""]}
    filt = st.get("review_filter", {}).get("state")
    if st["ai_review"]["state"] == "ok" and (report["ai"] or {}).get("findings"):
        if filt == "missing":
            warnings.append("AI 意見沒有篩選過（舊題組），全部帶走；要篩選：python -m src run " + f"{d} --from review_filter --until bundle --text claude")
        elif filt != "ok":
            return {"ok": False, "warnings": warnings, "problems": [
                f"AI 意見的篩選不是最新（{st['review_filter']['reason']}）",
                f"重新篩選：python -m src run {d} --from review_filter --until review_filter --force --text claude"]}
    set_json = build_set_json(meta, set_, st, paper, plan, script, timing, key, transcript, report, audio)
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
    # 只看大版號；小版號不限（相容的改動），沒有 transcript 的舊檔照收
    if set_json.get("schema_version") != BUNDLE_SCHEMA_VERSION:
        raise ValueError(f"不支援的 schema_version：{set_json.get('schema_version')}（只收 {BUNDLE_SCHEMA_VERSION}.x）")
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
    if "blocks" in (read_json(d / "paper.json") if (d / "paper.json").exists() else {}):
        raise StepError("單選、配對的題組不單獨打包：2.2 格式沒有這兩種題型，網站還不能收。用 exam 指令合成完整考卷", 2)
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
