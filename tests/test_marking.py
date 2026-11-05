"""#252 的寫法清單：考生把正確答案寫成合理的形式就算對。"""
import pytest

from src.core.answer import matches_answer, number_word_to_digits
from src.errors import AssembleError
from src.steps.plan import assemble_plan, plan_problems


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
    from pathlib import Path
    prompt = (Path(__file__).resolve().parents[1] / "src/steps/ai_review/prompt.md").read_text(encoding="utf-8")
    assert "exact words they hear" in prompt
