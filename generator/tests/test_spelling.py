"""#284 V23 的拼法對照表：擋得到另一國的拼法，也不能誤擋兩國都通的字。"""
import pytest

from src.core import spelling
from src.core.answer import NUMBER_WORDS, TENS, matches_answer
from src.core.spelling import PAIRS, spelling_problems
from src.steps.answer_fix import ORDINALS


def found(text, country):
    return [w for _, w, _ in spelling_problems([("t1", text)], country)]


@pytest.mark.parametrize("word", ["color", "center", "program", "neighbor", "organize", "organized", "organization", "traveled",
                                  "favorite", "theater", "enrollment", "analyze", "realize", "catalog", "gray", "defense", "kilometers"])
def test_american_spellings_are_blocked_in_a_british_set(word):
    assert found(f"We talked about the {word} today.", "GB") == [word]


@pytest.mark.parametrize("word", ["colour", "centre", "programme", "neighbour", "organise", "organisation", "travelled", "favourite",
                                  "theatre", "enrolment", "analyse", "realise", "catalogue", "grey", "defence", "cheque", "tyres"])
def test_british_spellings_are_blocked_in_an_american_set(word):
    assert found(f"We talked about the {word} today.", "US") == [word]


def test_words_both_countries_use_are_never_blocked():
    text = ("The size of the prize was fine. Check the meter. They license it and practice. The tire was flat. "
            "The analyses were done. She learned a lot, aging well, a judgment call. Programming and programmed. Capsize.")
    for country in ("GB", "US"):
        assert found(text, country) == []


def test_program_is_fine_in_britain_when_it_is_about_computers():
    assert found("The computer program crashed.", "GB") == []
    assert found("You can download the program from our website.", "GB") == []
    assert found("The volunteer program starts in May.", "GB") == ["program"]
    assert found("The computer programme crashed.", "US") == ["programme"]


def test_capitalised_words_and_suggestions():
    got = spelling_problems([("q01", "Visit the Community Center.")], "GB")
    assert got == [("q01", "Center", "Centre")]
    assert spelling_problems([("t1", "Pay by cheque.")], "US") == [("t1", "cheque", None)]


def test_each_word_is_reported_once_per_place():
    assert found("color, color and more color", "GB") == ["color"]


def test_unknown_country_checks_nothing():
    assert found("color colour", None) == []


def test_pairs_are_unique_and_distinct():
    gb = [g for g, _ in PAIRS]
    us = [u for _, u in PAIRS if u]
    assert len(gb) == len(set(gb)) and len(us) == len(set(us)) and not set(gb) & set(us)


def test_loose_spelling_changes_nothing_but_the_heard_check():
    """#421：licence／license 這類只給 answer_fix 比對有沒有說過；拼法檢查、批改照舊。"""
    for gb, us in (("licence", "license"), ("practice", "practise"), ("yoghurt", "yogurt"), ("storey", "story"), ("fertiliser", "fertilizer"), ("chilli", "chili"), ("cheque", "check"), ("tyre", "tire")):
        assert spelling.same_word(gb) == spelling.same_word(us) and spelling.spellings(us) == [us] and spelling.spellings(gb) == [gb]
        assert us not in spelling.foreign_words("GB") and spelling.foreign_words("US").get(gb) is None
        assert not matches_answer("exact_word", us, {"answer": gb, "accepted": []})
    for word in (*NUMBER_WORDS, *TENS, *ORDINALS, "hundred"):              # 數字不能被換掉，four 不是 for
        assert spelling.same_word(word) == word
    for a, b in (("four", "for"), ("shoe", "she"), ("flour", "floor"), ("dinner", "diner"), ("dessert", "desert"), ("quiet", "quite"), ("station", "stationery")):
        assert spelling.same_word(a) != spelling.same_word(b)
    for gb, us in PAIRS:
        assert us is None or spelling.same_word(gb) == spelling.same_word(us)
