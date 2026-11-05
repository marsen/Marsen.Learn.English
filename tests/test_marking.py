"""#252 的寫法清單：考生把正確答案寫成合理的形式就算對。"""
import json
from pathlib import Path

import pytest

from src.content import load_content
from src.core.answer import bare_last_word_turns, matches_answer, number_word_to_digits
from src.errors import AssembleError
from src.steps.plan import assemble_plan, plan_problems
from src.steps.validate import validate

HERE = Path(__file__).resolve().parent


def entry(answer, *accepted):
    return {"answer": answer, "accepted": list(accepted)}


@pytest.mark.parametrize("given, answer", [
    ("£37", "37"), ("£ 37", "37"), ("37 pounds", "37"), ("1 pound", "1"), ("£37.", "37"),
    ("thirty-seven", "37"), ("thirty seven", "37"), ("Thirty-Seven", "37"), ("thirty-seven pounds", "37"), ("£116", "116"),
    ("one hundred and sixteen", "116"), ("a hundred and sixteen", "116"), ("one hundred sixteen", "116"),
    ("nine hundred and ninety-nine", "999"), ("two hundred", "200"),
    ("07700 900386", "07700 900 386"), ("07700-900-386", "07700 900 386"), ("37", "37"),
])
def test_digits_only_right(given, answer):
    assert matches_answer("digits_only", given, entry(answer))


@pytest.mark.parametrize("given, answer", [
    ("oh seven seven", "077"), ("thirty seven people", "37"), ("37 dollars", "37"), ("thirty-eight", "37"), ("£38", "37"),
    ("abc", "37"), ("one thousand", "1000"), ("zero seven seven zero zero nine zero zero three eight six", "07700 900 386"),
])
def test_digits_only_wrong(given, answer):
    assert not matches_answer("digits_only", given, entry(answer))


@pytest.mark.parametrize("given, expected", [
    ("twenty-five", "25"), ("twenty five", "25"), ("one hundred and five", "105"), ("ninety", "90"), ("a hundred", "100"),
    ("twenty", "20"), ("zero", "0"), ("hundred", None), ("a", None), ("ten hundred", None), ("thirty twelve", None), ("thirty hundred", None), ("5 people", None),
])
def test_number_words(given, expected):
    assert number_word_to_digits(given) == expected


@pytest.mark.parametrize("given", ["28/5", "5/28", "28/05", "05/28", "28th of May", "May 28th"])
def test_slash_dates_right(given):
    assert matches_answer("date_equivalence", given, entry("28 May"))


@pytest.mark.parametrize("given", ["the 28th of May", "28.5", "28/6", "32/5", "28/13", "28/5/2026", "28/", "/5"])
def test_dates_wrong(given):
    assert not matches_answer("date_equivalence", given, entry("28 May"))


def test_old_sets_with_small_day_accept_both_orders():
    assert matches_answer("date_equivalence", "2/11", entry("2 November"))
    assert matches_answer("date_equivalence", "11/2", entry("2 November"))
    assert not matches_answer("date_equivalence", "3/11", entry("2 November"))


SKELETON = {"topic": "t", "variant": "v", "recipe": "r", "seed": 1,
            "slots": [{"question_id": "q01", "field_id": "f", "type": "date", "trap": "none", "answer_policy": "date_equivalence"}]}


def values(answer):
    return {"values": [{"question_id": "q01", "answer": answer}]}


@pytest.mark.parametrize("answer", ["5 June", "12 May", "June 5th"])
def test_plan_rejects_date_with_two_readings(answer):
    assert "13 or later" in plan_problems(SKELETON, values(answer))[0]
    with pytest.raises(AssembleError):
        assemble_plan(SKELETON, values(answer), "x")


@pytest.mark.parametrize("answer", ["13 May", "28 September"])
def test_plan_accepts_date_with_one_reading(answer):
    assert plan_problems(SKELETON, values(answer)) == []
    assert assemble_plan(SKELETON, values(answer), "x")["answers"][0]["answer"] == answer


def test_ai_review_judges_by_words_heard():
    prompt = (HERE.parent / "src/steps/ai_review/prompt.md").read_text(encoding="utf-8")
    assert "exact words they hear" in prompt


TURNS = [{"id": "t1", "text": "It's not just any old anniversary."}, {"id": "t2", "text": "It's our ruby anniversary."}]
RUBY = {"type": "word", "answer": "ruby anniversary", "accepted": []}


def test_last_word_said_alone_is_found():
    assert bare_last_word_turns(RUBY, TURNS) == ["t1"]


@pytest.mark.parametrize("answer, turns", [
    (RUBY, TURNS[1:]),                                                                      # 只有整組講
    ({**RUBY, "answer": "anniversary"}, TURNS),                                             # 一個字
    ({**RUBY, "type": "place"}, TURNS),                                                     # 不是文字題
    ({**RUBY, "accepted": ["any old anniversary"]}, TURNS),                                 # 算在可接受答案裡
    ({**RUBY, "wrong_value": "old anniversary"}, TURNS),                                    # 故意講的錯誤答案
    ({"type": "word", "answer": "sugar free", "accepted": []}, [{"id": "t1", "text": "It's fat-free."}]),  # 別的字的一部分
])
def test_last_word_not_reported(answer, turns):
    assert bare_last_word_turns(answer, turns) == []


def test_v17_blocks_last_word_said_alone():
    content = load_content(HERE / "golden")
    s = {n: json.loads((HERE / "fixtures/good-0001" / f"{n}.json").read_text(encoding="utf-8")) for n in ["skeleton", "plan", "script", "paper"]}
    topic = next(t for t in content["topics"] if t["id"] == s["skeleton"]["topic"])
    a = next(a for a in s["plan"]["answers"] if a["answer"] == "civil engineering")
    s["script"]["turns"][-1]["text"] += " Engineering is a great subject."
    last = s["script"]["turns"][-1]["id"]
    found = [i for i in validate(s["skeleton"], s["plan"], s["script"], s["paper"], topic, content["recipes"], content["profile"])["issues"] if i["rule"] == "V17"]
    assert [(i["level"], i["question_id"]) for i in found] == [("block", a["question_id"])]
    assert last in found[0]["message"]
