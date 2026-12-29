"""#414：£2.5 million 和小數的錄音念法，以及錄音檢查抓得到漏念的 point。Kokoro 只經過 prep（數字自己會念），其他聲音再經過 say_numbers。"""
import importlib.util
import sys
from pathlib import Path

import pytest

_dir = Path(__file__).resolve().parent.parent / "speech" / "common"
_spec = importlib.util.spec_from_file_location("spoken_decimals", _dir / "spoken.py")
spoken = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(spoken)
prep, say_numbers = spoken.prep, spoken.say_numbers
sys.path.insert(0, str(_dir))
_spec = importlib.util.spec_from_file_location("check_decimals", _dir / "check.py")
check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check)


@pytest.mark.parametrize("text, kokoro, others", [
    ("It cost £2.5 million.", "It cost 2.5 million pounds.", "It cost two point five million pounds."),
    ("It cost £40 million.", "It cost 40 million pounds.", "It cost forty million pounds."),
    ("a £2.5 million project", "a 2.5 million pound project", "a two point five million pound project"),
    ("a £2.5-million project", "a 2.5 million pound project", "a two point five million pound project"),
    ("£1 million", "1 million pounds", "one million pounds"),
    ("£1,200 million", "1,200 million pounds", "one thousand two hundred million pounds"),
    ("£1.2 trillion", "1.2 trillion pounds", "one point two trillion pounds"),
    ("£1.5 million to £2.5 million", "1.5 million pounds to 2.5 million pounds", "one point five million pounds to two point five million pounds"),
    ("It is 3.7 metres long.", "It is 3.7 metres long.", "It is three point seven metres long."),
    ("2.5 million visitors", "2.5 million visitors", "two point five million visitors"),
])
def test_big_money_and_decimals_for_every_voice(text, kokoro, others):
    assert prep(text) == kokoro
    assert say_numbers(prep(text)) == others


@pytest.mark.parametrize("text, said", [
    ("2.05 per cent", "two point zero five per cent"),
    ("4.5% of it", "four point five per cent of it"),
    ("0.5", "zero point five"),
    ("12,000.5", "twelve thousand point five"),
    ("1450.5 metres", "one thousand four hundred and fifty point five metres"),
    ("a 2.5-metre wave", "a two point five-metre wave"),
    ("from 1.4 to 3.7 metres", "from one point four to three point seven metres"),
    ("between 1.4 and 3.7 metres", "between one point four and three point seven metres"),
    ("about 2.5", "about two point five"),
    ("1.5 to 2 metres", "one point five to two metres"),
    ("between 0.5 and 1 per cent", "between zero point five and one per cent"),
    ("1.5 to 2 million people", "one point five to two million people"),
    ("a score of 4.3 out of 5", "a score of four point three out of five"),
    ("1.8 people per home", "one point eight people per home"),
])
def test_decimals_are_said_with_point(text, said):
    assert say_numbers(prep(text)) == said


@pytest.mark.parametrize("text", ["a 4.3 drawn from it", "Version 2.5.1", "about 7.30", "at 9.40", "At 7.30 students arrive", "at 7.30.", "from 7.30 to 9 days later", "a 4.3 and 5 others"])
def test_without_evidence_nothing_becomes_a_decimal(text):
    assert spoken.say_decimals(text) == text


def test_whole_percentages_times_and_small_prices_are_unchanged():
    assert say_numbers("10% of them") == "ten% of them"
    assert say_numbers(prep("at 7:30")) == "at seven thirty"
    assert say_numbers(prep("£3.50 and £4.99")) == "three pounds fifty and four pounds ninety-nine"
    assert say_numbers(prep("a £10 deposit")) == "a ten pound deposit"


# ---- 錄音檢查 ----

@pytest.mark.parametrize("want, heard", [
    ("The project cost £2.5 million.", "The project cost £2.5 million."),
    ("The project cost £2.5 million.", "The project cost 2.5 million pounds."),
    ("It was a £2.5 million project.", "It was a 2.5 million pound project."),
    ("Waves of 3.7 metres are common.", "Waves of 3.7 meters are common."),
    ("Waves of 3.7 metres are common.", "Waves of three point seven metres are common."),
    ("It grew by 0.5 per cent.", "It grew by .5%."),
    ("It grew by 0.5 per cent.", "It grew by 0.5 percent."),
    ("The ratio is about 2.5", "The ratio is 2.5, about"),
])
def test_right_readings_pass(want, heard):
    assert check.score("say", want, heard, 0) == (0.0, "")


@pytest.mark.parametrize("want, heard, why", [
    ("The new project in the north of the country cost the city £2.5 million in the end.",
     "The new project in the north of the country cost the city two five million pounds in the end.", "小數沒念對"),
    ("In the winter months the waves along this coast can reach 3.7 metres on some days.",
     "In the winter months the waves along this coast can reach 37 metres on some days.", "小數沒念對"),
    ("In the end the whole market was worth 1.2 trillion pounds to the people who ran it.",
     "In the end the whole market was worth 1.2 pounds to the people who ran it.", "大數字沒念對"),
])
def test_a_wrong_number_fails_even_in_a_long_sentence(want, heard, why):
    score, reason = check.score("say", want, heard, 0)
    assert score >= 1.0 and why in reason and not check.recheckable(reason)


def test_point_as_an_ordinary_word_is_not_a_decimal():
    assert check.decimals_ok("At this point five of them left.", "At this stage five of them left.")
