"""#310：稿子寫明的號碼念法（read_as）— V26 檢查、寫稿說明、AI 審稿看得到念法。"""
import copy
import json
from pathlib import Path

import pytest

from src.content import load_content
from src.core.read_as import READ_AS_NOTE, read_as_problems, spoken_hint
from src.steps.script import build_script_prompt
from src.steps.validate import validate

HERE = Path(__file__).resolve().parent

# s1-car-0003（#284 驗收那套，qg-accept）第 4 題的原稿
CAR = [
    {"id": "t11", "speaker": "A", "text": "And I'll need to see your driving licence. Have you got it with you?"},
    {"id": "t12", "speaker": "B", "text": "Right here. Let's see... the number on it is 8417263."},
    {"id": "t13", "speaker": "A", "text": "So that's 8470263?"},
    {"id": "t14", "speaker": "B", "text": "No, it's 8417263. Seventeen, not seventy, in the middle there. The print's pretty small, I know."},
    {"id": "t15", "speaker": "A", "text": "Got it, thanks. Are you here on holiday?"},
]
FIXED = {"t12": {"8417263": "84-17-263"}, "t13": {"8470263": "84-70-263"}, "t14": {"8417263": "84-17-263"}}


def with_read_as(turns, read_as):
    out = copy.deepcopy(turns)
    for t in out:
        if t["id"] in read_as:
            t["read_as"] = read_as[t["id"]]
    return out


def test_number_trap_without_read_as_is_blocked():
    assert [tid for tid, _ in read_as_problems(CAR)] == ["t12", "t13", "t14"]
    assert "講到 17" in read_as_problems(CAR)[0][1] and "講到 70" in read_as_problems(CAR)[1][1]


def test_number_trap_with_read_as_passes():
    assert read_as_problems(with_read_as(CAR, FIXED)) == []


def test_read_as_must_keep_the_heard_group():
    msgs = read_as_problems(with_read_as(CAR, {**FIXED, "t12": {"8417263": "8-41-72-63"}}))
    assert [tid for tid, _ in msgs] == ["t12"]


@pytest.mark.parametrize("read_as, why", [
    ({"8417263": "84-71-263"}, "接起來等於"),
    ({"8417263": "8417-263"}, "接起來等於"),
    ({"8417263": "eighty-four, seventeen"}, "接起來等於"),
    ({"1234567": "12-34-567"}, "沒有以 4 位以上的獨立號碼出現"),
])
def test_bad_read_as_is_blocked(read_as, why):
    msgs = read_as_problems(with_read_as(CAR, {**FIXED, "t12": read_as}))
    assert any(tid == "t12" and why in m for tid, m in msgs)


@pytest.mark.parametrize("turns", [
    # 一位一位念也成立的長號碼陷阱（library-0003：21509／21590）
    [{"id": "t1", "text": "It's 21509."}, {"id": "t2", "text": "Was that 21590?"}, {"id": "t3", "text": "No, it's 21509, so two-one-five-oh-nine."}],
    # 有長號碼、沒講兩位數（car-0001）
    [{"id": "t1", "text": "Okay, it's 58214637."}, {"id": "t2", "text": "Thanks."}],
    # 電話、金額不算
    [{"id": "t1", "text": "It's 07700 900 418, and that's 18 not 80."}, {"id": "t2", "text": "That's £1618 for 16 nights."}],
])
def test_no_block_when_the_reading_does_not_matter(turns):
    assert read_as_problems(turns) == []


def test_compound_tens_count_as_a_group():
    turns = [{"id": "t1", "text": "It's 3417."}, {"id": "t2", "text": "No, it's 3417. Thirty-four, seventeen."}]
    assert [tid for tid, _ in read_as_problems(turns)] == ["t1", "t2"]       # 兩輪都缺 34、17 兩組
    assert read_as_problems(with_read_as(turns, {"t1": {"3417": "34-17"}, "t2": {"3417": "34-17"}})) == []


def test_spoken_hint_for_ai_review():
    assert spoken_hint({"text": "x", "read_as": {"8417263": "84-17-263"}}) == " [spoken as: 8417263 = eighty-four, seventeen, two six three]"
    assert spoken_hint({"text": "x"}) == ""


@pytest.fixture
def good():
    content = load_content(HERE / "golden")
    d = HERE / "fixtures" / "good-0001"
    s = {n: json.loads((d / f"{n}.json").read_text(encoding="utf-8")) for n in ["skeleton", "plan", "script", "paper"]}
    topic = next(t for t in content["topics"] if t["id"] == s["skeleton"]["topic"])
    return s, topic, content


def v26(s, topic, content):
    r = validate(s["skeleton"], s["plan"], s["script"], s["paper"], topic, content["recipes"], content["profile"])
    return [i for i in r["issues"] if i["rule"] == "V26"]


def test_validate_reports_v26_as_block(good):
    s, topic, content = good
    s = copy.deepcopy(s)
    for t in s["script"]["turns"]:
        t.pop("read_as", None)
    issues = v26(s, topic, content)
    assert issues and all(i["level"] == "block" for i in issues)


def test_fixture_with_read_as_passes_v26(good):
    assert v26(*good) == []


def test_script_prompt_explains_read_as_only_for_long_number_answers(good):
    s, topic, content = good
    assert READ_AS_NOTE in build_script_prompt(topic, s["plan"], content["profile"])
    plan = copy.deepcopy(s["plan"])
    for a in plan["answers"]:
        if a["answer"] == "3417":
            a["answer"] = "34"
    assert READ_AS_NOTE not in build_script_prompt(topic, plan, content["profile"])


def big_number_talk(s, section):
    """review 的例子：講稿裡的長號碼旁邊剛好講到 twenty years（12000 含 20），跟念法無關。
    #315 起 12000 visitors 照數量念、不觸發 V26，改用看不出是數量的寫法。"""
    s = copy.deepcopy(s)
    s["skeleton"]["ielts_section"] = section
    t = s["script"]["turns"][-1]
    t["text"] += " Our site code is 12000, and we've been open for twenty years."
    return s


def test_v26_only_warns_outside_section_1(good):
    s, topic, content = good
    issues = v26(big_number_talk(s, 2), topic, content)
    assert issues and all(i["level"] == "warn" and i.get("message_en") for i in issues)


def test_v26_still_blocks_in_section_1(good):
    s, topic, content = good
    issues = v26(big_number_talk(s, 1), topic, content)
    assert issues and all(i["level"] == "block" for i in issues)


def test_quantities_do_not_need_read_as():
    """#315：看得出是數量的照數量念（twelve thousand），旁邊講 twenty 也不用寫 read_as。"""
    turns = [{"id": "t1", "text": "Last year we had 12000 visitors."}, {"id": "t2", "text": "And we've been open for twenty years."}]
    assert read_as_problems(turns) == []
    turns = [{"id": "t1", "text": "Our site code is 12000."}, {"id": "t2", "text": "And we've been open for twenty years."}]
    assert read_as_problems(turns)


def test_years_do_not_need_read_as():
    """#313：年份照年份念，不會一位一位念，旁邊講 seventy 也不用寫 read_as。"""
    turns = [{"id": "t1", "text": "The hall opened in 1970."}, {"id": "t2", "text": "That's over seventy years ago... well, nearly."}]
    assert read_as_problems(turns) == []
    turns = [{"id": "t1", "text": "Until the early 1970s it was a school."}, {"id": "t2", "text": "Seventy children studied here."}]
    assert read_as_problems(turns) == []


def test_read_as_can_still_be_written_on_a_year():
    """號碼被誤判成年份時，寫 read_as 蓋過去不能被格式檢查擋。"""
    turns = [{"id": "t1", "text": "It's in 1205.", "read_as": {"1205": "12-05"}}]
    assert read_as_problems(turns) == []
