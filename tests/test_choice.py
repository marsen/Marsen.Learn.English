"""單選、配對題（Section 2、3）：抽籤、plan 組裝、題目卷、驗證規則、盲答、AI 審稿、錄音分組、合成前的檢查。"""
import copy
import importlib.util
import json
import sys
from types import SimpleNamespace

import pytest

from src.cli import main
from src.content import for_section, load_content
from src.core.cast import assign_cast
from src.core.meta import check_chain, load_meta, read_set
from src.core.preview import render_preview
from src.errors import AssembleError
from src.exam import check_exam, compose_exam
from src.orchestrator import STAGES, decide
from src.steps.ai_review import build_ai_review_prompt
from src.steps.blind import build_blind_prompt
from src.steps.blind_compare import compare_blind
from src.steps.draw import draw
from src.steps.paper import build_paper
from src.steps.plan import assemble_plan, build_plan_prompt, plan_problems
from src.steps.script import build_script_prompt
from src.steps.validate import validate

from .test_exam import four_sections
from .test_run import ROOT

C = load_content()


def skeleton_of(section, seed=5):
    s = for_section(C, section)
    sk = draw(seed, s["topics"], s["recipes"], s["profile"])
    sk["ielts_section"] = section
    topic = next(t for t in s["topics"] if t["id"] == sk["topic"])      # #301：一個 section 有很多主題，照抽到的拿
    sk["cast"] = assign_cast(sk, C["voices"], speakers=[x["id"] for x in topic["speakers"]])
    return sk, topic, s


def values():
    """AI 的 plan 回覆樣本。"""
    return {"scenario": {"setting": "A welcome evening.", "accent": "en-GB"},
            "choice": [{"question_id": f"q0{i}", "stem": f"Stem {i}", "options": {"A": f"first {i}", "B": f"second {i}", "C": f"third {i}"},
                        "answer": "BACAB"[i - 1], "plan": f"plan {i}"} for i in range(1, 6)],
            "matching": {"question": "What is said about each job?", "options": {k: f"feature {k}" for k in "ABCDEFG"},
                         "items": [{"question_id": f"q{i:02d}", "text": f"Job {i}", "answer": "ECFAD"[i - 6], "plan": f"plan {i}"} for i in range(6, 11)]}}


def a_set(section=2):
    """一套驗證會過的樣本：骨架、plan、題目卷、逐字稿。每題的證據各在一輪，第 5、6 題中間隔一輪過場。"""
    sk, topic, s = skeleton_of(section)
    plan = assemble_plan(sk, values(), "s-x")
    paper = build_paper(topic, plan=plan)
    speakers = [x["id"] for x in topic["speakers"]]
    filler = " ".join(["and"] * 45)
    turns = [{"id": "t1", "speaker": speakers[0], "text": f"Welcome everyone {filler}."}, {"id": "t2", "speaker": speakers[-1], "text": f"Some more opening {filler}."}]
    evidence = []
    for i in range(1, 11):
        if i == 6:
            turns.append({"id": f"t{len(turns) + 1}", "speaker": speakers[0], "text": f"Now the jobs {filler}."})
        tid = f"t{len(turns) + 1}"
        turns.append({"id": tid, "speaker": speakers[i % len(speakers)], "text": f"Here is the clue for number {i}. Then {filler}."})
        evidence.append({"question_id": f"q{i:02d}", "turn": tid, "quote": f"Here is the clue for number {i}.", "note": f"{tid} decides it."})
    return sk, plan, {"set_id": "s-x", "turns": turns, "evidence": evidence}, paper, topic, s


def rules(result, level=None):
    return {i["rule"] for i in result["issues"] if level is None or i["level"] == level}


def check(sk, plan, script, paper, topic, s):
    return validate(sk, plan, script, paper, topic, s["recipes"], s["profile"])


# ---- 內容與抽籤 ----

@pytest.mark.parametrize("section", [2, 3])
def test_draw_gives_five_choice_then_five_matching(section):
    s = for_section(C, section)
    assert len(s["topics"]) >= 2 and all("fields_pool" not in t for t in s["topics"])
    for seed in range(1, 21):
        sk = draw(seed, s["topics"], s["recipes"], s["profile"])
        assert [x["question_id"] for x in sk["slots"]] == [f"q{i:02d}" for i in range(1, 11)]
        assert [x["type"] for x in sk["slots"]] == ["choice"] * 5 + ["matching"] * 5
        assert all(x["answer_policy"] == "letter" for x in sk["slots"])
        recipe = next(r for r in s["recipes"] if r["id"] == sk["recipe"])
        assert {t: sum(1 for x in sk["slots"] if x["trap"] == t) for t in recipe["traps"]} == recipe["traps"]
    assert draw(3, s["topics"], s["recipes"], s["profile"]) == draw(3, s["topics"], s["recipes"], s["profile"])      # 同一個種子同一個骨架


def test_section2_has_one_speaker_and_section3_two_distinct_voices():
    assert all(len(t["speakers"]) == 1 for t in for_section(C, 2)["topics"])
    for seed in range(1, 31):
        cast2, cast3 = skeleton_of(2, seed)[0]["cast"], skeleton_of(3, seed)[0]["cast"]
        assert set(cast2) == {"A", "speller"} and cast2["speller"] is None
        a, b = cast3["A"], cast3["B"]
        assert a["id"] != b["id"] and (a["gender"], a["age"], a["accent"]) != (b["gender"], b["age"], b["accent"])   # 聽得出是不同的人


def test_draw_command_writes_an_empty_block_paper_and_a_preview(tmp_path):
    assert main(["draw", "--seed", "7", "--section", "2", "--out", str(tmp_path / "a")]) == 0
    paper = json.loads((tmp_path / "a" / "paper.json").read_text())
    assert paper["type"] == "blocks" and [b["type"] for b in paper["blocks"]] == ["choice", "matching"]
    assert json.loads((tmp_path / "a" / "skeleton.json").read_text())["ielts_section"] == 2
    assert "題目卷" in (tmp_path / "a" / "preview.html").read_text()


# ---- plan、題目卷 ----

def test_plan_puts_letters_in_the_key_and_questions_in_blocks():
    sk, topic, s = skeleton_of(2)
    plan = assemble_plan(sk, values(), "s-x")
    assert [a["answer"] for a in plan["answers"]] == list("BACABECFAD")
    assert all(a["accepted"] == [] and a["answer_policy"] == "letter" and a["type"] == x["type"] and a["trap"] == x["trap"] for a, x in zip(plan["answers"], sk["slots"]))
    paper = build_paper(topic, plan=plan)
    choice, matching = paper["blocks"]
    assert paper["type"] == "blocks" and paper["title"] == topic["paper_title"]
    assert [o["key"] for o in choice["questions"][0]["options"]] == ["A", "B", "C"] and choice["questions"][0]["stem"] == "Stem 1"
    assert len(matching["options"]) == 7 and [i["question_id"] for i in matching["items"]] == ["q06", "q07", "q08", "q09", "q10"]
    assert "FIVE" in matching["instruction"] and "A-G" in matching["instruction"] and not any(ch.isdigit() for ch in matching["instruction"])   # 不寫題號：合成時題號會位移
    assert '"answer"' not in json.dumps(paper) and "plan 1" not in json.dumps(paper)       # 題目卷沒有答案，也沒有出題的安排


@pytest.mark.parametrize("mutate,word", [
    (lambda v: v["choice"][0].update(answer="D"), "q01"),
    (lambda v: v["choice"][1]["options"].pop("C"), "q02"),
    (lambda v: v["choice"][2]["options"].update(B="first 3"), "same text"),
    (lambda v: v["matching"]["items"][1].update(answer="E"), "at most once"),
    (lambda v: v["matching"]["options"].pop("G"), "at least 7"),
    (lambda v: v["matching"]["items"].pop(), "q10"),
])
def test_bad_plan_replies_are_refused_with_a_reason_for_the_rewrite(mutate, word):
    sk, _, _ = skeleton_of(2)
    v = values()
    mutate(v)
    assert any(word in p for p in plan_problems(sk, v)), plan_problems(sk, v)
    with pytest.raises(AssembleError):
        assemble_plan(sk, v, "s-x")


@pytest.mark.parametrize("section,word", [(2, "ONE speaker"), (3, "TWO people")])
def test_sections_2_and_3_use_their_own_instructions(section, word):
    sk, topic, s = skeleton_of(section)
    prompt = build_plan_prompt(topic, sk, s["profile"])
    assert f"Section {section}" in prompt and word in prompt and "{{" not in prompt
    plan = assemble_plan(sk, values(), "s-x")
    script = build_script_prompt(topic, plan, s["profile"])
    assert f"Section {section}" in script and "{{" not in script
    assert '[q01] Stem 1' in script and 'correct answer B = "second 1"' in script and "plan 1" in script      # 題目卷、答案、出題的安排都給寫稿的人
    assert 'B "feature B"' in script and 'G "feature G"' in script                                           # 沒用到的配對選項也講明


# ---- 驗證 ----

@pytest.mark.parametrize("section", [2, 3])
def test_a_sound_choice_set_passes_and_fill_in_rules_stay_out_of_the_way(section):
    result = check(*a_set(section))
    assert result["ok"] and not result["issues"], result["issues"]


@pytest.mark.parametrize("mutate,rule", [
    (lambda sk, plan, script, paper: plan["answers"][0].update(answer="D"), "V19"),                                  # 字母不在選項裡
    (lambda sk, plan, script, paper: paper["blocks"][0]["questions"][1]["options"].pop(), "V19"),                    # 選項數不對
    (lambda sk, plan, script, paper: plan["answers"][6].update(answer="E"), "V19"),                                  # 配對一個選項用兩次
    (lambda sk, plan, script, paper: paper["blocks"][1]["options"].pop(1), "V19"),                                   # 配對選項不夠多
    (lambda sk, plan, script, paper: paper["blocks"][0]["questions"][2]["options"][1].update(text="First 3 "), "V20"),   # 選項文字重複
    (lambda sk, plan, script, paper: script["evidence"][5].update(turn=script["evidence"][4]["turn"], quote=script["evidence"][4]["quote"]), "V22"),   # 第 5、6 題同一輪
    (lambda sk, plan, script, paper: script["evidence"][2].update(quote="not in the turn"), "V3a"),
    (lambda sk, plan, script, paper: script["evidence"][3].update(turn="t3", quote="Welcome"), "V3a"),
    (lambda sk, plan, script, paper: script["turns"][0].update(text="Call 020 7946 0000 please."), "V12"),
    (lambda sk, plan, script, paper: plan["answers"][0].update(trap="none"), "V13"),
])
def test_broken_choice_sets_are_blocked(mutate, rule):
    sk, plan, script, paper, topic, s = a_set()
    mutate(sk, plan, script, paper)
    result = check(sk, plan, script, paper, topic, s)
    assert not result["ok"] and rule in rules(result, "block"), result["issues"]


def test_evidence_out_of_order_is_blocked():
    sk, plan, script, paper, topic, s = a_set()
    e = script["evidence"]
    e[7], e[8] = {**e[8], "question_id": "q08"}, {**e[7], "question_id": "q09"}
    assert "V4" in rules(check(sk, plan, script, paper, topic, s), "block")


def test_reading_the_correct_option_out_is_only_a_warning():
    sk, plan, script, paper, topic, s = a_set()
    turn = next(t for t in script["turns"] if t["id"] == script["evidence"][0]["turn"])
    turn["text"] = turn["text"].replace("Here is the clue for number 1.", "They must take the Second 1 route.")
    script["evidence"][0]["quote"] = "They must take the Second 1 route."
    result = check(sk, plan, script, paper, topic, s)
    w = [i for i in result["issues"] if i["rule"] == "V21"]
    assert result["ok"] and len(w) == 1 and w[0]["level"] == "warn" and w[0]["question_id"] == "q01" and "word for word" in w[0]["message_en"]


def test_missing_note_is_still_warned():
    sk, plan, script, paper, topic, s = a_set()
    del script["evidence"][4]["note"]
    assert "V16" in rules(check(sk, plan, script, paper, topic, s), "warn")


# ---- 盲答、AI 審稿 ----

def test_blind_prompt_shows_the_options_but_never_the_key():
    sk, plan, script, paper, topic, s = a_set()
    prompt = build_blind_prompt(paper, script)
    assert "[q01] Stem 1" in prompt and "B  second 1" in prompt and "G  feature G" in prompt and "[q06] Job 6" in prompt and "ONE LETTER" in prompt
    assert "plan 1" not in prompt and "decides it" not in prompt and "{{" not in prompt


def test_blind_answers_are_compared_by_letter():
    plan = a_set()[1]
    check_ = {"answers": [{"question_id": a["question_id"], "answer": f" {a['answer'].lower()} ", "alternatives": [], "confidence": "high"} for a in plan["answers"]]}
    assert compare_blind(plan, check_)["ok"]
    check_["answers"][0]["answer"] = "C"
    check_["answers"][6]["alternatives"] = ["F"]
    assert [(i["rule"], i["question_id"]) for i in compare_blind(plan, check_)["issues"]] == [("B1", "q01"), ("B2", "q07")]


@pytest.mark.parametrize("section,word", [(2, "ONE speaker gives a talk"), (3, "TWO people have a discussion")])
def test_ai_review_sees_the_paper_the_letters_and_the_option_text(tmp_path, section, word):
    sk, plan, script, paper, topic, s = a_set(section)
    files = {"skeleton.json": sk, "plan.json": plan, "script.json": script, "paper.json": paper}
    for name, obj in files.items():
        (tmp_path / name).write_text(json.dumps(obj))
    content = {**C, "topics": [topic], "recipes": s["recipes"], "profile": s["profile"]}
    prompt = build_ai_review_prompt(lambda n: files[n], content, tmp_path)
    assert word in prompt and "{{" not in prompt and "marking=letter" in prompt
    assert "- q01: answer='B' ('second 1')" in prompt and "- q06: answer='E' ('feature E')" in prompt and "B  second 1" in prompt


def test_section1_instruction_files_are_not_the_ones_used():
    from src.core.prompt_kit import step_prompt_file
    for name in ("plan", "script", "ai_review"):
        for n in (2, 3):
            assert step_prompt_file(name, n).name == f"prompt.s{n}.md"
        assert step_prompt_file(name, 1).name == "prompt.md"


# ---- 流程：題目卷跟著 plan、不單獨打包 ----

def test_paper_is_rebuilt_from_the_plan_and_the_set_is_not_bundled_alone(tmp_path, capsys):
    d = tmp_path / "s2"
    assert main(["draw", "--seed", "7", "--section", "2", "--out", str(d)]) == 0
    sk = json.loads((d / "skeleton.json").read_text())
    (d / "plan.json").write_text(json.dumps(assemble_plan(sk, values(), "s2")))
    content = {**C, **{k: json.loads((d / "content.json").read_text())[k if k != "topics" else "topic"] for k in ("recipes", "profile")},
               "topics": [json.loads((d / "content.json").read_text())["topic"]]}
    paper_state = next(o for o in check_chain(load_meta(d), read_set(d), content) if o["stage"] == "paper")
    assert paper_state["state"] == "stale" and "plan" in paper_state["reason"]                 # plan 出來了，骨架階段的空題目卷就過期
    stage = {s["name"]: s for s in STAGES}
    assert decide(d, stage["paper"], content, {})[0] == "run"
    assert main(["paper", str(d)]) == 0
    assert json.loads((d / "paper.json").read_text())["blocks"][0]["questions"][0]["stem"] == "Stem 1"
    assert decide(d, stage["bundle"], content, {})[0] == "skip"
    capsys.readouterr()
    assert main(["bundle", str(d)]) == 2 and "exam" in capsys.readouterr().err


def test_single_set_preview_draws_choice_and_matching_with_the_key():
    sk, plan, script, paper, topic, s = a_set()
    html = render_preview(paper, sk, plan, script)
    assert "Stem 1" in html and '<b class="ans">B second 1</b>' in html and "feature G" in html and "Job 6" in html and "逐字稿" in html


# ---- 錄音：分組 ----

np = pytest.importorskip("numpy")
sys.path.insert(0, str(ROOT / "speech" / "common"))
_spec = importlib.util.spec_from_file_location("mixed_make_audio_choice", ROOT / "speech" / "mixed" / "make_audio.py")
mk = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mk)


def _lay_out(section, first=1):
    sk, plan, script, paper, topic, s = a_set(section)
    cast = {k: {**v, "engine": "kokoro"} for k, v in sk["cast"].items() if v}
    voices = mk.voices_for({**cast, "speller": None})
    mk.ENGINE_CLASSES.update({n: SimpleNamespace for n in ("kokoro", "breeze", "higgs")})
    said = []

    def fetch(seg):
        said.append(seg.voice["id"])
        return np.ones(int(mk.SR * 0.1), dtype=np.float32) * 0.1
    args = SimpleNamespace(scenario=topic["announce"], pause=30, check=30, section=section, first_question=first)
    audio, events = mk.lay_out(script, mk.block_groups(paper, script, first), args, voices, fetch)
    return script, events, said, sk


def test_section2_recording_pauses_between_the_two_tasks_and_calls_it_a_talk():
    script, events, said, sk = _lay_out(2)
    by = {e["id"]: e for e in events}
    q5, q6 = script["evidence"][4]["turn"], script["evidence"][5]["turn"]
    ids = [e["id"] for e in events]
    assert ids[:4] == ["intro", "look1", "pause1", "now1"] and ids[-2:] == ["end", "check"]
    assert ids.index(q5) < ids.index("look2") < ids.index("pause2") < ids.index("now2") < ids.index(q6)        # 第 5 題講完才停，第 6 題在看題之後
    assert by["intro"]["text"].startswith("Section 2. You will hear a")      # 播報念的是抽到的主題那句
    assert by["look1"]["text"] == "First you have some time to look at questions 1 to 5."
    assert by["look2"]["text"] == "Before you hear the rest of the talk, you have some time to look at questions 6 to 10."
    assert by["now2"]["text"] == "Now listen to the rest of the talk and answer questions 6 to 10."
    assert "conversation" not in " ".join(e.get("text", "") for e in events if e["type"] == "announce")
    assert (by["pause1"]["questions"], by["pause2"]["questions"], by["check"]["questions"]) == ([1, 5], [6, 10], [1, 10])
    assert by["pause1"]["seconds"] == by["pause2"]["seconds"] == 30
    assert {by[q5]["group"], by[q6]["group"]} == {1, 2} and [e["id"] for e in events if e["type"] == "turn"] == [t["id"] for t in script["turns"]]
    assert set(said) == {"bm_george", sk["cast"]["A"]["id"]}


def test_section3_recording_uses_two_voices_and_exam_wide_numbers():
    script, events, said, sk = _lay_out(3, first=21)
    by = {e["id"]: e for e in events}
    assert by["look1"]["text"] == "First you have some time to look at questions 21 to 25."
    assert by["look2"]["text"] == "Before you hear the rest of the discussion, you have some time to look at questions 26 to 30."
    assert by["pause2"]["questions"] == [26, 30] and by["end"]["text"].startswith("That is the end of Section 3.")
    assert set(said) == {"bm_george", sk["cast"]["A"]["id"], sk["cast"]["B"]["id"]}


def test_speak_announces_the_topic_sentence_and_preview_time_from_the_settings(tmp_path):
    from src.steps.speak import section_options
    sk, plan, script, paper, topic, s = a_set(3)
    (tmp_path / "skeleton.json").write_text(json.dumps(sk))
    o = section_options(tmp_path, {"topics": [topic], "profile": s["profile"]}, {})
    assert o == {"section": 3, "first_question": 1, "pause_seconds": 30.0, "check_seconds": 30.0, "scenario": topic["announce"]}


# ---- 合成前的檢查 ----

def test_exam_refuses_a_matching_option_used_twice(tmp_path):
    sets, timing, _ = four_sections(tmp_path)
    exam = compose_exam("x", sets, timing, b"m", 10)
    assert check_exam(exam) == []
    broken = copy.deepcopy(exam)
    answers = broken["sections"][1]["answers"]["answers"]
    answers[6]["answer"] = answers[5]["answer"]
    assert any("最多用一次" in p for p in check_exam(broken)), check_exam(broken)


def test_answers_in_the_exam_carry_no_paper_blocks_or_writer_plan():
    from src.steps.bundle import answers_with_notes
    sk, plan, script, paper, topic, s = a_set()
    out = answers_with_notes(plan, script)
    assert "blocks" not in out and "design" not in out and "blocks" in plan            # 不改動傳進來的 plan
    assert out["answers"][0]["answer"] == "B" and out["answers"][0]["note"].endswith("decides it.")
    assert set(out) <= {"set_id", "topic", "variant", "recipe", "seed", "scenario", "answers", "cast"}       # 3.0 schema 的 answers 只收這幾項


def test_speak_announcement_follows_the_drawn_variant_then_the_topic(tmp_path):
    from src.steps.speak import section_options
    sk, plan, script, paper, topic, s = a_set(2)
    topic = copy.deepcopy(topic)
    for v in topic["variants"]:
        v["announce"] = f"You will hear about {v['id']}."
    sk = {**sk, "variant": topic["variants"][1]["id"]}
    (tmp_path / "skeleton.json").write_text(json.dumps(sk))
    content = {"topics": [topic], "profile": s["profile"]}
    assert section_options(tmp_path, content, {})["scenario"] == f"You will hear about {topic['variants'][1]['id']}."
    del topic["variants"][1]["announce"]                    # 情境沒寫就退回主題的那句
    assert section_options(tmp_path, content, {})["scenario"] == topic["announce"]
    assert section_options(tmp_path, content, {"scenario": "Hi."})["scenario"] == "Hi."


def test_volunteer_topic_announces_each_variant_its_own_audience():
    topic = next(t for t in for_section(C, 2)["topics"] if t["id"] == "volunteer-programme")
    said = {v["id"]: v["announce"] for v in topic["variants"]}
    assert "new volunteers" in said["welcome-evening"] and "open day" in said["open-day"] and "new volunteers" not in said["open-day"]


@pytest.mark.parametrize("section", [2, 3])
def test_script_prompt_names_at_most_one_wrong_option_but_keeps_one_answer(section):
    text = (ROOT / f"src/steps/script/prompt.s{section}.md").read_text()
    assert "AT MOST ONE wrong option is named and explicitly rejected" in text
    assert "only the keyed option may be defensible" in text
    assert "never say anything, anywhere in the transcript, that makes a wrong option true as well" in text
    # #284：拼法、用詞不再寫死英式，改由程式依這份題目的國家產生（見 tests/test_locale.py）
    assert "British spelling" not in text


def test_section4_script_prompt_no_longer_hard_codes_british_spelling():
    text = (ROOT / "src/steps/script/prompt.s4.md").read_text()
    assert "British spelling" not in text and "fit their own background and accent" not in text


@pytest.mark.parametrize("section", [2, 3])
def test_matching_plan_follows_the_trap_and_varies_how_the_answer_comes_out(section):
    """#299：配對題不再每題都「先點名排除一個選項再給答案」。paraphrase 不點名其他選項，distractor 排除的位置不固定。"""
    text = (ROOT / f"src/steps/plan/prompt.s{section}.md").read_text()
    assert "which other option will seem possible for a moment" not in text
    assert "for PARAPHRASE, no other option is named" in text
    assert "A PARAPHRASE item names no other option from the box" in text
    assert "When there are two or more distractor items, use at least two different ways" in text and "do not name an option in a paraphrase item to make up for it" in text and "the answer comes first and the other option is mentioned and dismissed afterwards" in text
