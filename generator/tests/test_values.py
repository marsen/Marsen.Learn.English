"""#406 Section 1 的電話、日期、星期、數字、金額由程式抽，AI 照用。"""
import json
import re
import shutil
from collections import Counter

import pytest

from src.content import OTHER_SECTIONS, content_for, for_section, load_content
from src.core.answer import confusable_twins, instruction_limit, number_word_to_digits, parse_date
from src.core.locale import cast_for_topic
from src.core.meta import check_chain, load_meta, read_set
from src.core.values import MONTH_NAMES, WEEKDAYS, WRONG_VALUE_TRAPS, _key, candidates, fill_values, used_values
from src.core.prng import create_rng
from src.errors import AssembleError
from src.steps.draw import _run, draw_from_topic
from src.steps.paper import build_paper
from src.steps.plan import assemble_plan, build_plan_prompt, plan_problems
from src.steps.validate import validate
from src.topic_usage import compare_set

from .test_run import FIX, stamp_ready, stamped_fixture

CONTENT = load_content()
TOPICS = CONTENT["topics"]
PROFILE = CONTENT["profile"]
by_topic = pytest.mark.parametrize("topic", TOPICS, ids=lambda t: t["id"])


def drawn(topic, seed, variant=None, out=None):
    s = draw_from_topic(seed, topic, CONTENT["recipes"], PROFILE, variant)
    return {**s, "slots": fill_values(s, topic, PROFILE, out)}


def run_draw(out, seed, **flags):
    result = _run({"flags": {"seed": seed, "out": str(out), **flags}, "content": CONTENT})
    out.mkdir(parents=True, exist_ok=True)
    skeleton = result["files"]["skeleton.json"]
    (out / "skeleton.json").write_text(json.dumps(skeleton), encoding="utf-8")
    return result["files"]


def fixed(skeleton):
    return [s for s in skeleton["slots"] if s.get("value")]


def reply_to(skeleton):
    """假裝 AI 照用了抽好的值；沒抽的題隨便填。"""
    return {"scenario": {}, "values": [{"question_id": s["question_id"], "answer": s.get("value") or f"Alpha{i}", "accepted": [],
                                        **({"wrong_value": s.get("wrong_value") or f"Beta{i}"} if s["trap"] in WRONG_VALUE_TRAPS else {})}
                                       for i, s in enumerate(skeleton["slots"])]}


def needs_values(f):
    return f["type"] in ("date", "phone", "number") or f["field_id"].endswith("_day")


# ---------- 值域 ----------

@by_topic
def test_every_program_drawn_field_has_a_range(topic):
    assert [f["field_id"] for f in topic["fields_pool"] if needs_values(f) != bool(f.get("values"))] == []


@by_topic
def test_every_allowed_trap_has_enough_candidates(topic):
    word_limit = instruction_limit(topic["form"])
    for f in topic["fields_pool"]:
        for trap in f["allowed_traps"] if f.get("values") else []:
            pool = set(candidates(f, trap, topic, PROFILE, create_rng(1)))
            assert len(pool) >= 3, (f["field_id"], trap)
            for x in pool:
                words = [w for w in x.split() if not w.isdigit()]
                assert len(words) <= word_limit and len(words) + any(w.isdigit() for w in x.split()) <= f["max_words"]
                assert trap != "similar_numbers" or confusable_twins(x)


def test_printed_words_and_unknown_specs_are_refused():
    topic = {"form": {"title": "Form", "instruction": "x", "rows": [{"label": "Nights", "field_id": "n", "template": "Stay {} nights, leave before 11 a.m."}]}}
    f = {"field_id": "n", "values": {"range": [10, 12]}}
    assert candidates(f, "none", topic, PROFILE, None) == ["10", "12"]
    with pytest.raises(ValueError, match="看不懂"):
        candidates({**f, "values": {"rnage": [1, 2]}}, "none", topic, PROFILE, None)


# ---------- 抽到的值 ----------

@by_topic
def test_drawn_values_are_well_formed_and_distinct(topic):
    fields = {f["field_id"]: f for f in topic["fields_pool"]}
    for variant in topic["variants"]:
        for seed in range(120):
            s = drawn(topic, seed, variant["id"])
            assert {x["field_id"] for x in fixed(s)} == {x["field_id"] for x in s["slots"] if needs_values(fields[x["field_id"]])}
            values = [v for x in fixed(s) for v in (x["value"], x.get("wrong_value")) if v]
            assert len({_key(v) for v in values}) == len(values)
            for x in fixed(s):
                assert ("wrong_value" in x) == (x["trap"] in WRONG_VALUE_TRAPS)
                for v in filter(None, (x["value"], x.get("wrong_value"))):
                    if x["type"] == "date":
                        day, month = v.split()
                        assert 13 <= int(day) <= 28 and month in MONTH_NAMES and parse_date(v)
                        assert month == x["value"].split()[1]
                    elif x["type"] == "phone":
                        assert re.fullmatch(r"07700 900 \d{3}", v)
                    elif x["type"] == "word":
                        assert v in WEEKDAYS
                    else:
                        assert re.fullmatch(r"[1-9]\d*", v) and int(number_word_to_digits(v)) <= x.get("max_value", 10 ** 9)


@by_topic
def test_drawn_values_never_trip_the_format_rules(topic):
    """V5 字數、V6 洩漏、V9 相近數字、V10 同套相同：把答案直接寫進假對話裡驗證，這幾條都不該出現。"""
    for variant in topic["variants"]:
        for seed in range(30):
            s = drawn(topic, seed, variant["id"])
            plan = assemble_plan(s, reply_to(s), "x")
            turns = [{"id": f"t{i}", "speaker": "A", "text": " ".join([a["answer"], a.get("wrong_value", ""), *confusable_twins(a["answer"])])}
                     for i, a in enumerate(plan["answers"])]
            script = {"turns": turns, "evidence": [{"question_id": a["question_id"], "turn": f"t{i}", "quote": a["answer"]} for i, a in enumerate(plan["answers"])]}
            issues = validate(s, plan, script, build_paper(topic, plan), topic, CONTENT["recipes"], PROFILE)["issues"]
            assert [i for i in issues if i["rule"] in ("V5", "V6", "V9", "V10", "V13")] == []


def test_lost_date_is_before_leaving_date_in_the_same_month():
    topic = next(t for t in TOPICS if t["id"] == "lost-property")
    seen = 0
    for seed in range(300):
        date = {x["field_id"]: parse_date(x["value"]) for x in drawn(topic, seed, "visitor")["slots"] if x["type"] == "date"}
        if len(date) == 2:
            seen += 1
            assert date["lost_date"]["month"] == date["leaving_date"]["month"] and date["lost_date"]["day"] < date["leaving_date"]["day"]
    assert seen


# ---------- 可重現、避開重複 ----------

def test_same_seed_and_same_sets_give_the_same_values(tmp_path):
    topic = TOPICS[0]["id"]
    for folder in ("a", "b"):
        for i in range(3):
            run_draw(tmp_path / folder / f"s1-x-{i}", i, topic=topic)
    a, b = (run_draw(tmp_path / folder / "s1-x-9", 9, topic=topic)["skeleton.json"] for folder in ("a", "b"))
    assert a == b
    assert [x.get("value") for x in drawn(TOPICS[0], 1)["slots"]] == [x.get("value") for x in drawn(TOPICS[0], 1)["slots"]]
    base = draw_from_topic(1, TOPICS[0], CONTENT["recipes"], PROFILE)
    other = [fill_values({**base, "seed": n}, TOPICS[0], PROFILE) for n in range(5)]
    assert len({json.dumps(x) for x in other}) == 5


def test_a_batch_repeats_no_phone_and_spreads_weekdays(tmp_path):
    phones, days, n = [], Counter(), 0
    for topic in TOPICS:
        for variant in topic["variants"]:
            for _ in range(2):
                n += 1
                s = run_draw(tmp_path / f"s1-x-{n:04d}", n, topic=topic["id"], variant=variant["id"])["skeleton.json"]
                phones += [x["value"] for x in s["slots"] if x["type"] == "phone"]
                days.update({x["value"] for x in fixed(s) if x["type"] == "word"})
    assert len(phones) > 20 and len(set(phones)) == len(phones)
    assert max(days.values()) <= n / 5


def test_redrawing_a_set_ignores_itself(tmp_path):
    first = run_draw(tmp_path / "s1-x-1", 5)["skeleton.json"]
    assert run_draw(tmp_path / "s1-x-1", 5)["skeleton.json"] == first


def test_counts_old_sets_from_the_plan_but_not_their_weekdays(tmp_path):
    def old(name, extra=None):
        d = tmp_path / name
        d.mkdir()
        slots = [{"question_id": "q01", "field_id": "phone", "type": "phone"}, {"question_id": "q02", "field_id": "guests", "type": "number"},
                 {"question_id": "q03", "field_id": "start_day", "type": "word"}]
        (d / "skeleton.json").write_text(json.dumps({"topic": "t", "slots": slots, **(extra or {})}))
        (d / "plan.json").write_text(json.dumps({"answers": [{"question_id": q, "answer": a} for q, a in (("q01", "07700 900 582"), ("q02", "4"), ("q03", "Thursday"))]}))
    old("s1-a")
    old("s1-b")
    old("s4-a", {"ielts_section": 4})
    (tmp_path / "broken").mkdir()
    (tmp_path / "broken" / "skeleton.json").write_text("{")
    assert used_values(tmp_path) == {"phone": {"07700900582": 2}, ("t", "guests"): {"4": 2}}
    assert used_values(tmp_path, skip=tmp_path / "s1-a") == {"phone": {"07700900582": 1}, ("t", "guests"): {"4": 1}}


# ---------- 交給 AI、核對 ----------

def slot(**extra):
    return {"question_id": "q01", "field_id": "arrival_date", "type": "date", "trap": "self_correction", "answer_policy": "date_equivalence", "max_words": 2,
            "value": "23 May", "wrong_value": "26 May", **extra}


def test_the_prompt_gives_the_value_instead_of_the_trap():
    topic = next(t for t in TOPICS if t["id"] == "hotel-booking")
    s = {"topic": topic["id"], "variant": "holiday", "slots": [slot()]}
    prompt = build_plan_prompt(topic, s, PROFILE)
    assert 'answer must be exactly "23 May"; wrong_value must be exactly "26 May". Do not add a day of the week' in prompt
    assert "SELF-CORRECTION: also give" not in prompt


@pytest.mark.parametrize("given, key", [({"answer": "24 May", "wrong_value": "26 May"}, "`answer`"), ({"answer": "23 May", "wrong_value": "27 May"}, "`wrong_value`")])
def test_a_reply_that_changes_the_value_is_sent_back(given, key):
    s = {"topic": "hotel-booking", "variant": "holiday", "recipe": "T0", "seed": 1, "slots": [slot()]}
    values = {"values": [{"question_id": "q01", **given}]}
    problems = plan_problems(s, values)
    assert len(problems) == 1 and key in problems[0] and "already chosen" in problems[0]
    with pytest.raises(AssembleError, match="照用程式抽好的"):
        assemble_plan(s, values, "x")
    good = {"values": [{"question_id": "q01", "answer": " 23 May ", "wrong_value": "26 May"}]}
    assert plan_problems(s, good) == [] and assemble_plan(s, good, "x")["answers"][0]["answer"] == "23 May"


@pytest.mark.parametrize("key", ["answer", "wrong_value"])
def test_v13_blocks_a_hand_edited_value(key):
    topic = next(t for t in TOPICS if t["id"] == "hotel-booking")
    s = next(s for s in (drawn(topic, n) for n in range(200)) if any(x.get("wrong_value") for x in s["slots"]))
    plan = assemble_plan(s, reply_to(s), "x")
    target = next(x["question_id"] for x in s["slots"] if x.get("wrong_value"))
    script = {"turns": [], "evidence": []}

    def v13():
        issues = validate(s, plan, script, build_paper(topic, plan), topic, CONTENT["recipes"], PROFILE)["issues"]
        return [(i["question_id"], i["message"]) for i in issues if i["rule"] == "V13"]
    assert v13() == []
    next(a for a in plan["answers"] if a["question_id"] == target)[key] = "手改"
    assert [q for q, m in v13() if key in m] == [target]


# ---------- 舊題組、其他 section 不受影響 ----------

OLD = json.loads((FIX / "set-sample" / "skeleton.json").read_text(encoding="utf-8"))


def test_old_skeletons_keep_their_prompt_and_still_assemble():
    topic = next(t for t in TOPICS if t["id"] == OLD["topic"])
    assert not fixed(OLD)
    prompt = build_plan_prompt(topic, OLD, PROFILE)
    assert "FIXED VALUE" not in prompt
    without_ranges = {**topic, "fields_pool": [{k: v for k, v in f.items() if k != "values"} for f in topic["fields_pool"]]}
    assert build_plan_prompt(without_ranges, OLD, PROFILE) == prompt
    plan = json.loads((FIX / "set-sample" / "plan.json").read_text(encoding="utf-8"))
    assert plan_problems(OLD, {"values": plan["answers"]}) == []
    assert [a["answer"] for a in assemble_plan(OLD, {"values": plan["answers"]}, "x")["answers"]] == [a["answer"] for a in plan["answers"]]


def test_adding_ranges_to_a_topic_does_not_touch_old_sets(tmp_path):
    """快照是加值域之前的主題檔，目前主題檔多了 values：topic-usage 判不受影響，指紋鏈照樣最新。"""
    d = tmp_path / "results" / "sets" / "s1-fix-0001"
    d.parent.mkdir(parents=True)
    shutil.copytree(stamped_fixture(tmp_path / "tmp"), d)
    topic = next(t for t in TOPICS if t["id"] == OLD["topic"])
    before = {**topic, "fields_pool": [{k: v for k, v in f.items() if k != "values"} for f in topic["fields_pool"]]}
    old = {**CONTENT, "topics": [before if t is topic else t for t in TOPICS]}
    (d / "content.json").write_text(json.dumps({"topic": before, "recipes": CONTENT["recipes"], "profile": PROFILE}), encoding="utf-8")
    stamp_ready(d, old)
    r = compare_set(d, TOPICS)
    assert (r["state"], r["redo_from"]) == ("unaffected", None), r
    chain = check_chain(load_meta(d), read_set(d), content_for(d, CONTENT))
    assert all(x["state"] == "ok" for x in chain if x["stage"] in ("skeleton", "plan", "script", "paper")), chain


def test_the_paper_never_shows_the_values(tmp_path):
    files = run_draw(tmp_path / "s1-x-1", 3)
    assert fixed(files["skeleton.json"]) and "value" not in json.dumps(files["paper.json"])


@pytest.mark.parametrize("section", OTHER_SECTIONS)
def test_other_sections_are_not_filled(section):
    rules = for_section(CONTENT, section)
    for topic in rules["topics"][:3]:
        s = draw_from_topic(1, topic, rules["recipes"], rules["profile"])
        s["cast"], s["locale"] = cast_for_topic(s, topic, CONTENT["voices"])
        assert fill_values(s, topic, rules["profile"]) == s["slots"] and not fixed(s)
