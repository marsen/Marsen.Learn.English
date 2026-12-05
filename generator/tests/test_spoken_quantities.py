"""#315：大數字照數量念（1,450 → one thousand four hundred and fifty、12000 visitors → twelve thousand visitors），
號碼、電話、年份、金額不受影響；錄音檢查抓得到大數字念錯。"""
import importlib.util
import sys
from pathlib import Path

import pytest

_dir = Path(__file__).resolve().parent.parent / "speech" / "common"
_spec = importlib.util.spec_from_file_location("spoken_quantities", _dir / "spoken.py")
spoken = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(spoken)
prep = spoken.prep
sys.path.insert(0, str(_dir))
_spec = importlib.util.spec_from_file_location("check_quantities", _dir / "check.py")
check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check)


@pytest.mark.parametrize("n, said", [
    (1450, "one thousand four hundred and fifty"),
    (2000, "two thousand"),
    (12000, "twelve thousand"),
    (12050, "twelve thousand and fifty"),
    (450000, "four hundred and fifty thousand"),
    (1000050, "one million and fifty"),
    (3400000, "three million four hundred thousand"),
    (2500000000, "two billion five hundred million"),
])
def test_number_words_for_big_numbers(n, said):
    assert spoken.number_words(n) == said


@pytest.mark.parametrize("text, said", [
    # 盤點的句子（qg-284 s4-roman-0002 t10、qg-314 s4-roman-0001 t9／t12、s4-memory-0001 t7）
    ("huge kilns at around 1,450 degrees Celsius, and", "huge kilns at around one thousand four hundred and fifty degrees Celsius, and"),
    ("and, nearly 2,000 years on, remains", "and, nearly two thousand years on, remains"),
    ("These buildings have lasted 2,000 years", "These buildings have lasted two thousand years"),
    ("A team followed around 2,000 adults over 65", "A team followed around two thousand adults over 65"),
    # ① 千分位
    ("The total was 1,450.", "The total was one thousand four hundred and fifty."),
    ("a population of 3,400,000", "a population of three million four hundred thousand"),
    ("1,000,050 people", "one million and fifty people"),
    # ② 後面接單位、可數名詞
    ("Last year we had 12000 visitors.", "Last year we had twelve thousand visitors."),
    ("It is 1450 degrees inside.", "It is one thousand four hundred and fifty degrees inside."),
    ("It covers 4500 hectares.", "It covers four thousand five hundred hectares."),
    ("a 2000-word essay", "a two thousand-word essay"),
    ("1990 people signed it.", "one thousand nine hundred and ninety people signed it."),
    # ③ 前面有數量的提示字
    ("about 12000", "about twelve thousand"),
    ("It has grown to over 25000.", "It has grown to over twenty-five thousand."),
    ("a total of 12000", "a total of twelve thousand"),
    ("Sales reached 150000 last year.", "Sales reached one hundred and fifty thousand last year."),
    ("about 5000", "about five thousand"),
    # ④ 範圍：後面的數有單位
    ("12000 to 15000 visitors", "twelve thousand to fifteen thousand visitors"),
    ("between 12000 and 15000 people", "between twelve thousand and fifteen thousand people"),
    ("3000-4000 species", "three thousand to four thousand species"),
    ("2,000-3,000 people", "two thousand to three thousand people"),
    ("2,000 – 3,000 people", "two thousand to three thousand people"),
    ("a 2000-word essay", "a two thousand-word essay"),      # 接單位的連字號不換
])
def test_quantities_are_said_as_numbers(text, said):
    assert prep(text) == said


@pytest.mark.parametrize("text, said", [
    # 房號、證件號碼、會員號碼、報案號碼（現有題組的寫法）
    ("It's 5218.", "It's five two one eight."),
    ("Was that 12000?", "Was that one two zero zero zero?"),
    ("Room 1205, please.", "Room one two zero five, please."),
    ("My number is 38165.", "My number is three eight one six five."),
    ("the number on it is 8417263.", "the number on it is eight four one seven two six three."),
    ("Okay, it's 58214637.", "Okay, it's five eight two one four six three seven."),
    ("Your report is number 46182.", "Your report is number four six one eight two."),
    ("What about 1205?", "What about one two zero five?"),
    ("How about 1205 instead?", "How about one two zero five instead?"),
    ("Rooms 1205 to 1210 are upstairs.", "Rooms one two zero five to one two one zero are upstairs."),
    ("Tickets 1001 to 1050 are sold.", "Tickets one zero zero one to one zero five zero are sold."),
    ("pages 1205-1210", "pages one two zero five-one two one zero"),
    ("Code 1234-5678.", "Code one two three four-five six seven eight."),
    ("about 0123 people", "about zero one two three people"),           # 開頭是 0：編號
    ("about 12345678 people", "about one two three four five six seven eight people"),     # 8 位以上：號碼
    ("Flight BA1205 leaves at noon.", "Flight BAone two zero five leaves at noon."),     # 跟改前一樣
    # 郵遞區號
    ("The zip code is 90210.", "The zip code is nine zero two one zero."),
    ("postcode 2000", "postcode two zero zero zero"),
    # 電話（#250）
    ("It's 07700 900 386.", "It's oh double seven double oh, nine double oh, three eight six."),
    ("Call 1800 555 123.", "Call one eight zero zero 555 123."),
    ("Passport number 2019 4410.", "Passport number two zero one nine four four one zero."),
    # 時間
    ("It starts at 14:30.", "It starts at 14:30."),
    ("at 1430 hours", "at one four three zero hours"),
    # 年份（#313 的念法不變）
    ("Until the early 1970s, local children", "Until the early nineteen seventies, local children"),
    ("In 2009, for instance", "In two thousand and nine, for instance"),
    ("in 1990 people moved", "in nineteen ninety people moved"),
    ("around 1500 people", "around fifteen hundred people"),
    ("from 1914 to 1918", "from nineteen fourteen to nineteen eighteen"),
    ("2010 was a hard year", "two zero one zero was a hard year"),
    # 金額（#250、#310 不變；Kokoro 收到的文字）
    ("£1,250 in total", "1,250 pounds in total"),
    ("£12000 a year", "12000 pounds a year"),
    ("It's $1,450.", "It's $1,450."),
    ("It costs £1205.50.", "It costs 1205 pounds 50."),
    # 小數、短數字
    ("1,450.5 metres", "1,450.5 metres"),
    # 後面黏字母的（review-20261201-01 建議）：維持原樣
    ("It weighs 1,450kg.", "It weighs 1,450kg."),
    ("the 1,001st visitor", "the 1,001st visitor"),
    ("1,000s of tickets", "1,000s of tickets"),
    ("over 65 years", "over 65 years"),
    ("16 nights", "16 nights"),
])
def test_numbers_that_are_not_quantities_stay_the_same(text, said):
    assert prep(text) == said


def test_read_as_comes_before_quantities():
    assert prep("about 1205 people", {"1205": "12-05"}) == "about twelve, oh five people"


@pytest.mark.parametrize("text, said", [
    ("huge kilns at around 1,450 degrees", "huge kilns at around one thousand four hundred and fifty degrees"),
    ("£1,250 in total", "one thousand two hundred and fifty pounds in total"),     # 改前 one,two hundred and fifty
    ("£12000 a year", "twelve thousand pounds a year"),
    ("Last year we had 12000 visitors.", "Last year we had twelve thousand visitors."),
    ("It's 5218.", "It's five two one eight."),
])
def test_non_kokoro_voices_get_words(text, said):
    """非 Kokoro 的聲音收到 say_numbers(prep(…))：不再出現 one,four hundred and fifty。"""
    assert spoken.say_numbers(prep(text)) == said


def test_loose_treats_any_big_number_as_a_quantity():
    assert spoken.say_quantities("The total was 1450.", loose=True) == "The total was one thousand four hundred and fifty."
    assert spoken.say_quantities("It's 07700 900 386.", loose=True) == "It's 07700 900 386."


# 錄音檢查（AC-3）

KILN = "Manufacturing modern cement means running huge kilns at around 1,450 degrees Celsius, and keeping them that hot involves burning vast quantities of fuel."


@pytest.mark.parametrize("want, heard", [
    (KILN, "Manufacturing modern cement means running huge kilns at around 1,450 degrees Celsius. And keeping them that hot involves burning vast quantities of fuel."),
    (KILN, KILN.replace("1,450", "1450")),
    (KILN, KILN.replace("1,450", "one thousand four hundred and fifty")),
    ("The total was 1,450.", "The total was 1450."),            # Whisper 沒寫逗號、也沒有單位：loose 對得上
    ("It peaked at around 1,450.", "It peaked at around 1450."),      # around 是年份提示字：聽到的字另用「數量先換」算一次
    ("2,000-3,000 people", "2,000 to 3,000 people"),
    ("3000-4000 species", "three thousand to four thousand species"),
    # 年份規則先換掉的（#313：around 1500 people 念 fifteen hundred people），Whisper 寫成千分位
    ("around 1500 people", "around 1,500 people"),
    ("around 1500 people", "around fifteen hundred people"),
    ("It ran at around 1450 degrees.", "It ran at around 1,450 degrees."),
    ("from 1500 to 1600 people", "from 1,500 to 1,600 people"),        # review-20261201-02：範圍的第二個數也去逗號
    ("between 1200 and 1500 people", "between 1,200 and 1,500 people"),
    ("Last year we had 12000 visitors.", "Last year we had 12,000 visitors."),
    ("Last year we had 12000 visitors.", "Last year we had twelve thousand visitors."),
    ("A population of 3,400,000.", "A population of 3,400,000."),
    ("In 2005, the hall closed.", "In 2005, the hall closed."),
    ("Rooms 1205 to 1210 are upstairs.", "Rooms 1-2-0-5 to 1-2-1-0 are upstairs."),
    ("It's 5218.", "It's 5218."),
])
def test_quantities_said_right_pass(want, heard):
    s, why = check.score("say", want, heard, 0)
    assert s <= check.RETRY_AT, why


@pytest.mark.parametrize("heard", [
    KILN.replace("1,450", "1, 450"),
    KILN.replace("1,450", "one, four hundred and fifty"),
    KILN.replace("1,450", "1-4-5-0"),
    KILN.replace("1,450", "one four five zero"),
])
def test_big_number_said_wrong_is_caught(heard):
    """改前送進引擎的 one,four hundred and fifty：一句裡只少 thousand，漏字率過不了門檻，要另外抓。"""
    s, why = check.score("say", KILN, heard, 0)
    assert s > check.RETRY_AT and "大數字沒念對" in why


@pytest.mark.parametrize("want, heard", [
    ("Last year we had 12000 visitors.", "Last year we had one two zero zero zero visitors."),
    ("Last year we had 12000 visitors.", "Last year we had 1-2-0-0-0 visitors."),
    ("It's 5218.", "It's five thousand two hundred and eighteen."),        # 號碼被念成數量
    ("It's 5218.", "It's 5,218."),
    ("Was that 1205?", "Was that 1,205?"),                                  # 沒有年份提示字，逗號不去
    ("Rooms 1205 to 1210 are upstairs.", "Rooms 1,205 to 1,210 are upstairs."),     # 前一個沒去逗號，後面也不接
    ("My number is 46182.", "My number is 46,182."),
    ("Rooms 1205 to 1210 are upstairs.", "Rooms twelve hundred and five to twelve hundred and ten are upstairs."),
])
def test_numbers_said_the_wrong_way_are_caught(want, heard):
    s, _ = check.score("say", want, heard, 0)
    assert s > check.RETRY_AT


def test_big_numbers_ok_without_big_numbers():
    assert check.big_numbers_ok("It's 5218.", "It's 5218.")
    assert check.big_numbers_ok("Room 217, please.", "Room 217 please.")
