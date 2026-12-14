"""Section 4（學術演講、一人獨白、筆記填空）：內容、抽籤、選角、指示檔、錄音排法、預覽、命名。"""
import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from src import commands, nb_state
from src.cli import main
from src.content import for_section, load_content
from src.core.answer import instruction_limit
from src.core.cast import assign_cast
from src.core.meta import prompt_hash, section_of_set
from src.core.preview import render_preview
from src.core.prompt_kit import prompt_file
from src.errors import AssembleError
from src.providers.speech.mixed import create_mixed_provider
from src.steps.draw import draw, pick_section
from src.steps.paper import build_paper
from src.steps.plan import build_plan_prompt
from src.steps.script import assemble_script, build_script_prompt
from src.steps.speak import section_options

ROOT = Path(__file__).resolve().parent.parent
STEPS = ROOT / "src" / "steps"
C = load_content()
S4 = for_section(C, 4)


# ---- 內容與抽籤 ----

def test_academic_topics_with_distinct_short_names():
    topics = S4["topics"]                                                            # 主題數量和情境的規則在 test_topics_s4.py（#314）
    shorts = [t["id"].split("-")[0] for t in topics]
    assert len(set(shorts)) == len(topics)
    assert not set(shorts) & {t["id"].split("-")[0] for t in C["topics"]}          # 不和 Section 1 的主題簡稱重複
    for t in topics:
        assert [s["id"] for s in t["speakers"]] == ["A"]                           # 一人獨白
        assert all(f["type"] == "word" for f in t["fields_pool"])                  # 沒有姓名、地名、電話欄位
        assert len(t["fields_pool"]) >= 10 and t["about"]
        assert instruction_limit({"instruction": t["form"]["instruction"]}) == 1


def test_top_level_content_is_still_section1_only():
    assert all(t.get("section", 1) == 1 for t in C["topics"]) and len(C["topics"]) == 14
    assert C["profile"]["section"]["value"] == 1 and S4["profile"]["section"]["value"] == 4


def test_frozen_content_without_section4_files_still_loads():
    golden = load_content(ROOT / "tests" / "golden")
    assert golden["sections"] == {} and golden["topics"]


@pytest.mark.parametrize("topic", [t["id"] for t in S4["topics"]])
def test_every_topic_draws_ten_note_questions(topic):
    for seed in range(1, 21):
        section, topics, recipes, profile = pick_section(C, topic)
        sk = draw(seed, topics, recipes, profile)
        assert section == 4 and len(sk["slots"]) == 10 and [s["question_id"] for s in sk["slots"]] == [f"q{i:02d}" for i in range(1, 11)]
        t = topics[0]
        paper = build_paper(topic=t, skeleton=sk)
        assert paper["type"] == "form_table" and sum(1 for r in paper["rows"] for p in r["parts"] if p.get("blank")) == 10
        assert all(s["trap"] in ("paraphrase", "distractor", "none") for s in sk["slots"])


def test_section_is_decided_before_the_topic():
    assert pick_section(C)[0] == 1 and pick_section(C)[1] == C["topics"]                    # 沒指定就是 Section 1
    assert {t["id"] for t in pick_section(C, section="4")[1]} == {t["id"] for t in S4["topics"]}
    assert pick_section(C, "tour-booking")[0] == 1 and pick_section(C, "coral-reefs")[0] == 4   # 由主題推出來
    for bad in (dict(topic_id="tour-booking", section=4), dict(topic_id="nope"), dict(section=5), dict(section="x")):
        with pytest.raises(ValueError):
            pick_section(C, **bad)


def test_draw_command_marks_the_section_only_when_it_is_not_1(tmp_path, capsys):
    assert main(["draw", "--seed", "7", "--section", "4", "--out", str(tmp_path / "a")]) == 0
    sk = json.loads((tmp_path / "a" / "skeleton.json").read_text())
    assert sk["ielts_section"] == 4 and sk["topic"] in {t["id"] for t in S4["topics"]}
    snap = json.loads((tmp_path / "a" / "content.json").read_text())
    assert snap["profile"]["section"]["value"] == 4 and snap["recipes"] == S4["recipes"]   # 快照是那個 section 的配方和設定
    assert main(["draw", "--seed", "7", "--out", str(tmp_path / "b")]) == 0
    assert "ielts_section" not in json.loads((tmp_path / "b" / "skeleton.json").read_text())
    assert main(["draw", "--seed", "7", "--section", "4", "--topic", "tour-booking"]) == 2


# ---- 選角 ----

def test_one_speaker_gets_one_voice_middle_aged_or_older_never_the_announcer():
    seen = set()
    for seed in range(1, 200):
        cast = assign_cast({"seed": seed, "variant": "public", "slots": []}, C["voices"], speakers=["A"])
        assert set(cast) == {"A", "speller"} and cast["speller"] is None
        assert cast["A"]["age"] in ("middle", "old") and cast["A"]["id"] != C["voices"]["announcer"]
        assert cast == assign_cast({"seed": seed, "variant": "public", "slots": []}, C["voices"], speakers=["A"])
        seen.add(cast["A"]["id"])
    assert len(seen) > 5


# ---- 指示檔 ----

def test_section4_has_its_own_instructions_and_section1_files_are_untouched():
    for name in ("plan", "script", "ai_review"):
        assert prompt_file(STEPS / name, 4).name == "prompt.s4.md"
        assert prompt_file(STEPS / name).name == "prompt.md"
        assert prompt_hash(name, 4) != prompt_hash(name)
    for name in ("blind", "answer_fix"):                       # 沒有專用檔的步驟沿用原本的
        assert prompt_file(STEPS / name, 4).name == "prompt.md"
    # 原本的指示檔一個位元組都不能動：動了，舊題組全部會被標成過期
    # 例外：ai_review 在 #284／#292（2026-11-26）加了「不評整份、整段的難易度」，Marsen 接受現有 Section 1 題組的 AI 審稿過期
    # （原本是 96a77367f2b5b73a）；#292 AC-4（2026-11-27）再加「不報題目設計偏好（沒有干擾選項、可以更難）」，同樣接受過期（前一版 237cc354e2679cf0；同分支 review 後補「靠規律猜到」「陷阱太明顯」，未合併前的中間版 fa4111520a1b2a7c）。
    # script 在 #321（2026-12-01）規則 8 補「答案旁邊別講另一個也填得進空格的名詞」（S4 規則 10 搬過來），Marsen 決定做，接受現有 Section 1 題組的 script 過期
    # （原本是 3d812eac072c1e0b）
    # ai_review 在 #309 AC-2（2026-12-14）加「字數由程式檢查，超字數的寫法不要回報」，Marsen 同意改審稿提示，接受現有 Section 1 題組的 AI 審稿過期
    # （前一版 521b2eba8c51ba35）
    # plan、blind 仍不能動：國家、拼法、用詞的說明由程式產生，不寫進指示檔
    assert {n: prompt_hash(n) for n in ("plan", "script", "blind", "ai_review")} == {
        "plan": "b3369eeef4ce1b5e", "script": "5b7ae9f5ba6b538f", "blind": "b2e164365699e6da", "ai_review": "670b485057440ce2"}


def test_section_of_a_set_comes_from_its_skeleton():
    assert section_of_set({"skeleton": {"ielts_section": 4}}) == 4
    assert section_of_set({"skeleton": {}}) == 1 and section_of_set({"skeleton": None}) == 1


def _drawn(topic_id="coral-reefs", seed=3):
    _, topics, recipes, profile = pick_section(C, topic_id)
    sk = draw(seed, topics, recipes, profile)
    sk["ielts_section"] = 4
    sk["cast"] = assign_cast(sk, C["voices"], speakers=["A"])
    return topics[0], sk, profile


def test_plan_and_script_prompts_are_the_lecture_versions():
    topic, sk, profile = _drawn()
    plan_prompt = build_plan_prompt(topic, sk, profile)
    assert "Section 4" in plan_prompt and "ONE word" in plan_prompt and "{{" not in plan_prompt
    plan = {"variant": sk["variant"], "cast": sk["cast"], "scenario": {"setting": "A lecture hall."},
            "answers": [{**s, "answer": f"word{i}", "accepted": []} for i, s in enumerate(sk["slots"])]}
    script_prompt = build_script_prompt(topic, plan, profile)
    assert "monologue" in script_prompt and "600 to 750" in script_prompt and "{{" not in script_prompt
    assert "- B:" not in script_prompt


def test_script_with_a_speaker_outside_the_cast_is_rejected():
    script = {"turns": [{"id": "t1", "speaker": "A", "text": "x"}, {"id": "t2", "speaker": "B", "text": "y"}], "evidence": []}
    with pytest.raises(AssembleError, match="B"):
        assemble_script(script, "s", {"A": {"id": "v"}, "speller": None})
    assert assemble_script(script, "s", {"A": {}, "B": {}, "speller": "B"})["turns"]
    assert assemble_script(script, "s")["turns"]              # 沒有選角的舊題組不檢查


@pytest.mark.parametrize("text,limit", [("Write ONE WORD ONLY for each answer.", 1), ("Write TWO WORDS ONLY.", 2),
                                        ("Write NO MORE THAN TWO WORDS AND/OR A NUMBER for each answer.", 2), ("Complete the notes.", float("inf"))])
def test_word_limit_is_read_from_both_wordings(text, limit):
    assert instruction_limit({"instruction": text}) == limit


# ---- 錄音 ----

np = pytest.importorskip("numpy")
sys.path.insert(0, str(ROOT / "speech" / "common"))
_spec = importlib.util.spec_from_file_location("mixed_make_audio_s4", ROOT / "speech" / "mixed" / "make_audio.py")
mk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mk)

LECTURE = {"set_id": "t", "turns": [{"id": f"t{i}", "speaker": "A", "text": f"Paragraph {i} of the lecture."} for i in range(1, 5)],
           "evidence": [{"question_id": f"q{i:02d}", "turn": "t2"} for i in range(1, 11)]}


def _lay_out(first=1, pause=30, check=30):
    class Fake:
        def say(self, text, voice, seed=0):
            return np.ones(int(mk.SR * 0.1), dtype=np.float32) * 0.1
    said = []
    voices = mk.voices_for({"A": {"id": "higgs-gb-m-old-1", "engine": "higgs", "ref": "gb-m-old-1", "accent": "en-GB"}, "speller": None})
    args = SimpleNamespace(scenario="You will hear a lecture about coral reefs.", pause=pause, check=check, section=4)

    def fetch(seg):
        said.append((seg.voice["id"], seg.want))
        return Fake().say(seg.text, seg.voice)
    mk.ENGINE_CLASSES.update({n: Fake for n in ("kokoro", "breeze", "higgs")})
    audio, events = mk.lay_out(LECTURE, mk.one_group(LECTURE, first), args, voices, fetch)
    return said, audio, events


def test_lecture_recording_is_announced_previewed_once_and_never_interrupted():
    said, audio, events = _lay_out()
    assert [e["id"] for e in events] == ["intro", "look1", "pause1", "now1", "t1", "t2", "t3", "t4", "end", "check"]
    by = {e["id"]: e for e in events}
    assert by["intro"]["text"] == "Section 4. You will hear a lecture about coral reefs."
    assert by["look1"]["text"] == "First you have some time to look at questions 1 to 10."      # 看題前先預告（#281）
    assert by["now1"]["text"] == "Now listen carefully and answer questions 1 to 10."
    assert by["end"]["text"].startswith("That is the end of Section 4.") and "30 seconds" in by["end"]["text"]
    assert (by["pause1"]["seconds"], by["pause1"]["questions"]) == (30, [1, 10]) and by["check"]["seconds"] == 30
    assert by["pause1"]["end"] - by["pause1"]["start"] == pytest.approx(30, abs=0.01)
    assert all(e["group"] == 1 and e["speaker"] == "A" for e in events if e["type"] == "turn")
    assert {v for v, _ in said} == {"bm_george", "higgs-gb-m-old-1"}                # 播報員和講者，沒有第三個聲音
    assert len(audio) / mk.SR == pytest.approx(events[-1]["end"], abs=0.01)


def test_announced_question_numbers_come_from_the_section_settings():
    _, _, events = _lay_out(first=31)
    by = {e["id"]: e for e in events}
    assert by["now1"]["text"] == "Now listen carefully and answer questions 31 to 40." and by["pause1"]["questions"] == [31, 40]


def test_one_speaker_cast_is_enough_to_record():
    voices = mk.voices_for({"A": {"id": "bf_emma"}, "speller": None})
    assert set(voices) == {"announcer", "A"} and voices["A"]["engine"] == "kokoro"


class _Popen:
    calls = []

    def __init__(self, args, **kw):
        _Popen.calls.append(args)
        self.stdout = iter([])

    def wait(self):
        return 0


def test_only_other_sections_pass_section_arguments_to_the_recorder(tmp_path):
    _Popen.calls.clear()
    p = create_mixed_provider(python="py", popen=_Popen)
    p["synthesize"](set_dir=tmp_path, out_dir=tmp_path / "audio", pause_seconds=20.0, check_seconds=30.0, scenario=None, asr=False)
    p["synthesize"](set_dir=tmp_path, out_dir=tmp_path / "audio", pause_seconds=30.0, check_seconds=30.0, scenario="You will hear a lecture about x.",
                    asr=False, section=4, first_question=1)
    s1, s4 = _Popen.calls
    assert s1 == ["py", "make_audio.py", str(tmp_path.resolve()), str((tmp_path / "audio").resolve()), "--pause", "20", "--check", "30"]   # 和以前一樣
    assert s4[-6:] == ["--section", "4", "--first-question", "1", "--scenario", "You will hear a lecture about x."] and "30" in s4


def test_speak_reads_preview_time_and_topic_from_the_section_settings(tmp_path):
    topic, sk, profile = _drawn()
    (tmp_path / "skeleton.json").write_text(json.dumps(sk), encoding="utf-8")
    content = {"topics": [topic], "profile": profile}
    o = section_options(tmp_path, content, {})
    assert o == {"section": 4, "first_question": 1, "pause_seconds": 30.0, "check_seconds": 30.0,
                 "scenario": next(v for v in topic["variants"] if v["id"] == sk["variant"])["announce"]}   # 情境的 announce 優先（#314）
    assert section_options(tmp_path, content, {"pause": "5"})["pause_seconds"] == 5.0
    sk.pop("ielts_section")
    (tmp_path / "skeleton.json").write_text(json.dumps(sk), encoding="utf-8")
    assert section_options(tmp_path, content, {}) is None                           # Section 1 走原本的路


# ---- 預覽、命名、一行指令 ----

def test_preview_has_a_player_only_when_there_is_a_recording(tmp_path, monkeypatch):
    topic, sk, _ = _drawn()
    paper = build_paper(topic=topic, skeleton=sk)
    assert "<audio" not in render_preview(paper, sk)
    assert render_preview(paper, sk, audio=None) == render_preview(paper, sk)
    assert '<audio controls preload="metadata" src="audio/full.mp3"' in render_preview(paper, sk, audio="audio/full.mp3")

    opened = []
    monkeypatch.setattr(commands.webbrowser, "open", opened.append)
    d = tmp_path / "s4-coral-0001"
    assert main(["draw", "--seed", "3", "--topic", "coral-reefs", "--out", str(d)]) == 0
    assert main(["preview", str(d)]) == 0 and "<audio" not in (d / "preview.html").read_text() and opened == []
    (d / "audio").mkdir()
    (d / "audio" / "full.mp3").write_bytes(b"x")
    assert main(["preview", str(d), "--open"]) == 0 and "<audio" in (d / "preview.html").read_text()
    assert opened == [(d.resolve() / "preview.html").as_uri()]


def test_new_sets_are_named_after_their_section(tmp_path, monkeypatch):
    monkeypatch.setenv("QG_RESULTS", str(tmp_path / "results"))
    a = nb_state.new_set(topic="coral-reefs", seed=1, select=False)
    b = nb_state.new_set(section=4, topic="coral-reefs", seed=2, select=False)
    c = nb_state.new_set(seed=3)
    assert (a, b) == ("s4-coral-0001", "s4-coral-0002") and c.startswith("s1-")
    assert nb_state.current_set() == nb_state.set_ref(c)                            # select=False 不動目前題組


def test_one_command_draws_and_names_a_section4_set(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("QG_RESULTS", str(tmp_path / "results"))
    assert main(["run", "--new", "--section", "4", "--seed", "11", "--until", "draw"]) == 0
    made = [p.name for p in (tmp_path / "results" / "sets").iterdir() if p.is_dir()]
    assert len(made) == 1 and made[0].startswith("s4-") and made[0].endswith("-0001")
    sk = json.loads((tmp_path / "results" / "sets" / made[0] / "skeleton.json").read_text())
    assert sk["ielts_section"] == 4 and sk["seed"] == 11 and set(sk["cast"]) == {"A", "speller"}
    assert "新題組" in capsys.readouterr().err
    assert main(["run", "--new", "--section", "9"]) == 2
