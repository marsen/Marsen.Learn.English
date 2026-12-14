"""完整考卷：把幾個 section 的題組合成一份（格式 3.0，規格在 schema/exam.schema.json）。
  results/out/exams/<exam-id>/set.json    各段的題目卷、答案、逐字稿、來源紀錄＋一條連續的時間軸
  results/out/exams/<exam-id>/audio.mp3   一段連續的錄音
原本的題組資料夾只讀不寫。題號全卷唯一：每段照它在完整考卷的位置編號（Section 4 一定是 31–40），
所以之後補上別的 section 只要重跑合成。時間軸和逐字稿的 id 加段落前綴（s1-intro、s4-t5），
AI 審稿意見裡的句子編號也跟著補段號（t10 → s1-t10）。考卷編號是 8 位數字，由各段題組的編號算出來（#287）。
網站從 #282 起收 3.0，產出的考卷可以上傳；上傳前先打開預覽頁聽一遍。
"""
import hashlib
import json
import re
import webbrowser
from functools import cache
from pathlib import Path

import jsonschema

from .content import content_for, load_content
from .core.jsonio import dumps, read_json
from .core.preview import render_exam_preview
from .errors import StepError
from .paths import ROOT, exams_dir, out_dir
from .providers.speech import get_speech_provider
from .steps.base import Step
from .steps.bundle import _pick, prepare_bundle
from .steps.speak import S1_CHECK_SECONDS, S1_PAUSE_SECONDS, section_options

EXAM_SCHEMA_VERSION = 3
EXAM_SCHEMA_MINOR = 1
GAP_SECONDS = 2                       # 段和段之間的空檔
CLOSING = "That is the end of the listening test."
_QID = re.compile(r"\bq(\d{2})\b")
_ID_KEYS = ("question_id", "blank")                 # 值是題號的欄位
_TEXT_KEYS = ("note", "message", "suggestion")      # 給人看的文字，裡面提到的題號也要跟著改
# 句子編號：t10、範圍 t19-20／t19–t20／t5 – t6、連續的 t1-t2-t3、已經有段號的 s1-t10。前後不能黏著英數字（和網站的 reviewTime.ts 同一套認法）。
# 破折號前後有空白時，後面一定要接 t 才算範圍：「t5 - 10 seconds」「t5 — 3 distractors」是一般文字（#287）
_TURN_SEP = r"(?:[-–—]t?|\s*[-–—]\s*t)"
_TURN_REF = re.compile(rf"(?<![A-Za-z0-9-])(?:s(\d{{1,2}})-)?t(\d{{1,3}})((?:{_TURN_SEP}\d{{1,3}})*)(?![A-Za-z0-9])")


def exam_id_of(set_ids):
    """完整考卷的編號：各段題組的編號（照段序）雜湊成 8 位數字，不會是 0 開頭。同樣幾段永遠同一個編號，換掉任何一段就換編號。"""
    h = int(hashlib.sha256("|".join(set_ids).encode("utf-8")).hexdigest(), 16)
    return str(10_000_000 + h % 90_000_000)


def prefix_turns(text, section):
    """AI 審稿意見裡的句子編號補上段號：t10 → s1-t10，t19-20 → s1-t19–s1-t20，t1-t2-t3 → s1-t1–s1-t2–s1-t3。
    已經有段號的照它自己的段號，不重複加；補過再補一次結果不變。"""
    def sub(m):
        pre = f"s{m.group(1) or section}-"
        nums = [m.group(2)] + re.findall(r"\d{1,3}", m.group(3))
        return "–".join(f"{pre}t{n}" for n in nums)
    return _TURN_REF.sub(sub, text) if isinstance(text, str) else text


def _prefix_review(provenance, section):
    """一段的 AI 審稿意見和自動警告：給人看的文字補段號。回傳新的物件。"""
    out = dict(provenance)
    review = out.get("ai_review")
    if review and review.get("findings"):
        out["ai_review"] = {**review, "findings": [{**f, **{k: prefix_turns(f[k], section) for k in ("message", "suggestion") if k in f}}
                                                   for f in review["findings"]]}
    if out.get("warnings"):
        out["warnings"] = [{**w, "message": prefix_turns(w["message"], section)} if "message" in w else w for w in out["warnings"]]
    return out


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
            "paper": {"blocks": blocks}, "answers": s["answers"], "transcript": transcript, "provenance": _prefix_review(s["provenance"], n)}


def _verdict(sections):
    """各段的 AI 審稿都 pass 才是 pass。"""
    ok = all((s["provenance"].get("ai_review") or {}).get("verdict") == "pass" for s in sections)
    return "pass" if ok else "needs_human"


TEST_TITLE = re.compile(r"Test \d{3,}")


def next_exam_title(exams_root, exam_id=None):
    """整份考卷的預設標題 Test NNN：NNN ＝ 資料夾裡現有 Test 編號的最大值 +1（三位數補零；刪掉一套也不會重號，標題不是 Test NNN 的不算）。
    exam_id 的考卷已經在資料夾裡（原地重產）且標題本來就是 Test NNN，沿用，不會因為算到自己而跳號。"""
    root = Path(exams_root)
    nums = []
    if root.is_dir():
        for d in root.iterdir():
            f = d / "set.json"
            old = read_json(f).get("title") if f.is_file() else None
            if isinstance(old, str) and TEST_TITLE.fullmatch(old):
                if d.name == exam_id:
                    return old
                nums.append(int(old[5:]))
    return f"Test {max(nums, default=0) + 1:03d}"


def compose_exam(exam_id, set_jsons, timing, audio, per_section, title=None):
    """set_jsons：各段的打包內容；timing：make_exam.py 算出來的整條時間軸；audio：錄音的位元組。"""
    sections = [section_entry(s, first_question_of(s.get("ielts_section", 1), per_section))
                for s in sorted(set_jsons, key=lambda s: s.get("ielts_section", 1))]
    return {
        "schema_version": EXAM_SCHEMA_VERSION, "schema_minor": EXAM_SCHEMA_MINOR,
        "set_id": exam_id,
        # 標題是流水號 Test NNN（#322），由呼叫端用 next_exam_title 算好傳進來；沒給就退回考卷編號
        "title": title or exam_id,
        "question_count": sum(len(s["answers"]["answers"]) for s in sections),
        "sections": sections,
        "timing": {"set_id": exam_id, "total_seconds": timing.get("total_seconds"),
                   "events": [_pick(e, ["type", "id", "section", "start", "end", "questions", "seconds", "group"]) for e in timing["events"]]},
        "audio": {"file": "audio.mp3", "bytes": len(audio), "sha256": hashlib.sha256(audio).hexdigest(), "seconds": timing.get("total_seconds")},
        "ai_review_verdict": _verdict(sections),
    }


@cache
def _exam_validator():
    return jsonschema.Draft202012Validator(json.loads((ROOT / "schema" / "exam.schema.json").read_text(encoding="utf-8")))


def schema_problems(exam):
    """照 schema/exam.schema.json 檢查（#300）。回傳問題清單，每條帶出錯的位置（例如 sections/1/paper/blocks/0）。"""
    # oneOf（區塊類型）不合時，best_match 往下找到真正出錯的欄位，不只報「整個區塊都不合」
    errors = [jsonschema.exceptions.best_match([e]) for e in _exam_validator().iter_errors(exam)]
    errors.sort(key=lambda e: list(map(str, e.absolute_path)))
    return [f"{'/'.join(map(str, e.absolute_path)) or '（最上層）'}：{_short(e.message)}" for e in errors]


def _short(text, limit=200):
    return text if len(text) <= limit else text[:limit] + "…"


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


def _refuse_collision(old, sources):
    """算出來的編號已經被另一個組合用掉（雜湊碰撞）：不覆蓋，請人用 --id 另給。同樣的組合重跑就照常覆蓋。"""
    if not old.exists():
        return
    before = [s.get("source_set_id") for s in read_json(old).get("sections", [])]
    if before != sources:
        raise StepError(f"考卷編號 {old.parent.name} 已經是另一份考卷（{'、'.join(map(str, before))}），"
                        f"這次是 {'、'.join(sources)}。用 --id 另外指定編號", 1)


def _new_exam_id(sources, out_root):
    """--new-id：網站上已刪除的考卷用過這個編號（上傳被擋 setIdTaken）時另給一個。
    由各段編號加流水號雜湊，跳過本機輸出資料夾已有的編號；同樣的本機狀態結果固定。"""
    n = 1
    while (out_root / exam_id_of([*sources, f"new-{n}"])).exists():
        n += 1
    return exam_id_of([*sources, f"new-{n}"])


def _run(ctx):
    args, flags = ctx["args"], ctx["flags"]
    if not args:
        raise StepError("用法：exam <題組資料夾> [<題組資料夾>…] [--id <考卷編號> | --new-id] [--title 標題] [--open]\n"
                        "  每個 section 給一個已經打包過的題組；考卷編號預設由各段題組的編號算出來（8 位數字）\n"
                        "  --new-id：網站說這個編號是已刪除的題組用過的（setIdTaken）時，另給一個沒用過的編號", 2)
    if isinstance(flags.get("new-id"), str):
        raise StepError("--new-id 不帶值：放在題組資料夾後面", 2)
    if isinstance(flags.get("id"), str) and flags.get("new-id") is True:
        raise StepError("--id 和 --new-id 只能給一個", 2)
    base = load_content()                 # 每個題組各用自己的快照，不沿用第一個題組的
    per_section = base["profile"]["question_count"]["value"]
    picked, notes = {}, []                # notes：打包時的注意事項（例如剔除超字數的可接受答案，#309），合成完一起印
    for a in args:
        d = Path(a).resolve()
        content = content_for(d, base)
        prep = prepare_bundle(d, content)
        if not prep["ok"]:
            raise StepError("\n".join(f"{d.name} 不能合成：{p}" for p in prep["problems"]), 1)
        sj = prep["set_json"]
        notes += [f"{d.name} {w}" for w in prep["warnings"]]
        n = sj["ielts_section"]
        if n in picked:
            raise StepError(f"Section {n} 給了兩個題組：{picked[n]['set_json']['set_id']}、{sj['set_id']}", 2)
        speak = section_options(d, content, {}) or {"section": 1, "pause_seconds": float(S1_PAUSE_SECONDS), "check_seconds": float(S1_CHECK_SECONDS), "scenario": None}
        picked[n] = {"set_json": sj, "plan": {"section": n, "set_dir": str(d), "first_question": first_question_of(n, per_section),
                                               "pause": speak["pause_seconds"], "check": speak["check_seconds"], "scenario": speak["scenario"]}}
    order = sorted(picked)
    sources = [picked[n]["set_json"]["set_id"] for n in order]
    given = isinstance(flags.get("id"), str)
    out_root = Path(flags["out"]).resolve() if isinstance(flags.get("out"), str) else out_dir() / "exams"
    if flags.get("new-id") is True:
        exam_id, given = _new_exam_id(sources, out_root), True
    else:
        exam_id = flags["id"] if given else exam_id_of(sources)
    if not given:
        _refuse_collision(out_root / exam_id / "set.json", sources)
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
                        title=flags["title"] if isinstance(flags.get("title"), str) else next_exam_title(out_root, exam_id))
    # 先照 schema 檢查格式：格式不合的考卷不寫檔，也不再跑 check_exam（它假設形狀是對的）
    problems = schema_problems(exam)
    if problems:
        raise StepError("\n".join(f"不能合成，格式不合 exam.schema.json：{p}" for p in problems), 1)
    problems = check_exam(exam)
    if problems:
        raise StepError("\n".join(f"不能合成：{p}" for p in problems), 1)
    out = write_exam(exam, audio, out_root)
    page = work / "preview.html"
    from .listen import listen_result      # 同一個考卷編號重組過、錄音換了，預覽頁會標出結果是舊的
    page.write_text(render_exam_preview(exam, audio="audio/full.mp3", listen=listen_result(work)), encoding="utf-8")
    if flags.get("open") is True:
        webbrowser.open(page.as_uri())
    return {"stdout": f"{exam_id}「{exam['title']}」{len(order)} 段、{exam['question_count']} 題，錄音 {exam['audio']['seconds'] / 60:.1f} 分鐘，AI 審稿結論 {exam['ai_review_verdict']}\n"
                      f"  {out / 'set.json'}\n  {out / 'audio.mp3'}\n  預覽頁 {page}\n"
                      "  上傳到網站前，先打開預覽頁聽一遍、看過題目卷和答案" + "".join(f"\n  注意：{x}" for x in notes)
                      + (f"\n  這是 --new-id 給的新編號：之後改版重組要帶 --id {exam_id}，網站上才會同編號覆蓋" if flags.get("new-id") is True else "")}


exam = Step(name="exam", kind="command", needs=[], produces=["<out>/exams/<exam-id>/set.json", "<out>/exams/<exam-id>/audio.mp3"], run=_run)
