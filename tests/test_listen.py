"""聽錄音作答（#307）：聽到的號碼分組、答案句比對（C1～C3）、AI 作答比對（L1～L3）、prompt 不給逐字稿、
listen 指令（題組、完整考卷）不改其他檔案、沿用快取、記用量、預覽頁、stats。全部用假的 Whisper 和假的 AI。"""
import hashlib
import importlib.util
import json
import shutil
from pathlib import Path

import pytest

from src.core.answer import full_key
from src.core.listen import answer_heard, clock, find_mismatches, wrong_answers
from src.core.preview import render_exam_preview, render_preview
from src.core.read_as import heard_grouping
from src.core.usage import exam_sets, format_exam
from src.errors import StepError
from src.listen import listen, listen_result
from src.steps.blind import build_blind_prompt
from src.steps.listen import build_listen_prompt

ROOT = Path(__file__).resolve().parent.parent
FIX = Path(__file__).resolve().parent / "fixtures"
SAMPLE = FIX / "set-sample"


def load(name):
    return json.loads((SAMPLE / name).read_text(encoding="utf-8"))


SCRIPT, PLAN, PAPER = load("script.json"), load("plan.json"), load("paper.json")

# s1-car-0003（qg-accept，#284 驗收產生、還沒有 read_as）第 4 題的三輪，和 #310 修好之後 Whisper 聽到的寫法
CAR = {"turns": [
    {"id": "t11", "speaker": "A", "text": "And I'll need to see your driving licence. Have you got it with you?"},
    {"id": "t12", "speaker": "B", "text": "Right here. Let's see... the number on it is 8417263."},
    {"id": "t13", "speaker": "A", "text": "So that's 8470263?"},
    {"id": "t14", "speaker": "B", "text": "No, it's 8417263. Seventeen, not seventy, in the middle there. The print's pretty small, I know."},
    {"id": "t15", "speaker": "A", "text": "Got it, thanks."},
], "evidence": [{"question_id": "q04", "turn": "t14", "quote": "No, it's 8417263."}]}
CAR_PLAN = {"answers": [{"question_id": "q04", "answer": "8417263", "accepted": [], "type": "number", "trap": "similar_numbers", "answer_policy": "digits_only"}]}
CAR_OLD = {"t11": "And I'll need to see your driving licence. Have you got it with you?",
           "t12": "Right here. Let's see. The number on it is 8417263.",
           "t13": "So that's 8 4 7 0 2 6 3.",
           "t14": "No, it's 8-4-1-7-2-6-3. 17, not 70, in the middle there. The print's pretty small, I know.",
           "t15": "Got it, thanks."}
CAR_FIXED = {**CAR_OLD, "t12": "Right here. Let's see. The number on it is 84 17 263.", "t13": "So that's 8470263?",
             "t14": "No, it's 84, 17, 263. 17, not 70, in the middle there. The print's pretty small, I know."}


def heard_map(texts):
    return {k: {"heard": v, "start": 10.0 * n, "end": 10.0 * n + 5, "speaker": "A"} for n, (k, v) in enumerate(texts.items())}


def sample_heard(**changes):
    """set-sample 的「聽到的字」：照 Whisper 的習慣寫（數字寫阿拉伯數字），再換掉指定的輪次。"""
    texts = {t["id"]: t["text"] for t in SCRIPT["turns"]}
    texts["t20"] = "Let me have a look. It's here somewhere, um, in my wallet. Right, it's 24, 16, 30, 85. Quite a mouthful, isn't it?"
    texts.update(changes)
    return heard_map(texts)


def key(plan=PLAN):
    return full_key(plan, PAPER, {}, articles=False)


# ---- 聽到的號碼分組 ----

def test_聽到的號碼分組():
    assert heard_grouping("No, it's 8-4-1-7-2-6-3. 17, not 70", "8417263") == [list("8417263")]
    assert heard_grouping("So that's 8 4 7 0 2 6 3.", "8470263") == [list("8470263")]
    assert heard_grouping("No, it's 84, 17, 263. 17, not 70", "8417263") == [["84", "17", "263"]]
    assert heard_grouping("the number on it is 8417263.", "8417263") == [["8417263"]]
    assert heard_grouping("it is 8470263", "8417263") == []
    assert heard_grouping("it's 1 84 17 263", "8417263") == [["84", "17", "263"]]       # 前面多一個數字也找得到


def test_秒數寫法():
    assert clock(166.54) == "2:46.5"
    assert clock(5) == "0:05.0"


# ---- C2：s1-car-0003 第 4 題（AC-5 的單元版） ----

def test_原版一位一位念_抓到第4題():
    found = find_mismatches(CAR_PLAN, CAR, heard_map(CAR_OLD))
    c2 = [f for f in found if f["check"] == "C2"]
    assert c2 and all(f["question_id"] == "q04" for f in c2)
    assert any(f["level"] == "warn" and "t14" in f["turns"] for f in c2)
    assert not [f for f in found if f["check"] == "C1"]           # 每一位都念了，答案本身聽得到


def test_修好之後照分組念_不出warn():
    found = find_mismatches(CAR_PLAN, CAR, heard_map(CAR_FIXED))
    assert not [f for f in found if f["level"] == "warn"]
    assert not [f for f in found if f["check"] == "C2"]               # t12 聽得到 84 17 263


def test_連成一串分不出念法_只是info():
    found = find_mismatches(CAR_PLAN, CAR, heard_map({**CAR_OLD, "t14": "No, it's 8417263. 17, not 70, in the middle there. The print's pretty small, I know."}))
    c2 = [f for f in found if f["check"] == "C2"]
    assert [(f["level"], f["turns"]) for f in c2] == [("info", ["t12", "t14"])]


# ---- C1、C3：常見寫法差異不誤報 ----

def test_聽得清楚的題組沒有warn():
    found = find_mismatches(key(), SCRIPT, sample_heard(
        t10="No, no, it's the 17th of November. I'll be 19, which feels terribly old.",       # 日期寫法不同
        t14="Wittersham Road. That's W-I-T-T-E-R-S-H-A-M. People always get it wrong because it sounds like there ought to be an extra T in the middle.",
        t16="Yes, it's 07700 900614. I only got the new SIM last week, so I still have to look it up every time somebody asks.",   # 電話分組不同
    ))
    assert [f for f in found if f["level"] == "warn"] == []


def test_答案沒聽到_C1():
    found = find_mismatches(key(), SCRIPT, sample_heard(
        t14="Wittersham Road. That's W-I-T-E-R-S-H-A-M. People always get it wrong.",
        t12="Well, no, I'm in a shared house just off the ring road. It's number 62, no sorry, 62."))
    c1 = {(f["question_id"], f["level"]) for f in found if f["check"] == "C1"}
    assert c1 == {("q02", "warn"), ("q03", "warn")}              # 52 聽成 62；拼字少一個 T
    assert any("W-I-T-E-R-S-H-A-M" in f["why"] for f in found if f["question_id"] == "q03")


def test_拼字沒聽到字母_只是info():
    found = find_mismatches(key(), SCRIPT, sample_heard(t14="Wittersham Road. That's Wittersham. People always get it wrong."))
    assert [(f["check"], f["level"]) for f in found if f["question_id"] == "q03" and f["check"] == "C1"] == [("C1", "info")]


def test_拼字和名字():
    entry = {"answer": "Wittersham", "accepted": [], "answer_policy": "exact_word"}
    assert answer_heard(entry, "That's W-I-T-T-E-R-S-H-A-M.")
    assert answer_heard(entry, "It's Wittersham Road.")
    assert not answer_heard(entry, "That's W-I-T-E-R-S-H-A-M.")


def test_一位一位念的號碼_沒有分組說事就不報():
    found = find_mismatches(key(), SCRIPT, sample_heard(t20="Right, it's 2 4 1 6 3 0 8 5. Quite a mouthful, isn't it?"))
    c2 = [f for f in found if f["check"] == "C2"]
    assert c2 and c2[0]["question_id"] == "q05" and c2[0]["level"] == "warn"    # 稿子說 Sixteen, not sixty，錄音一位一位念


def test_整句漏字只是info():
    found = find_mismatches(key(), SCRIPT, sample_heard(t28="Mostly course books."))
    c3 = [f for f in found if f["check"] == "C3"]
    assert c3 and all(f["level"] == "info" for f in c3)


# ---- L：AI 聽錄音作答 ----

def test_答錯有備選信心低():
    reply = {"answers": [{"question_id": "q04", "answer": "8470263", "alternatives": ["8417263"], "confidence": "low", "heard_in": ["t13"], "note": "two readings"}]}
    found = wrong_answers(CAR_PLAN, reply)
    assert [(f["check"], f["level"]) for f in found] == [("L1", "warn"), ("L3", "info")]     # 備選就是答案本身，不算 L2
    assert found[0]["heard_in"] == ["t13"]
    assert wrong_answers(CAR_PLAN, {"answers": []})[0]["why"] == "沒有回答這一題"
    reply = {"answers": [{"question_id": "q04", "answer": "8417263", "alternatives": ["8470263"], "confidence": "high"}]}
    assert [f["check"] for f in wrong_answers(CAR_PLAN, reply)] == ["L2"]


# ---- prompt：不給逐字稿、答案、evidence ----

def test_prompt只有題目卷和聽到的字():
    turns = [{"id": t["id"], "speaker": t["speaker"], "heard": "HEARD-" + t["id"]} for t in SCRIPT["turns"]]
    p = build_listen_prompt(PAPER, turns)
    assert "t20 B: HEARD-t20" in p
    assert "Library Membership Application" in p
    for t in SCRIPT["turns"]:
        assert t["text"] not in p
    for a in PLAN["answers"]:
        assert a.get("note", "§") not in p
    for e in SCRIPT["evidence"]:
        assert e["quote"] not in p
    assert "Wittersham" not in p and "Northgate" not in p


def test_盲答prompt沒變():
    p = build_blind_prompt(PAPER, SCRIPT)
    assert "B: No, 2416. Sixteen, not sixty. Then 3085 after that." in p
    assert "- Date of birth: [q01] ______" in p


# ---- listen 指令 ----

def _timing(turns, prefix="", section=None, offset=0.0):
    ev, pos = [{"type": "announce", "id": prefix + "intro", "text": "Section 1.", "start": offset, "end": offset + 5}], offset + 5
    for t in turns:
        e = {"type": "turn", "id": prefix + t["id"], "speaker": t["speaker"], "text": t["text"], "start": round(pos, 2), "end": round(pos + 4, 2)}
        if section:
            e["section"] = section
        ev.append(e)
        pos += 4.5
    return ev


def make_set(tmp, name="s1-library-0001"):
    d = tmp / "sets" / name
    shutil.copytree(SAMPLE, d)
    (d / "meta.json").write_text("{}", encoding="utf-8")
    (d / "audio").mkdir()
    (d / "audio" / "full.mp3").write_bytes(b"fake mp3")
    (d / "audio" / "timing.json").write_text(json.dumps({"events": _timing(SCRIPT["turns"])}), encoding="utf-8")
    return d


class FakeWhisper:
    """假的轉文字：照時間軸寫 heard.json，聽到的字由 texts 決定（沒給就照逐字稿）。"""
    def __init__(self, texts=None):
        self.calls, self.texts = 0, texts or {}

    def __call__(self, mp3, timing, out):
        self.calls += 1
        events = json.loads(Path(timing).read_text(encoding="utf-8"))["events"]
        turns = [dict({k: e[k] for k in ("id", "speaker", "start", "end") if k in e}, **({"section": e["section"]} if "section" in e else {}),
                      heard=self.texts.get(e["id"], e["text"])) for e in events if e["type"] == "turn"]
        Path(out).parent.mkdir(parents=True, exist_ok=True)
        Path(out).write_text(json.dumps({"audio_sha1": hashlib.sha1(Path(mp3).read_bytes()).hexdigest(), "model": "fake", "turns": turns}), encoding="utf-8")


class FakeAI:
    def __init__(self, answers):
        self.calls, self.answers = [], answers

    @property
    def provider(self):
        def generate(kind, prompt, d):
            self.calls.append((kind, prompt, Path(d)))
            response = Path(d) / "responses" / f"{kind}.json"
            if response.exists():
                return {"status": "done", "data": json.loads(response.read_text()), "event": {"usage": None, "reused": True}}
            data = {"answers": [{"question_id": q, "answer": a, "alternatives": [], "confidence": "high", "heard_in": [], "note": ""} for q, a in self.answers.items()],
                    "unclear": [{"turn": "t22", "what": "sixteen not sixty but digits were read one by one"}]}
            response.parent.mkdir(parents=True, exist_ok=True)
            response.write_text(json.dumps(data))
            return {"status": "done", "data": data, "event": {"usage": {"input": 3000, "cache_write": 0, "cache_read": 0, "output": 500, "cost_usd": 0.01}}}
        return {"name": "claude", "generate": generate}


RIGHT = {a["question_id"]: a["answer"] for a in PLAN["answers"]}


def digest(d):
    return {str(p.relative_to(d)): hashlib.sha1(p.read_bytes()).hexdigest() for p in sorted(d.rglob("*")) if p.is_file()}


def test_題組_結果寫在listen_其他檔案不動(tmp_path):
    d = make_set(tmp_path)
    before = digest(d)
    whisper, ai = FakeWhisper({"t20": "Right, it's 2 4 1 6 3 0 8 5."}), FakeAI({**RIGHT, "q02": "62"})
    code, result = listen(d, {"text": "claude"}, out=lambda m: None, transcribe=whisper, provider=ai.provider)
    assert code == 0
    after = digest(d)
    changed = {k for k in after if before.get(k) != after[k]}
    assert all(k.startswith("listen/") or k == "events.jsonl" for k in changed), changed
    assert (d / "listen" / "result.json").exists() and (d / "listen" / "heard.json").exists()
    wrong = result["wrong"]
    assert wrong[0]["question_id"] == "q02" and wrong[0]["lines"][0]["turn"] == "t12"      # AC-2：逐字稿、聽到的、秒數
    assert wrong[0]["lines"][0]["transcript"].startswith("Well, no") and wrong[0]["lines"][0]["at"]
    assert any(f["check"] == "C2" and f["question_id"] == "q05" for f in result["mismatch"])
    assert result["unclear"][0]["turn"] == "t22" and result["unclear"][0]["at"]
    events = [json.loads(x) for x in (d / "events.jsonl").read_text().splitlines()]
    assert [(e["step"], e["kind"]) for e in events] == [("generate", "listen")]
    assert events[0]["usage"]["input"] == 3000


def test_錄音沒變不重轉_prompt沒變不重問(tmp_path):
    d = make_set(tmp_path)
    whisper, ai = FakeWhisper(), FakeAI(RIGHT)
    listen(d, {"text": "claude"}, out=lambda m: None, transcribe=whisper, provider=ai.provider)
    listen(d, {"text": "claude"}, out=lambda m: None, transcribe=whisper, provider=ai.provider)
    assert whisper.calls == 1
    assert (d / "listen" / "responses" / "listen.json").exists()
    events = [json.loads(x) for x in (d / "events.jsonl").read_text().splitlines()]
    assert [e.get("reused") for e in events] == [None, True]        # 第二次沿用回覆，沒花 token
    (d / "audio" / "full.mp3").write_bytes(b"new mp3")              # 錄音換了 → 重轉；聽到的字一樣所以 prompt 一樣
    assert listen_result(d)["stale"] is True
    listen(d, {"text": "claude"}, out=lambda m: None, transcribe=whisper, provider=ai.provider)
    assert whisper.calls == 2
    assert listen_result(d)["stale"] is False


def test_asr_only不問AI(tmp_path):
    d = make_set(tmp_path)
    ai = FakeAI(RIGHT)
    code, result = listen(d, {"asr-only": True}, out=lambda m: None, transcribe=FakeWhisper(), provider=ai.provider)
    assert code == 0 and ai.calls == [] and result["asr_only"] and result["wrong"] == []
    assert not (d / "events.jsonl").exists()


def test_不是題組也不是考卷(tmp_path):
    with pytest.raises(StepError):
        listen(tmp_path, {}, out=lambda m: None, transcribe=FakeWhisper())


def make_exam(tmp):
    s1 = make_set(tmp)
    e = tmp / "exams" / "12345678"
    (e / "audio").mkdir(parents=True)
    (e / "audio" / "full.mp3").write_bytes(b"exam mp3")
    (e / "audio" / "timing.json").write_text(json.dumps({"events": _timing(SCRIPT["turns"], "s1-", 1, 0.0)}), encoding="utf-8")
    (e / "exam.json").write_text(json.dumps({"set_id": "12345678", "sections": [{"section": 1, "set_dir": str(s1), "first_question": 1}]}), encoding="utf-8")
    return s1, e


def test_完整考卷_結果和用量寫在考卷資料夾(tmp_path):
    s1, e = make_exam(tmp_path)
    before = digest(s1)
    ai = FakeAI({**RIGHT, "q05": "24603085"})
    code, result = listen(e, {"text": "claude"}, out=lambda m: None, transcribe=FakeWhisper({"s1-t20": "Right, it's 2 4 1 6 3 0 8 5."}), provider=ai.provider)
    assert code == 0
    assert digest(s1) == before                                     # 各段題組資料夾只讀
    assert ai.calls[0][2] == e / "listen" / "s1"
    w = result["wrong"][0]
    assert (w["section"], w["question_number"], w["lines"][0]["turn"]) == (1, 5, "s1-t20")
    assert any(f["check"] == "C2" and f["section"] == 1 for f in result["mismatch"])
    events = [json.loads(x) for x in (e / "events.jsonl").read_text().splitlines()]
    assert events[0]["kind"] == "listen" and events[0]["section"] == 1
    text = format_exam(e, exam_sets(e))
    assert "完整考卷本身" in text and "listen" in text


# ---- 預覽頁 ----

def test_預覽頁_沒有結果時不變_有結果多一段(tmp_path):
    sk = load("skeleton.json")
    plain = render_preview(PAPER, sk, PLAN, SCRIPT, audio="audio/full.mp3")
    assert render_preview(PAPER, sk, PLAN, SCRIPT, audio="audio/full.mp3", listen=None) == plain
    d = make_set(tmp_path)
    listen(d, {"text": "claude"}, out=lambda m: None, transcribe=FakeWhisper({"t20": "Right, it's 2 4 1 6 3 0 8 5."}), provider=FakeAI({**RIGHT, "q02": "62"}).provider)
    page = render_preview(PAPER, sk, PLAN, SCRIPT, audio="audio/full.mp3", listen=listen_result(d))
    assert "<h2>聽錄音作答</h2>" in page and "qgSeek(" in page and "q02" not in page.split("聽錄音作答")[0]
    assert "錄音已經換過" not in page
    stale = render_preview(PAPER, sk, PLAN, SCRIPT, audio="audio/full.mp3", listen={**listen_result(d), "stale": True})
    assert "錄音已經換過" in stale


def test_完整考卷預覽_沒有結果時不變():
    exam = {"set_id": "1", "title": "T", "question_count": 0, "audio": {"seconds": 60}, "ai_review_verdict": "pass", "schema_version": 3, "schema_minor": 0, "sections": []}
    assert render_exam_preview(exam, audio="a.mp3") == render_exam_preview(exam, audio="a.mp3", listen=None)
    assert "聽錄音作答" in render_exam_preview(exam, audio="a.mp3", listen={"wrong": [], "mismatch": [], "unclear": [], "questions": 10, "model": "m"})


# ---- 轉文字腳本（不載入 Whisper） ----

def test_轉文字腳本只轉每一輪_前後多留一點():
    spec = importlib.util.spec_from_file_location("listen_asr", ROOT / "speech" / "mixed" / "listen_asr.py")
    asr = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(asr)
    events = [{"type": "announce", "id": "intro", "start": 0, "end": 2}, {"type": "pause", "id": "p", "start": 2, "end": 4},
              {"type": "turn", "id": "s1-t1", "speaker": "A", "start": 4, "end": 6, "section": 1}, {"type": "turn", "id": "s1-t2", "speaker": "B", "start": 6.5, "end": 10, "section": 1}]
    audio = list(range(100))           # 10 取樣／秒、10 秒
    got = []
    turns = asr.transcribe(audio, 10, events, lambda a: got.append((a[0], a[-1])) or "hi")
    assert [t["id"] for t in turns] == ["s1-t1", "s1-t2"] and turns[0]["section"] == 1 and turns[1]["heard"] == "hi"
    assert got == [(39, 60), (64, 99)]   # 3.9～6.1 秒、6.4～10 秒（最後不超過整份錄音）


# ---- review-20261201-01 的兩個拼字誤報 ----

ZED = {"turns": [{"id": "t1", "speaker": "B", "text": "It's Hazelwood, H-A-Z-E-L-W-O-O-D."}], "evidence": [{"question_id": "q01", "turn": "t1"}]}
ZED_PLAN = {"answers": [{"question_id": "q01", "answer": "Hazelwood", "accepted": [], "type": "name_spelled", "answer_policy": "exact_word"}]}


def test_拼字的Z念成zed_不誤報():
    for heard in ("It's Hazelwood, H-A-zed-E-L-W-O-O-D.", "It's Hazelwood. H. A. Zed. E. L. W. O. O. D."):
        found = find_mismatches(ZED_PLAN, ZED, heard_map({"t1": heard}))
        assert [f for f in found if f["check"] == "C1"] == [], heard


def test_拼字用點寫_名字聽成同音別字_不算聽不到():
    script = {"turns": [{"id": "t1", "speaker": "B", "text": "It's Halden, H-A-L-D-E-N."}], "evidence": [{"question_id": "q01", "turn": "t1"}]}
    plan = {"answers": [{"question_id": "q01", "answer": "Halden", "accepted": [], "type": "name_spelled", "answer_policy": "exact_word"}]}
    found = find_mismatches(plan, script, heard_map({"t1": "It's Haldon. H. A. L. D. E. N."}))
    assert [f for f in found if f["check"] == "C1"] == []
    found = find_mismatches(plan, script, heard_map({"t1": "It's Haldon. H. A. L. D. O. N."}))       # 拼錯照樣報
    assert {f["level"] for f in found if f["check"] == "C1"} == {"warn"}
