"""#414：Section 4 講稿的大數、小數。找得出來、抽題時挑講法和凍結用過的數字、寫稿說明、V28，以及沒有 amounts 的題組不受影響。"""
import copy
import json

import pytest

from src.content import content_for, load_content
from src.core.amounts import amounts_note, amounts_problems, draw_amounts, find_amounts, script_amounts, spoken
from src.core.meta import check_chain, load_meta, read_set
from src.orchestrator import run_stages
from src.steps.draw import draw, pick_section
from src.steps.paper import build_paper
from src.steps.plan import assemble_plan
from src.steps.script import build_script_prompt
from src.steps.validate import validate
from tests.test_notes import load, new_set, put, reply, script_reply

C = load_content()
AMOUNTS = {"styles": ["millions", "measure"], "used": []}


def found(text):
    return [(x["text"], x["value"], x["style"]) for x in find_amounts(text)]


# ---- 找數字 ----

@pytest.mark.parametrize("text, expected", [
    ("around 2.5 million visitors", [("2.5 million", 2500000, "millions")]),
    ("2,500,000 visitors", [("2,500,000", 2500000, "millions")]),
    ("nearly 48,500 homes", [("48,500", 48500, "thousands")]),
    ("some 12000 visitors", [("12000", 12000, "thousands")]),
    ("900 thousand tonnes", [("900 thousand", 900000, "thousands")]),
    ("worth £340 million", [("£340 million", 340000000, "millions")]),
    ("a £2.5 million project", [("£2.5 million", 2500000, "millions")]),
    ("it cost £3,000", [("£3,000", 3000, "thousands")]),
    ("1.2 trillion pieces", [("1.2 trillion", 1200000000000, "millions")]),
    ("twenty thousand people", [("twenty thousand", 20000, "thousands")]),
    ("three hundred and forty thousand", [("three hundred and forty thousand", 340000, "thousands")]),
    ("two thousand five hundred bees", [("two thousand five hundred", 2500, "thousands")]),
    ("half a million bees", [("half a million", 500000, "thousands")]),
    ("two and a half million bees", [("two and a half million", 2500000, "millions")]),
    ("2 and a half million bees", [("2 and a half million", 2500000, "millions")]),
    ("two point five million bees", [("two point five million", 2500000, "millions")]),
    ("waves of 3.7 metres", [("3.7", 3.7, "measure")]),
    ("rose by 4.5 per cent", [("4.5", 4.5, "percent")]),
    ("1.4 to 3.7 metres", [("1.4", 1.4, "measure"), ("3.7", 3.7, "measure")]),
    ("a jar at £4.99", [("£4.99", 4.99, None)]),
])
def test_amounts_are_found_by_value(text, expected):
    assert found(text) == expected
    assert all(x["unit"] for x in find_amounts(text))


@pytest.mark.parametrize("text", [
    "in 1995 and the 1970s", "between 1914 and 1918", "in the summer of 1969", "at 7:30", "thousands of fragments", "tens of millions of pounds",
    "a few million", "40 times", "over 10 years", "Room 1205", "the Apollo 11 mission", "every 90 minutes"])
def test_years_times_and_small_numbers_are_not_amounts(text):
    assert found(text) == []


def test_a_decimal_without_a_unit_is_found_but_marked():
    assert [(x["text"], x["unit"]) for x in find_amounts("a 4.3 drawn from 2,000 reviews")] == [("4.3", False), ("2,000", True)]
    assert not find_amounts("It opens at 7.30 every day.")[0]["unit"]


def test_the_whole_sentence_is_kept_and_decimals_do_not_split_it():
    x, = script_amounts({"turns": [{"id": "t1", "speaker": "A", "text": "Hello. The wall is 3.7 metres high. It still stands."}]})
    assert (x["turn"], x["sentence"]) == ("t1", "The wall is 3.7 metres high.")


# ---- 抽題 ----

def put_set(root, name, text, topic="infant-language", variant="bilingual-children"):
    put(root / name / "skeleton.json", {"topic": topic, "variant": variant, "slots": []})
    put(root / name / "script.json", {"set_id": name, "turns": [{"id": "t1", "speaker": "A", "text": text}], "evidence": []})


def test_used_numbers_come_from_every_situation_of_the_topic(tmp_path):
    put_set(tmp_path, "a", "It cost £4.99. About 2.5 million came. Again, 2.5 million came.")
    put_set(tmp_path, "b", "Waves of 3.7 metres.", variant="first-words")
    put_set(tmp_path, "c", "It weighs 9.9 tonnes.", topic="coral-reefs")
    put_set(tmp_path, "me", "It weighs 8.8 tonnes.")
    put(tmp_path / "d" / "skeleton.json", {"topic": "infant-language", "variant": "bilingual-children"})      # 還沒寫講稿
    before = {f: f.read_bytes() for f in tmp_path.rglob("*.json")}
    a = draw_amounts(3, "infant-language", "bilingual-children", tmp_path, skip=tmp_path / "me")
    assert [(u["set_id"], u["value"], u["variant"]) for u in a["used"]] == [("a", 4.99, "bilingual-children"), ("a", 2500000, "bilingual-children"), ("b", 3.7, "first-words")]
    assert a["used"][1]["sentence"] == "About 2.5 million came."
    assert {f: f.read_bytes() for f in tmp_path.rglob("*.json")} == before


def test_the_least_used_style_of_the_same_situation_comes_first(tmp_path):
    put_set(tmp_path, "a", "About 2.5 million came. It rose by 4.5 per cent.")
    put_set(tmp_path, "b", "Some 48,500 homes. It is 3.7 metres long.", variant="first-words")
    put_set(tmp_path, "c", "It is 2.2 metres long.", variant="first-words")
    for seed in range(20):
        assert draw_amounts(seed, "infant-language", "bilingual-children", tmp_path)["styles"] == ["thousands", "measure"]
        assert draw_amounts(seed, "infant-language", "first-words", tmp_path)["styles"] == ["millions", "percent"]
    fresh = [tuple(draw_amounts(s, "coral-reefs", "reef-life", tmp_path)["styles"]) for s in range(40)]
    assert len(set(fresh)) == 4                                              # 都沒用過就照種子，四種組合都抽得到
    assert fresh == [tuple(draw_amounts(s, "coral-reefs", "reef-life", tmp_path)["styles"]) for s in range(40)]


def test_a_style_that_was_drawn_but_not_used_still_counts(tmp_path):
    put_set(tmp_path, "a", "About 2.5 million came.")
    f = tmp_path / "a" / "skeleton.json"
    put(f, {**json.loads(f.read_text()), "amounts": {"styles": ["millions", "percent"], "used": []}})
    for seed in range(20):                                                   # millions 抽到也用到，只算 1 次
        assert draw_amounts(seed, "infant-language", "bilingual-children", tmp_path)["styles"] == ["thousands", "measure"]
    put_set(tmp_path, "b", "Some 48,500 homes. It is 3.7 metres long.")
    assert len({tuple(draw_amounts(s, "infant-language", "bilingual-children", tmp_path)["styles"]) for s in range(40)}) == 4


def test_draw_adds_amounts_without_changing_the_rest(tmp_path):
    sk = load(new_set(tmp_path), "skeleton.json")
    _, topics, recipes, profile = pick_section(C, "infant-language")
    plain = draw(3, topics, recipes, profile, variant_id="bilingual-children")
    assert "amounts" not in plain and set(sk) - set(plain) == {"amounts", "ielts_section", "cast", "locale"}
    assert {k: sk[k] for k in ("seed", "topic", "variant", "recipe", "slots")} == {k: plain[k] for k in ("seed", "topic", "variant", "recipe", "slots")}


# ---- 寫稿說明 ----

def test_the_note_goes_after_the_untouched_prompt():
    _, topics, recipes, profile = pick_section(C, "infant-language")
    sk = draw(3, topics, recipes, profile, variant_id="bilingual-children")
    plan = assemble_plan(sk, reply(sk), "s")
    plain = build_script_prompt(topics[0], plan, profile)
    amounts = {"styles": ["thousands", "percent"], "used": [{"text": "£4.99", "value": 4.99, "sentence": "A jar at £4.99 looks cheap.", "set_id": "x", "variant": "v"}]}
    full = build_script_prompt(topics[0], plan, profile, amounts)
    assert full.startswith(plain.rstrip()) and "48,500 homes" in full and "4.5 per cent" in full and '- £4.99: "A jar at £4.99 looks cheap."' in full
    assert amounts_note(None) == "" and "(none)" in amounts_note(AMOUNTS)


# ---- V28 ----

def problems(text, amounts=AMOUNTS, avoid=()):
    return [m for m, _ in amounts_problems(amounts, "v", {"turns": [{"id": "t1", "speaker": "A", "text": text}]}, avoid)]


USED = {"styles": ["millions", "measure"], "used": [
    {"text": "2.5 million", "value": 2500000, "sentence": "Some 2.5 million came.", "set_id": "old", "variant": "v"},
    {"text": "£4.99", "value": 4.99, "sentence": "A jar at £4.99.", "set_id": "old", "variant": "v"},
    {"text": "3.7", "value": 3.7, "sentence": "It is 3.7 metres.", "set_id": "other", "variant": "w"}]}


@pytest.mark.parametrize("text", ["Some 48,500 homes.", "It is 3.7 metres long.", "It cost £2.6 million.", "From 1914–1918, it grew by 2.5 per cent.",
                                  "It opens at 7:30 and has 2,000 seats.", "It is 1.5 to 2.5 metres.",
                                  "It is 1.5 to 2 metres.", "Between 0.5 and 1 per cent.", "It cost £10 to £20, or £10 million to £20 million.",
                                  "They paid £10 and 20 million people watched.", "Between £10 and £20 for 48,500 homes.", "It holds 2500 people.",
                                  "It cost £500,000 to £2 million.", "Between £800,000 and £1.2 million.", "The U.S. built 48,500 homes. It starts at 10 a.m. and ends."])
def test_good_lectures_have_no_problems(text):
    assert problems(text, USED) == []


@pytest.mark.parametrize("text, expected", [
    ("Nothing to see in 1995.", "沒有大數或小數"),
    ("A jar at £6.99.", "沒有大數或小數"),                                     # 小額價格不算達成下限
    ("In all 2,500,000 came.", "同一個值"), ("Two and a half million came.", "同一個值"), ("Some 48,500 jars at £4.99.", "同一個值"),
    ("A 4.3 is good.", "沒有單位"), ("It opens at 7.30 daily.", "沒有單位"),
    ("It cost $3,000.", "念不對"), ("It cost €2.5 million.", "念不對"), ("It cost £2.6m to build 48,500 homes.", "念不對"), ("It is 3.8m long, or 3.8 metres.", "念不對"),
    ("It cost £10 to £20 million.", "念不對"), ("It cost between £10 and £20 million.", "念不對"), ("It cost £1.25 to £2.6 million.", "念不對"),
    ("It cost £10 to 20 million.", "念不對"), ("It cost between £10 and 20 million.", "念不對"), ("It cost £10 or £20 million.", "念不對"),
    ("It is 1.5 to 2,000 metres.", "one.five to two thousand"), ("It is 1.5 to 2000 metres.", "one.five to two thousand"), ("It cost £2.5 Million.", "pounds.five"),
    ("Some 30000 pieces.", "念不對"), ("It is 30000km away.", "念不對"), ("It cost £30000.", "念不對"),
    ("It rose by 4.5%.", "念不對"), ("It is 1.5–2.5 metres.", "念不對"), ("Some 48,500 lasted 30-40 days.", "念不對"), ("It is £1.5 to £2.6 million.", "念不對"),
])
def test_each_rule_is_reported(text, expected):
    assert any(expected in p for p in problems(text, USED)), problems(text, USED)


NUMBERS = [
    ("3.7 metres", "three point seven metres"), ("2.05 per cent", "two point zero five per cent"), ("0.5 seconds", "zero point five seconds"),
    ("12.5 degrees Celsius", "twelve point five degrees Celsius"), ("1,450.5 tonnes", "one thousand four hundred and fifty point five tonnes"),
    ("2.5 million people", "two point five million people"), ("48,500 homes", "forty-eight thousand five hundred homes"),
    ("1.4 to 3.7 metres", "one point four to three point seven metres"), ("1.5 to 2 metres", "one point five to two metres"),
    ("0.5 or 1 per cent", "zero point five or one per cent"), ("1.5 to 300 kilometres", "one point five to three hundred kilometres"),
    ("1,500 to 2,000 metres", "one thousand five hundred to two thousand metres"), ("1.5 to 2 million people", "one point five to two million people"),
    ("£2.5 million", "two point five million pounds"), ("£340 billion", "three hundred and forty billion pounds"),
    ("£10 million to £20 million", "ten million pounds to twenty million pounds"), ("£500,000 to £2 million", "five hundred thousand pounds to two million pounds"),
    ("£1,200", "one thousand two hundred pounds")]
FRAMES = [
    ("It is {} today.", "It is {} today."), ("In 1995, it was {}.", "In nineteen ninety-five, it was {}."),
    ("From the 1970s it rose to {}; then it fell.", "From the nineteen seventies it rose to {}; then it fell."),
    ("In the U.S. it was {} at 10 a.m. daily.", "In the U.S. it was {} at ten a.m. daily."),
    ("(roughly {}) at 7:30", "(roughly {}) at seven thirty"), ("\"It was {},\" she said.", "\"It was {},\" she said.")]


@pytest.mark.parametrize("written, said", NUMBERS)
def test_what_v28_allows_is_read_out_right(written, said):
    for text, want in FRAMES:
        text = text.format(written)
        assert problems(text) == [], text
        assert spoken.say_numbers(spoken.prep(text)) == want.format(said)


def _set(turn=None, wrong=False):
    """一份過得了驗證的題組；turn 給的話，把一個數字放進 q03 的證據句（wrong=False）或 wrong_value 的句子。"""
    _, topics, recipes, profile = pick_section(C, "infant-language")
    sk = {**draw(3, topics, recipes, profile, variant_id="bilingual-children"), "ielts_section": 4, "locale": {"country": "GB", "host": "A"},
          "amounts": copy.deepcopy(AMOUNTS)}
    plan = assemble_plan(sk, reply(sk), "s")
    script = {"set_id": "s", **script_reply(plan)}
    if turn:
        a = next(a for a in plan["answers"] if bool(a.get("wrong_value")) == wrong)
        i = int(a["question_id"][1:])
        old = f"It was not {a['wrong_value']}, though." if wrong else f"What they wrote down was {a['answer']}."
        new = old.replace(".", f" {turn}.")
        script["turns"][i]["text"] = script["turns"][i]["text"].replace(old, new)
        if not wrong:
            script["evidence"][i - 1]["quote"] = f"was {a['answer']} "
    result = validate(sk, plan, script, build_paper(topics[0], plan), topics[0], recipes, profile)
    return sk, plan, script, topics[0], recipes, profile, [i for i in result["issues"] if i["level"] == "block"]


def test_v28_blocks_numbers_next_to_an_answer():
    assert _set()[-1] == []
    for wrong, what in ((False, "證據句"), (True, "干擾值")):
        issues = _set("in 6,200 homes", wrong)[-1]
        assert [i["rule"] for i in issues] == ["V28"] and what in issues[0]["message"] and "6,200" in issues[0]["message"]


def test_sets_without_amounts_are_not_checked():
    sk, plan, script, topic, recipes, profile, _ = _set()
    script["turns"][0]["text"] = script["turns"][0]["text"].replace("48,500", "many")
    args = (plan, script, build_paper(topic, plan), topic, recipes, profile)
    assert [i["rule"] for i in validate(sk, *args)["issues"] if i["level"] == "block"] == ["V28"]
    sk.pop("amounts")
    assert validate(sk, *args)["ok"]


# ---- 整條鏈 ----

def test_second_set_avoids_the_first_and_is_rewritten_on_a_repeat(tmp_path, fake):
    first = new_set(tmp_path)
    sk = load(first, "skeleton.json")
    plan = assemble_plan(sk, reply(sk), first.name)
    fake.queue(put(tmp_path / "r" / "p1.json", reply(sk)), put(tmp_path / "r" / "s1.json", script_reply(plan)))
    assert run_stages(first, C, until="validate", flags={"text": "claude"}, out=lambda _: None) == 0

    second = new_set(tmp_path, "s4-infant-0002", seed=4)
    sk = load(second, "skeleton.json")
    assert [(u["set_id"], u["value"]) for u in sk["amounts"]["used"]] == [(first.name, 48500)]
    sk["notes"]["asked"] = []                                                # 這裡只看數字，不管筆記重複
    put(second / "skeleton.json", sk)
    plan = assemble_plan(sk, reply(sk), second.name)
    put(second / "plan.json", plan)
    bad = script_reply(plan)
    good = json.loads(json.dumps(bad).replace("48,500 recordings", "2.5 million recordings"))
    fake.queue(put(tmp_path / "r" / "s2.json", bad), put(tmp_path / "r" / "s3.json", good))
    put(second / "paper.json", build_paper(pick_section(C, "infant-language")[1][0], plan))
    log = []
    assert run_stages(second, C, "script", "validate", {"text": "claude", "force": True}, out=log.append) == 0, "\n".join(log)
    prompts = [c["prompt"] for c in fake.calls()[2:]]
    assert len(prompts) == 2 and "The archive now holds 48,500 recordings." in prompts[0]
    assert "V28" in prompts[1] and "already used in another lecture" in prompts[1]


def test_a_new_set_is_up_to_date_after_the_script(tmp_path, fake):
    d = new_set(tmp_path)
    sk = load(d, "skeleton.json")
    fake.queue(put(tmp_path / "r" / "p.json", reply(sk)), put(tmp_path / "r" / "s.json", script_reply(assemble_plan(sk, reply(sk), d.name))))
    assert run_stages(d, C, until="validate", flags={"text": "claude"}, out=lambda _: None) == 0
    s = {o["stage"]: o["state"] for o in check_chain(load_meta(d), read_set(d), content_for(d, C))}
    assert [s[k] for k in ("skeleton", "plan", "paper", "script", "validate")] == ["ok"] * 5
