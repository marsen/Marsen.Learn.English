"""錄音前的文字處理：電話、金額的念法。"""
import importlib.util
import sys
from pathlib import Path

import pytest

_path = Path(__file__).resolve().parent.parent / "speech" / "common" / "spoken.py"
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


def test_spelling_gives_the_letters_themselves():
    assert prep("That's K-I-M.") == "That's K. I. M.."


@pytest.mark.parametrize("letter, said", [("A", "A."), ("F", "F."), ("Z", "zed.")])
def test_letter_text(letter, said):
    assert spoken.letter_text(letter) == said


def test_each_letter_is_said_alone_with_a_fixed_gap():
    pytest.importorskip("kokoro_onnx")
    np = pytest.importorskip("numpy")
    sys.path.insert(0, str(_path.parent.parent / "kokoro"))
    try:
        import make_audio
    finally:
        sys.path.pop(0)

    said = []

    class Voice:
        def say(self, text, role, speed=None):
            said.append((text, speed))
            return np.ones(100, dtype=np.float32)

    audio = make_audio.spell(Voice(), "K-I-M", "A")
    assert said == [("K.", 0.8), ("I.", 0.8), ("M.", 0.8)]
    assert len(audio) == 3 * 100 + 2 * int(make_audio.SR * 0.6)


# ---- #310 稿子寫明的念法（read_as）----

@pytest.mark.parametrize("groups, said", [
    ("84-17-263", "eighty-four, seventeen, two six three"),
    ("84-70-263", "eighty-four, seventy, two six three"),
    ("52-18", "fifty-two, eighteen"),
    ("7-09", "seven, oh nine"),
    ("2-900-1", "two, nine double oh, one"),
    ("47-16-39", "forty-seven, sixteen, thirty-nine"),
])
def test_group_words(groups, said):
    assert spoken.group_words(groups) == said


def test_read_as_is_applied_before_the_other_rules():
    text = "No, it's 8417263. Seventeen, not seventy, in the middle there."
    assert prep(text, {"8417263": "84-17-263"}) == "No, it's eighty-four, seventeen, two six three. Seventeen, not seventy, in the middle there."


def test_read_as_changes_every_standalone_copy_and_nothing_else():
    text = "It's 7416, so 7416 not 74160. Call 07700 900 741 or pay £7416."
    assert prep(text, {"7416": "74-16"}) == ("It's seventy-four, sixteen, so seventy-four, sixteen not seven four one six zero. "
                                             "Call oh double seven double oh, nine double oh, seven four one or pay 7416 pounds.")


@pytest.mark.parametrize("text", ["It's 07700 900 386.", "It costs £116.", "Member number 3417.", "16 nights"])
def test_without_read_as_nothing_changes(text):
    assert prep(text, None) == prep(text) == prep(text, {})


@pytest.mark.parametrize("text, said", [
    ("Yes, it's carol.whitby@example.com.", "Yes, it's carol dot whitby at example dot com."),
    ("Send it to j.lee@mail.example.co.uk, please", "Send it to j dot lee at mail dot example dot co dot uk, please"),
    ("It's tom_hart@example.com", "It's tom underscore hart at example dot com"),
])
def test_email_is_read_with_dot_and_at(text, said):
    """#348：email 照口語念 dot、at；原樣送進引擎念法不穩（carol.whitby@example.com 念得又慢又含糊）。"""
    assert prep(text) == said
