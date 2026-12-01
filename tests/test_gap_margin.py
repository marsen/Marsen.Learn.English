"""#321：寫稿指示要求的答案間距比 V11 檢查的多留 10 個字；V11 照樣檢查考試設定的 min_gap_words。"""
import copy
import json
from pathlib import Path

import pytest

from src.content import load_content
from src.steps.script import GAP_MARGIN, build_script_prompt

from .test_choice import a_set, check
from .test_section4 import _drawn

HERE = Path(__file__).resolve().parent


def test_section1_script_prompt_asks_for_the_gap_plus_the_margin():
    content = load_content(HERE / "golden")
    d = HERE / "fixtures" / "good-0001"
    plan = json.loads((d / "plan.json").read_text(encoding="utf-8"))
    topic = next(t for t in content["topics"] if t["id"] == plan["topic"])
    gap = content["profile"]["min_gap_words"]["value"]
    text = build_script_prompt(topic, plan, content["profile"])
    assert f"at least {gap + GAP_MARGIN} words between the end of one answer's quote" in text
    assert f"at least {gap} words" not in text


@pytest.mark.parametrize("section", [2, 3])
def test_choice_script_prompt_asks_for_the_gap_plus_the_margin(section):
    sk, plan, script, paper, topic, s = a_set(section)
    gap = s["profile"]["min_gap_words"]["value"]
    assert f"at least {gap + GAP_MARGIN} words between the end of one answer's quote" in build_script_prompt(topic, plan, s["profile"])


def test_section4_script_prompt_asks_for_the_gap_plus_the_margin():
    topic, sk, profile = _drawn()
    plan = {"variant": sk["variant"], "cast": sk["cast"], "scenario": {"setting": "A lecture hall."},
            "answers": [{**s, "answer": f"word{i}", "accepted": []} for i, s in enumerate(sk["slots"])]}
    gap = profile["min_gap_words"]["value"]
    assert f"at least {gap + GAP_MARGIN} words between the end of one answer's quote" in build_script_prompt(topic, plan, profile)


def with_gap(section, filler_words):
    """a_set 的每一輪是「線索句. Then and and …」：答案之間隔 1＋filler_words 個字。"""
    sk, plan, script, paper, topic, s = a_set(section)
    script = copy.deepcopy(script)
    for t in script["turns"]:
        t["text"] = t["text"].replace(" ".join(["and"] * 45), " ".join(["and"] * filler_words))
    return check(sk, plan, script, paper, topic, s)


def gap_blocks(result):
    return [i for i in result["issues"] if i["rule"] == "V11" and i["level"] == "block" and "只隔" in i["message"]]


def test_v11_still_checks_the_exam_setting_not_the_prompt_target():
    assert gap_blocks(with_gap(2, 29)) == []                     # 隔 30 個字：沒達到指示的 35，但 V11 只要 25，照樣過
    blocked = gap_blocks(with_gap(2, 20))                        # 隔 21 個字：V11 擋
    assert blocked and all("至少要 25" in i["message"] for i in blocked)
