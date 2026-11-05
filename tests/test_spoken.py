"""錄音前的文字處理：電話、金額的念法。"""
import importlib.util
from pathlib import Path

import pytest

_path = Path(__file__).resolve().parent.parent / "speech" / "kokoro" / "spoken.py"
_spec = importlib.util.spec_from_file_location("spoken", _path)
spoken = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(spoken)
prep = spoken.prep


@pytest.mark.parametrize("text, said", [
    ("It's 07700 900 386.", "It's oh double seven double oh, nine double oh, three eight six."),
    ("07700 900 570?", "oh double seven double oh, nine double oh, five seven oh?"),
    ("07700 900 555", "oh double seven double oh, nine double oh, triple five"),
    ("07700 900 122", "oh double seven double oh, nine double oh, one double two"),
    ("07700 900 100", "oh double seven double oh, nine double oh, one double oh"),
])
def test_phone_is_read_digit_by_digit(text, said):
    assert prep(text) == said


@pytest.mark.parametrize("text, said", [
    ("It costs £116.", "It costs 116 pounds."),
    ("It's £168... oh no, £186.", "It's 168 pounds... oh no, 186 pounds."),
    ("£115, including tax", "115 pounds, including tax"),
    ("Only £1 a day", "Only 1 pound a day"),
    ("£45.50 for two", "45 pounds 50 for two"),
    ("£1,250 in total", "1,250 pounds in total"),
    ("£1250 in total", "1250 pounds in total"),
    ("£45.00 each", "45 pounds each"),
    ("There's a £10 deposit", "There's a 10 pound deposit"),
    ("Just an £80 fee", "Just an 80 pound fee"),
])
def test_money_says_the_unit_after_the_number(text, said):
    assert prep(text) == said


@pytest.mark.parametrize("text, said", [
    ("16 nights", "16 nights"),
    ("Room 217, please.", "Room 217, please."),
    ("the 14th of March", "the 14th of March"),
    ("Member number 3417.", "Member number three four one seven."),
    ("It ends in four, one, six.", "It ends in four, one, six."),
])
def test_other_numbers_stay_the_same(text, said):
    assert prep(text) == said


def test_spelling_stays_the_same():
    assert prep("That's K-I-M.") == "That's kay... eye... em...,."
