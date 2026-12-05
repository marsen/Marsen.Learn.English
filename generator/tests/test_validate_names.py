"""V8：姓名、地名題不管抽到什麼陷阱，逐字稿都要逐字母拼出答案。"""
import copy
import json
from pathlib import Path

import pytest

from src.content import load_content
from src.steps.validate import validate

HERE = Path(__file__).resolve().parent
FIXTURE = HERE / "fixtures" / "good-0001"
SPELLED = " That's H-A-R-G-R-E-A-V-E-S."


@pytest.fixture
def case():
    content = load_content(HERE / "golden")
    s = {n: json.loads((FIXTURE / f"{n}.json").read_text(encoding="utf-8")) for n in ["skeleton", "plan", "script", "paper"]}
    for x in [*s["skeleton"]["slots"], *s["plan"]["answers"]]:
        if x["question_id"] == "q01":
            x["trap"] = "none"                                    # 名字題沒抽到拼字陷阱
    topic = next(t for t in content["topics"] if t["id"] == s["skeleton"]["topic"])
    return s, topic, content


def v8_on_q01(s, topic, content):
    r = validate(s["skeleton"], s["plan"], s["script"], s["paper"], topic, content["recipes"], content["profile"])
    return [i for i in r["issues"] if i["rule"] == "V8" and i.get("question_id") == "q01"]


def test_name_without_spelling_trap_must_still_be_spelled(case):
    s, topic, content = case
    s = copy.deepcopy(s)
    for t in s["script"]["turns"]:
        t["text"] = t["text"].replace(SPELLED, "")
    for e in s["script"]["evidence"]:
        e["quote"] = e["quote"].replace(SPELLED, "")
    issues = v8_on_q01(s, topic, content)
    assert issues and issues[0]["level"] == "block"


def test_name_without_spelling_trap_passes_when_spelled(case):
    s, topic, content = case
    assert v8_on_q01(s, topic, content) == []


def test_second_name_chance_raises_the_name_limit_by_one(case):
    s, topic, content = case                                      # fixture 有 2 題名字題（q01、q04）
    profile = {**content["profile"], "max_name_questions": {"value": 1}}

    def v15(p):
        r = validate(s["skeleton"], s["plan"], s["script"], s["paper"], topic, content["recipes"], p)
        return [i for i in r["issues"] if i["rule"] == "V15"]

    assert v15(profile)
    assert v15({**profile, "second_name_chance": {"value": 0.2}}) == []
