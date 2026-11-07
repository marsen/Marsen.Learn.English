"""#260 數字相近陷阱只放在兩個數字都說得通的欄位。"""
import pytest

from src.content import load_content
from src.steps.draw import draw_from_topic
from src.errors import AssembleError
from src.steps.plan import assemble_plan, plan_problems

CONTENT = load_content()


def clock_fields(topic):
    found = []

    def walk(x):
        if isinstance(x, dict):
            if "o'clock" in str(x.get("template", "")):
                found.append(x["field_id"])
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)
    walk(topic["form"])
    return found


@pytest.mark.parametrize("topic", CONTENT["topics"], ids=lambda t: t["id"])
def test_fields_where_it_cannot_work_do_not_allow_the_trap(topic):
    clock = clock_fields(topic)
    for f in topic["fields_pool"]:
        if f["type"] == "phone" or f["field_id"] in clock:
            assert "similar_numbers" not in f["allowed_traps"], f["field_id"]
        if f["field_id"] in clock:
            assert f["max_value"] == 12


@pytest.mark.parametrize("topic", CONTENT["topics"], ids=lambda t: t["id"])
def test_every_topic_can_still_be_drawn(topic):
    for seed in range(60):
        s = draw_from_topic(seed, topic, CONTENT["recipes"], CONTENT["profile"])
        assert len(s["slots"]) == 10
        assert not [x for x in s["slots"] if x["trap"] == "similar_numbers" and x["type"] == "phone"]


def skeleton():
    return {"slots": [{"question_id": "q08", "type": "number", "trap": "none", "answer_policy": "number_word", "max_value": 12}]}


@pytest.mark.parametrize("answer, bad", [("16", True), ("sixteen", True), ("0", True), ("4", False), ("twelve", False)])
def test_clock_answer_must_fit(answer, bad):
    problems = plan_problems(skeleton(), {"values": [{"question_id": "q08", "answer": answer}]})
    assert bool(problems) is bad


def test_assemble_rejects_it_so_the_auto_rewrite_runs():
    s = {**skeleton(), "topic": "t", "variant": "v", "recipe": "T0", "seed": 1}
    s["slots"][0]["field_id"] = "appointment_time"
    with pytest.raises(AssembleError):
        assemble_plan(s, {"scenario": {}, "values": [{"question_id": "q08", "answer": "16"}]}, "x")
