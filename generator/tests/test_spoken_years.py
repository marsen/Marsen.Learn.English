"""#313：年份照英語習慣念（1970s → nineteen seventies），號碼、電話、金額不受影響。"""
import importlib.util
from pathlib import Path

import pytest

_path = Path(__file__).resolve().parent.parent / "speech" / "common" / "spoken.py"
_spec = importlib.util.spec_from_file_location("spoken_years", _path)
spoken = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(spoken)
prep = spoken.prep


@pytest.mark.parametrize("n, said", [
    (1970, "nineteen seventy"),
    (1905, "nineteen oh five"),
    (1900, "nineteen hundred"),
    (1066, "ten sixty-six"),
    (1000, "one thousand"),
    (2000, "two thousand"),
    (2005, "two thousand and five"),
    (2010, "twenty ten"),
    (2024, "twenty twenty-four"),
])
def test_year_words(n, said):
    assert spoken.year_words(n) == said


@pytest.mark.parametrize("n, said", [
    (1970, "nineteen seventies"),
    (1800, "eighteen hundreds"),
    (1900, "nineteen hundreds"),
    (2000, "two thousands"),
    (2010, "twenty tens"),
])
def test_decade_words(n, said):
    assert spoken.year_words(n, decade=True) == said


@pytest.mark.parametrize("text, said", [
    # 盤點的兩句（s2-volunteer-0003 t2、s3-study-0001 t22）
    ("Until the early 1970s, local children aged 5 to 11", "Until the early nineteen seventies, local children aged 5 to 11"),
    ("the studies we rely on are from the 1990s, before laptops", "the studies we rely on are from the nineteen nineties, before laptops"),
    ("It was popular in the 1990's.", "It was popular in the nineteen nineties."),
    ("houses from the 1800s", "houses from the eighteen hundreds"),
    # 前面有時間提示字
    ("It opened in 1970.", "It opened in nineteen seventy."),
    ("In 2005, the hall closed.", "In two thousand and five, the hall closed."),
    ("since 2010", "since twenty ten"),
    ("until 1905", "until nineteen oh five"),
    ("in the year 2000", "in the year two thousand"),
    ("built c. 1066", "built c. ten sixty-six"),
    # 月份、季節
    ("It reopened in May 2010.", "It reopened in May twenty ten."),
    ("on 3 May 2010", "on 3 May twenty ten"),
    ("on May 3rd, 2010", "on May 3rd, twenty ten"),
    ("the summer of 1969", "the summer of nineteen sixty-nine"),
    ("autumn 2004", "autumn two thousand and four"),
    # 範圍
    ("from 1914 to 1918", "from nineteen fourteen to nineteen eighteen"),
    ("between 1914 and 1918", "between nineteen fourteen and nineteen eighteen"),
    ("the war (1914–1918)", "the war (nineteen fourteen to nineteen eighteen)"),
    ("the war (1914-18)", "the war (nineteen fourteen to nineteen eighteen)"),
    ("the war of 1914–18", "the war of nineteen fourteen to nineteen eighteen"),
    ("data from 1990-1995", "data from nineteen ninety to nineteen ninety-five"),
    ("in 1914 to 1918", "in nineteen fourteen to nineteen eighteen"),
    ("during 1939 and 1945", "during nineteen thirty-nine and nineteen forty-five"),
    ("the 1970s and 1980s", "the nineteen seventies and nineteen eighties"),
    ("since 2005, the hall has grown", "since two thousand and five, the hall has grown"),
])
def test_years_are_said_as_years(text, said):
    assert prep(text) == said


@pytest.mark.parametrize("text, said", [
    ("It's 5218.", "It's five two one eight."),
    ("Was that 1205?", "Was that one two zero five?"),
    ("Room 1205, please.", "Room one two zero five, please."),
    ("My number is 1205.", "My number is one two zero five."),
    ("Member number 3417.", "Member number three four one seven."),
    ("a total of 1500", "a total of one thousand five hundred"),     # #315 起照數量念（不是年份）
    ("2010 was a hard year", "two zero one zero was a hard year"),
    ("the 1975s", "the one nine seven fives"),
    ("It costs £1970.", "It costs 1970 pounds."),
    ("about 1,970 visitors", "about one thousand nine hundred and seventy visitors"),     # #315：千分位照數量念
    ("1970.5 metres", "1970.5 metres"),
    ("in 12000 years", "in twelve thousand years"),     # #315：後面接單位照數量念
    ("in 19700", "in one nine seven zero zero"),
    ("It's 07700 900 386.", "It's oh double seven double oh, nine double oh, three eight six."),
    ("Code 1234-5678.", "Code one two three four-five six seven eight."),
    ("from 2 to 1205", "from 2 to one two zero five"),
    ("Rooms 1205, 1206 or 1207.", "Rooms one two zero five, one two zero six or one two zero seven."),     # 第一個不是年份，後面也不接
    # 沒有提示字時，連字號單獨不算範圍（只認 en dash 或括號）：編號常用連字號
    ("Reference 1990-1995.", "Reference one nine nine zero-one nine nine five."),
    ("Order 2010-15, please.", "Order two zero one zero-15, please."),
    ("the war of 1914-18", "the war of one nine one four-18"),
    ("It's 1205 to 1350.", "It's one two zero five to one three five zero."),     # 差超過 100，不算範圍
    # 2026-12-01 Marsen 選 B：沒有提示字的「X to／and Y」不算範圍，逗號、or 後面的數不接
    ("Rooms 1205 to 1210 are upstairs.", "Rooms one two zero five to one two one zero are upstairs."),
    ("The numbers are 1205 and 1207.", "The numbers are one two zero five and one two zero seven."),
    ("Tickets 1001 to 1050 are sold.", "Tickets one zero zero one to one zero five zero are sold."),
    ("the war 1914 to 1918 ended", "the war one nine one four to one nine one eight ended"),
    ("In 2005, 1847 members joined.", "In two thousand and five, one thousand eight hundred and forty-seven members joined."),     # #315：1847 照數量念，不是年份
    ("In 2019, 1205 was booked.", "In twenty nineteen, one two zero five was booked."),
    ("In 1066, 1205 soldiers", "In ten sixty-six, one two zero five soldiers"),
    ("the 1970s, 1205 visitors", "the nineteen seventies, one thousand two hundred and five visitors"),     # #315
    ("in 1914 or 1205", "in nineteen fourteen or one two zero five"),
    ("In 1914, 1915 and 1916 it flooded.", "In nineteen fourteen, one nine one five and one nine one six it flooded."),
    # 電話、證件號碼、金額（#250、#310）
    ("Call 1800 555 123.", "Call one eight zero zero 555 123."),
    ("Passport number 2019 4410.", "Passport number two zero one nine four four one zero."),
    ("Your ID is 1984 2005.", "Your ID is one nine eight four two zero zero five."),
    ("It's $2005.", "It's $2005."),
    ("It costs £1205.50.", "It costs 1205 pounds 50."),
])
def test_other_numbers_are_not_years(text, said):
    assert prep(text) == said


def test_read_as_comes_before_years():
    """號碼被誤判成年份時，稿子寫 read_as 可以蓋過去（#310 的念法最先套）。"""
    assert prep("It's in 1205.") == "It's in twelve oh five."
    assert prep("It's in 1205.", {"1205": "12-05"}) == "It's in twelve, oh five."
