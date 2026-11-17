"""完整考卷：把幾個 section 的題組合成一份（格式 3.0，規格在 schema/exam.schema.json）。
  results/out/exams/<exam-id>/set.json    各段的題目卷、答案、逐字稿、來源紀錄＋一條連續的時間軸
  results/out/exams/<exam-id>/audio.mp3   一段連續的錄音
原本的題組資料夾只讀不寫。題號全卷唯一：每段照它在完整考卷的位置編號（Section 4 一定是 31–40），
所以之後補上別的 section 只要重跑合成。時間軸和逐字稿的 id 加段落前綴（s1-intro、s4-t5）。
3.0 是草案：網站能收（#282）之前只在本機產出，不得上傳。
"""
import hashlib
import re
import webbrowser
from pathlib import Path

from .content import content_for, load_content
from .core.jsonio import dumps, read_json
from .core.preview import render_exam_preview
from .errors import StepError
from .paths import exams_dir, out_dir
from .providers.speech import get_speech_provider
from .steps.base import Step
from .steps.bundle import _pick, prepare_bundle
from .steps.speak import S1_CHECK_SECONDS, S1_PAUSE_SECONDS, section_options

EXAM_SCHEMA_VERSION = 3
EXAM_SCHEMA_MINOR = 0
GAP_SECONDS = 2                       # 段和段之間的空檔
CLOSING = "That is the end of the listening test."
_QID = re.compile(r"\bq(\d{2})\b")
_ID_KEYS = ("question_id", "blank")                 # 值是題號的欄位
_TEXT_KEYS = ("note", "message", "suggestion")      # 給人看的文字，裡面提到的題號也要跟著改


def first_question_of(section, per_section):
    """這一段的第一題在完整考卷是第幾題：照位置算，不看前面實際有幾段。"""
    return (section - 1) * per_section + 1


def renumber(obj, offset):
    """把整個結構裡的題號往後移 offset 題（q03 → q33）。回傳新的物件，不改原本的。"""
    def shift(m):
        return f"q{int(m.group(1)) + offset:02d}"

    def walk(v, key=None):
        if isinstance(v, dict):
            return {k: walk(x, k) for k, x in v.items()}
        if isinstance(v, list):
            return [walk(x, key) for x in v]
        if isinstance(v, str) and (key in _TEXT_KEYS or (key in _ID_KEYS and _QID.fullmatch(v))):
            return _QID.sub(shift, v)
        return v
    return walk(obj) if offset else obj


def section_entry(set_json, first_question):
    """單一 section 的打包內容（2.2 的形狀）→ 完整考卷裡的一段。"""
    n = set_json.get("ielts_section", 1)
    s = renumber(set_json, first_question - 1)
    paper = s["paper"]
    # 題組自己有 blocks（單選、配對）就直接用；現有的填空題目卷整個包成一個 form 區塊
    blocks = paper["blocks"] if "blocks" in paper else [{"type": "form", "form": paper}]
    pre = f"s{n}-"
    transcript = {"turns": [{**t, "id": pre + t["id"]} for t in s["transcript"]["turns"]],
                  "evidence": [{**e, "turn": pre + e["turn"]} for e in s["transcript"]["evidence"]]}
    return {"ielts_section": n, "source_set_id": s["set_id"], "topic": s["topic"], "title": s["title"],
            "first_question": first_question, "last_question": first_question + len(s["answers"]["answers"]) - 1,
            "paper": {"blocks": blocks}, "answers": s["answers"], "transcript": transcript, "provenance": s["provenance"]}


def _verdict(sections):
    """各段的 AI 審稿都 pass 才是 pass。"""
    ok = all((s["provenance"].get("ai_review") or {}).get("verdict") == "pass" for s in sections)
    return "pass" if ok else "needs_human"


def compose_exam(exam_id, set_jsons, timing, audio, per_section, title=None):
    """set_jsons：各段的打包內容；timing：make_exam.py 算出來的整條時間軸；audio：錄音的位元組。"""
    sections = [section_entry(s, first_question_of(s.get("ielts_section", 1), per_section))
                for s in sorted(set_jsons, key=lambda s: s.get("ielts_section", 1))]
    return {
        "schema_version": EXAM_SCHEMA_VERSION, "schema_minor": EXAM_SCHEMA_MINOR,
        "set_id": exam_id,
        "title": title or f"IELTS Listening Test (Section{'s' if len(sections) > 1 else ''} {', '.join(str(s['ielts_section']) for s in sections)})",
        "question_count": sum(len(s["answers"]["answers"]) for s in sections),
        "sections": sections,
        "timing": {"set_id": exam_id, "total_seconds": timing.get("total_seconds"),
                   "events": [_pick(e, ["type", "id", "section", "start", "end", "questions", "seconds", "group"]) for e in timing["events"]]},
        "audio": {"file": "audio.mp3", "bytes": len(audio), "sha256": hashlib.sha256(audio).hexdigest(), "seconds": timing.get("total_seconds")},
        "ai_review_verdict": _verdict(sections),
    }


def _block_questions(block):
    if block["type"] == "form":
        return [p["blank"] for r in block["form"]["rows"] for p in r["parts"] if p.get("blank")]
    return [q["question_id"] for q in block["questions" if block["type"] == "choice" else "items"]]


def check_exam(exam):
    """schema 表達不了的規則。回傳問題清單（空的就是沒問題）。"""
    problems, seen = [], set()
    numbers = [s["ielts_section"] for s in exam["sections"]]
    if numbers != sorted(set(numbers)):
        problems.append(f"section 重複或沒照順序：{numbers}")
    for s in exam["sections"]:
        name = f"Section {s['ielts_section']}"
        want = [f"q{i:02d}" for i in range(s["first_question"], s["last_question"] + 1)]
        on_paper = [q for b in s["paper"]["blocks"] for q in _block_questions(b)]
        answers = {a["question_id"]: a for a in s["answers"]["answers"]}
        if on_paper != want or list(answers) != want:
            problems.append(f"{name} 的題號應該是 {want[0]}–{want[-1]}，題目卷是 {on_paper}，答案是 {list(answers)}")
        if seen & set(want):
            problems.append(f"{name} 的題號和別段重複：{sorted(seen & set(want))}")
        seen |= set(want)
        for b in s["paper"]["blocks"]:
            if b["type"] == "form":
                continue
            choice = b["type"] == "choice"
            for q in (b["questions"] if choice else b["items"]):
                keys = [o["key"] for o in (q["options"] if choice else b["options"])]
                a = answers.get(q["question_id"]) or {}
                if a.get("answer") not in keys or a.get("answer_policy") != "letter" or a.get("type") != b["type"]:
                    problems.append(f"{q['question_id']} 的答案要是選項的字母（{'、'.join(keys)}），type 是 {b['type']}、比對規則是 letter")
            if choice and any([o["key"] for o in q["options"]] != ["A", "B", "C"] for q in b["questions"]):
                problems.append(f"{name} 的單選題每題要剛好 A、B、C 三個選項")
            if not choice:
                keys = [o["key"] for o in b["options"]]
                if len(set(keys)) != len(keys) or len(keys) < len(b["items"]) + 2:
                    problems.append(f"{name} 的配對題：選項不能重複，而且至少要比題目多 2 個（選項 {len(keys)}、題目 {len(b['items'])}）")
                used = [(answers.get(q["question_id"]) or {}).get("answer") for q in b["items"]]
                for k in sorted({k for k in used if k and used.count(k) > 1}):
                    problems.append(f"{name} 的配對題：選項 {k} 是不只一題的答案，一個選項最多用一次")
    turns = [t["id"] for s in exam["sections"] for t in s["transcript"]["turns"]]
    if turns != [e["id"] for e in exam["timing"]["events"] if e["type"] == "turn"]:
        problems.append("逐字稿的句子編號和時間軸對不上（句數或順序不同）")
    return problems


def write_exam(exam, audio, out):
    d = Path(out) / exam["set_id"]
    d.mkdir(parents=True, exist_ok=True)
    (d / "set.json").write_text(dumps(exam) + "\n", encoding="utf-8")
    (d / "audio.mp3").write_bytes(audio)
    return d


def _run(ctx):
    args, flags = ctx["args"], ctx["flags"]
    if not args:
        raise StepError("用法：exam <題組資料夾> [<題組資料夾>…] [--id <考卷編號>] [--title 標題] [--open]\n"
                        "  每個 section 給一個已經打包過的題組；考卷編號預設是 Section 1 題組的編號", 2)
    base = load_content()                 # 每個題組各用自己的快照，不沿用第一個題組的
    per_section = base["profile"]["question_count"]["value"]
    picked = {}
    for a in args:
        d = Path(a).resolve()
        content = content_for(d, base)
        prep = prepare_bundle(d, content)
        if not prep["ok"]:
            raise StepError("\n".join(f"{d.name} 不能合成：{p}" for p in prep["problems"]), 1)
        sj = prep["set_json"]
        n = sj["ielts_section"]
        if n in picked:
            raise StepError(f"Section {n} 給了兩個題組：{picked[n]['set_json']['set_id']}、{sj['set_id']}", 2)
        speak = section_options(d, content, {}) or {"section": 1, "pause_seconds": float(S1_PAUSE_SECONDS), "check_seconds": float(S1_CHECK_SECONDS), "scenario": None}
        picked[n] = {"set_json": sj, "plan": {"section": n, "set_dir": str(d), "first_question": first_question_of(n, per_section),
                                               "pause": speak["pause_seconds"], "check": speak["check_seconds"], "scenario": speak["scenario"]}}
    order = sorted(picked)
    exam_id = flags["id"] if isinstance(flags.get("id"), str) else picked[order[0]]["set_json"]["set_id"]
    work = exams_dir() / exam_id
    work.mkdir(parents=True, exist_ok=True)
    manifest = {"set_id": exam_id, "gap_seconds": GAP_SECONDS, "closing": CLOSING, "sections": [picked[n]["plan"] for n in order]}
    (work / "exam.json").write_text(dumps(manifest) + "\n", encoding="utf-8")
    try:
        made = get_speech_provider("mixed")["compose"](work / "exam.json", work / "audio")
    except RuntimeError as e:
        raise StepError(str(e), 1)
    audio = Path(made["audio_path"]).read_bytes()
    exam = compose_exam(exam_id, [picked[n]["set_json"] for n in order], read_json(made["timing_path"]), audio, per_section,
                        title=flags["title"] if isinstance(flags.get("title"), str) else None)
    problems = check_exam(exam)
    if problems:
        raise StepError("\n".join(f"不能合成：{p}" for p in problems), 1)
    out = write_exam(exam, audio, Path(flags["out"]).resolve() if isinstance(flags.get("out"), str) else out_dir() / "exams")
    page = work / "preview.html"
    page.write_text(render_exam_preview(exam, audio="audio/full.mp3"), encoding="utf-8")
    if flags.get("open") is True:
        webbrowser.open(page.as_uri())
    return {"stdout": f"{exam_id}「{exam['title']}」{len(order)} 段、{exam['question_count']} 題，錄音 {exam['audio']['seconds'] / 60:.1f} 分鐘，AI 審稿結論 {exam['ai_review_verdict']}\n"
                      f"  {out / 'set.json'}\n  {out / 'audio.mp3'}\n  預覽頁 {page}\n"
                      "  3.0 是草案：網站能收之前（#282）不要上傳"}


exam = Step(name="exam", kind="command", needs=[], produces=["<out>/exams/<exam-id>/set.json", "<out>/exams/<exam-id>/audio.mp3"], run=_run)
