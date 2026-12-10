"""錄音品質檢查：漏字、語速、拼字，以及換種子重念。"""
import importlib.util
import sys
from pathlib import Path

import pytest

_dir = Path(__file__).resolve().parent.parent / "speech" / "common"
sys.path.insert(0, str(_dir))
_spec = importlib.util.spec_from_file_location("speech_check", _dir / "check.py")
check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check)


def test_numbers_heard_as_digits_still_count():
    assert check.miss_rate("Sorry, did you say sixty?", "Sorry, did you say 60?") == 0
    assert check.miss_rate("I put £480 down.", "I put four hundred and eighty pounds down.") == 0


def test_missing_and_extra_words_are_counted():
    assert check.miss_rate("one two three four", "one two") == 0.5
    assert check.miss_rate("one two", "one two three four") == 1.0


def test_spelling_only_checks_the_letters():
    assert check.spell_ok(["B", "A", "R"], "B-A-R.")
    assert check.spell_ok(["B", "A", "R"], "b, a, r")
    assert not check.spell_ok(["H", "A", "N"], "h a n m")


def test_spelling_is_never_judged_on_pace():
    """拼字念得慢是對的，不能因為語速被重念。"""
    assert check.score("spell", ["B", "A", "R", "F", "O", "R", "D"], "B A R F O R D", seconds=30) == (0.0, "")


def test_talking_too_fast_costs_points():
    text = "one two three four five six seven eight nine ten"
    assert check.score("say", text, text, seconds=4)[0] == 0                    # 150 字／分
    s, why = check.score("say", text, text, seconds=2)
    assert s == check.PACE_PENALTY and "語速" in why


def test_best_take_retries_until_good_and_keeps_the_best():
    heard = ["one", "one two", "one two three four"]
    out = check.best_take(lambda seed: (seed, 1.0), lambda seed: heard[seed], "say", "one two three four")
    assert out["seed"] == 2 and out["tries"] == 3 and out["ok"]
    out = check.best_take(lambda seed: (seed, 1.0), lambda seed: "one two three four", "say", "one two three four")
    assert out["tries"] == 1


def test_best_take_reports_failure_after_three_tries():
    out = check.best_take(lambda seed: (seed, 1.0), lambda a: "x", "spell", ["A", "B", "C"])
    assert out["tries"] == 3 and not out["ok"] and out["why"] == "字母不對"


def test_phone_numbers_written_as_digits_still_match():
    """語音辨識把 oh double seven… 寫成數字，不能算漏字（2026-11-15 重產時誤判了十幾段）。"""
    assert check.miss_rate("It's oh double seven double oh, nine double oh, four one eight.", "It's 07700900418.") == 0
    assert check.miss_rate("seven three nine zero four eight two?", "739-0482.") == 0
    assert check.miss_rate("Oh, no problem at all.", "Oh, no problem at all.") == 0


def test_pace_can_be_recorded_without_counting():
    want = "Can I have your full name and phone number please?"
    s, why = check.score("say", want, want, 1.0, pace=False)
    assert s == 0 and "不計" in why
    s, why = check.score("say", want, want, 1.0)
    assert s > 0 and "不計" not in why


def test_grouped_numbers_heard_with_commas_still_match():
    """#310：稿子寫 8417263、照 84-17-263 分組念，語音辨識常寫成 84, 17, 263。"""
    for heard in ("No, it's 84, 17, 263.", "No, it's 84-17-263.", "No, it's 84 17 263."):
        assert check.miss_rate("No, it's 8417263.", heard) == 0


def test_years_heard_as_digits_or_words_still_match():
    """#313：稿子寫年份、錄音照年份念，語音辨識寫成數字或英文字都算對。"""
    for heard in ("Until the early 1970s, they stayed.", "Until the early nineteen seventies, they stayed."):
        assert check.miss_rate("Until the early 1970s, they stayed.", heard) == 0
    for heard in ("from 1914 to 1918", "from nineteen fourteen to nineteen eighteen"):
        assert check.miss_rate("from 1914-1918", heard) == 0
    assert check.miss_rate("in 2005", "in two thousand and five") == 0
    assert check.miss_rate("the war (1914–1918) ended", "the war 1914 to 1918 ended") == 0      # 沒有提示字的範圍


def test_year_range_without_cue_matches_when_heard_as_to():
    """#313 review-20261127-01 必須修正：稿子 (1914–1918) 念成年份，Whisper 寫 1914 to 1918 也要對得上。
    只在比對放寬（loose），念的時候 Rooms 1205 to 1210 照舊一位一位念。"""
    s = "The museum covers the war (1914–1918) and the years after it, when the town slowly rebuilt its main square."
    assert check.miss_rate(s, s.replace("(1914–1918)", "1914 to 1918")) == 0
    assert check.miss_rate("the war (1914-18) ended", "the war 1914 to 1918 ended") == 0
    assert check.miss_rate("Rooms 1205 to 1210 are upstairs.", "Rooms 1205 to 1210 are upstairs.") == 0
    assert check.miss_rate("the war (1914–1918) ended", "the war nineteen fourteen to nineteen eighteen ended") == 0


@pytest.mark.parametrize("want, heard", [
    ("Rooms 1205 to 1210 are upstairs.", "Rooms 1-2-0-5 to 1-2-1-0 are upstairs."),
    ("Rooms 1205 to 1210 are upstairs.", "Rooms one two zero five to one two one zero are upstairs."),
    ("The numbers are 1205 and 1207.", "The numbers are one two zero five and one two zero seven."),
    ("Tickets 1001 to 1050 are sold.", "Tickets one zero zero one to one zero five zero are sold."),
])
def test_numbers_said_digit_by_digit_still_match(want, heard):
    """#313 review-20261201-03：稿子那邊照實際念法（一位一位），不用 loose。"""
    assert check.miss_rate(want, heard) == 0


def test_number_range_said_as_years_is_caught():
    """引擎把沒有提示字的房號範圍念成年份，要抓得到。"""
    assert check.miss_rate("Rooms 1205 to 1210 are upstairs.", "Rooms twelve oh five to twelve ten are upstairs.") > check.RETRY_AT


def test_years_said_digit_by_digit_are_caught():
    assert check.miss_rate("Until the early 1970s.", "Until the early one nine seven zeros.") > 0


def test_英美拼法不同不算漏字():
    """#331：s1-car-0004 t8-4 稿子 licence，Whisper 寫 license，以前被判漏字 10%。"""
    assert check.miss_rate("The year's on my driver's licence if you need it.", "The year's on my driver's license, if you need it.") == 0
    assert check.score("say", "The year's on my driver's licence if you need it.", "The year's on my driver's license, if you need it.", 2.62) == (0.0, "")


@pytest.mark.parametrize("uk,us", [
    ("colour", "color"), ("favourite", "favorite"), ("neighbourhood", "neighborhood"), ("behaviours", "behaviors"),
    ("centre", "center"), ("centres", "centers"), ("centred", "centered"), ("theatre", "theater"), ("kilometres", "kilometers"), ("fibre", "fiber"),
    ("licence", "license"), ("defence", "defense"), ("offences", "offenses"),
    ("organise", "organize"), ("organised", "organized"), ("realisation", "realization"), ("analyse", "analyze"),
    ("travelled", "traveled"), ("travelling", "traveling"), ("traveller", "traveler"), ("cancelled", "canceled"), ("dialled", "dialed"),
    ("jewellery", "jewelry"), ("programme", "program"), ("catalogue", "catalog"), ("cheque", "check"), ("tyres", "tires"), ("grey", "gray"),
    ("practise", "practice"), ("enrolment", "enrollment"), ("judgement", "judgment"), ("aluminium", "aluminum"),
])
def test_常見的英美拼法視為同一個字(uk, us):
    assert check.miss_rate(f"It is the {uk} one.", f"It is the {us} one.") == 0
    assert check.miss_rate(f"It is the {us} one.", f"It is the {uk} one.") == 0


def test_OK_和_Okay_不算漏字():
    """#356：s3-literature-0001 t10-1 稿子 OK，Whisper 寫 Okay，以前被判漏字 17%。"""
    want, heard = "OK, I'll go along with that.", "Okay, I'll go along with that."
    assert check.miss_rate(want, heard) == 0
    assert check.score("say", want, heard, 1.8) == (0.0, "")


@pytest.mark.parametrize("a", ["OK", "Okay", "okay", "ok", "OKAY", "O.K.", "o.k."])
@pytest.mark.parametrize("b", ["OK", "Okay", "okay", "O.K."])
def test_OK_的各種寫法視為同一個字(a, b):
    assert check.miss_rate(f"{a}, that works.", f"{b}, that works.") == 0
    assert check.miss_rate(f"That is {a} with me.", f"That is {b} with me.") == 0


@pytest.mark.parametrize("want,heard", [("OK", "oak"), ("Okay", "OK then"), ("O.K.", "oh K")])
def test_不是_OK_的字照樣算漏字(want, heard):
    assert check.miss_rate(f"That is {want} with me.", f"That is {heard} with me.") > 0


@pytest.mark.parametrize("want,heard", [
    ("four", "for"), ("hour", "her"), ("your", "yor"), ("flour", "flor"), ("tour", "tor"),          # -our 太短
    ("here", "her"), ("there", "ther"), ("acre", "acer"), ("timbre", "timber"),                       # -re
    ("filled", "filed"), ("filling", "filing"), ("holly", "holy"),                                    # -ll-
])
def test_不是拼法變體的字照樣算漏字(want, heard):
    assert check.miss_rate(f"It is the {want} one.", f"It is the {heard} one.") > 0


def test_稿子裡的引號不算漏字():
    """#340：s3-plant-0001 t7-1 稿子 'more light helps plants grow'，Whisper 沒寫引號，以前被判漏字 15%。"""
    want = "Well, your first version was more or less 'more light helps plants grow'."
    heard = "Well, your first version was more or less, more light helps plants grow."
    assert check.miss_rate(want, heard) == 0
    assert check.score("say", want, heard, 6.22) == (0.0, "")


@pytest.mark.parametrize("want", [
    "It is the 'more' one.", "It is the \"more\" one.", "It is the ‘more’ one.", "It is the “more” one.",
    "They said 'the students' were late.",
])
def test_單引號雙引號彎引號都去掉(want):
    plain = want.translate(str.maketrans("", "", "'\"‘’“”"))
    assert check.miss_rate(want, plain) == 0
    assert check.miss_rate(plain, want) == 0


@pytest.mark.parametrize("w", ["driver's", "it's", "don't", "students'", "driver’s", "they're"])
def test_縮寫和所有格的單引號維持原判(w):
    assert check.words(f"It is {w} car.") == ["it", "is", w.replace("’", "'"), "car"]
    assert check.miss_rate(f"It is {w} car.", f"It is {w} car.") == 0
    bare = w.replace("'", "").replace("’", "")
    assert check.miss_rate(f"It is {w} car.", f"It is {bare} car.") > 0
