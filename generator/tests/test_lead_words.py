"""#415：對話說「some cheese」「your leaflets」，照寫要算對：程式在組 script.json 時補收，不用等 AI 審稿擋下。"""
import json

import pytest

from src.core.answer import article_variants, drop_over_limit, find_lead_forms, full_key, matches_answer, read_added, read_fixes
from src.errors import AssembleError
from src.orchestrator import _rewrite_script
from src.over_limit import workdir_over_limit
from src.steps.ai_review import build_ai_review_prompt
from src.steps.answer_fix import fix_answers
from src.steps.review_filter import _set_section
from src.steps.script import STEP, assemble_script

TWO = "Write NO MORE THAN TWO WORDS AND/OR A NUMBER for each answer."


def word(text, *accepted, **more):
    return {"question_id": "q01", "field_id": "f", "answer": text, "accepted": list(accepted), "type": "word", "answer_policy": "exact_word", "trap": "none", **more}


def paper_of(before="Carrying", instruction=TWO, **row):
    parts = [*([{"text": before}] if before else []), {"blank": "q01"}, {"text": "."}]
    return {"title": "Form", "instruction": instruction, "rows": [{"label": "Food", "parts": parts, "inline": True, **row}]}


def script_of(text, *others):
    turns = [{"id": f"t{n}", "speaker": "B", "text": x} for n, x in enumerate([text, *others], 1)]
    return {"turns": turns, "evidence": [{"question_id": "q01", "turn": "t1", "quote": text}]}


def forms(a, text, paper=None):
    found = find_lead_forms({"answers": [a]}, paper or paper_of(), script_of(text))
    return found[0]["accepted"] if found else []


@pytest.mark.parametrize("a, text, expected", [
    (word("cheese"), "I've got some cheese in there.", ["some cheese"]),             # s1-airport-0018 q07
    (word("leaflets"), "It was through your leaflets.", ["your leaflets"]),          # s1-course-0009 q10
    (word("cousins"), "Gifts for my cousins", ["my cousins"]),                       # 句尾
    (word("colleagues"), "Some colleagues told me about you.", ["some colleagues"]),    # 一律小寫
    (word("neighbours"), "Our neighbours recommended you.", ["our neighbours"]),
    (word("homework"), "He does his homework here.", ["his homework"]),
    (word("lamps"), "Yes, just her lamps - they're old.", ["her lamps"]),
    (word("sketchbook", "sketch book"), "I had my sketch-book.", []),                # 加上去 3 個字，超過；另一種寫法沒說
])
def test_spoken_lead_word_is_accepted(a, text, expected):
    assert forms(a, text) == expected


@pytest.mark.parametrize("text", ["They have their lamps.", "I've got any lamps.", "I want this lamps.", "There are no lamps.", "I have one lamps.",
                                  "Lamps, mostly.", "some old lamps.", "awesome lamps."])
def test_other_words_before_the_answer_are_not_added(text):
    assert forms(word("lamps"), text) == []


def test_number_of_the_noun_follows_the_talk():
    assert forms(word("flatmates", "flatmate", "a flatmate"), "My flatmates told me.") == ["my flatmates"]


def test_british_and_american_spellings_count_as_one_word():
    assert forms(word("neighbours", "neighbors"), "Our neighbors told us.") == ["our neighbours", "our neighbors"]
    assert forms(word("neighbours"), "Our neighbors told us.") == ["our neighbours"]


def test_only_the_evidence_turn_counts():
    plan = {"answers": [word("cheese")]}
    assert find_lead_forms(plan, paper_of(), script_of("Just cheese.", "I love some cheese.")) == []


@pytest.mark.parametrize("a, text", [
    (word("Australian"), "I'm your Australian."),                 # 大寫開頭
    (word("2 bags"), "It's my 2 bags."),                          # 含數字
    (word("the harbour"), "It's my the harbour."),                # 已經有冠詞
    (word("his bike"), "It's my his bike."),                      # 已經有前導字
])
def test_answers_that_never_take_a_lead_word(a, text):
    assert forms(a, text, paper_of(instruction="Write NO MORE THAN THREE WORDS.")) == []


@pytest.mark.parametrize("kind, policy", [("name_spelled", "exact_word"), ("place", "exact_word"), ("number", "digits_only")])
def test_only_plain_word_answers(kind, policy):
    assert forms({**word("cheese"), "type": kind, "answer_policy": policy}, "some cheese.") == []


@pytest.mark.parametrize("wrong", ["cheese", "some cheese", "the cheese", "Cheese"])
def test_never_adds_the_wrong_value(wrong):
    assert forms(word("cheese", wrong_value=wrong), "some cheese.") == []
    assert forms(word("neighbours", wrong_value="my neighbors"), "my neighbours.") == []


def test_two_lead_words_for_the_same_answer_are_left_to_the_review():
    assert forms(word("cousins"), "They're for my cousins. No, your cousins.") == []
    assert forms(word("cousins"), "They're for my cousins, and their cousins.") == []
    assert forms(word("cousins"), "For my cousins. Yes, my cousins.") == ["my cousins"]


@pytest.mark.parametrize("before", ["Left a", "Wants the", "Has an", "The trip is for their", "Works with our", "Sees some", "The mother's", "Visitors' ",
                                    "Without any", "Has no", "Likes this", "Likes that", "Bought these", "Bought those"])
def test_determiner_already_printed(before):
    assert forms(word("cheese"), "my cheese.", paper_of(before)) == []


def test_the_row_label_counts_only_when_it_is_printed():
    assert forms(word("cheese"), "my cheese.", paper_of("", label="Name of the", inline=False)) == []
    assert forms(word("cheese"), "my cheese.", paper_of("", label="Name of the")) == ["my cheese"]


@pytest.mark.parametrize("text", ["our harbour shop. They're open.", "some harbour-side cafe", "my harbour's lights"])
def test_unfinished_noun_after_the_answer(text):
    assert forms(word("harbour"), text) == []


@pytest.mark.parametrize("verb", ["is", "are", "was", "were"])
def test_a_verb_after_the_answer_means_the_noun_is_complete(verb):
    assert forms(word("luggage"), f"My luggage {verb} over there.") == ["my luggage"]


@pytest.mark.parametrize("text", ["It's not my car, it's a hire car.", "No, not my car.", "That isn't my car.", "That isn’t my car.", "NOT my car.",
                                  "My car. Well, it's not my car.", "It's not my car. I'd call it my car."])
def test_a_denied_form_is_never_added(text):
    assert forms(word("car"), text) == []


def test_only_a_denial_right_before_the_lead_word_counts():
    assert forms(word("car"), "I'm not sure, but my car is here.") == ["my car"]
    assert forms(word("car"), "I tied the knot, my car. Not a van.") == ["my car"]


def test_word_limit():
    assert forms(word("bus shelter"), "It's near my bus shelter.") == []
    three = paper_of(instruction="Write NO MORE THAN THREE WORDS for each answer.")
    assert forms(word("bus shelter"), "It's near my bus shelter.", three) == ["my bus shelter"]


def test_no_article_on_top_of_a_lead_word():
    assert article_variants("some cheese", 3) == [] and article_variants("their hands", 3) == []


def put(d, a, script, paper=None):
    d.mkdir(exist_ok=True)
    for name, body in (("plan", {"answers": [a]}), ("paper", paper or paper_of()), ("script", script), ("skeleton", {})):
        (d / f"{name}.json").write_text(json.dumps(body), encoding="utf-8")
    return lambda n: json.loads((d / n).read_text(encoding="utf-8"))


def test_assemble_records_the_forms_and_leaves_the_plan_alone(tmp_path):
    d = tmp_path / "set"
    load = put(d, word("cheese"), {})
    before = (d / "plan.json").read_text()
    talk = script_of("I've got some cheese in there.")
    got = STEP.assemble(load, {**talk, "lead_forms": "AI 自己寫的不算"}, "set")
    assert got == {"set_id": "set", **talk, "lead_forms": [{"question_id": "q01", "accepted": ["some cheese"]}]}
    assert (d / "plan.json").read_text() == before and not (d / "answer_fix.json").exists()
    assert "lead_forms" not in STEP.assemble(load, script_of("Just cheese."), "set")
    assert "lead_forms" not in assemble_script(talk, "set")


def test_assemble_without_a_paper_says_what_to_do(tmp_path):
    load = put(tmp_path / "set", word("cheese"), {})
    (tmp_path / "set" / "paper.json").unlink()
    with pytest.raises(AssembleError, match="題目卷"):
        STEP.assemble(load, script_of("some cheese."), "set")


@pytest.mark.parametrize("broken", [
    {"turns": [{"speaker": "B"}, "x", {"id": [1], "text": "some cheese"}], "evidence": [{"question_id": "q01", "turn": "t1"}]},
    {"turns": [{"id": "t1", "text": "some cheese"}], "evidence": [{"question_id": ["q01"], "turn": ["t1"]}, "x", {}]},
])
def test_broken_replies_still_reach_the_validator(tmp_path, broken):
    assert STEP.assemble(put(tmp_path / "set", word("cheese"), {}), broken, "set") == {"set_id": "set", **broken}


def ready(tmp_path, text="I've got some cheese in there.", now=None):
    d, a = tmp_path / "set", word("cheese")
    load = put(d, a, script_of(text))
    script = STEP.assemble(load, script_of(text), "set")
    put(d, a, {**script, **script_of(now)} if now else script)
    return d, load


def test_writing_what_was_said_is_marked_right_everywhere(tmp_path):
    d, load = ready(tmp_path)
    assert read_added(d) == {"q01": ["some cheese"]} and read_fixes(d) == {}
    key = drop_over_limit(full_key(load("plan.json"), load("paper.json"), read_added(d)), 2)[0]["answers"][0]
    assert key["accepted"] == ["some cheese", "the cheese", "a cheese"]
    assert matches_answer("exact_word", "Some cheese", key) and not matches_answer("exact_word", "my cheese", key)
    assert _set_section(load, d)["answers"][0]["accepted"] == key["accepted"]
    assert workdir_over_limit(d) == []


def test_the_review_sees_the_added_form(tmp_path, monkeypatch):
    d, load = ready(tmp_path)
    monkeypatch.setitem(build_ai_review_prompt.__globals__, "collect_warnings", lambda d, content: [])
    assert "also accepted=['some cheese']" in build_ai_review_prompt(load, {}, d)


def test_sets_without_the_field_do_not_change(tmp_path):
    d = tmp_path / "set"
    load = put(d, word("cheese"), script_of("I've got some cheese in there."))
    (d / "answer_fix.json").write_text(json.dumps({"added": [{"question_id": "q01", "accepted": ["cheddar"]}]}))
    assert read_added(d) == read_fixes(d) == {"q01": ["cheddar"]}
    (d / "script.json").unlink()
    assert read_added(d) == {"q01": ["cheddar"]}
    assert full_key(load("plan.json"), load("paper.json"), read_added(d))["answers"][0]["accepted"] == ["cheddar", "the cheese", "a cheese", "the cheddar", "a cheddar"]


@pytest.mark.parametrize("now", ["I've got cheese in there.", "I've got my cheese in there.", "I've got some cheese crackers in there."])
def test_a_form_the_edited_talk_no_longer_says_is_dropped(tmp_path, now):
    d, _ = ready(tmp_path, now=now)
    assert read_added(d) == {}


def test_answer_fix_file_keeps_only_what_the_ai_added(tmp_path, monkeypatch):
    d, _ = ready(tmp_path, "I've got some cheese in there, in there.")
    prompts = []

    def generate(kind, prompt, dir):
        prompts.append(prompt)
        return {"status": "done", "data": {"fixes": [{"problem": 1, "fix_in": "answers", "add": ["cheese there"]}]}}
    monkeypatch.setattr("src.steps.answer_fix.get_text_provider", lambda name, model=None: {"generate": generate})
    (d / "responses").mkdir()
    gate = [{"question_id": "q01", "category": "ambiguity", "severity": "warn", "message": "m"}]
    fix_answers(d, gate, {"text": "claude"}, lambda line: None)
    assert "also accepted=['some cheese']" in prompts[0]
    assert json.loads((d / "answer_fix.json").read_text())["added"] == [{"question_id": "q01", "accepted": ["cheese there"]}]
    assert read_added(d) == {"q01": ["cheese there", "some cheese"]}


def test_the_rewrite_prompt_does_not_show_the_field(tmp_path, monkeypatch):
    d, _ = ready(tmp_path)
    monkeypatch.setattr("src.orchestrator.run_step", lambda step, ctx: 1)            # 不真的問 AI；失敗時回饋檔會留著
    _rewrite_script(d, {}, {"text": "claude"}, lambda line: None, "F", "M")
    text = (d / "prompts" / "script.feedback.md").read_text(encoding="utf-8")
    assert "some cheese" in text and "lead_forms" not in text
