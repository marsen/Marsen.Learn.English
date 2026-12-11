"""完整考卷（格式 3.0）：多段合成、題號位移、id 前綴、單選與配對的格式、Section 4 單獨打包、一個指令看結果。
Section 2、3 的出題流程還沒做（#283），這裡用樣本證明格式裝得下、合成處理得了。"""
import copy
import importlib.util
import json
import sys
from types import SimpleNamespace

import jsonschema
import pytest

from src import exam as exam_mod
from src.cli import main
from src.content import content_for, load_content
from src.core.answer import matches_answer
from src.core.preview import render_exam_preview
from src.exam import check_exam, compose_exam, exam_id_of, first_question_of, next_exam_title, prefix_turns, renumber
from src.steps.bundle import prepare_bundle

from .test_run import ROOT, stamp_ready, stamped_fixture

np = pytest.importorskip("numpy")
sys.path.insert(0, str(ROOT / "speech" / "common"))
_spec = importlib.util.spec_from_file_location("mixed_make_exam", ROOT / "speech" / "mixed" / "make_exam.py")
me = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(me)
# make_exam 用名字 import 同資料夾的 make_audio；測試載完就把名字和路徑還回去，別的測試（Kokoro 的 make_audio）才不會拿錯
sys.modules.pop("make_audio", None)
sys.path.remove(str(ROOT / "speech" / "mixed"))

V3 = jsonschema.Draft202012Validator(json.loads((ROOT / "schema" / "exam.schema.json").read_text(encoding="utf-8")))
V2 = jsonschema.Draft202012Validator(json.loads((ROOT / "schema" / "set.schema.json").read_text(encoding="utf-8")))
VOICES = {"announcer": me.mk.ANNOUNCER, "A": {"id": "va", "engine": "kokoro", "accent": "en-GB"}, "B": {"id": "vb", "engine": "kokoro", "accent": "en-US"}}


class _Fake:
    def say(self, text, voice, seed=0):
        return np.ones(int(me.SR * 0.1), dtype=np.float32) * 0.1


def _fetch(seg):
    return _Fake().say(seg.text, seg.voice)


me.mk.ENGINE_CLASSES.update({n: _Fake for n in ("kokoro", "breeze", "higgs")})


# ---- 樣本：四段，Section 2、3 是單選 5 題 ＋ 配對 5 題 ----

def _script(speakers, n=10):
    turns = [{"id": f"t{i}", "speaker": speakers[i % len(speakers)], "text": f"Sentence {i} says word{i}."} for i in range(1, n + 3)]
    return {"set_id": "x", "turns": turns, "evidence": [{"question_id": f"q{i:02d}", "turn": f"t{i + 1}", "quote": f"word{i + 1}"} for i in range(1, n + 1)]}


def _provenance(verdict="pass"):
    return {"generator_version": "t", "plan": {}, "script": {}, "blind": {}, "validate": {"ok": True},
            "ai_review": {"verdict": verdict, "findings": [{"question_id": "q02", "category": "trap", "severity": "info", "message": "q02 is fine.", "suggestion": None}]},
            "warnings": [{"id": "w01", "source": "blind", "rule": "B2", "question_id": "q03", "message": "m", "ai_ruling": "ok"}]}


def choice_set(section, verdict="pass"):
    """單一 section 的樣本（2.2 的形狀，但題目卷是 blocks）：單選 q01–q05、配對 q06–q10。"""
    letters = "ABCDEFG"
    blocks = [
        {"type": "choice", "instruction": "Choose the correct letter, A, B or C.",
         "questions": [{"question_id": f"q{i:02d}", "stem": f"Stem {i}", "options": [{"key": k, "text": f"option {k}{i}"} for k in "ABC"]} for i in range(1, 6)]},
        {"type": "matching", "instruction": "Choose FIVE answers from the box and write the correct letter, A-G.",
         "options": [{"key": k, "text": f"feature {k}"} for k in letters],
         "items": [{"question_id": f"q{i:02d}", "text": f"Item {i}"} for i in range(6, 11)]}]
    answers = [{"question_id": f"q{i:02d}", "field_id": f"f{i}", "answer": "ABC"[i % 3] if i <= 5 else letters[i - 6], "accepted": [],
                "type": "choice" if i <= 5 else "matching", "trap": "distractor", "answer_policy": "letter", "note": f"q{i:02d} is said in t{i + 1}."} for i in range(1, 11)]
    script = _script(["A"] if section == 2 else ["A", "B"])
    return {"schema_version": 2, "schema_minor": 2, "set_id": f"s{section}-sample-0001", "ielts_section": section, "title": f"Sample {section}", "topic": f"topic-{section}",
            "question_count": 10, "paper": {"type": "blocks", "title": f"Sample {section}", "blocks": blocks},
            "answers": {"set_id": f"s{section}-sample-0001", "topic": f"topic-{section}", "answers": answers, "cast": {"A": {"id": "va"}}},
            "transcript": {"turns": script["turns"], "evidence": [{k: e[k] for k in ("question_id", "turn", "quote")} for e in script["evidence"]]},
            "provenance": _provenance(verdict)}, script


def form_set(tmp_path, section, name):
    """填空題的樣本：用測試題組真的打包一次，再標成指定的 section。"""
    d = stamped_fixture(tmp_path / name, name)
    prep = prepare_bundle(d, load_content())
    assert prep["ok"], prep["problems"]
    sj = {**prep["set_json"], "ielts_section": section}
    sj["provenance"]["ai_review"] = {"verdict": "pass", "findings": []}
    return sj, json.loads((d / "script.json").read_text()), d


def four_sections(tmp_path, s3_verdict="pass"):
    s1, script1, d1 = form_set(tmp_path, 1, "s1-fix-0001")
    s4, script4, _ = form_set(tmp_path, 4, "s4-fix-0001")
    (s2, script2), (s3, script3) = choice_set(2), choice_set(3, s3_verdict)
    plans = []
    for n, script, pause in ((1, script1, 20), (2, script2, 30), (3, script3, 30), (4, script4, 30)):
        first = first_question_of(n, 10)
        groups = me.mk.plan_groups(str(d1 / "paper.json"), script) if n == 1 else me.mk.one_group(script, first)
        plans.append({"section": n, "script": script, "voices": VOICES, "groups": groups,
                      "args": SimpleNamespace(section=n, first_question=first, pause=pause, check=30, scenario="You will hear something.")})
    audio, events = me.compose(plans, _fetch, gap_seconds=2, closing="That is the end of the listening test.")
    timing = {"set_id": "exam", "total_seconds": round(len(audio) / me.SR, 1), "events": events}
    return [s1, s2, s3, s4], timing, audio


# ---- 錄音的排法 ----

def test_sections_are_laid_out_in_one_recording_with_prefixed_ids_and_exam_wide_numbers(tmp_path):
    _, timing, audio = four_sections(tmp_path)
    ev = timing["events"]
    assert [e["section"] for e in ev[:-1]] == sorted(e["section"] for e in ev[:-1]) and {e["section"] for e in ev[:-1]} == {1, 2, 3, 4}
    assert all(e["id"].startswith(f"s{e['section']}-") for e in ev[:-1])
    assert ev[-1]["id"] == "exam-end" and "section" not in ev[-1] and ev[-1]["text"] == "That is the end of the listening test."
    assert len({e["id"] for e in ev}) == len(ev)                                          # 全卷唯一
    by = {e["id"]: e for e in ev}
    assert by["s1-intro"]["text"].startswith("Section 1. Listen and answer questions 1 to 10.")
    assert by["s1-check"]["questions"] == [1, 10] and by["s1-pause1"]["seconds"] == 20     # Section 1 看題 20 秒
    for n, first in ((2, 11), (3, 21), (4, 31)):
        assert by[f"s{n}-intro"]["text"].startswith(f"Section {n}.")
        assert by[f"s{n}-look1"]["text"] == f"First you have some time to look at questions {first} to {first + 9}."
        assert by[f"s{n}-now1"]["text"] == f"Now listen carefully and answer questions {first} to {first + 9}."
        assert by[f"s{n}-pause1"]["questions"] == [first, first + 9] and by[f"s{n}-pause1"]["seconds"] == 30
        assert by[f"s{n}-intro"]["start"] == pytest.approx(by[f"s{n - 1}-check"]["end"] + 2, abs=0.02)   # 段和段之間空 2 秒
    assert all(a["end"] <= b["start"] + 0.01 for a, b in zip(ev, ev[1:]))                 # 一條連續的時間軸，不重疊
    assert len(audio) / me.SR == pytest.approx(ev[-1]["end"], abs=0.02)


def test_section1_recording_is_unchanged_by_default_and_shifts_with_first_question(tmp_path):
    d = stamped_fixture(tmp_path)
    script = json.loads((d / "script.json").read_text())
    groups = me.mk.plan_groups(str(d / "paper.json"), script)
    before = copy.deepcopy(groups)

    def lay(**kw):
        return me.mk.lay_out(script, groups, SimpleNamespace(section=1, scenario="You will hear a conversation.", pause=20, check=30, **kw), VOICES, _fetch)[1]
    plain, first1, first11 = lay(), lay(first_question=1), lay(first_question=11)
    assert plain == first1 and groups == before                                           # 預設就是 1，輸出不變，也不改傳進來的分段
    assert plain[0]["text"].startswith(f"Section 1. Listen and answer questions 1 to {groups[-1]['last']}.")
    assert [e["id"] for e in first11] == [e["id"] for e in plain]
    pauses = [(a["questions"], b["questions"]) for a, b in zip(plain, first11) if a["type"] == "pause"]
    assert pauses and all(b == [a[0] + 10, a[1] + 10] for a, b in pauses)
    assert first11[0]["text"].startswith(f"Section 1. Listen and answer questions 11 to {groups[-1]['last'] + 10}.")


# ---- 3.0 的內容 ----

def test_four_sections_compose_into_a_valid_exam(tmp_path):
    sets, timing, audio = four_sections(tmp_path)
    exam = compose_exam("s1-fix-0001", list(reversed(sets)), timing, b"mp3" * 5000, 10)   # 順序亂給也照 section 排
    assert list(V3.iter_errors(exam)) == [] and check_exam(exam) == []
    assert (exam["schema_version"], exam["schema_minor"], exam["set_id"], exam["question_count"]) == (3, 1, "s1-fix-0001", 40)
    assert [(s["ielts_section"], s["first_question"], s["last_question"]) for s in exam["sections"]] == [(1, 1, 10), (2, 11, 20), (3, 21, 30), (4, 31, 40)]
    assert [s["source_set_id"] for s in exam["sections"]] == ["s1-fix-0001", "s2-sample-0001", "s3-sample-0001", "s4-fix-0001"]
    ids = [a["question_id"] for s in exam["sections"] for a in s["answers"]["answers"]]
    assert ids == [f"q{i:02d}" for i in range(1, 41)]                                     # 題號全卷唯一
    assert [b["type"] for s in exam["sections"] for b in s["paper"]["blocks"]] == ["form", "choice", "matching", "choice", "matching", "form"]
    assert exam["ai_review_verdict"] == "pass" and exam["audio"]["bytes"] == 15000
    assert all("text" not in e and "speaker" not in e for e in exam["timing"]["events"])  # 時間軸照舊不帶逐字稿
    turns = [t["id"] for s in exam["sections"] for t in s["transcript"]["turns"]]
    assert turns == [e["id"] for e in exam["timing"]["events"] if e["type"] == "turn"] and turns[0] == "s1-t1"


def test_every_question_reference_moves_together(tmp_path):
    sets, timing, _ = four_sections(tmp_path)
    exam = compose_exam("x", sets, timing, b"m", 10)
    s1, s2, _, s4 = exam["sections"]
    assert s1["paper"]["blocks"][0]["form"] == sets[0]["paper"]                           # Section 1 的題目卷原樣放進來
    blanks = [p["blank"] for r in s4["paper"]["blocks"][0]["form"]["rows"] for p in r["parts"] if p.get("blank")]
    assert blanks == [f"q{i}" for i in range(31, 41)]
    assert {e["question_id"] for e in s4["transcript"]["evidence"]} == set(blanks) and all(e["turn"].startswith("s4-t") for e in s4["transcript"]["evidence"])
    choice, matching = s2["paper"]["blocks"]
    assert [q["question_id"] for q in choice["questions"]] == [f"q{i}" for i in range(11, 16)]
    assert [q["question_id"] for q in matching["items"]] == [f"q{i}" for i in range(16, 21)]
    assert s2["provenance"]["warnings"][0]["question_id"] == "q13"
    assert s2["provenance"]["ai_review"]["findings"][0] == {"question_id": "q12", "category": "trap", "severity": "info", "message": "q12 is fine.", "suggestion": None}
    assert s2["answers"]["answers"][0]["note"] == "q11 is said in t2." and s2["answers"]["cast"]      # 備註裡提到的題號也改；3.0 允許 cast
    assert sets[1]["answers"]["answers"][0]["question_id"] == "q01"                       # 不改傳進來的資料
    assert renumber({"question_id": "q07", "quote": "q07 stays"}, 30) == {"question_id": "q37", "quote": "q07 stays"}


def test_fewer_than_four_sections_keep_their_place_in_the_full_exam(tmp_path):
    sets, timing, _ = four_sections(tmp_path)
    timing = {**timing, "events": [e for e in timing["events"] if e.get("section") in (1, 4)]}
    exam = compose_exam("x", [sets[0], sets[3]], timing, b"m", 10)
    assert list(V3.iter_errors(exam)) == [] and check_exam(exam) == []
    assert exam["question_count"] == 20 and exam["title"] == "x"
    assert [(s["first_question"], s["last_question"]) for s in exam["sections"]] == [(1, 10), (31, 40)]   # 補上 2、3 之後題號不用變


def test_verdict_is_pass_only_when_every_section_passes(tmp_path):
    sets, timing, _ = four_sections(tmp_path, s3_verdict="needs_human")
    assert compose_exam("x", sets, timing, b"m", 10)["ai_review_verdict"] == "needs_human"
    sets[2]["provenance"]["ai_review"] = None                                             # 沒審稿也不算過
    assert compose_exam("x", sets, timing, b"m", 10)["ai_review_verdict"] == "needs_human"


@pytest.mark.parametrize("mutate,why", [
    (lambda e: e.update(schema_version=2), "大版號不對"),
    (lambda e: e.pop("ai_review_verdict"), "缺全卷結論"),
    (lambda e: e["sections"][1]["paper"]["blocks"][0]["questions"][0]["options"].pop(), "單選只有兩個選項"),
    (lambda e: e["sections"][1]["paper"]["blocks"][0].update(type="multi"), "未知的區塊"),
    (lambda e: e["sections"][1]["paper"]["blocks"][1]["items"][0].pop("text"), "配對題目缺文字"),
    (lambda e: e["sections"][0]["transcript"]["turns"][0].update(id="t1"), "逐字稿 id 沒有段落前綴"),
    (lambda e: e["sections"][1]["answers"]["answers"][0].update(answer_policy="fuzzy"), "未知的比對規則"),
    (lambda e: e["timing"]["events"][0].update(text="洩漏逐字稿"), "時間軸不該帶逐字稿"),
    (lambda e: e["sections"][0].pop("first_question"), "缺題號範圍"),
])
def test_schema_rejects_broken_exams(tmp_path, mutate, why):
    sets, timing, _ = four_sections(tmp_path)
    exam = compose_exam("x", sets, timing, b"m", 10)
    mutate(exam)
    assert list(V3.iter_errors(exam)), why


def test_schema_minor_is_a_lower_bound(tmp_path):
    sets, timing, _ = four_sections(tmp_path)
    exam = {**compose_exam("x", sets, timing, b"m", 10), "schema_minor": 3}
    assert list(V3.iter_errors(exam)) == []


@pytest.mark.parametrize("mutate,word", [
    (lambda e: e["sections"][1]["paper"]["blocks"][1]["options"].pop(), "至少要比題目多 2 個"),
    (lambda e: e["sections"][1]["answers"]["answers"][0].update(answer="D"), "選項的字母"),
    (lambda e: e["sections"][1]["answers"]["answers"][7].update(answer_policy="exact_word"), "letter"),
    (lambda e: e["sections"][1]["paper"]["blocks"][0]["questions"][0].update(question_id="q31"), "題號"),
    (lambda e: e["sections"].reverse(), "順序"),
    (lambda e: e["sections"][3]["transcript"]["turns"].pop(), "時間軸"),
    (lambda e: e["sections"][1]["paper"]["blocks"][0]["questions"][0]["options"][2].update(key="D"), "A、B、C"),
])
def test_rules_the_schema_cannot_express_are_checked_before_writing(tmp_path, mutate, word):
    sets, timing, _ = four_sections(tmp_path)
    exam = compose_exam("x", sets, timing, b"m", 10)
    mutate(exam)
    assert any(word in p for p in check_exam(exam)), check_exam(exam)


def test_letter_answers_ignore_case_and_spaces():
    entry = {"answer": "B", "accepted": []}
    assert matches_answer("letter", " b ", entry) and matches_answer("letter", "B", entry)
    assert not matches_answer("letter", "C", entry) and not matches_answer("letter", "", entry) and not matches_answer("letter", "BC", entry)


def test_preview_shows_every_section_with_one_player(tmp_path):
    sets, timing, _ = four_sections(tmp_path)
    exam = compose_exam("x", sets, timing, b"m", 10)
    html = render_exam_preview(exam, audio="audio/full.mp3")
    assert html.count("<audio") == 1 and 'src="audio/full.mp3"' in html
    assert all(f"Section {n}：" in html for n in (1, 2, 3, 4))
    assert "Stem 1" in html and "feature G" in html and "Item 10" in html and '<b class="ans">A option A3</b>' in html   # 單選、配對看得到題目和答案
    assert html.count("逐字稿（") == 4 and "<audio" not in render_exam_preview(exam)


# ---- 用指令跑：Section 4 單獨打包、合成、換 Section 1 題組 ----

def section4_set(root, name="s4-coral-0001"):
    """一套抽出來、每一步都登記好、有假錄音的 Section 4 題組（AI 的部分用寫好的答案和講稿代替）。"""
    d = root / name
    assert main(["draw", "--seed", "3", "--topic", "coral-reefs", "--out", str(d)]) == 0
    sk = json.loads((d / "skeleton.json").read_text())
    slots = sk["slots"]
    answers = [{"question_id": s["question_id"], "field_id": s["field_id"], "answer": f"word{i}", "accepted": [], "type": s["type"], "trap": s["trap"],
                "answer_policy": s["answer_policy"], **({"wrong_value": f"other{i}"} if s["trap"] == "distractor" else {})} for i, s in enumerate(slots, 1)]
    plan = {"set_id": name, "topic": sk["topic"], "variant": sk["variant"], "recipe": sk["recipe"], "seed": sk["seed"],
            "scenario": {"setting": "A lecture hall.", "accent": "en-GB"}, "answers": answers}
    turns = [{"id": f"t{i}", "speaker": "A", "text": f"Paragraph {i} mentions word{i - 1} in passing."} for i in range(1, 13)]
    script = {"set_id": name, "turns": turns, "evidence": [{"question_id": s["question_id"], "turn": f"t{i + 1}", "quote": f"word{i}"} for i, s in enumerate(slots, 1)]}
    (d / "plan.json").write_text(json.dumps(plan))
    (d / "script.json").write_text(json.dumps(script))
    return stamp_ready(d, content_for(d, load_content()))


def test_section4_set_bundles_end_to_end_as_2_2(tmp_path, capsys):
    d = section4_set(tmp_path)
    assert main(["bundle", str(d), "--out", str(tmp_path / "out")]) == 0
    sj = json.loads((tmp_path / "out" / "s4-coral-0001" / "set.json").read_text())
    assert (sj["schema_version"], sj["schema_minor"], sj["ielts_section"], sj["question_count"]) == (2, 2, 4, 10)
    assert sj["paper"]["type"] == "form_table" and {t["speaker"] for t in sj["transcript"]["turns"]} == {"A"}
    assert (tmp_path / "out" / "s4-coral-0001" / "audio.mp3").read_bytes() == (d / "audio" / "full.mp3").read_bytes()
    sj["answers"].pop("cast", None)            # 2.2 的 schema 還不認得 answers.cast（既有缺口，3.0 才補；2.2 的檔一個字都不動）
    assert list(V2.iter_errors(sj)) == []


def _fake_speech(monkeypatch, calls):
    """假的語音提供者：用真的 make_exam 排法、假的聲音，寫出時間軸和假的 mp3。"""
    monkeypatch.setattr(me.mk, "voices_for", lambda cast: VOICES)

    def compose(manifest, out_dir):
        m = json.loads(open(manifest).read())
        calls.append(m)
        audio, events = me.compose(me.load(m), _fetch, m["gap_seconds"], m["closing"])
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "timing.json").write_text(json.dumps({"set_id": m["set_id"], "total_seconds": round(len(audio) / me.SR, 1), "events": events}))
        (out_dir / "full.mp3").write_bytes(b"fake-mp3" * 2000)
        return {"audio_path": out_dir / "full.mp3", "timing_path": out_dir / "timing.json"}
    monkeypatch.setattr(exam_mod, "get_speech_provider", lambda name: {"name": name, "compose": compose})


def _snapshot(d):
    return {p.relative_to(d): p.read_bytes() for p in sorted(d.rglob("*")) if p.is_file()}


def test_one_command_makes_the_exam_and_opens_the_preview(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("QG_RESULTS", str(tmp_path / "results"))
    calls, opened = [], []
    _fake_speech(monkeypatch, calls)
    monkeypatch.setattr(exam_mod.webbrowser, "open", opened.append)
    s1, s4 = stamped_fixture(tmp_path), section4_set(tmp_path)
    before = (_snapshot(s1), _snapshot(s4))
    assert main(["exam", str(s4), str(s1), "--open"]) == 0                                 # 順序隨便給
    assert (_snapshot(s1), _snapshot(s4)) == before                                        # 原本的題組資料夾一個檔都沒動
    exam_id = exam_id_of(["s1-fix-0001", "s4-coral-0001"])
    out = tmp_path / "results" / "out" / "exams" / exam_id
    exam = json.loads((out / "set.json").read_text())
    assert list(V3.iter_errors(exam)) == [] and check_exam(exam) == []
    assert exam["set_id"] == exam_id and exam["question_count"] == 20                       # 考卷編號由各段題組的編號算出來（#287）
    assert [(s["ielts_section"], s["source_set_id"], s["first_question"]) for s in exam["sections"]] == [(1, "s1-fix-0001", 1), (4, "s4-coral-0001", 31)]
    assert exam["audio"]["bytes"] == len((out / "audio.mp3").read_bytes()) == 16000
    plan1, plan4 = calls[0]["sections"]
    assert (plan1["section"], plan1["first_question"], plan1["pause"], plan1["scenario"]) == (1, 1, 20.0, None)
    assert (plan4["section"], plan4["first_question"], plan4["pause"]) == (4, 31, 30.0) and plan4["scenario"].startswith("You will hear a lecture about")
    by = {e["id"]: e for e in exam["timing"]["events"]}
    assert by["s4-pause1"]["questions"] == [31, 40] and by["s4-pause1"]["seconds"] == 30 and by["s1-pause1"]["seconds"] == 20
    page = tmp_path / "results" / "exams" / exam_id / "preview.html"
    assert opened == [page.as_uri()] and "<audio" in page.read_text() and "Section 4：" in page.read_text()
    printed = capsys.readouterr().out
    assert "不要上傳" not in printed and "上傳到網站前" in printed     # #282 已上線，網站收 3.0（#284 AC-H）


def test_another_section1_set_makes_another_exam_with_the_same_command(tmp_path, monkeypatch):
    monkeypatch.setenv("QG_RESULTS", str(tmp_path / "results"))
    _fake_speech(monkeypatch, [])
    other, s4 = stamped_fixture(tmp_path, "s1-other-0007"), section4_set(tmp_path)
    assert main(["exam", str(other), str(s4)]) == 0
    exam_id = exam_id_of(["s1-other-0007", "s4-coral-0001"])
    exam = json.loads((tmp_path / "results" / "out" / "exams" / exam_id / "set.json").read_text())
    assert exam["set_id"] == exam_id != exam_id_of(["s1-fix-0001", "s4-coral-0001"]) and exam["sections"][0]["source_set_id"] == "s1-other-0007" and exam["sections"][1]["first_question"] == 31
    assert main(["exam", str(other), str(s4), "--id", "mock-test-1"]) == 0 and (tmp_path / "results" / "out" / "exams" / "mock-test-1" / "set.json").exists()


def test_exam_refuses_bad_input(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("QG_RESULTS", str(tmp_path / "results"))
    _fake_speech(monkeypatch, [])
    assert main(["exam"]) == 2
    a, b = stamped_fixture(tmp_path, "s1-a-0001"), stamped_fixture(tmp_path, "s1-b-0001")
    assert main(["exam", str(a), str(b)]) == 2 and "Section 1 給了兩個題組" in capsys.readouterr().err
    (a / "audio" / "full.mp3").unlink()
    assert main(["exam", str(a)]) == 1 and "不能合成" in capsys.readouterr().err                # 沒錄音、沒通過打包檢查的題組不能合
    assert not (tmp_path / "results" / "out").exists()


def test_provider_runs_make_exam_with_the_manifest(tmp_path):
    from src.providers.speech.mixed import create_mixed_provider
    seen = []

    class Popen:
        def __init__(self, args, **kw):
            seen.append((args, kw["cwd"]))
            self.stdout = iter([])

        def wait(self):
            return 0
    out = create_mixed_provider(python="py", popen=Popen, engine_dir=tmp_path)["compose"](tmp_path / "exam.json", tmp_path / "audio")
    assert seen == [(["py", "make_exam.py", str((tmp_path / "exam.json").resolve()), str((tmp_path / "audio").resolve())], str(tmp_path))]
    assert out["audio_path"] == (tmp_path / "audio").resolve() / "full.mp3"


# ---- #287 考卷編號、標題、AI 意見的句子編號 ----

def test_exam_id_is_eight_digits_computed_from_the_sections_in_order():
    ids = ["s1-tour-0002", "s2-volunteer-0001", "s3-study-0001", "s4-roman-0002"]
    a = exam_id_of(ids)
    assert len(a) == 8 and a.isdigit() and a[0] != "0" and a == exam_id_of(list(ids))       # 同樣四段永遠同一個編號
    assert exam_id_of(ids[:1] + ["s2-volunteer-0002"] + ids[2:]) != a                      # 換掉任何一段就是新編號
    assert exam_id_of(list(reversed(ids))) != a                                            # 照段序算
    assert all(len(exam_id_of([f"s1-x-{i:04d}"])) == 8 for i in range(300))
    import re
    assert re.fullmatch(r"^[a-z0-9-]+$", a)                                                # 網站的格式規則收得下


def test_exam_title_is_max_test_number_plus_one(tmp_path):
    root = tmp_path / "exams"
    assert next_exam_title(root) == "Test 001"                                              # 資料夾還不存在
    def make(name, title):
        (root / name).mkdir(parents=True, exist_ok=True)
        if title is not None:
            (root / name / "set.json").write_text(json.dumps({"title": title}))
    make("a", "Test 001"); make("b", "Test 003"); make("c", "Mock 9"); make("empty", None)
    assert next_exam_title(root) == "Test 004"                                              # 刪掉 Test 002 也不重號；非 Test NNN 不算
    assert next_exam_title(root, "b") == "Test 003"                                         # 原地重產沿用原標題
    assert next_exam_title(root, "c") == "Test 004"                                         # 舊標題不是 Test NNN：給下一號
    assert next_exam_title(root, "zzz") == "Test 004"


def test_compose_exam_uses_given_title(tmp_path):
    sets, timing, _ = four_sections(tmp_path)
    exam = compose_exam("x", sets, timing, b"m", 10, title="Test 004")
    assert exam["title"] == "Test 004" and list(V3.iter_errors(exam)) == []
    assert compose_exam("x", sets, timing, b"m", 10, title="Mock 1")["title"] == "Mock 1"   # --title 照給的


@pytest.mark.parametrize("text,want", [
    ("In t10, the clerk", "In s1-t10, the clerk"),
    ("(t19-20, t23-24, t27-29)", "(s1-t19–s1-t20, s1-t23–s1-t24, s1-t27–s1-t29)"),
    ("paragraph (t2–t11), and t1", "paragraph (s1-t2–s1-t11), and s1-t1"),
    ("t5 — t6 and t7-t8", "s1-t5–s1-t6 and s1-t7–s1-t8"),
    ("already s1-t10 and s3-t4-5", "already s1-t10 and s3-t4–s3-t5"),                     # 已經有段號的不重複加
    ("t8's line; at 2026-11-05T17:51 art1 t1x q05 t-shirt", "s1-t8's line; at 2026-11-05T17:51 art1 t1x q05 t-shirt"),
    # #287：有空白的破折號後面要接 t 才算範圍，不然是一般文字，只補單一編號
    ("In t5 - 10 seconds later", "In s1-t5 - 10 seconds later"),
    ("t5 — 3 distractors remain", "s1-t5 — 3 distractors remain"),
    ("t5 -10 and t6- 2", "s1-t5 -10 and s1-t6- 2"),
    # 連續三個以上：每個都補成完整編號，補兩次結果一樣
    ("t1-t2-t3", "s1-t1–s1-t2–s1-t3"),
    ("t1-2-3 and t4 – t5 – t6", "s1-t1–s1-t2–s1-t3 and s1-t4–s1-t5–s1-t6"),
])
def test_turn_refs_get_the_section_prefix(text, want):
    assert prefix_turns(text, 1) == want
    assert prefix_turns(want, 1) == want                                                   # 補過再補一次不變
    assert prefix_turns(None, 1) is None


def test_review_findings_in_the_exam_carry_full_turn_ids(tmp_path):
    sets, timing, _ = four_sections(tmp_path)
    sets[2]["provenance"]["ai_review"]["findings"] = [
        {"question_id": "q05", "severity": "info", "message": "The decision (t19-20) and t3.", "suggestion": "Reword t19–t20."},
        {"question_id": None, "severity": "info", "message": "Whole set: t2 to t4 are slow."}]
    sets[2]["provenance"]["warnings"][0]["message"] = "quote in t6"
    exam = compose_exam("x", sets, timing, b"m", 10)
    s3 = exam["sections"][2]["provenance"]
    assert [f["message"] for f in s3["ai_review"]["findings"]] == ["The decision (s3-t19–s3-t20) and s3-t3.", "Whole set: s3-t2 to s3-t4 are slow."]
    assert s3["ai_review"]["findings"][0]["suggestion"] == "Reword s3-t19–s3-t20." and "suggestion" not in s3["ai_review"]["findings"][1]
    assert s3["warnings"][0]["message"] == "quote in s3-t6" and s3["ai_review"]["findings"][0]["question_id"] == "q25"
    assert sets[2]["provenance"]["ai_review"]["findings"][0]["message"] == "The decision (t19-20) and t3."   # 不改傳進來的資料
    assert list(V3.iter_errors(exam)) == []


def test_exam_id_collision_is_refused_not_overwritten(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("QG_RESULTS", str(tmp_path / "results"))
    _fake_speech(monkeypatch, [])
    s1, s4 = stamped_fixture(tmp_path), section4_set(tmp_path)
    assert main(["exam", str(s1), str(s4)]) == 0
    out = tmp_path / "results" / "out" / "exams" / exam_id_of(["s1-fix-0001", "s4-coral-0001"]) / "set.json"
    assert main(["exam", str(s1), str(s4)]) == 0                                           # 同樣的組合重跑照常覆蓋
    fake = json.loads(out.read_text())
    fake["sections"][0]["source_set_id"] = "s1-someone-else"                               # 假裝別的組合算出同一個編號
    out.write_text(json.dumps(fake))
    assert main(["exam", str(s1), str(s4)]) == 1 and "--id" in capsys.readouterr().err
    assert json.loads(out.read_text())["sections"][0]["source_set_id"] == "s1-someone-else"  # 沒被蓋掉



def test_new_id_gives_an_unused_id_when_the_site_says_the_computed_one_is_taken(tmp_path, monkeypatch, capsys):
    """#355：網站上已刪除的考卷用過算出來的編號（setIdTaken）：--new-id 另給一個，本機已有的跳過，原本的不動"""
    monkeypatch.setenv("QG_RESULTS", str(tmp_path / "results"))
    _fake_speech(monkeypatch, [])
    s1, s4 = stamped_fixture(tmp_path), section4_set(tmp_path)
    exams = tmp_path / "results" / "out" / "exams"
    computed = exam_id_of(["s1-fix-0001", "s4-coral-0001"])
    assert main(["exam", str(s1), str(s4)]) == 0
    capsys.readouterr()
    assert main(["exam", str(s1), str(s4), "--new-id"]) == 0
    first = exam_id_of(["s1-fix-0001", "s4-coral-0001", "new-1"])
    assert first != computed and json.loads((exams / first / "set.json").read_text())["set_id"] == first
    assert f"--id {first}" in capsys.readouterr().out                                  # 提醒之後改版要帶 --id
    assert main(["exam", str(s1), str(s4), "--new-id"]) == 0                           # 再要一次：本機用過的跳過
    assert (exams / exam_id_of(["s1-fix-0001", "s4-coral-0001", "new-2"]) / "set.json").exists()
    assert (exams / computed / "set.json").exists()


def test_new_id_refuses_misuse(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("QG_RESULTS", str(tmp_path / "results"))
    _fake_speech(monkeypatch, [])
    s1, s4 = stamped_fixture(tmp_path), section4_set(tmp_path)
    assert main(["exam", str(s1), str(s4), "--id", "x1", "--new-id"]) == 2 and "只能給一個" in capsys.readouterr().err
    assert main(["exam", "--new-id", str(s1), str(s4)]) == 2 and "不帶值" in capsys.readouterr().err
    assert not (tmp_path / "results" / "out" / "exams").exists()

# ---- #300：寫檔前先用 schema/exam.schema.json 檢查 ----

def test_schema_problems_lists_where_the_exam_breaks_the_schema(tmp_path):
    from src.exam import schema_problems
    sets, timing, _ = four_sections(tmp_path)
    exam = compose_exam("x", sets, timing, b"m", 10)
    assert schema_problems(exam) == []
    exam.pop("ai_review_verdict")
    exam["sections"][1]["paper"]["blocks"][0]["questions"][0]["options"].pop()
    problems = schema_problems(exam)
    assert any("ai_review_verdict" in p for p in problems), problems
    assert any("sections/1/paper/blocks/0/questions/0/options" in p for p in problems), problems   # 列出哪裡不合


def test_exam_that_breaks_the_schema_is_not_written(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("QG_RESULTS", str(tmp_path / "results"))
    _fake_speech(monkeypatch, [])
    real = exam_mod.compose_exam

    def broken(*a, **kw):
        e = real(*a, **kw)
        e["sections"][0]["transcript"]["turns"][0]["id"] = "t1"                      # 少了段落前綴：check_exam 看不出來，只有 schema 擋得住
        e["timing"]["events"] = [{**ev, "id": "t1"} if ev["id"] == "s1-t1" else ev for ev in e["timing"]["events"]]
        return e
    monkeypatch.setattr(exam_mod, "compose_exam", broken)
    s1, s4 = stamped_fixture(tmp_path), section4_set(tmp_path)
    assert main(["exam", str(s1), str(s4)]) == 1
    err = capsys.readouterr().err
    assert "格式不合" in err and "sections/0/transcript/turns/0/id" in err
    assert not (tmp_path / "results" / "out").exists()                                   # 不寫檔


def test_jsonschema_is_a_runtime_dependency():
    import tomllib
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert any(d.split("[")[0].split(">")[0].split("=")[0].strip() == "jsonschema" for d in project["project"]["dependencies"])
    assert "jsonschema" not in project["dependency-groups"]["dev"]
