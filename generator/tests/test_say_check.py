"""#414 V29：確定念得對的寫法才放行。放行的句子逐字核對錄音文字；擋下的每一條，說明裡建議的寫法自己也要過得了。"""
import json
import re

import pytest

from src.content import load_content
from src.core.answer import find_in_text
from src.core.say_check import _PRICED, _PRICED_KIND, _VERB_TOO, CAPS, HINTS, SAY_NOTE, SAY_RULES, WORDS, say_problems, script_say_problems, spoken
from src.orchestrator import run_stages
from src.runner import run_step
from src.steps import step_by_name
from src.steps.draw import draw, pick_section
from src.steps.paper import build_paper
from src.steps.plan import assemble_plan
from src.steps.script import build_script_prompt
from src.steps.validate import validate
from tests.test_notes import load, new_set, put, reply, script_reply

C = load_content()


def words(text):
    return re.findall(r"[a-zé']+", text.lower().replace("’", "'"))


def split(table):
    return [x.strip() for line in table.splitlines() for x in line.split(" | ")]


RIGHT = [line.split(" | ") for line in """\
3.7 metres | three point seven metres
2.05 per cent | two point zero five per cent
1,450.5 tonnes | one thousand four hundred and fifty point five tonnes
2.5 million people | two point five million people
48,500 homes | forty-eight thousand five hundred homes
12000 visitors | twelve thousand visitors
a 2.5-metre wave | a two point five-metre wave
a 2,000-word essay | a two thousand-word essay
a 30-day trial | a thirty-day trial
5- to 7-year-olds | five- to seven-year-olds
8-, 9- and 10-year-olds | eight-, nine- and ten-year-olds
5 to 10 minutes | five to ten minutes
1.5 to 2 metres | one point five to two metres
between 1.4 and 3.7 metres | between one point four and three point seven metres
1,500 to 2,000 metres | one thousand five hundred to two thousand metres
the 21st visitor | the twenty-first visitor
the mid-19th century | the mid-nineteenth century
a 19th-century house | a nineteenth-century house
the late 1970s | the late nineteen seventies
minus 5 degrees Celsius | minus five degrees Celsius
1 in 5 people | one in five people
£2.5 million | two point five million pounds
£1450 | one thousand four hundred and fifty pounds
£4.99 | four pounds ninety-nine
£1.05 | one pound five
£1 | one pound
£5 per person | five pounds per person
£10 to £20 | ten pounds to twenty pounds
£10 million to £20 million | ten million pounds to twenty million pounds
£500,000 to £2 million | five hundred thousand pounds to two million pounds
a £2.5 million project | a two point five million pound project
a £2.5-million bridge | a two point five million pound bridge
the £2.5 million project | the two point five million pound project
the £10 deposit | the ten pound deposit
the £4.50 ticket | the four pound fifty ticket
a separate £3 ticket | a separate three pound ticket
each £10 weekly ticket | each ten pound weekly ticket
£480 down | four hundred and eighty pounds down
7:30 | seven thirty
12:05 | twelve oh five
18:45 | eighteen forty-five
9:00 | nine o'clock
8 a.m. | eight a.m.
the 23rd of May | the twenty-third of May
the 14th of March | the fourteenth of March
the 3rd of May 2010 | the third of May twenty ten
August 1957 | August nineteen fifty-seven
the years from 1914 to 1918 | the years from nineteen fourteen to nineteen eighteen
flat 12 | flat twelve
café owners in the UK | café owners in the UK
Mrs O'Brien and Dr. McDonald | Mrs O'Brien and Dr. McDonald
St John's church | St John's church
an X-ray and a T-shirt | an X-ray and a T-shirt
PhD students, GPs and an ID card | PhD students, GPs and an ID card""".splitlines()]
FRAMES = [("It is {} today.", "It is {} today."), ("(roughly {})", "(roughly {})"), ("“It was {},” she said.", "“It was {},” she said."),
          ("In 1995, at 7:30, they counted {}.", "In nineteen ninety-five, at seven thirty, they counted {}."),
          ("In the 1970s it rose to {}; then it fell.", "In the nineteen seventies it rose to {}; then it fell.")]


@pytest.mark.parametrize("written, said", RIGHT)
def test_what_is_allowed_is_read_out_right(written, said):
    for text, want in FRAMES:
        text = text.format(written)
        assert say_problems(text) == [], text
        assert words(spoken.say_numbers(spoken.prep(text))) == words(want.format(said))


@pytest.mark.parametrize("text, said", [
    ("My number is 38165.", "My number is three eight one six five."),
    ("The number under my name is 2918460.", "The number under my name is two nine one eight four six zero."),
    ("The number you'll need is 58263.", "The number you'll need is five eight two six three."),
    ("It opened in 1987, and the number on the card is 38165.", "It opened in nineteen eighty-seven, and the number on the card is three eight one six five."),
    ("The number for your report is 58294.", "The number for your report is five eight two nine four."),
    ("The number you need to quote is 48213.", "The number you need to quote is four eight two one three."),
    ("Your reference is 0482.", "Your reference is zero four eight two."),
    ("It's 07700 900 418.", "It's oh double seven double oh, nine double oh, four one eight."),
    ("It's carol.whitby@example.com, all lower case.", "It's carol dot whitby at example dot com, all lower case."),
    ("Write to p.lawson@example.com.", "Write to p dot lawson at example dot com."),
    ("Born on the 23rd of August 1957.", "Born on the twenty-third of August nineteen fifty-seven."),
    ("Hmm, the budget is £1450.", "Hmm, the budget is one thousand four hundred and fifty pounds."),
    ("It's 14 Bramley Road, flat 3.", "It's fourteen Bramley Road, flat three."),
])
def test_section_1_forms_pass(text, said):
    assert say_problems(text) == []
    assert words(spoken.say_numbers(spoken.prep(text))) == words(said)


@pytest.mark.parametrize("text", ["Sorry, 582937.", "Was that 5280?", "It's 4550.", "It ends in 7316.", "“48213.”"])
def test_a_bare_code_needs_an_earlier_mention(text):
    assert say_problems(text) and say_problems(text, before="So many people came. The total number of visitors rose.")
    assert say_problems(text, before="Could I take your card number?") == [] and say_problems(f"Your booking reference? {text}") == []


@pytest.mark.parametrize("text", [
    "By 1990 the number had fallen to 4550.", "The policy cut the total to 4550.", "The population is 48213.", "The number rose to 12550, then fell.", "In 1990 the number was 4550.",
    "The total number is 4550.", "The average number was 12550.", "The number of homes is 4550.", "The account has 4550.", "The number went from 48213.", "Around 1450 of them left.",
    "The highest number is 12550.", "The number living there is 48213.", "The number who came is 4550.", "The current number is 48213.", "The code count is 12550.",
])
def test_a_quantity_without_a_comma_is_never_read_as_a_code(text):
    assert say_problems(text) and say_problems(text, before="Your card number is 38165.")
    assert "comma" in " ".join(fix for _, fix in say_problems(text))


@pytest.mark.parametrize("text", [
    "The number rose from 1250 to 1870.", "It increased by 1450.", "The number was between 1450 and 1870.", "There were between 1450 and 1870 of them.", "There are around 1450.", "Sales fell to between 1450 and 1500.",
    "They sold between 1450 and 1500.", "In 1990, it grew from 1850 to 1870.", "The total went from 1450 to 1500.", "They planted around 1450.", "A drop from 1870 to 1920 would help.", "It ran from 1250 to 1870.",
    "Profits soared from 1850 to 1920.", "Enrolment was up from 1850 to 1920.", "The hall holds from 1850 to 1920.", "It surged from 1850 to 1900.", "They expanded it from 1850 to 1900.", "It recovered from 1850 to 1900.",
    "They moved from 1850 to 1900.", "It was raised from 1850 to 1900.", "The population was between 1850 and 1900.", "Attendance is down from 1920 to 1850.", "It ran between 1250 and 1870.",
])
def test_a_quantity_without_a_comma_is_never_read_as_a_year(text):
    fix = " ".join(f for _, f in say_problems(text))
    assert "comma" in fix
    assert say_problems(re.sub(r"\b(1)(\d{3})\b(?!,)", r"\1,\2", text.replace("In 1990", "In May"))) == []
    if "of them" not in text:
        assert "the year 1" in fix and say_problems(re.sub(r"(?<!In )\b(1\d{3})\b", r"the year \1", text)) == []


@pytest.mark.parametrize("text", ["It ran from 1914 to 1918.", "By 1990 the number had fallen to 4,550.", "The war lasted from 1914 to 1918.", "Between 1914 and 1918, prices rose.", "It was built between 1939 and 1945.", "The bridge that stood here between 1939 and 1945 was wooden.", "It dates from 1890.", "The problem there was that my list dated from 2019.", "It looked like this in around 1890.",
                                  "The mill closed, and by 1990 it was a museum.", "The number fell until 1990.", "It fell in 1990."])
def test_a_clear_year_still_passes(text):
    assert say_problems(text) == []


def test_messages_do_not_mislead():
    (message, fix), = say_problems("In 1960 Britain changed.")
    assert "comma" in fix and "1960, Britain" in fix and say_problems("In 1960, Britain changed.") == []
    for text in ("Call 020 7946 0018.", "It's 07700 900123.", "Ring 07700900123."):
        fixes = " ".join(f for _, f in say_problems(text))
        assert "07700 900 123" in fixes and "with a comma" not in fixes, fixes


def test_a_code_that_looks_like_a_year_needs_read_as():
    for text in ("It ends in 1845.", "It's the one ending in 1998.", "It ended in 1845."):
        assert '"read_as"' in say_problems(text, before="Your card number, please.")[0][1]
    assert say_problems("It ends in 1845.", {"1845": "1-8-4-5"}) == []


SHORTENED = """\
200 ha | 5 yrs old | 5 yd | 5 deg | 100 kcal | 5 psi | 5 ins long | Mon to Fri | Sept | On 5 Aug | Tel | Ext | Hwy | on Sat | on Wed | the 5 Mar show | on Sun | Thurs | approx | 5 zorp | 5 blit | 5 zorpels | 5-blit | 5 Kbo | zorp | Kbo | 5 D
£5 zorp | 2.5 blit | 5 tpm | 12 Dec | temp | info for Jan | the Gen | St. | in Oct | 3 vols | ha"""


@pytest.mark.parametrize("bad", [x.strip() for line in SHORTENED.splitlines() for x in line.split(" | ")])
def test_an_abbreviation_is_blocked_even_if_nobody_listed_it(bad):
    for frame in ("They said {} there.", "It was {}.", "Now, {}, then."):
        assert say_problems(frame.format(bad)), frame.format(bad)


def test_the_message_names_the_word():
    assert "「zorp」" in say_problems("He said zorp.")[0][0] and "「kcal」" in say_problems("It was 100 kcal.")[0][0]


def test_ordinary_short_words_pass():
    for text in ("The Sun is 5 light years away.", "York and Bath sat by the sea in May.", "He sat 5 men on a bus.", "Don't, she'd say, it's 5 o'clock.", "I'm sure they've 8 new keys.", "The co-worker re-read it.", "It's the 5th of May.",
                 "We need 14 Oak Road.", "“Go on,” said Tom. ‘Yes.’", "Ha, no way."):
        assert say_problems(text) == [], text


def test_the_words_of_the_set_itself_pass():
    plan = {"answers": [{"answer": "Zorp", "accepted": ["Blit"]}], "form": {"rows": [{"template": "Open Mon to Fri, 200 ha, {}"}]}}
    script = {"turns": [{"id": "t1", "text": "Ask Zorp."}, {"id": "t2", "text": "Ask Blit."}, {"id": "t3", "text": "It's Mon."}, {"id": "t4", "text": "It's 5 ha."}, {"id": "t5", "text": "It's 5 Zorp."}]}
    assert [m[:2] for m, _ in script_say_problems(script, plan)] == ["t2", "t3", "t4", "t5"]


def test_the_checker_sees_the_four_turns_before():
    turns = [{"id": f"t{i}", "text": text} for i, text in enumerate(["Your card number?", "Right.", "Yes.", "Fine.", "It's 4550.", "It's 4550."])]
    assert [m[:2] for m, _ in script_say_problems({"turns": turns})] == ["t5"]


def test_short_service_numbers_and_times_say_exactly_what_to_write():
    for text, fix in (("Call the NHS on 111.", "one one one"), ("Phone the police on 101.", "one zero one"), ("Ask for extension 214.", "two one four"), ("Call the 999 operator.", "nine nine nine"),
                      ("It's at 14:00.", "write 2 p.m."), ("It's at 7:00 a.m.", "write 7 a.m."), ("It's at 00:30.", "write 12:30 a.m."), ("It's at 19:30 p.m.", "write 7:30 p.m.")):
        (_, said), = say_problems(text)
        assert fix in said, text
    for text in ("Dial one one one.", "Extension two one four.", "It's at 2 p.m.", "It's at 7 a.m.", "It's at 12:30 a.m.", "The 999 homes.", "It has an extension 20 metres long.", "They built 101 homes."):
        assert say_problems(text) == [], text


def test_spelling_and_read_as_pass():
    assert say_problems("It's Halden, H-A-L-D-E-N.") == []
    assert say_problems("It's 1384 on the front.", {"1384": "1-3-8-4"}) == []
    assert say_problems("It's 8417263, so seventeen in the middle.", {"8417263": "84-17-263"}) == []
    assert say_problems("It's 1384 on the front.") and say_problems("It's 1384kg.", {"1384": "1-3-8-4"})


BLOCKED = """\
¥500 a day | $3,000 | €2.5 million | ₩500 | £2.5m | £300k | £12.5 | £0.50 | £.50 | £1.99p | £3,000-a-year | £2.5 million-a-year | £20-odd | £5 50 | £2 and a half million
£10 up to £20 million | £10 to around £20 million | £10 to £20 million | between £10 and 20 million | £10, or £20 to £30 million | £10 Million | £2.5 Million | £5-£10 | £5 – £10 | £1.5–2 million
two £5 notes | £4.99 strikes most of us | the £20 million allocated to it | the £3  ticket | that £2 million costs us | the £10 return | the £10 million Dr Hall raised | the £10 people pay
3200 bridges | the 1987 flood | 23 August, 1957 | 1500 BC | in 1450 homes | in 1450 wells | in 1450 men | between 1200 and 1500 people | from 1450 to 2,000 metres | by 2100 | 1995-1998 | 2019-20 | 2019/20
the total is 3250 | the number of visitors is 3250 | about 1995 | 30000 pieces | the total came to 32512 | a 2012 study | 300 000 people | 528 416 073 | 5 20 people | 12,34 | 1000th | 1,001st | 1,450kg
at 7.30 | 1.25 to 2 metres | 1.5 to 2,000 metres | a score of 4.3 | a magnitude of 6.5 | 2.5.1 | 2.5x | .5 metres | at 10.30 hours | 1.25 hours | 9.05 per day | 3.50 pounds | a 2.1 degree in history
00:30 | 14:00 | 24:15 | 7:30pm | 7:00 a.m. | 7am | 7 pm | 3:1 | 16:9
No. 5 | no. 5 | 5-10 minutes | 5 - 10 minutes | 5—10 minutes | 24/7 | 1/2 | 3 1/2 | 2½ | -5 degrees | −5 degrees | 5 x 3 | 5 × 3 | #5 | 4x4 | 10%% | 20°C
30mph | 30 mph | 5 km | 5-km run | 3 m | 6 mins | 50p | 5 oz | km/h | 5k | 10K
the 60s | the ’60s | under-16s | 1980s and 90s | 1st/2nd
Henry VIII | Elizabeth II | George V | World War II | Type II | CO2 | A4 | M25 | B12 | X4 | COVID-19 | Boeing 747-400 | 3D | MP3 | 4B | SW1A
NASA | GCSE | MSc | pH | Ph.D. students | I.D. card | e.g. this | etc. | approx. five | Prof. Hall | Fig. 3 | and/or | R&D | a & b | *very* | example.com | NOT
020 7946 0018 | +44 7700 900418 | 07700 900418 | call 999 | ring 101 for help | tom92@example.com | sm.kt@example.com | word–word | so… | 48\u00a0500 homes""".replace("%%", "%")


@pytest.mark.parametrize("bad", [x.strip() for line in BLOCKED.splitlines() for x in line.split(" | ")])
def test_what_is_not_sure_is_blocked(bad):
    for frame in ("They said {} there.", "So {}.", "Now, {}, then."):
        found = say_problems(frame.format(bad))
        assert found, frame.format(bad)
        assert all(message and fix for message, fix in found)


SUGGESTED = """\
£500 | 500 dollars | 4.5 per cent | 5,000 | £2.50 | £3 | £3,000 | fifty pence | 20 degrees Celsius | the 1960s | the sixties | under-sixteens | 5 to 10 minutes | from 1914 to 1918 | minus 5 degrees
half | two thirds | 24 hours a day | 2019 to 2020 | 7:30 | 7 a.m. | three to one | two point five point one | 07700 900 123 | zero four eight | 30 miles an hour | 50 pence | carbon dioxide | bus number 4
six point five | from 1995 to 1998 | 1,450 homes | in 1995, homes were cheap | the £3 ticket | at £3, it is cheap | the cake at £28 | the room at £45 or the one at £60 | an extra £50 on painting the fence | an extra £50, painting the fence | notes worth £5 | the £20 million that was spent | nine nine nine
in 1987 | twenty-one hundred | Henry the Eighth | the First World War | for example | a 5-kilometre walk | a score of eight point one | an hour and a quarter | an upper second | flat four B | S W one | £3.50 | a study in 2012 | the American space agency | £10 million | £10 million to £20 million
the 18th of June | from the 18th to the 20th of June | the flight on the 18th of June | in June, 18 people came"""


@pytest.mark.parametrize("good", [x.strip() for line in SUGGESTED.splitlines() for x in line.split(" | ")])
def test_every_suggested_form_passes(good):
    if good != "2019 to 2020":                         # 單獨一段沒有年份的證據，說明裡是配 from 用
        assert say_problems(f"They said {good}.") == [], good
    assert say_problems("It ran from 2019 to 2020.") == []


def test_the_message_says_how_to_rewrite():
    fixes = {bad: " ".join(fix for _, fix in say_problems(f"They said {bad} there.")) for bad in ("¥500", "£10 to £20 million", "3200 bridges", "the 1987 flood", "by 2150", "the 60s", "5 km")}
    assert "in words" in fixes["¥500"] and "£10 million to £20 million" in fixes["£10 to £20 million"]
    assert "3,200" in fixes["3200 bridges"] and "in 1987" in fixes["the 1987 flood"] and "twenty-one fifty" in fixes["by 2150"]
    assert "sixties" in fixes["the 60s"] and "kilometres" in fixes["5 km"]
    assert all(re.compile(p) for p, _, _ in HINTS)


def test_the_note_for_the_writer_only_shows_forms_that_pass():
    for good in ("1,450 homes", "2.5 million", "3.7 metres", "£10 million to £20 million", "at £4.99, it looks cheap", "a £10 deposit", "the £45 room", "the £2.5 million project", "£10 per person", "£10 a week", "the one at £60", "the £90 million that was set aside", "an extra fee of £10", "in 1987", "May 2010", "a study in 2012", "the flood of August 1987", "from 1914 to 1918", "between 1939 and 1945", "by the year 1850",
                 "from the year 1200 to the year 1500", "48,500", "4.5 per cent", "a score of eight point one", "an hour and a quarter", "£3", "£2.50", "£3,000", "£2.5 million", "£1450", "fifty pence", "the 1960s", "the sixties",
                 "extension two one four", "one one one", "under-sixteens", "kilometres", "carbon dioxide", "the American space agency", "Henry the Eighth",
                 "7:30", "7 a.m.", "the 23rd of May", "from the 23rd to the 25th of May", "the 23rd of May 2025", "an £8 fee", "an £11 bottle", "an 18-year-old", "a £1 coin", "a £100 fee", "07700 900 123", "5 to 10 minutes", "5-year-old"):
        assert good in SAY_NOTE and say_problems(f"It was {good}.") == []
    assert "By 1850, ..." in SAY_NOTE and say_problems("By 1850, homes were rare.") == [] and say_problems("Around 1850, trade grew.") == []
    assert "The number is 38165." in SAY_NOTE and say_problems("The number is 38165.") == []
    assert all(c in SAY_NOTE and say_problems(f"It is the {c}.") == [] for c in CAPS)


def test_it_checks_the_slices_that_are_really_recorded():
    """2,000 metres 在下一片，1995 那一片自己念得對。"""
    assert say_problems("It opened in 1995. 2,000 metres away, Mr. Hall watched. The number is 5218. People came.") == []


# ---- 日期、冠詞（#417） ----

@pytest.mark.parametrize("text, said", [
    ("It's the 18th of June.", "It's the eighteenth of June."),
    ("The 18th of June is free.", "The eighteenth of June is free."),
    ("He took the 18th of June flight.", "He took the eighteenth of June flight."),
    ("It runs from the 18th to the 20th of June.", "It runs from the eighteenth to the twentieth of June."),
    ("Choose the 18th and 19th of June.", "Choose the eighteenth and nineteenth of June."),
    ("Is it the 18th, 19th or 20th of June?", "Is it the eighteenth, nineteenth or twentieth of June?"),
    ("Come between the 18th and the 20th of June.", "Come between the eighteenth and the twentieth of June."),
    ("It opens on the 18th of June 2025.", "It opens on the eighteenth of June twenty twenty-five."),
    ("It runs from the 30th of June to the 2nd of July.", "It runs from the thirtieth of June to the second of July."),
    ("Not the 17th, the 18th.", "Not the seventeenth, the eighteenth."),
    ("The 70th?", "The seventieth?"),
    ("We're in room 5, the 20th of June.", "We're in room five, the twentieth of June."),
    ("In June, 18 people came.", "In June, eighteen people came."),
    ("In June 40 people came.", "In June forty people came."),
    ("There were 18 in June.", "There were eighteen in June."),
    ("You may 18 times out of 20.", "You may eighteen times out of twenty."),
    ("It opened in May 2010.", "It opened in May twenty ten."),
    ("In June 7:30 is still light.", "In June seven thirty is still light."),
    ("In June 18.5 metres fell.", "In June eighteen point five metres fell."),
    ("In June 1,450 people came.", "In June one thousand four hundred and fifty people came."),
    ("In June 18-year-olds travel free.", "In June eighteen-year-olds travel free."),
])
def test_a_date_said_in_full_passes(text, said):
    assert say_problems(text) == []
    assert words(spoken.say_numbers(spoken.prep(text))) == words(said)


@pytest.mark.parametrize("date", split("""\
18 June | June 18 | 18th June | the 18th June | June 18th | June the 18th | the 18 June flight | 18 to 20 June | 18th to 20th June | the 18th to 20th June | 18-20 June | June 18-20
18 and the 20th of June | 18th and the 20th of June | 18 of June | the 18 of June | 18th of June | 18 June 2025 | June 18, 2025 | 18 Jun | June 18 people | the 18th of June to 20 July | 8 June | 31 May"""))
def test_any_other_date_is_blocked(date):
    for text in (f"It was {date}.", f"In 1990, it was {date}, she said.", f"“{date[0].upper()}{date[1:]}”"):
        assert say_problems(text), text
    if date != "18 Jun":
        assert "the 18th of June" in " ".join(fix for _, fix in say_problems(f"It was {date}."))


@pytest.mark.parametrize("spoken_date, blocked", [("the 18th of June", False), ("18 June", True)])
def test_the_answer_keeps_its_own_form(spoken_date, blocked):
    answer = {"answer": "18 June", "accepted": []}
    assert find_in_text("date_equivalence", answer, f"So that's {spoken_date}, then.") and not find_in_text("date_equivalence", answer, "It's the 17th of June.")
    assert bool(say_problems(f"So that's {spoken_date}, then.")) == blocked


@pytest.mark.parametrize("right, rest", [("an", x) for x in split("£8 fee | £11 bottle | £18 ticket | £80 deposit | £8.50 ticket | £8 million project | 8-metre wall | 11-day trip | 18-year-old | 80 per cent rise | 8.5 metre wall | 11:30 start | 1800s house | 18th floor flat | 85-day trial")]
                         + [("a", x) for x in split("£1 coin | £100 fee | £1,100 deposit | £10 deposit | £7 ticket | 1 in 5 chance | 100-year lease | 1,100-year history | 0.5 per cent rise | 12-day trip | 1980s house | 9:00 start")])
def test_the_article_follows_how_the_number_is_said(right, rest):
    wrong = "a" if right == "an" else "an"
    for text in ("It was {} {}.", "“{} {},” she said."):
        cased = str.capitalize if text[0] == "“" else str
        assert say_problems(text.format(cased(right), rest)) == [], rest
        (message, fix), = say_problems(text.format(cased(wrong), rest))
        assert "a／an" in message and f'write "{cased(right)} {rest.split()[0]}' in fix


@pytest.mark.parametrize("noun", "building letter car house book ship boat record article visitor metre".split())
@pytest.mark.parametrize("number", ["1870", "1845", "1923", "2000", "1100"])
def test_a_bare_year_or_quantity_after_an_article_is_blocked(number, noun):
    for article in ("a", "an", "A", "An"):
        text = f"{article} {number} {noun} was here." if article[0] == "A" else f"It was {article} {number} {noun}."
        (message, fix), = say_problems(text)
        assert "看不出是年份還是數量" in message and f"({article[0]} {int(number):,})" in fix and f"built in {number}" in fix and 'write "a' not in fix.lower(), text


@pytest.mark.parametrize("text, said", [
    ("It has a 1,870-seat hall.", "It has a one thousand eight hundred and seventy-seat hall."),
    ("Write a 2000-word essay.", "Write a two thousand-word essay."),
    ("It's a 1,870 metre track.", "It's a one thousand eight hundred and seventy metre track."),
    ("It's a building from the year 1870.", "It's a building from the year eighteen seventy."),
    ("The hall was built in 1870.", "The hall was built in eighteen seventy."),
])
def test_the_way_out_of_a_bare_year_or_quantity_passes(text, said):
    assert say_problems(text) == [] and words(spoken.say_numbers(spoken.prep(text))) == words(said)


def test_a_letter_or_a_code_is_not_an_article():
    for text in ("She got Grade A 8 times.", "It's an extra £8.", "Is it bus A? 8 people asked.", "It's a mid-18th-century house.", "He is a B-A-L-E, not a 07700 900 418."):
        assert not [m for m, _ in say_problems(text) if "a／an" in m], text


# ---- 接到骨架、寫稿說明、驗證 ----

def test_every_section_gets_the_flag_and_the_note(tmp_path):
    for n, topic in enumerate(("hotel-booking", "museum-visit", "essay-feedback", "infant-language"), 1):
        out = tmp_path / f"s{n}"
        assert run_step(step_by_name("draw"), {"args": [], "flags": {"seed": "3", "section": str(n), "out": str(out)}, "content": C}) == 0, topic
        assert load(out, "skeleton.json")["say_rules"] == SAY_RULES


def _set(text=None, rules=True):
    _, topics, recipes, profile = pick_section(C, "infant-language")
    sk = {**draw(3, topics, recipes, profile, variant_id="bilingual-children"), "ielts_section": 4, "locale": {"country": "GB", "host": "A"}}
    if rules:
        sk["say_rules"] = 1
    plan = assemble_plan(sk, reply(sk), "s")
    script = {"set_id": "s", **script_reply(plan)}
    if text:
        script["turns"][0]["text"] += f" {text}"
    result = validate(sk, plan, script, build_paper(topics[0], plan), topics[0], recipes, profile)
    return sk, plan, topics[0], profile, [i for i in result["issues"] if i["level"] == "block"]


def test_v29_only_runs_when_the_skeleton_asks_for_it():
    assert _set()[-1] == [] and _set("It cost £10 Million.", rules=False)[-1] == [] and _set("Come on 18 June with a £11 bottle.", rules=False)[-1] == []
    issue, = _set("It cost £10 Million.")[-1]
    assert issue["rule"] == "V29" and "t1" in issue["message"] and "small letters" in issue["message"]


def test_the_note_is_added_only_for_new_sets():
    sk, plan, topic, profile, _ = _set()
    plain = build_script_prompt(topic, plan, profile)
    assert build_script_prompt(topic, plan, profile, {"slots": []}) == plain and SAY_NOTE not in plain
    assert build_script_prompt(topic, plan, profile, sk) == f"{plain.rstrip()}\n\n{SAY_NOTE}\n"


def test_a_doubtful_form_is_rewritten_with_the_reason(tmp_path, fake):
    d = new_set(tmp_path)
    sk = load(d, "skeleton.json")
    good = script_reply(assemble_plan(sk, reply(sk), d.name))
    bad = json.loads(json.dumps(good).replace("48,500 recordings", "48,500 recordings, at £10 to £20 million,"))
    assert bad != good
    fake.queue(put(tmp_path / "r" / "p.json", reply(sk)), put(tmp_path / "r" / "s1.json", bad), put(tmp_path / "r" / "s2.json", good))
    log = []
    assert run_stages(d, C, until="validate", flags={"text": "claude"}, out=log.append) == 0, "\n".join(log)
    prompts = [c["prompt"] for c in fake.calls()]
    assert SAY_NOTE in prompts[1] and "V29" in prompts[2] and "give both amounts their size (£10 million to £20 million)" in prompts[2]


def test_problems_name_the_turn():
    script = json.loads('{"turns": [{"id": "t1", "text": "Fine."}, {"id": "t2", "text": "It is 5 km."}]}')
    (message, fix), = script_say_problems(script)
    assert message.startswith("t2 ") and fix.startswith("t2: ")


# ---- 金額念 pound 還是 pounds（第三輪） ----

SURE_POUND = """\
the £10 deposit | the £2.5 million project | a £10 deposit | a £60 one | a £10 all-day ticket | a £20 return ticket | the £3 bus fare | the £25 tickets | the £35 annual membership | the £20 million government grant
your £45 room | each £10 ticket | a separate £3 ticket | the full £10 fee | the £4.50 ticket | the £2.5-million bridge | a £2.5-million repair"""
SURE_POUNDS = """\
£10 today | £10 per person | £10 a week | £5 each | £10 more | £10 extra | £10 off | £10 cheaper | £10 altogether | £10 last week | the £20 million spent on it | the £90 million that was set aside
the £12 applies to it | the £10 is paid | the £5 for lunch | the £20 million the council gave | for every £10 spent | an extra £10 per night | a further £2 million a year | the £90 million a year that it costs | £4 million restoring the canal | £10 million annually"""
UNSURE = """\
the £90 million set aside for it | the £60 one | the £18 one had it | the £2 million going to it | the £2 million coming from it | the £2 million available for it | the £5 shown on it
the £10 one-day ticket | the £10 all-day ticket | the £10 last-minute ticket | the £10 extra fee | the £10 total cost | the £10 cost us | the £10 return | the £20 million lost treasure
£25 tickets | £3 bus fare | £10 extra fee | £10 all day ticket | £5 each way fare | £20 last minute ticket | £5 down payment | £10 weekly ticket | £10 per person fee | the £10 per person charge | a £10 per person charge
a £10 to £15 ticket | the £10 or £15 ticket | the £20 million bridge builders received | the £10 a day habit | the £10 visitors book | £20-note | the £20-note | £2.5-million repairs | the museum's £20 million wing | two £5 notes | the £10 Hall ticket | the £45 room or the £60 | the £45 room, not the £60 on the left | the £45 or the £60 room | the £45 or £60 room | the £10 and the £15 ticket | the £45, not the £60 room | the £45 rather than the £60 room
the £2 million instead of the £5 million bridge | their £45 or a £60 room | the £4.50 versus the £6 ticket | a separate £10 or the £15 ticket"""


@pytest.mark.parametrize("unit, phrase", [("pound", x) for x in split(SURE_POUND)] + [("pounds", x) for x in split(SURE_POUNDS)])
def test_a_sure_amount_passes_with_the_right_unit(unit, phrase):
    for text in (f"They paid {phrase}.", f"In 1990, it was {phrase}, she said.", f"“{phrase[0].upper()}{phrase[1:]}”"):
        assert say_problems(text) == [], text
        assert re.findall(r"pounds?", spoken.say_numbers(spoken.prep(text))) == [unit], text


@pytest.mark.parametrize("phrase", split(UNSURE))
def test_an_unsure_amount_is_blocked_with_a_way_out(phrase):
    for text in (f"They paid {phrase}.", f"In 1990, it was {phrase}, she said."):
        assert any("£45 room" in fix or "£20 note" in fix or "price as" in fix for _, fix in say_problems(text)), text


@pytest.mark.parametrize("text, said", [
    ("Of the £90 million set aside for the railway, almost a third was spent on land.", None),
    ("Would you prefer the £45 room at the back or the £60 one overlooking the garden?", None),
    ("But the £18 one had much better reviews, didn't it?", None),
    ("Would you prefer the £30 membership or the £45 one?", None),
    ("Retailers know that the £50 shirt is there mainly to sell the £28 one.", None),
    ("The £45 bottle is mainly there to make the £22 one look reasonable.", None),
    ("Is that £45 a night?", "Is that forty-five pounds a night?"),
    ("It costs £10 today.", "It costs ten pounds today."),
    ("A fee of £90 million was paid.", "A fee of ninety million pounds was paid."),
    ("Prices run from £5 to £20.", "Prices run from five pounds to twenty pounds."),
    ("The £45 room at the back is quieter.", "The forty-five pound room at the back is quieter."),
    ("You find a £1 coin.", "You find a one pound coin."),
])
def test_the_sentences_from_the_acceptance_report(text, said):
    if said is None:
        assert say_problems(text)
    else:
        assert say_problems(text) == [] and words(spoken.say_numbers(spoken.prep(text))) == words(said)


@pytest.mark.parametrize("word", sorted(_PRICED))
def test_every_listed_noun_is_read_as_pound(word):
    for amount, said in (("£10", "ten pound"), ("£4.50", "four pound fifty"), ("£2.5 million", "two point five million pound")):
        for owner in ("the", "a separate", "your"):
            text = f"Look at {owner} {amount} {word}."
            assert say_problems(text) == [] and f"{said} {word}" in spoken.say_numbers(spoken.prep(text)), text


@pytest.mark.parametrize("answer", [True, False])
def test_the_check_does_not_follow_the_reader_when_it_is_wrong(monkeypatch, answer):
    monkeypatch.setattr(spoken, "money_as_adjective", lambda *_, **__: answer)
    wrong = SURE_POUNDS if answer else SURE_POUND.replace("the £2.5-million bridge | ", "")
    for phrase in split(wrong):
        assert any("£45 room" in fix for _, fix in say_problems(f"They paid {phrase}.")), phrase


ACTIVITIES = sorted({w for w in _PRICED | _PRICED_KIND if w.endswith("ing") and w != "wing"} | set("building painting training heating saving funding covering cleaning parking booking swimming washing repairing restoring".split()))


@pytest.mark.parametrize("word", ACTIVITIES)
def test_an_activity_after_an_amount_is_never_taken_for_the_thing_it_buys(word):
    assert word not in _PRICED
    for owner in ("an extra", "a further", "another", "an additional", "their first", "the", "that"):
        for amount in ("£50", "£200,000", "£4.50", "£20 million"):
            for after in ("the fence", "a new wall", "new walls", "flood defences", "tickets", "house", "it", "for others"):
                text = f"They spent {owner} {amount} {word} {after}."
                assert say_problems(text) or "pounds" in spoken.say_numbers(spoken.prep(text)), text
    assert say_problems(f"It is a £2 million {word} project.") == [] and "million pound " in spoken.say_numbers(spoken.prep(f"It is a £2 million {word} project."))


def test_a_fee_for_an_activity_and_a_plain_spending_still_pass():
    for text, unit in (("Pay the £10 parking fee.", "ten pound parking"), ("There's a separate £5 booking charge.", "five pound booking"), ("It is a £2 million building.", "two million pound building"),
                       ("They spent £2 million building a wall.", "two million pounds building")):
        assert say_problems(text) == [] and unit in spoken.say_numbers(spoken.prep(text)), text


WRONG_IN_REVIEW = """\
He made an extra £50 painting the fence.
The council spent a further £200,000 building a new wall.
The council spent a further £20 million building flood defences.
For an extra £10 breakfast is included.
For an extra £3 dessert is included.
For an extra £20 upgrade to a sea view.
Did the £500 fund the whole trip?
Would another £5 million fund the final stage?
We made another £200 gift wrapping.
Will the extra £2 million house more families?
They raised another £400 house to house.
The £10 station staff paid was refunded.
The £2 million hospital trusts saved was reinvested.
The £2 million museum staff raised was spent.
The £2 million school lost was found.
For the £10 breakfast is included.
For the £20 upgrade to a sea view.
For the £20 tickets are included.
The £500 tickets raised went on tea.
For the £15 drink as much as you like.
Did the £500 fund you for a week?
What would the £500 fund first?
Every £10 ticket sales bring in helps.
The £10 car washing raised went on tea.
The £20 book a room for two.
They need the £20 park their car."""


@pytest.mark.parametrize("text", WRONG_IN_REVIEW.splitlines())
def test_a_noun_that_is_really_a_subject_or_a_verb_is_blocked(text):
    assert say_problems(text) or "pounds" in spoken.say_numbers(spoken.prep(text)) and " pound " not in spoken.say_numbers(spoken.prep(text))


NEXT_WORDS = ("the", "a", "its", "their", "me", "it", "you", "more", "all", "staff", "trusts", "wrapping", "three")


@pytest.mark.parametrize("noun", sorted(_PRICED))
def test_every_listed_noun_needs_proof_after_it(noun):
    for owner in ("an extra", "another", "a further", "their first", "the extra"):
        for amount in ("£10", "£2 million"):
            assert say_problems(f"They paid {owner} {amount} {noun}."), noun
    for word in NEXT_WORDS:
        if word != "you" or noun in _VERB_TOO:
            assert say_problems(f"They know the £10 {noun} {word} thing."), (noun, word)


def test_two_amounts_without_an_owner_still_pass():
    for text in ("It is an extra £10 to £15 per night.", "It is £10 or £20.", "Prices run from £5 to £20.", "It cost £10 million to £20 million.", "Of the £10 million, £2 million was lost.", "I paid £10 and the £15 ticket was free.", "The £45 room or the £60 suite?"):
        assert say_problems(text) == [], text


@pytest.mark.parametrize("text", """I'd pick the £45 over the £60 room.
Most people choose the £10 over the £15 ticket.
Is it the £45 or maybe the £60 room?
Is it the £45, or perhaps the £60 room?
The £45 but not the £60 room has a view.
I want the £45, but not the £60 room.
Is the £45 as good as the £60 room?
The £45 is not quite as good as the £60 room.
We chose the £2 million over the £5 million bridge.
I'd pick their £45 over a £60 shampoo.""".splitlines())
def test_an_amount_compared_with_a_later_thing_is_blocked(text):
    assert say_problems(text), text


def test_a_later_amount_does_not_block_a_clear_one():
    for text in ("The £45 room is as good as the £60 suite.", "The £20 million that was spent on the £5 million bridge was a grant.", "We paid another £50 on top of the £100 deposit.", "It was an extra £10 on top of the £45 fee.",
                 "Of the £90 million, £20 million went on the £5 million bridge.", "I'd pick the room at £45 over the one at £60.", "They spent the £10. Then the £15 ticket was free."):
        assert say_problems(text) == [], text


def test_a_pass_is_a_thing():
    for text in ("With the £20 pass, you get tea.", "Does the £20 pass include tea?", "You could have the £20 pass, which lasts a day.", "Those of you with the £21 pass should wait here."):
        assert say_problems(text) == [] and " pound pass" in spoken.say_numbers(spoken.prep(text)), text


def test_common_ways_to_go_on_after_the_thing_pass():
    for text in ("The £10 ticket is cheap.", "The £30 fee you mentioned is gone.", "The £45 room at the back is quieter.", "The £2 million grant that we won helped.", "Does the £10 ticket include tea?", "The £10 ticket covers tea.",
                 "The £90 million bridge took six years.", "The £25 tickets are gone.", "The £15 book sells well.", "The £20 deposit, which we return, is small.", "The £5 million project was delayed.", "A £10 breakfast the guests like.",
                 "The £10 ticket I bought is lost.", "We paid the £10 fee yesterday.", "Is there a £10 charge?", "I paid for the £45 room on Monday."):
        assert say_problems(text) == [] and " pound " in spoken.say_numbers(spoken.prep(text)), text


def test_thousands_decades_and_ranges_that_are_quantities():
    for text in ("1000s of people came.", "In the 1000s, it was small.", "1990s of them left.", "Visitors number between 1450 and 1500 each day.", "It attracts between 1450 and 1500 each day.", "It moved from 1450 to 1500 a week."):
        assert say_problems(text), text
    for text in ("The early 1990s of course were hard.", "Thousands of people came.", "It attracts between 1,450 and 1,500 each day."):
        assert say_problems(text) == [], text


def test_roman_numerals_in_the_middle_of_a_sentence():
    for text in ("World War I ended.", "King George I offered it.", "The Mark V was fast.", "In Part I we saw it.", "Read Chapter X again."):
        assert any("羅馬" in m for m, _ in say_problems(text)), text
    for text in ("Can I go?", "When I left, I ran.", "I told Mark that I agreed.", "Mark, I think so.", "I told George I'd go.", "Mark one was fast."):
        assert say_problems(text) == [], text


def test_hedges_before_a_bigger_amount():
    for text in ("It cost £10 all the way up to £20 million.", "It cost £10 right up to £20 million."):
        assert say_problems(text), text


def test_every_unit_the_reader_knows_is_in_the_word_list():
    prefixes = {"": "metre gram kilo tonne ton pound ounce litre pint gallon second minute hour day week month year decade hectare acre degree calorie knot decibel hertz watt joule volt pascal mile yard micron".split(),
                "kilo": "metre gram calorie hertz watt joule volt pascal".split(), "centi": ["metre"], "milli": "metre gram litre second".split(), "micro": "metre gram".split(),
                "nano": ["metre"], "mega": "hertz watt joule volt pascal".split(), "giga": "watt joule volt".split()}
    units = {f"{p}{u}" for p, names in prefixes.items() for u in names}
    units |= {u if u.endswith("hertz") else f"{u}s" for u in units} | {"foot", "feet", "inch", "inches", "century", "centuries", "square", "cubic", "wolves", "knives", "hooves"}
    assert units - WORDS == set()
    assert say_problems("It is an 8.4-tonne satellite.") == [] and say_problems("It was 5 millimetres thick.") == []
