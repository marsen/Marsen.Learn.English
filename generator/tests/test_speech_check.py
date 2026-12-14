"""錄音品質檢查：漏字、語速、拼字，以及換種子重念。"""
import importlib.util
import sys
from collections import Counter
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
    s, why = check.score("say", text, text, seconds=1.5)                   # 400 字／分
    assert s == check.PACE_PENALTY and "語速" in why


def test_slow_opening_with_a_pause_still_passes():
    """#348：開場白句中停頓算進時間，s1-hotel-0003 t1-1 算出 88 字／分，聽起來正常；下限 85，再慢才扣分。"""
    text = "Good morning, Castlefield Business Hotel, reservations."   # 6 個字
    assert check.score("say", text, text, seconds=6 / 88 * 60)[0] == 0
    s, why = check.score("say", text, text, seconds=6 / 80 * 60)
    assert s == check.PACE_PENALTY and "語速 80" in why


def test_語速_305_通過_超過上限_310_才扣分():
    """#348：Marsen 2026-12-13 聽過 281 字／分覺得正常，上限 260 → 285；2026-12-14 What can I do for you? 等短句 295～309 聽起來可以，再放寬到 310。"""
    text = "one two three four five six seven eight nine ten"
    top = check.PACE[1]
    assert top == 310
    assert check.score("say", text, text, seconds=10 / 305 * 60)[0] == 0
    s, why = check.score("say", text, text, seconds=10 / 315 * 60)
    assert s == check.PACE_PENALTY and "語速 315" in why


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
    assert check.us_spelling(want) != check.us_spelling(heard)
    if not check.sounds(want) & check.sounds(heard):        # #348 起同音字（four／for、timbre／timber）比發音會對上，不在這條的範圍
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
    assert check.words(f"It is {bare} car.") != check.words(f"It is {w} car.")   # 單引號沒被拿掉；#348 起念法一樣的（drivers／driver's）比發音會對上


def _left(want, heard):
    """稿子裡沒對上的字（strict 讀法）：用來確認一句只剩不在規則範圍內的差異。"""
    return sorted((Counter(check.words(want)) - Counter(check.words(heard))).elements())


@pytest.mark.parametrize("want,heard", [
    ("That's quite all right.", "That's quite alright."),                    # #348：s1-airport-0001 t5-1
    ("Are you all right there, love?", "Are you alright there, love?"),      # #348：s1-library-0004 t1-2
    ("...you get ten per cent off the total.", "...you get 10% off the total."),   # #348：s1-course-0003 t23-2
    ("No, eighteen, one eight.", "No 1818."),                                # #348：s1-airport-0001 t12-1
    ("It did with the over-sixties.", "It did with the over 60s."),          # #348：s3-language-0001 t12-1
])
def test_recheck_抓到的誤判不再算漏字(want, heard):
    """#348：實際 recheck 抓到的句子，以前都被判漏字。"""
    assert check.miss_rate(want, heard) == 0
    assert check.score("say", want, heard, 2.0, pace=False)[0] == 0


def test_數字寫成阿拉伯數字不算漏字_其他差異照算():
    """#348：s3-marketing-0001 t10-4 的 12／twelve 對得上；about／out、I've／I 不在這次範圍，照樣算漏字。"""
    want = "I've drafted about 12, and some of them are pretty full."
    heard = "I drafted out twelve, and some of them are pretty full."
    assert _left(want, heard) == ["about", "i've"]
    assert check.miss_rate("I've drafted about 12.", "I've drafted about twelve.") == 0


def test_email_的小老鼠和點不算漏字_拼錯的名字照算():
    """#348：s1-delivery-0003 t28-1 的 @／at 對得上；whitby／witby 不在這次範圍，照樣算漏字。"""
    want, heard = "Yes, it's carol.whitby@example.com.", "Yes, it's carol.witby at example.com."
    assert _left(want, heard) == ["whitby"]
    assert check.miss_rate("Yes, it's carol.whitby@example.com.", "Yes, it's carol.whitby at example.com.") == 0


@pytest.mark.parametrize("heard", [
    "It's carol.whitby@example.com.", "It's carol.whitby at example.com.", "It's carol dot whitby at example dot com.",
    "It's carol.whitby at example dot com.", "It's Carol.Whitby At Example.com.",
])
def test_email_的各種寫法視為相同(heard):
    assert check.miss_rate("It's carol.whitby@example.com.", heard) == 0
    assert check.miss_rate(heard, "It's carol.whitby@example.com.") == 0


@pytest.mark.parametrize("heard", [
    "It's carol.whitby example.com.",          # 沒念 at
    "It's carol.whitby@example.co.",           # 網域念錯
    "It's carol whitby at example com.",       # 沒念 dot
    "It's carol.whitby@sample.com.",
])
def test_email_念錯照樣算漏字(heard):
    assert check.miss_rate("It's carol.whitby@example.com.", heard) > 0


def test_不是_email_的點和_at_維持原判():
    assert check.words("Meet me at 3.30, it's 2.5 km.") == check.words("Meet me at three thirty, it's 2.5 km.")
    assert "dot" not in check.words("I was at the shop. Then home.")


@pytest.mark.parametrize("a,b", [("all right", "alright"), ("All right", "Alright"), ("alright", "all right")])
def test_all_right_和_alright_視為相同(a, b):
    assert check.miss_rate(f"Is that {a} with you?", f"Is that {b} with you?") == 0


@pytest.mark.parametrize("want,heard", [
    ("all right", "all night"), ("alright", "right"), ("all right", "right"), ("all right", "all"), ("alright", "already"),
])
def test_不是_alright_的字照樣算漏字(want, heard):
    assert check.miss_rate(f"Is that {want} with you?", f"Is that {heard} with you?") > 0


@pytest.mark.parametrize("want,heard", [
    ("ten per cent", "10%"), ("ten per cent", "10 %"), ("ten per cent", "10 percent"), ("ten per cent", "ten percent"),
    ("10%", "ten per cent"), ("15 per cent", "15%"), ("seventy-five per cent", "75%"), ("one hundred per cent", "100%"),
    ("twenty per cent", "20 per-cent"),
])
def test_百分比的各種寫法視為相同(want, heard):
    assert check.miss_rate(f"You get {want} off.", f"You get {heard} off.") == 0


@pytest.mark.parametrize("heard", ["20%", "10", "ten cents", "10 percentage", "ten per", "1%", "100%"])
def test_百分比念錯照樣算漏字(heard):
    assert check.miss_rate("You get ten per cent off.", f"You get {heard} off.") > 0


@pytest.mark.parametrize("want,heard", [
    ("over-sixties", "over 60s"), ("over-sixties", "over-60s"), ("over sixties", "over 60's"), ("over-fifties", "over 50s"),
    ("in their twenties", "in their 20s"), ("the nineties", "the 90s"), ("over 70s", "over seventies"),
])
def test_年代複數的各種寫法視為相同(want, heard):
    assert check.miss_rate(f"It did with the {want}.", f"It did with the {heard}.") == 0


@pytest.mark.parametrize("heard", ["over 70s", "over 60", "over sixty", "over 16s", "over 600s"])
def test_年代複數念錯照樣算漏字(heard):
    assert check.miss_rate("It did with the over-sixties.", f"It did with the {heard}.") > 0


def test_十九世紀的年代維持年份規則():
    assert check.miss_rate("It was popular in the 1960s.", "It was popular in the nineteen sixties.") == 0
    assert check.miss_rate("It was popular in the 1960s.", "It was popular in the sixties.") > 0


@pytest.mark.parametrize("want,heard", [
    ("No, eighteen, one eight.", "No 1818."), ("It's twenty-one, two one.", "It's 2121."), ("Room thirteen, one three.", "Room 1313."),
    ("It's seven, five, nine, two.", "It's 7592."),
])
def test_一串數字被寫成號碼不算漏字(want, heard):
    assert check.miss_rate(want, heard) == 0


@pytest.mark.parametrize("want,heard", [
    ("No, eighteen, one eight.", "No 1881."), ("No, eighteen, one eight.", "No 18."), ("No, eighteen, one eight.", "No 18180."),
    ("It's twenty-one, two one.", "It's 20121."), ("Room eighteen.", "Room 1800."), ("No, eighteen, one eight.", "No 1818 please."),
])
def test_號碼數字不一樣照樣算漏字(want, heard):
    assert check.miss_rate(want, heard) > 0


def test_沒有四位以上號碼時不把數字接起來():
    """數字接起來只在聽到的字有 4 位以上號碼時才多比一次：eighteen 和 one eight 平常仍是不同的字。"""
    assert check.miss_rate("No, eighteen.", "No, one eight.") > 0


# ---- #348 同音字比發音（CMU Pronouncing Dictionary）----

def test_同音字比發音_實例都對得上():
    """#348：Whisper 把同音字寫成另一個字（right／write、mind／mined），音標一樣就算對上。"""
    assert check.miss_rate("Right, tickets.", "Write tickets.") == 0                                   # s2-arts-0001 t4-1
    assert check.miss_rate("Right, first things first: dogs.", "Write first things first, dogs.") == 0   # s2-farm-0001 t2-1
    assert check.miss_rate("Carry the baskets carefully, mind!", "Carry the baskets carefully mined.") == 0  # s2-farm-0001 t10-4


def test_同音字比發音_音標不同的照舊算漏字():
    """反例：writer／right（s3-app-0001 t3-1，多一個音節，要人聽）、time／times、court／caught、Holt／Ho 音標不同，不能放過。"""
    assert check.miss_rate("Right.", "Writer") == 1.0
    assert check.miss_rate("Any time.", "Any times.") == 0.5
    assert check.miss_rate("The court.", "The caught.") == 0.5
    assert check.miss_rate("Mr Holt.", "Mr Ho.") == 0.5


def test_同音字比發音_字典查不到的字照舊比拼法():
    assert check.sounds("castlefieldx") == frozenset()
    assert check.miss_rate("Castlefieldx hotel.", "Castlefieldz hotel.") == 0.5


def test_同音字比發音_一個聽到的字只能對上一次():
    """稿子兩個 right、聽到只有一個 write：只對上一個，另一個算漏字。"""
    assert check.miss_rate("Right, right.", "Write.") == 0.5


# ---- #348 語氣詞兩邊都不算字 ----

def test_語氣詞兩邊都拿掉再比_實例():
    assert check.miss_rate("Ah, yes.", "Oh yes.") == 0                                    # s3-app-0001 t23-1
    assert check.miss_rate("Ugh, I know that feeling.", "I know that feeling.") == 0      # s3-literature-0001 t5-1
    assert check.miss_rate("They don't.", "They don't, huh?") == 0                       # s4-bee-0001 t2-4


def test_整句只有語氣詞_沒字可比_判通過():
    assert check.miss_rate("Ha!", "Huh.") == 0                                            # s1-airport-0001 t15-1
    assert check.score("say", "Ha!", "Huh.", seconds=0.54) == (0.0, "")


def test_語氣詞的各種寫法():
    for w in ["ah", "oh", "ha", "huh", "ugh", "uh", "um", "hmm", "hm", "er", "eh", "mm", "ooh", "ahh", "umm", "hmmm", "mmm"]:
        assert check.words(f"{w}, yes") == ["yes"], w


def test_語氣詞以外的字照舊算():
    """反例：no、OK、O'Neil、err、a、o 不是語氣詞。"""
    assert check.words("No, O'Neil, err, a hat") == ["no", "o'neil", "err", "a", "hat"]
    assert check.words("OK") == ["okay"]
    assert check.miss_rate("No, thanks.", "Thanks.") == 0.5


def test_號碼裡的_oh_是零_不當語氣詞拿掉():
    """oh 前後是數字（oh double seven、seven oh four）時是 0；只有句首那個 Oh 是語氣詞。"""
    assert check.words("oh double seven") == ["zero", "seven", "seven"]
    assert check.words("seven oh four") == ["seven", "zero", "four"]
    assert check.words("Oh, it's oh one two") == ["it's", "zero", "one", "two"]
    assert check.miss_rate("Oh, it's oh double seven double oh, nine double oh, four one eight.", "Oh, it's 07700900418.") == 0
    assert check.miss_rate("It's oh double seven double oh, nine double oh, four one eight.", "It's 07700900418.") == 0


# ---- #348 人名比子音骨架 ----

def test_人名拼法不同_子音骨架一樣就算對上():
    """#348：Whisper 把念對的人名寫成另一種拼法；有一邊字典查不到時比子音骨架。"""
    assert check.miss_rate("Right, Mr Corbin, that's all done.", "Right, Mr. Corbyn, that's all done.") == 0   # s1-airport-0001 t27-2
    assert check.miss_rate("Yes, it's carol.whitby@example.com.", "Yes, it's carol.witby at example.com.") == 0  # s1-delivery-0003 t28-1


def test_人名比骨架_不該放過的():
    """兩邊都查得到字典的一般字不比骨架；骨架不同、太短的照舊算漏字。"""
    assert check.name_alike("holt", "ho") is False
    assert check.name_alike("corbin", "carbon") is False          # 兩個都在字典裡，照音標比
    assert check.miss_rate("Mr Corbin.", "Mr Corbett.") == 0.5
    assert check.name_alike("there", "ther") is False             # 太短的字骨架容易撞
    assert check.miss_rate("Mrs Hartleigh.", "Mrs Harley.") == 0.5           # 少一個子音照算漏字
    assert check.skeleton("corbyn") == "crbn"
    assert check.skeleton("whitby") == "wtb"
