"""#421：意思一樣的寫法要收。次數由程式補；審稿 info 級、盲答寫出沒收的寫法問 AI，錄音沒說過的只列報告，拿不準就停下等人。"""
import json
import shutil

import pytest

from src import orchestrator
from src.content import load_content
from src.core.answer import NUMBER_WORDS, TIMES_RULE, article_variants, full_key, matches_answer
from src.core.meta import load_meta
from src.core.report import build_report
from src.steps.ai_review import build_ai_review_prompt
from src.steps.answer_fix import _doubts, _numbers, _rule, _same_answer, build_prompt, fix_answers, read_fixes, unlisted

from .test_ai_review import ok_response
from .test_auto import cli
from .test_run import FIX, stamp_ready

TWO = "Write NO MORE THAN TWO WORDS AND/OR A NUMBER for each answer."


def word(text, *accepted, **more):
    return {"question_id": "q01", "answer": text, "accepted": list(accepted), "type": "word", "answer_policy": "exact_word", **more}


def paper_of(after="a month.", instruction=TWO):
    return {"title": "Form", "instruction": instruction, "rows": [{"label": "Visits", "inline": True, "parts": [{"text": "Visits about"}, {"blank": "q01"}, *([{"text": after}] if after else [])]}]}


def accepted(a, paper=None, **more):
    return full_key({"answers": [a]}, paper or paper_of(), {}, **more)["answers"][0]["accepted"]


# ---- 次數：程式自動收 ----

@pytest.mark.parametrize("a", [word("three times"), word("3 times"), word("Three times", "3 times")])
def test_a_count_is_right_in_words_or_digits_with_or_without_times(a):
    key = {**a, "accepted": accepted(a)}
    for given in ("three times", "3 times", "three", "3", "Three", "3 Times."):
        assert matches_answer("exact_word", given, key), given
    for given in ("third", "thirteen", "four", "3rd", "13", "times", "the three", "a three", "three months"):
        assert not matches_answer("exact_word", given, key), given


def test_the_ai_sees_the_same_forms():
    assert accepted(word("three times"), articles=False) == ["3 times", "3", "three"]


@pytest.mark.parametrize("n, spelled", [*[(v, w) for w, v in NUMBER_WORDS.items() if v], (21, "twenty-one"), (30, "thirty"), (45, "forty-five"), (99, "ninety-nine")])
def test_every_count_gets_exactly_four_forms(n, spelled):
    four = {f"{spelled} times", f"{n} times", spelled, str(n)}
    for given in (f"{spelled} times", f"{n} times"):
        assert {given, *accepted(word(given))} == four


@pytest.mark.parametrize("after", ["a week.", "per day", "each year", "every month", "A Month", "a month, bills not included.", "a week (on average)", "a week - mostly mornings", "a month ."])
def test_period_words_after_the_gap(after):
    assert "three" in accepted(word("three times"), paper_of(after))


@pytest.mark.parametrize("after", ["", ".", "in total.", "a visit", "a weekend", "a week-long course", "a month's course", "a month’s course", "a year ago.", "a day trip", "a week or so", "a month/year", "a school year", "a week on average", "and a month later", "monthly"])
def test_without_a_period_right_after_the_gap_nothing_is_added(after):
    assert accepted(word("three times"), paper_of(after)) == []


@pytest.mark.parametrize("a", [word("twice", "two times", "2 times"), word("once"), word("three visits", "three times"), word("the third time"),
                               {**word("three times"), "answer_policy": "number_word"}])
def test_only_a_count_in_the_answer_itself_is_extended(a):
    assert not {"two", "2", "one", "1", "three", "3"} & set(accepted(a))


@pytest.mark.parametrize("wrong", ["four times", "4 times", "four", "twice"])
def test_the_wrong_count_is_never_added(wrong):
    a = word("three times", wrong_value=wrong)
    key = {**a, "accepted": accepted(a)}
    assert matches_answer("exact_word", "three", key) and not any(matches_answer("exact_word", x, key) for x in ("four", "4", "four times", "two", "2", "twice"))


@pytest.mark.parametrize("wrong", ["three", "3", "3 times"])
def test_nothing_is_added_when_the_wrong_value_differs_only_by_times(wrong):
    assert accepted(word("three times", wrong_value=wrong)) == []


def test_counts_stay_within_the_word_limit():
    one = paper_of(instruction="Write NO MORE THAN ONE WORD AND/OR A NUMBER for each answer.")
    assert accepted(word("3 times"), one) == ["3", "three"]
    assert accepted(word("106 times")) == ["106"]
    assert accepted(word("one hundred and six times")) == ["106 times", "106"]


def test_numbers_never_get_an_article():
    assert article_variants("three", 2) == article_variants("three times", 3) == []


# ---- 程式把關 ----

@pytest.mark.parametrize("form, a, same", [
    ("at lunchtime", word("lunchtime"), True), ("lunch time", word("lunchtime"), True), ("at lunch time", word("lunchtime"), True),
    ("card", word("credit card"), True), ("neighborhood shop", word("neighbourhood"), True),
    ("online tutor", word("teacher", "tutor"), True),
    ("cash", word("credit card"), False), ("bank card", word("credit card"), False),
    ("three", word("three times"), True), ("3", word("three times", "3 times"), True),
    ("third", word("three times"), False), ("thirteen", word("three times"), False), ("four times", word("three times"), False), ("times", word("three times"), False),
    ("three weeks", word("three times", "3 times", "3", "three"), False), ("3 months", word("three times", "3 times", "3", "three"), False),
    ("three visits", word("three times", "three"), False), ("3", word("three times"), True), ("3 times", word("three times"), True), ("three people", word("three"), True),
    ("two", word("twice", "two times"), False), ("platform 4", word("platform"), False), ("floor", word("third floor"), False), ("third floor", word("floor"), False),
])
def test_a_form_must_share_its_words_and_numbers_with_the_key(form, a, same):
    assert _same_answer(form, a) is same


def test_numbers_are_compared_by_value():
    assert _numbers("twenty-one times") == _numbers("21 times") == ["21"]
    assert _numbers("one hundred and six") == ["106"] and _numbers("3rd floor") == ["3rd"] and _numbers("twice") == []


def rule(said, form, a, limit=2):
    return _rule(form, a, {"turns": [{"text": x} for x in ([said] if isinstance(said, str) else said)]}, limit)[0]


@pytest.mark.parametrize("said, form, a, result", [
    ("my neighbours told me", "my neighbors", word("neighbours"), "ok"),          # s1-library-0012
    ("my neighbors told me", "my neighbours", word("neighbors"), "ok"),
    ("about three times a month", "3 times", word("three times"), "ok"), ("21 people", "twenty-one people", word("people"), "doubt"),
    ("the third time", "3", word("three times"), "declined"), ("three times", "3rd", word("three times"), "declined"), ("thirteen", "3", word("three times"), "declined"),
    ("send me a voicemail", "voice mail", word("voicemail"), "ok"), ("leave a voice mail", "voicemail", word("voice mail"), "ok"),
    ("leave a voice-mail", "a voicemail", word("voice mail"), "ok"), ("a neighbour hood", "neighborhood", word("neighbour hood"), "ok"),
    ("use my voice, mail is slow", "voicemail", word("voice mail"), "declined"), ("my voice and mail", "voicemail", word("voice mail"), "declined"),
    ("mail voice", "voicemail", word("voice mail"), "declined"), ("a voicemail", "voice box", word("voicemail"), "declined"), ("room 1 4", "14", word("room 1"), "declined"),
    ("voicemail, no, email", "voice mail", word("email", wrong_value="voicemail"), "never"),
    ("the continental, please", "continental breakfast", word("continental"), "declined"),
    ("four times, no, three times", "4 times", word("three times", wrong_value="four times"), "never"),
])
def test_spelling_and_digits_count_as_spoken(said, form, a, result):
    assert rule(said, form, a) == result


@pytest.mark.parametrize("said, form, a, result", [
    ("Probably twice a month.", "two times", word("twice"), "declined"), ("Just once.", "one time", word("once"), "declined"), ("I enjoy cookery.", "cooking", word("cookery"), "declined"),
    ("By post, please.", "mail", word("post"), "declined"),
    ("Just once, at one of the desks, every time.", "one time", word("once"), "declined"),       # 同一輪各說過，沒連在一起
    (["Just once.", "One moment.", "Next time."], "one time", word("once"), "declined"),        # 在別輪各說過
    ("Twice. I came at two. Times have changed.", "two times", word("twice"), "declined"),       # 換句了
    ("Twice, the last two times.", "two times", word("twice"), "doubt"), (["Twice.", "The last two times?"], "2 times", word("twice"), "doubt"),
    ("Twice, for 2 weeks.", "2", word("twice"), "declined"), ("Once, on platform 1.", "1", word("once"), "declined"),       # 只有數字：說過 2 不等於說過次數
    ("I'm a tutor, a few evenings, online.", "online tutor", word("tutor"), "ok"), (["I'm a tutor.", "Is that online?"], "online tutor", word("tutor"), "declined"),
    ("A large, comfortable room.", "large comfortable", word("quiet"), "doubt"),
])
def test_a_form_counts_as_said_only_within_one_turn(said, form, a, result):
    assert rule(said, form, a) == result


SPELLINGS = """licence license, licensed licenced, tyre tire, cheque check, chequebook checkbook, practice practise, yoghurt yogurt, storey story, storeys stories, kerbside curbside,
draught draft, socialising socializing, hospitalised hospitalized, urbanisation urbanization, fertiliser fertilizer, moustache mustache, chilli chili, artefact artifact, sulphur sulfur,
archaeology archeology, omelette omelet, moulding molding, flavouring flavoring, watercolours watercolors, councillor councilor, harbourside harborside, fibreglass fiberglass,
centrepiece centerpiece, catalogue catalog, metre meter, disc disk, judgement judgment, doughnut donut, instalment installment, jeweller jeweler, ageing aging, cosy cozy, woollen woolen,
enquiry inquiry, enquiries inquiries, mollusc mollusk, sceptic skeptic, sceptical skeptical, pyjama pajama, manoeuvre maneuver, manoeuvres maneuvers, chequer checker, chequered checkered,
axe ax, liquorice licorice, whisky whiskey, whiskies whiskeys, ochre ocher, meagre meager"""


@pytest.mark.parametrize("pair", SPELLINGS.replace("\n", " ").split(", "))
def test_both_spellings_count_as_said(pair):
    gb, us = pair.split()
    for said, form in ((gb, us), (us, gb)):
        assert rule(f"It was my new {said}, actually.", form, word(said)) == "ok"
        assert rule(f"It was my new {said}, actually.", f"new {form}", word(said)) == "ok"


def test_the_other_spelling_of_the_trap_is_not_dropped_silently():
    assert rule("Not by cheque, by cash.", "check", word("cash", wrong_value="cheque")) == "doubt"
    assert rule("Not by cheque, by cash.", "cheque", word("cash", wrong_value="cheque")) == "never"


NAME = "It's Harlow, H-A-R-L-O-W. Harlow Road. My first name is Philip."


@pytest.mark.parametrize("said, form, a, result", [
    (NAME, "Harlowe", word("Harlow", type="name_spelled"), "declined"), (NAME, "Harlowe Road", word("Harlow Road", type="place"), "declined"),
    (NAME.replace("H-A-R-L-O-W", "right"), "Harlowe", word("Harlow", type="name_spelled"), "doubt"),                      # 沒拼
    (NAME, "Phillip Harlow", word("Philip Harlow", type="name_spelled"), "doubt"), (NAME, "Phillip", word("Philip", type="name_spelled"), "doubt"),      # 只拼了姓
    (NAME, "Harlow Rode", word("Harlow Road", type="place"), "doubt"), (NAME, "Harlowe Street", word("Harlow Road", type="place"), "doubt"),            # Road 沒拼
    (NAME, "Harlow", word("Harlow Road", type="place"), "ok"), (NAME, "Har low", word("Harlow", type="name_spelled"), "ok"),                         # 少寫、分開寫：照舊
    (NAME + " Not Marlow.", "Marlow", word("Harlow", type="name_spelled"), "doubt"),                                                          # 對話裡的另一個名字
])
def test_another_spelling_of_a_name_is_wrong_once_it_is_spelled_out(said, form, a, result):
    assert rule(said, form, a) == result


@pytest.mark.parametrize("said, form, a, result", [
    ("by post", "by post", word("post", "by post"), "known"), ("by post", "the post", word("post", "the post"), "known"),        # 冠詞寫法沒人說，但已經收了
    ("by post", "sent by post", word("post"), "declined"), ("by post", "?", word("post"), "never"),
    ("Harlow", "Harlowe", word("Harlow", type="name_spelled"), "doubt"), ("Kenwick", "Kenwick Road Station", word("Kenwick", type="place"), "doubt"),
    ("37 pounds", "37", {**word("37"), "answer_policy": "digits_only"}, "never"),
])
def test_what_is_never_declined(said, form, a, result):
    assert rule(said, form, a) == result


@pytest.mark.parametrize("form, a, why", [
    ("card", word("credit card", wrong_value="debit card"), "陷阱答案也可以這樣寫"),
    ("Monday", word("Monday morning", wrong_value="Monday afternoon"), "陷阱答案也可以這樣寫"),
    ("not vegetarian", word("vegetarian"), "多了否定的字"), ("don't smoke", word("smoke"), "多了否定的字"),
    ("ten", word("ten kilos"), "只剩數字，少了單位"), ("three", word("half past three"), "只剩數字，少了單位"), ("3", word("three times"), "只剩數字，少了單位"),
    ("two times", word("twice"), "和已收的寫法用字或數字對不上"),
])
def test_forms_that_could_be_wrong_are_never_added_by_the_program(form, a, why):
    assert why in _doubts(form, a) and _doubts(a["answer"], a) == []


# ---- 收集審稿和盲答寫出、清單沒收的寫法 ----

INFO = {"question_id": "q08", "category": "ambiguity", "severity": "info", "message": "A student who writes 'books' would be marked wrong.", "suggestion": ""}
WARN = {**INFO, "severity": "warn"}
CLASH = {"question_id": "q02", "category": "consistency", "severity": "block", "message": "The house number changes later.", "suggestion": ""}


def ready(tmp_path, blind=None, audio=False):
    """審稿前都最新的題組。blind：{題號: 盲答的欄位}。"""
    d = tmp_path / "s1-flex-0001"
    shutil.copytree(FIX / "set-sample", d)
    check = json.loads((d / "check.json").read_text())
    for a in check["answers"]:
        a.update((blind or {}).get(a["question_id"], {}))
    (d / "check.json").write_text(json.dumps(check))
    stamp_ready(d, load_content())
    if not audio:
        shutil.rmtree(d / "audio")
    return d


def test_every_unlisted_form_that_could_be_right_is_collected(tmp_path):
    d = ready(tmp_path, {"q08": {"answer": "books", "alternatives": ["course books", "the coursebooks", "novels", "library books", "mostly course books", 3]},
                         "q06": {"alternatives": ["Tuesday"]}, "q02": {"alternatives": ["62"]}})
    found, declined = unlisted(d, [])
    assert [(x["question_id"], x["form"]) for x in found] == [("q08", "books"), ("q08", "novels")]                      # 一個寫法一條
    assert [(x["forms"], x["why"]) for x in declined] == [(["library books"], "錄音沒說過"), (["mostly course books"], "超過字數上限（2 字）")]      # 不用問 AI
    others = [{**INFO, "question_id": "q02"}, {**INFO, "category": "naturalness"}, WARN]
    assert unlisted(d, [INFO, *others])[0] == [INFO, *found]              # 數字題、別的類別、warn 以上（本來就會處理）不收


def test_forms_already_in_the_key_are_not_sent_again(tmp_path):
    d = ready(tmp_path, {"q08": {"alternatives": ["books"]}, "q10": {"alternatives": ["the email", "e-mail"]}})
    (d / "answer_fix.json").write_text(json.dumps({"added": [{"question_id": "q08", "accepted": ["books"]}], "findings": []}))
    assert unlisted(d, []) == ([], [])


# ---- 整段：審稿 → 判斷 → 重審／停下 ----

def queue(fake, tmp_path, *bodies):
    files = []
    for n, body in enumerate(bodies):
        files.append(tmp_path / f"reply{n}.json")
        files[-1].write_text(json.dumps(body))
    fake.queue(*files, "FAIL")


def review(d, *findings):
    return {**ok_response(d), "findings": list(findings)}


def judged(side, *add, problem=1, reason="why it is hard"):
    return {"problem": problem, "fix_in": side, "add": list(add), "reason": reason}


def run(d, *more):
    return cli("run", d, "--text", "claude", "--until", "ai_review", *more)


def test_an_info_finding_is_added_then_reviewed_once_more_without_a_loop(tmp_path, fake):
    d = ready(tmp_path)
    queue(fake, tmp_path, review(d, INFO), {"fixes": [judged("answers", "books")]}, review(d, INFO), {"fixes": [judged("answers", "books")]})
    before = [(d / f).read_bytes() for f in ("plan.json", "script.json", "paper.json")]
    code, _, err = run(d)
    assert code == 0 and "補上：books" in err and len(fake.calls()) == 4
    assert read_fixes(d) == {"q08": ["books"]} and "review_blocked" not in load_meta(d)     # 沒被擋過，不用人確認
    assert [(d / f).read_bytes() for f in ("plan.json", "script.json", "paper.json")] == before
    assert build_report(d, load_content())["chain"]["ai_review"] == "ok"


def test_a_blind_form_is_added_whatever_the_reviewer_ruled(tmp_path, fake):
    d = ready(tmp_path, {"q08": {"answer": "books"}})
    queue(fake, tmp_path, review(d), {"fixes": [judged("answers", "books")]}, review(d))
    assert run(d)[0] == 0 and read_fixes(d) == {"q08": ["books"]} and len(fake.calls()) == 3


@pytest.mark.parametrize("blind, findings", [({}, [INFO]), ({"q08": {"alternatives": ["books"]}}, [])])
def test_unsure_stops_with_the_form_and_the_reason_until_accepted(tmp_path, fake, blind, findings):
    d = ready(tmp_path, blind)
    queue(fake, tmp_path, review(d, *findings), {"fixes": [judged("unsure", "books", reason="books is wider than course books")]})
    code, _, err = run(d)
    assert code == 1 and "拿不準" in err and "「books」" in err and "books is wider than course books" in err and "accept" in err
    assert not (d / "answer_fix.json").exists() and len(fake.calls()) == 2
    report = (d / "review-report.md").read_text(encoding="utf-8")
    assert "books is wider than course books" in report.split("## 曾被擋的意見")[1] and "→ 拿不準能不能收" in report
    code, _, err = run(d)
    assert code == 1 and "ai_review 卡住" in err and len(fake.calls()) == 2                   # 沒確認再跑：不花額度
    assert cli("accept", d, "ai_review", "--note", "不收")[0] == 0
    code, _, err = run(d)
    assert code == 0 and "ai_review 略過" in err and len(fake.calls()) == 2


def test_an_unsure_blocked_finding_stops_without_a_rewrite(tmp_path, fake):
    d = ready(tmp_path)
    queue(fake, tmp_path, review(d, WARN), {"fixes": [judged("unsure", "books")]})
    code, _, err = run(d)
    assert code == 1 and "「books」" in err and "why it is hard" in err and "重寫對話" not in err and len(fake.calls()) == 2
    assert len(load_meta(d)["review_blocked"]) == 1 and not (d / "answer_fix.json").exists()
    assert "why it is hard" in (d / "review-report.md").read_text(encoding="utf-8")
    assert cli("accept", d, "ai_review", "--note", "不收")[0] == 0
    assert run(d)[0] == 0 and len(fake.calls()) == 2


def test_a_form_the_program_doubts_counts_as_unsure(tmp_path, fake):
    d = ready(tmp_path)
    queue(fake, tmp_path, review(d, WARN), {"fixes": [judged("answers", "novels")]})          # 對話有說，但跟答案沒有共同的字
    code, _, err = run(d)
    assert code == 1 and "「novels」" in err and "用字或數字對不上" in err and len(fake.calls()) == 2


@pytest.mark.parametrize("reply", [judged("transcript"), judged("transcript", "books"), judged("answers", "course books"), judged("unsure", "course books"),
                                   judged("answers", "mostly course books"), judged("unsure", "all my library books")])
def test_an_info_finding_that_is_another_answer_changes_nothing(tmp_path, fake, reply):
    """判成別的答案、已經收了、超過字數：維持原樣，不重寫、不重審。"""
    d = ready(tmp_path)
    queue(fake, tmp_path, review(d, INFO), {"fixes": [reply]})
    code, _, err = run(d)
    assert code == 0 and "重寫" not in err and len(fake.calls()) == 2
    assert not (d / "answer_fix.json").exists() and "review_blocked" not in load_meta(d)


@pytest.mark.parametrize("body", [{"fixes": []}, {}, {"fixes": [judged("answers", "books", problem=7)]}, {"fixes": [judged("answers")]}, {"fixes": [judged("unsure")]}, {"fixes": [judged("maybe", "books")]}])
def test_without_a_usable_ruling_an_unlisted_form_waits_for_a_person(tmp_path, fake, body):
    d = ready(tmp_path, {"q08": {"alternatives": ["books"]}})
    queue(fake, tmp_path, review(d), body)
    code, _, err = run(d)
    assert code == 1 and "'books'" in err and read_fixes(d) == {} and len(fake.calls()) == 2
    assert cli("accept", d, "ai_review", "--note", "不收")[0] == 0 and run(d)[0] == 0


def test_a_problem_number_written_as_text_is_understood(tmp_path, fake):
    d = ready(tmp_path)
    queue(fake, tmp_path, review(d, INFO), {"fixes": [judged("answers", "books", problem="1")]}, review(d))
    assert run(d)[0] == 0 and read_fixes(d) == {"q08": ["books"]}


BIOLOGY = {**INFO, "question_id": "q09", "message": "'biology' would be marked wrong."}


def test_a_form_first_reported_after_the_automatic_round_waits_for_a_person(tmp_path, fake):
    d = ready(tmp_path)
    queue(fake, tmp_path, review(d, INFO), {"fixes": [judged("answers", "books")]}, review(d, BIOLOGY), {"fixes": [judged("answers", "biology")]})
    code, _, err = run(d)
    assert code == 1 and "「biology」（已自動補過一次）" in err and read_fixes(d) == {"q08": ["books"]} and len(fake.calls()) == 4
    assert cli("accept", d, "ai_review", "--note", "不收")[0] == 0 and run(d)[0] == 0


def test_a_form_first_reported_after_a_rewrite_is_still_added(tmp_path, monkeypatch, fake):
    d = ready(tmp_path, {"q08": {"alternatives": ["books"]}})
    (tmp_path / "review.json").write_text(json.dumps(review(d)))
    assert cli("assemble", "ai_review", d, tmp_path / "review.json")[0] == 0
    queue(fake, tmp_path, {"fixes": [judged("answers", "books")]})
    seen = []
    monkeypatch.setattr(orchestrator, "run_stages", lambda d, content, frm, until, flags, out: seen.append(flags) or 0)
    assert orchestrator._review_gate(d, load_content(), {"text": "claude", "review-rewritten": True}, lambda m: None) == 0
    assert read_fixes(d) == {"q08": ["books"]} and seen[0]["review-extra"] is True and "review-final" not in seen[0]


def test_a_form_that_could_be_added_waits_when_the_talk_stops_the_run(tmp_path, fake):
    d = ready(tmp_path)
    (tmp_path / "review.json").write_text(json.dumps(review(d, INFO, CLASH)))
    assert cli("assemble", "ai_review", d, tmp_path / "review.json")[0] == 0
    queue(fake, tmp_path, {"fixes": [judged("answers", "books")]})
    assert orchestrator._review_gate(d, load_content(), {"text": "claude", "review-rewritten": True}, lambda m: None) == 1
    assert not (d / "answer_fix.json").exists() and [x["question_id"] for x in load_meta(d)["review_blocked"]] == ["q02", "q08"]


def test_the_rounds_always_end(tmp_path, fake):
    """每次審稿都報新的寫法、AI 都說能補：最多審 4 次、判斷 4 次（這裡沒有對話問題，不會重寫）。"""
    d = ready(tmp_path)
    reports = [("q08", "books"), ("q09", "biology"), ("q07", "Northgate closest"), ("q03", "Road")]
    bodies = []
    for n, (q, form) in enumerate(reports):
        warn = [] if n == 0 else [{**WARN, "question_id": q, "message": f"{form} {n}"}]
        info = [{**INFO, "question_id": q, "message": f"{form} info {n}"}]
        bodies += [review(d, *warn, *info), {"fixes": [judged("answers", form, problem=i) for i in (1, 2)]}]
    queue(fake, tmp_path, *bodies)
    assert run(d)[0] == 1 and len(fake.calls()) == 8 and read_fixes(d) == {"q07": ["Northgate closest"], "q08": ["books"], "q09": ["biology"]}


def test_a_complaint_about_a_listed_form_waits_for_a_person(tmp_path, fake):
    """嫌清單收太寬：被擋的停下、不重寫；info 維持原樣（見 test_an_info_finding_that_is_another_answer_changes_nothing）。"""
    d = ready(tmp_path)
    queue(fake, tmp_path, review(d, WARN), {"fixes": [judged("unsure", "coursebooks", reason="the listed form is too loose")]})
    code, _, err = run(d)
    assert code == 1 and "「coursebooks」" in err and "too loose" in err and "重寫對話" not in err and len(fake.calls()) == 2


@pytest.mark.parametrize("a, after, told", [(word("six times", trap="none"), "a week.", True), (word("six times", trap="none"), ".", False), (word("twice", trap="none"), "a week.", False)])
def test_both_ai_steps_are_told_the_bare_count_is_right(tmp_path, a, after, told):
    plan, paper, script = {"answers": [a]}, paper_of(after), {"turns": [{"id": "t1", "speaker": "A", "text": "Six times a week."}], "evidence": []}
    (tmp_path / "script.json").write_text(json.dumps(script))
    files = {"plan.json": plan, "paper.json": paper, "script.json": script}
    assert (TIMES_RULE in build_ai_review_prompt(files.get, load_content(), tmp_path)) is told
    assert (TIMES_RULE in build_prompt([], full_key(plan, paper, {}, articles=False), script, paper)) is told


def declined_of(d):
    return [(x["question_id"], x["forms"], x["why"]) for x in load_meta(d)["stages"]["ai_review"].get("declined") or []]


@pytest.mark.parametrize("side", ["answers", "unsure"])
@pytest.mark.parametrize("finding", [INFO, WARN])
def test_a_form_nobody_says_goes_on_and_is_only_reported(tmp_path, fake, side, finding):
    d = ready(tmp_path)
    queue(fake, tmp_path, review(d, finding), {"fixes": [judged(side, "library book", "textbooks")]})
    code, _, err = run(d)
    assert code == 0 and "停下" not in err and "重寫" not in err and "照規則不收 2 個寫法，不用處理" in err and len(fake.calls()) == 2
    assert declined_of(d) == [("q08", ["library book", "textbooks"], "錄音沒說過")] and "review_blocked" not in load_meta(d) and read_fixes(d) == {}
    report = (d / "review-report.md").read_text(encoding="utf-8")
    (line,) = report.split("## 照規則不收（不用處理）\n")[1].split("\n\n")[0].splitlines()
    assert line == "- q08（標準答案 Course books）：library book、textbooks　→ 錄音沒說過" + ("（AI 拿不準：why it is hard）" if side == "unsure" else "")
    assert "## 不能打包" not in report and run(d)[0] == 0 and len(fake.calls()) == 2


@pytest.mark.parametrize("side, waits", [("answers", False), ("unsure", True)])
def test_a_listed_form_next_to_one_that_can_be_added_is_ignored(tmp_path, fake, side, waits):
    d = ready(tmp_path)
    queue(fake, tmp_path, review(d, INFO), {"fixes": [judged(side, "Course books", "books")]}, review(d))
    code, _, err = run(d)
    assert code == int(waits) and ("已經在答案清單裡" in err) is False and read_fixes(d) == ({} if waits else {"q08": ["books"]})


@pytest.mark.parametrize("side", ["answers", "unsure"])
def test_a_blocked_listed_form_waits_only_when_the_ai_is_unsure(tmp_path, fake, side):
    d = ready(tmp_path)
    queue(fake, tmp_path, {"fixes": [judged(side, "Course books", "books")]})
    fixed = fix_answers(d, [WARN], {"text": "claude"}, lambda m: None)
    assert [x["forms"] for x in fixed.unsure] == ([] if side == "answers" else [["Course books", "books"]])


def test_a_blind_misspelling_of_a_spelled_name_is_only_reported(tmp_path, fake):
    d = ready(tmp_path, {"q03": {"alternatives": ["Wittershem"]}})
    queue(fake, tmp_path, review(d))
    assert run(d)[0] == 0 and len(fake.calls()) == 1 and declined_of(d) == [("q03", ["Wittershem"], "錄音有拼出來，拼法不同")]


@pytest.mark.parametrize("side, forms, code", [("answers", ["Course books", "textbooks"], 0), ("unsure", ["Course books", "textbooks"], 1), ("answers", ["Course books"], 1)])
def test_a_listed_form_next_to_an_unsaid_one_only_stops_when_the_ai_is_unsure(tmp_path, fake, side, forms, code):
    d = ready(tmp_path)
    queue(fake, tmp_path, review(d, WARN), {"fixes": [judged(side, *forms)]})
    got, _, err = run(d)
    assert got == code and ("停下" in err) is bool(code) and "重寫" not in err and len(fake.calls()) == 2
    assert declined_of(d) == ([("q08", ["textbooks"], "錄音沒說過")] if "textbooks" in forms else [])
    assert WARN["message"] in (d / "review-report.md").read_text(encoding="utf-8").split("## AI 發現")[1]      # 整條不收，原意見還是看得到


def test_the_trap_answer_next_to_an_unsaid_form_still_stops(tmp_path, fake):
    d = ready(tmp_path)
    queue(fake, tmp_path, review(d, {**WARN, "question_id": "q06"}), {"fixes": [judged("answers", "Tuesday", "midweek")]})
    code, _, err = run(d)
    assert code == 1 and "程式不補 Tuesday：是陷阱答案" in err


def test_a_blind_form_nobody_says_is_reported_without_asking_the_ai(tmp_path, fake):
    d = ready(tmp_path, {"q08": {"alternatives": ["library books", "textbooks"]}})
    queue(fake, tmp_path, review(d))
    code, _, err = run(d)
    assert code == 0 and "照規則不收 2 個寫法" in err and len(fake.calls()) == 1
    assert declined_of(d) == [("q08", ["library books"], "錄音沒說過"), ("q08", ["textbooks"], "錄音沒說過")]


def test_declined_blind_forms_stay_when_the_ai_adds_more(tmp_path, fake):
    d = ready(tmp_path, {"q08": {"alternatives": ["library books"]}})
    queue(fake, tmp_path, review(d, WARN), {"fixes": [judged("answers", "textbooks")]})
    assert run(d)[0] == 0 and [x[1] for x in declined_of(d)] == [["library books"], ["textbooks"]]


def test_a_talk_problem_is_rewritten_even_if_nobody_says_the_form(tmp_path, fake, monkeypatch):
    d = ready(tmp_path)
    rewritten = []
    monkeypatch.setattr(orchestrator, "_rewrite_for_review", lambda d, content, flags, out, talk, next_flags, located: rewritten.append(talk) or 0)
    (tmp_path / "review.json").write_text(json.dumps(review(d, WARN)))
    assert cli("assemble", "ai_review", d, tmp_path / "review.json")[0] == 0
    queue(fake, tmp_path, {"fixes": [judged("transcript", "textbooks")]})
    assert orchestrator._review_gate(d, load_content(), {"text": "claude"}, lambda m: None) == 0
    assert rewritten == [[WARN]] and declined_of(d) == [] and len(load_meta(d)["review_blocked"]) == 1


def test_a_blocked_finding_with_said_and_unsaid_forms_still_waits_for_the_said_one(tmp_path, fake):
    d = ready(tmp_path)
    queue(fake, tmp_path, review(d, WARN), {"fixes": [judged("unsure", "books", "textbooks")]})
    code, _, err = run(d)
    assert code == 1 and "「books」" in err and "「books、textbooks」" not in err and declined_of(d) == [("q08", ["textbooks"], "錄音沒說過")]
    assert [f["question_id"] for f in build_report(d, load_content())["gate"]] == ["q08"] and len(load_meta(d)["review_blocked"]) == 1
    code, _, err = run(d)
    assert code == 1 and "ai_review 卡住" in err and len(fake.calls()) == 2


@pytest.mark.parametrize("blind, findings, shown", [({}, [INFO], INFO["message"]), ({"q08": {"alternatives": ["books"]}}, [], "books")])
def test_a_form_ruled_another_answer_is_listed_with_the_reason(tmp_path, fake, blind, findings, shown):
    d = ready(tmp_path, blind)
    queue(fake, tmp_path, review(d, *findings), {"fixes": [judged("transcript", reason="any books is another fact")]})
    code, _, err = run(d)
    assert code == 0 and "停下" not in err and "個寫法，不用處理" not in err                   # 不算進「照規則不收 N 個寫法」
    assert f"- q08（標準答案 Course books）：{shown}　→ AI 判成另一個答案，沒收：any books is another fact\n" in (d / "review-report.md").read_text(encoding="utf-8")
    assert not (d / "events.jsonl").exists() or '"redo": "declined"' not in (d / "events.jsonl").read_text(encoding="utf-8")


@pytest.mark.parametrize("finding", [INFO, WARN])
def test_adding_a_form_by_hand_works_from_the_stop_to_the_bundle(tmp_path, fake, finding):
    """停下 → 照 README 自己建只有 added 的 answer_fix.json → 重審 → accept → run 往下，打包讀得到。"""
    d = ready(tmp_path, audio=True)
    shutil.move(d / "audio", tmp_path / "audio")
    queue(fake, tmp_path, review(d, finding), {"fixes": [judged("unsure", "books")]})
    code, _, err = run(d)
    assert code == 1 and "要收某個寫法的話" in err and str(d / "answer_fix.json") in err
    assert "要收某個寫法的話" in run(d)[2]
    (d / "answer_fix.json").write_text(json.dumps({"added": [{"question_id": "q08", "accepted": ["books"]}]}))
    queue(fake, tmp_path, review(d))
    code, _, err = run(d, "--from", "ai_review", "--force")
    assert code == 1 and "這次審稿沒有再擋" in err and "Traceback" not in err
    assert cli("accept", d, "ai_review", "--note", "books 要收")[0] == 0
    assert run(d)[0] == 0 and read_fixes(d) == {"q08": ["books"]}
    shutil.move(tmp_path / "audio", d / "audio")
    code, _, err = cli("bundle", d, "--out", tmp_path / "out")
    assert "KeyError" not in err and code == 0, err
    q08 = next(a for a in json.loads(next((tmp_path / "out").rglob("set.json")).read_text())["answers"]["answers"] if a["question_id"] == "q08")
    assert "books" in q08["accepted"]


def test_a_form_added_by_hand_survives_the_next_automatic_one(tmp_path, fake):
    d = ready(tmp_path)
    (d / "answer_fix.json").write_text(json.dumps({"added": [{"question_id": "q08", "accepted": ["books"]}, {"question_id": "q08", "accepted": ["novels"]}]}))
    queue(fake, tmp_path, review(d, BIOLOGY), {"fixes": [judged("answers", "biology")]}, review(d))
    assert run(d, "--from", "ai_review", "--force")[0] == 0
    assert read_fixes(d) == {"q08": ["books", "novels"], "q09": ["biology"]}


def test_a_finding_next_to_a_declined_one_still_waits(tmp_path, fake):
    d = ready(tmp_path)
    other = {**WARN, "question_id": "q09", "message": "'biology' would be marked wrong."}
    queue(fake, tmp_path, review(d, WARN, other), {"fixes": [judged("answers", "textbooks"), judged("unsure", "biology", problem=2)]})
    assert run(d)[0] == 1 and [x["question_id"] for x in load_meta(d)["review_blocked"]] == ["q09"]


@pytest.mark.parametrize("fixes", [[], [judged("answers")], [judged("unsure")], [judged("maybe", "textbooks")], [judged("unsure", "textbooks")]])
def test_a_blind_form_the_ai_did_not_answer_is_never_let_through(tmp_path, fake, fixes):
    """問的是 books，AI 沒回到這個寫法（包括只列了別的、沒人說的寫法）：停下等人。"""
    d = ready(tmp_path, {"q08": {"alternatives": ["books"]}})
    queue(fake, tmp_path, review(d), {"fixes": fixes})
    code, _, err = run(d)
    assert code == 1 and "「books」（AI 沒有給有效的判斷）" in err and declined_of(d) == []


def test_one_form_added_and_another_unsure_reviews_again_then_waits(tmp_path, fake):
    d = ready(tmp_path, {"q09": {"alternatives": ["biology"]}})
    queue(fake, tmp_path, review(d, INFO), {"fixes": [judged("answers", "books"), judged("unsure", "biology", problem=2)]}, review(d))
    code, _, err = run(d)
    assert code == 1 and "「biology」" in err and read_fixes(d) == {"q08": ["books"]} and len(fake.calls()) == 3
    assert cli("accept", d, "ai_review", "--note", "不收")[0] == 0
    assert run(d)[0] == 0 and len(fake.calls()) == 3


def test_a_blocked_finding_and_an_info_finding_share_one_call(tmp_path, fake):
    d = ready(tmp_path, {"q09": {"alternatives": ["biology"]}})
    queue(fake, tmp_path, review(d, WARN), {"fixes": [judged("answers", "books"), judged("answers", "biology", problem=2)]}, review(d))
    code, _, err = run(d)
    assert code == 1 and "曾被擋的 1 條等你確認" in err and len(fake.calls()) == 3               # 被擋過的補完仍要人確認（#309）
    assert read_fixes(d) == {"q08": ["books"], "q09": ["biology"]}


def test_a_problem_found_after_adding_an_info_form_still_gets_its_own_round(tmp_path, fake):
    d = ready(tmp_path)
    warn = {**WARN, "question_id": "q09", "message": "'biology' would be marked wrong."}
    queue(fake, tmp_path, review(d, INFO), {"fixes": [judged("answers", "books")]}, review(d, INFO, warn), {"fixes": [judged("answers", "biology"), judged("answers", "books", problem=2)]}, review(d))
    code, _, err = run(d)
    assert code == 1 and "曾被擋的 1 條等你確認" in err and len(fake.calls()) == 5
    assert read_fixes(d) == {"q08": ["books"], "q09": ["biology"]}


def test_nothing_unlisted_means_no_extra_call(tmp_path, fake):
    d = ready(tmp_path)
    queue(fake, tmp_path, review(d))
    assert run(d)[0] == 0 and len(fake.calls()) == 1


def test_after_a_failed_call_the_same_command_still_stops_until_judged(tmp_path, fake):
    d = ready(tmp_path, {"q08": {"alternatives": ["textbooks"]}})
    queue(fake, tmp_path, review(d, INFO))
    code, _, err = run(d)
    assert code == 1 and "--from ai_review --force" in err and declined_of(d) == [("q08", ["textbooks"], "錄音沒說過")]
    n = len(fake.calls())
    code, _, err = run(d)
    assert code == 1 and "還沒判斷" in err and len(fake.calls()) == n
    queue(fake, tmp_path, review(d, INFO), {"fixes": [judged("answers", "books")]}, review(d))
    assert run(d, "--from", "ai_review", "--force")[0] == 0
    assert read_fixes(d) == {"q08": ["books"]} and "review_blocked" not in load_meta(d)


@pytest.mark.parametrize("stop", [KeyboardInterrupt, RuntimeError])
def test_a_ruling_cut_off_halfway_still_stops_the_next_run(tmp_path, fake, monkeypatch, stop):
    d = ready(tmp_path)
    (tmp_path / "review.json").write_text(json.dumps(review(d, INFO)))
    assert cli("assemble", "ai_review", d, tmp_path / "review.json")[0] == 0

    def cut(*a, **k):
        raise stop
    monkeypatch.setattr(orchestrator, "fix_answers", cut)
    with pytest.raises(stop):
        orchestrator._review_gate(d, load_content(), {"text": "claude"}, lambda m: None)
    code, _, err = run(d)
    assert code == 1 and "還沒判斷" in err and fake.calls() == []


def test_a_failed_call_can_be_followed_by_a_clean_review_or_accepted(tmp_path, fake):
    d = ready(tmp_path)
    queue(fake, tmp_path, review(d, INFO))
    assert run(d)[0] == 1
    queue(fake, tmp_path, review(d, INFO))
    assert run(d, "--from", "ai_review", "--force")[0] == 1
    assert len(load_meta(d)["review_blocked"]) == 1                    # 又失敗：不重複記
    queue(fake, tmp_path, review(d))
    assert run(d, "--from", "ai_review", "--force")[0] == 0 and "review_blocked" not in load_meta(d)
    queue(fake, tmp_path, review(d, INFO))
    assert run(d, "--from", "ai_review", "--force")[0] == 1
    assert cli("accept", d, "ai_review", "--note", "不收")[0] == 0 and run(d)[0] == 0


@pytest.mark.parametrize("side", ["answers", "unsure"])
@pytest.mark.parametrize("q, form, why", [("q03", "Wittersham Street", "錄音沒說過"), ("q08", "novels", "和已收的寫法用字或數字對不上")])
def test_an_info_form_the_program_refuses_waits_for_a_person(tmp_path, fake, side, q, form, why):
    d = ready(tmp_path)
    info = {**INFO, "question_id": q, "message": f"'{form}' would be marked wrong."}
    queue(fake, tmp_path, review(d, info), {"fixes": [judged(side, form)]})
    code, _, err = run(d)
    assert code == 1 and f"程式不補 {form}：{why}" in err and "重寫對話" not in err and len(fake.calls()) == 2
    assert not (d / "answer_fix.json").exists() and cli("accept", d, "ai_review", "--note", "不收")[0] == 0 and run(d)[0] == 0


@pytest.mark.parametrize("side", ["answers", "unsure"])
def test_an_info_form_that_is_the_wrong_value_changes_nothing(tmp_path, fake, side):
    d = ready(tmp_path)
    queue(fake, tmp_path, review(d, {**INFO, "question_id": "q06"}), {"fixes": [judged(side, "Tuesday")]})
    assert run(d)[0] == 0 and len(fake.calls()) == 2 and "review_blocked" not in load_meta(d)


def twice_set(tmp_path, answer, said, *blind):
    d = ready(tmp_path)
    a = word(answer, trap="none")
    for name, body in (("plan", {"answers": [a]}), ("paper", paper_of()), ("check", {"answers": [{"question_id": "q01", "answer": blind[0], "alternatives": list(blind[1:])}]}),
                       ("script", {"turns": [{"id": "t1", "speaker": "A", "text": said}], "evidence": []})):
        (d / f"{name}.json").write_text(json.dumps(body))
    return d


def test_two_times_said_about_something_else_is_asked_but_never_added(tmp_path, fake):
    d = twice_set(tmp_path, "twice", "Twice, the last two times.", "two times", "2", "2 times a month")
    (x,), declined = unlisted(d, [])
    assert x["form"] == "two times" and [y["forms"] for y in declined] == [["2"], ["2 times a month"]]
    queue(fake, tmp_path, {"fixes": [judged("answers", "two times")]})
    fixed = fix_answers(d, [], {"text": "claude"}, lambda m: None, extra=[x])
    assert not fixed.added and fixed.unsure[0]["forms"] == ["two times"] and "對不上" in fixed.unsure[0]["reason"] and read_fixes(d) == {}


@pytest.mark.parametrize("answer, said, form", [("twice", "Probably twice a month.", "two times"), ("once", "Just once. One at a time.", "one time"), ("cookery", "I love cookery.", "cooking"),
                                                ("post", "By post, please.", "mail"), ("text", "By text, please.", "text message"), ("continental", "The continental, please.", "continental breakfast")])
def test_blind_forms_nobody_says_are_not_asked(tmp_path, answer, said, form):
    ask, declined = unlisted(twice_set(tmp_path, answer, said, form), [])
    assert ask == [] and [(x["forms"], x["why"]) for x in declined] == [([form], "錄音沒說過")]


@pytest.mark.parametrize("side", ["answers", "unsure"])
def test_the_other_spelling_of_a_spoken_word_is_added_or_waits_but_never_declined(tmp_path, fake, side):
    d = twice_set(tmp_path, "driving licence", "I'll leave my driving licence.", "license")
    (d / "plan.json").write_text(json.dumps({"answers": [word("driving licence", "driving license", trap="none")]}))
    (x,), declined = unlisted(d, [])
    assert x["form"] == "license" and declined == []                      # 盲答寫的會去問 AI，不直接列沒說過
    blocked = {**WARN, "question_id": "q01", "message": "'licence' and 'license' would be marked wrong."}
    queue(fake, tmp_path, {"fixes": [judged(side, "licence", "license"), judged(side, "license", problem=2)]})
    fixed = fix_answers(d, [blocked], {"text": "claude"}, lambda m: None, extra=[x])
    assert fixed.talk == fixed.declined == []
    assert read_fixes(d) == ({"q01": ["licence", "license"]} if side == "answers" else {})
    assert [y["forms"] for y in fixed.unsure] == ([] if side == "answers" else [["licence", "license"], ["license"]])


def test_another_meaning_spelled_the_other_way_waits_for_a_person(tmp_path, fake):
    d = twice_set(tmp_path, "story", "It's a story about a lighthouse.", "storey")
    (x,), _ = unlisted(d, [])
    queue(fake, tmp_path, {"fixes": [judged("unsure", "storey", reason="a storey is a floor")]})
    fixed = fix_answers(d, [], {"text": "claude"}, lambda m: None, extra=[x])
    assert fixed.unsure[0]["forms"] == ["storey"] and fixed.declined == [] and read_fixes(d) == {}


def test_another_unit_is_never_added(tmp_path, fake):
    d = twice_set(tmp_path, "three times", "Three times a month. I have been here three weeks.", "three weeks")
    queue(fake, tmp_path, {"fixes": [judged("answers", "three weeks")]})
    fixed = fix_answers(d, [], {"text": "claude"}, lambda m: None, extra=[{**INFO, "question_id": "q01"}])
    assert not fixed.added and "對不上" in fixed.unsure[0]["reason"] and read_fixes(d) == {}


@pytest.mark.parametrize("case", ["recorded", "manual", "choice"])
def test_the_new_step_is_only_for_unrecorded_gap_fill_in_auto_mode(tmp_path, monkeypatch, case):
    d = ready(tmp_path, audio=case == "recorded")
    monkeypatch.setattr(orchestrator, "build_report", lambda d, content: {"gate": [], "ai": {"findings": [INFO]}})
    monkeypatch.setattr(orchestrator, "fix_answers", lambda *a, **k: pytest.fail("不該問 AI"))
    monkeypatch.setattr(orchestrator, "_is_choice_set", lambda d: case == "choice")
    flags = {"text": "manual" if case == "manual" else "claude"}
    assert orchestrator._review_gate(d, load_content(), flags, lambda m: None) == 0


def test_an_unsure_info_finding_next_to_a_talk_problem_is_kept_for_a_person(tmp_path, fake, monkeypatch):
    d = ready(tmp_path)
    rewritten = []
    monkeypatch.setattr(orchestrator, "_rewrite_for_review", lambda d, content, flags, out, talk, next_flags, located: rewritten.append(talk) or 0)
    (tmp_path / "review.json").write_text(json.dumps(review(d, INFO, CLASH)))
    assert cli("assemble", "ai_review", d, tmp_path / "review.json")[0] == 0
    queue(fake, tmp_path, {"fixes": [judged("unsure", "books")]})
    assert orchestrator._review_gate(d, load_content(), {"text": "claude"}, lambda m: None) == 0
    assert rewritten == [[CLASH]]                                     # 只重寫真的有問題的那條
    assert [x["question_id"] for x in load_meta(d)["review_blocked"]] == ["q02", "q08"]


def test_over_limit_forms_are_ruled_out_even_when_the_ai_is_unsure(tmp_path, fake):
    d = ready(tmp_path)
    queue(fake, tmp_path, {"fixes": [judged("unsure", "mostly course books")]})
    (d / "prompts").mkdir(exist_ok=True)
    (d / "responses").mkdir(exist_ok=True)
    fixed = fix_answers(d, [WARN], {"text": "claude"}, lambda m: None)
    assert fixed.unsure == fixed.talk == [] and fixed.declined[0]["forms"] == ["mostly course books"] and not fixed.added


@pytest.mark.parametrize("flags, tail", [({"text": "claude"}, "--force --text claude"), ({}, "--force")])
def test_the_printed_redo_command_can_be_copied_as_is(tmp_path, monkeypatch, flags, tail):
    d = ready(tmp_path)
    monkeypatch.setattr(orchestrator, "decide", lambda d, stage, content, flags: ("stale", "上游已變：ai_review"))
    lines = []
    assert orchestrator.run_stages(d, load_content(), "review_filter", "review_filter", flags, out=lines.append) == 1
    assert lines[-1].endswith(f"--from review_filter --until review_filter {tail}")
