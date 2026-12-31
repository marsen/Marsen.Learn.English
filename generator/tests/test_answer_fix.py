"""#257 冠詞寫法、#258 答案清單的問題只補答案、#309、#421 超字數或錄音沒說過的照規則不收。"""
import json

import pytest

from src.core.answer import article_variants, full_key, instruction_limit, matches_answer, read_fixes
from src.core.meta import check_chain, new_meta, stamp
from src.core.report import to_markdown
from src.steps.answer_fix import fix_answers

PAPER = {"title": "Form", "instruction": "Write NO MORE THAN TWO WORDS AND/OR A NUMBER for each answer.",
         "rows": [{"label": "Item", "parts": [{"blank": "q01"}]}]}
SCRIPT = {"turns": [{"id": "t1", "speaker": "A", "text": "It was at lunchtime, near the bus shelter, not at noon."}]}


def answer(text, qid="q01", kind="word", policy="exact_word", **more):
    return {"question_id": qid, "answer": text, "accepted": [], "type": kind, "answer_policy": policy, **more}


@pytest.mark.parametrize("text, expected", [
    ("ceramics", ["the ceramics"]),                  # 結尾是 s：不加 a
    ("bookkeeper", ["the bookkeeper", "a bookkeeper"]),
    ("umbrella", ["the umbrella", "an umbrella"]),
    ("bus shelter", []),                             # 超過兩個字
    ("the ceramics", []),                            # 已經有冠詞
    ("Thursday", []), ("twice", []), ("2 times", []),
])
def test_article_variants(text, expected):
    assert article_variants(text, 2) == expected


@pytest.mark.parametrize("kind, policy", [("name_spelled", "exact_word"), ("place", "exact_word"), ("number", "digits_only"),
                                          ("date", "date_equivalence"), ("phone", "digits_only")])
def test_only_plain_word_answers_get_articles(kind, policy):
    plan = {"answers": [answer("Harlow", kind=kind, policy=policy)]}
    assert full_key(plan, PAPER, {})["answers"][0]["accepted"] == []


def test_full_key_keeps_the_plan_and_covers_accepted_forms():
    a = {**answer("text message"), "accepted": ["text"]}
    plan = {"answers": [a]}
    key = full_key(plan, PAPER, {"q01": ["message"]})["answers"][0]
    assert key["accepted"] == ["text", "message", "the text", "a text", "the message", "a message"]
    assert full_key(plan, PAPER, {"q01": ["message"]}, articles=False)["answers"][0]["accepted"] == ["text", "message"]
    assert a["accepted"] == ["text"]


def test_student_with_an_article_is_marked_right_only_within_the_limit():
    key = full_key({"answers": [answer("ceramics"), answer("bus shelter", "q02")]}, PAPER, {})["answers"]
    assert matches_answer("exact_word", "the ceramics", key[0])
    assert not matches_answer("exact_word", "the bus shelter", key[1])


def test_instruction_limit():
    assert instruction_limit(PAPER) == 2
    assert instruction_limit({"instruction": "Complete the form."}) == float("inf")


GATE = [{"question_id": "q01", "category": "ambiguity", "severity": "warn", "message": "at lunchtime would be marked wrong"}]
CLASH = {"question_id": "q02", "category": "consistency", "severity": "block", "message": "the price changes"}


@pytest.fixture
def fix(tmp_path, monkeypatch):
    """假的文字提供者：回傳指定的內容，記下呼叫次數。"""
    d = tmp_path / "set"
    (d / "responses").mkdir(parents=True)
    plan = {"answers": [answer("lunchtime", wrong_value="noon"), answer("37", "q02", "number", "digits_only")]}
    for name, body in (("paper", PAPER), ("script", SCRIPT), ("plan", plan)):
        (d / f"{name}.json").write_text(json.dumps(body))
    calls = []

    def run(reply, gate=GATE, add=True, declined=None, can_rewrite=True, held=None):
        def generate(kind, prompt, dir):
            calls.append(prompt)
            return {"status": "done", "data": reply}
        monkeypatch.setattr("src.steps.answer_fix.get_text_provider", lambda name, model=None: {"generate": generate})
        lines = []
        talk, refused, unsure, _ = fix_answers(d, gate, {"text": "claude"}, lines.append, add=add, can_rewrite=can_rewrite)
        if held is not None:
            held.extend(unsure)
        else:
            assert unsure == []
        if declined is not None:
            declined.extend(refused)
        else:
            assert refused == []
        return talk, "\n".join(lines)
    return d, run, calls


def test_answer_problem_only_adds_the_form(fix):
    d, run, _ = fix
    before = (d / "plan.json").read_text()
    talk, text = run({"fixes": [{"problem": 1, "fix_in": "answers", "add": ["at lunchtime"]}]})
    assert talk == [] and "q01 問題在答案清單，補上：at lunchtime" in text
    assert read_fixes(d) == {"q01": ["at lunchtime"]}
    assert (d / "plan.json").read_text() == before


@pytest.mark.parametrize("reply", [
    {"fixes": [{"problem": 1, "fix_in": "transcript", "add": []}]},
    {"fixes": []}, {"oops": 1}, [],
    {"fixes": [{"problem": [1], "fix_in": "answers", "add": ["at lunchtime"]}]},          # 題號不是整數（#302 review 建議 1）
    {"fixes": [{"problem": {"n": 1}, "fix_in": "answers", "add": ["at lunchtime"]}]},
])
def test_a_talk_ruling_or_no_usable_reply_counts_as_a_talk_problem(fix, reply):
    d, run, _ = fix
    talk, _ = run(reply)
    assert talk == GATE and read_fixes(d) == {}


@pytest.mark.parametrize("side", ["answers", "unsure"])
@pytest.mark.parametrize("forms, why", [
    (["noon"], "程式不補 noon：是陷阱答案"),
    (["bus shelter"], "程式不補 bus shelter：和已收的寫法用字或數字對不上"),
    (["lunchtime"], "程式不補 lunchtime：已經在答案清單裡"),
    ([], ""),
])
def test_forms_the_program_refuses_wait_for_a_person_instead_of_a_rewrite(fix, side, forms, why):
    d, run, _ = fix
    held = []
    talk, text = run({"fixes": [{"problem": 1, "fix_in": side, "add": forms}]}, held=held)
    assert talk == [] and [x["forms"] for x in held] == [forms] and why in held[0]["reason"] and why in text
    assert read_fixes(d) == {} and not (d / "answer_fix.json").exists()


@pytest.mark.parametrize("side", ["answers", "unsure"])
@pytest.mark.parametrize("forms, whys", [
    (["near the bus shelter"], ["超過字數上限（2 字）"]), (["at lunchtime, near", "the bus shelter"], ["超過字數上限（2 字）"]),
    (["around lunchtime"], ["錄音沒說過"]), (["midday"], ["錄音沒說過"]), (["near the bus shelter", "midday"], ["超過字數上限（2 字）", "錄音沒說過"]),
])
def test_forms_nobody_says_or_over_the_limit_are_declined_not_sent_to_the_talk(fix, side, forms, whys):
    d, run, _ = fix
    declined = []
    talk, _ = run({"fixes": [{"problem": 1, "fix_in": side, "add": forms, "reason": "because"}]}, declined=declined)
    assert talk == [] and [x["why"] for x in declined] == whys and sorted(f for x in declined for f in x["forms"]) == sorted(forms)
    for x in declined:
        assert x["whole"] is True and x["note"] == ("because" if side == "unsure" else "") and all(x[k] == GATE[0][k] for k in ("question_id", "category", "message"))
    assert read_fixes(d) == {} and not (d / "answer_fix.json").exists()       # 答案沒變：不寫檔，審稿不會因此過期


def test_a_talk_ruling_wins_even_if_nobody_says_the_form(fix):
    _, run, _ = fix
    assert run({"fixes": [{"problem": 1, "fix_in": "transcript", "add": ["midday"]}]})[0] == GATE


@pytest.mark.parametrize("side, forms, added, held", [("answers", ["at lunchtime", "midday"], {"q01": ["at lunchtime"]}, []), ("unsure", ["at lunchtime", "midday"], {}, [["at lunchtime"]])])
def test_a_finding_with_said_and_unsaid_forms_is_split(fix, side, forms, added, held):
    d, run, _ = fix
    unsure, declined = [], []
    talk, _ = run({"fixes": [{"problem": 1, "fix_in": side, "add": forms}]}, held=unsure, declined=declined)
    assert talk == [] and read_fixes(d) == added and [x["forms"] for x in unsure] == held
    assert [(x["forms"], x["whole"]) for x in declined] == [(["midday"], False)]


def test_a_name_nobody_spells_that_way_waits_for_a_person(fix):
    """人名、地名：同音的拼法是對話沒拼清楚，不能當成照規則不收。"""
    d, run, _ = fix
    (d / "plan.json").write_text(json.dumps({"answers": [answer("Harlow", kind="name_spelled")]}))
    held = []
    run({"fixes": [{"problem": 1, "fix_in": "unsure", "add": ["Harlowe"]}]}, held=held)
    assert "程式不補 Harlowe：錄音沒有逐字母拼出來" in held[0]["reason"]


def test_declined_with_other_problems_records_the_split(fix):
    d, run, _ = fix
    declined = []
    talk, _ = run({"fixes": [{"problem": 1, "fix_in": "answers", "add": ["near the bus shelter"]}]}, [*GATE, CLASH], declined=declined)
    assert talk == [CLASH] and [x["question_id"] for x in declined] == ["q01"]
    findings = json.loads((d / "answer_fix.json").read_text())["findings"]
    assert findings == [{"question_id": "q01", "fix_in": "declined", "forms": ["near the bus shelter"]}, {"question_id": "q02", "fix_in": "transcript"}]


def test_last_review_only_declines_and_never_adds(fix):
    d, run, _ = fix
    talk, _ = run({"fixes": [{"problem": 1, "fix_in": "answers", "add": ["at lunchtime"]}]}, add=False)
    assert talk == GATE and read_fixes(d) == {} and not (d / "answer_fix.json").exists()
    declined = []
    talk, _ = run({"fixes": [{"problem": 1, "fix_in": "answers", "add": ["near the bus shelter"]}]}, add=False, declined=declined)
    assert talk == [] and len(declined) == 1


def test_about_to_stop_leaves_the_fixes_file_alone(fix):
    """#309：對話已經重寫過、又有對話問題，馬上要停下：不寫 answer_fix.json，剛做完的審稿才不會過期；能補的講明這次沒補。"""
    d, run, _ = fix
    reply = {"fixes": [{"problem": 1, "fix_in": "answers", "add": ["at lunchtime"]}]}
    talk, text = run(reply, [*GATE, CLASH], can_rewrite=False)
    assert talk == [CLASH] and not (d / "answer_fix.json").exists()
    assert "補上" not in text and "q01 可以補：at lunchtime" in text and "這次沒補" in text
    assert "--from ai_review --force --text claude" in text
    talk, text = run(reply, can_rewrite=False)                    # 沒有對話問題：補完還會再審，照舊補
    assert talk == [] and read_fixes(d) == {"q01": ["at lunchtime"]} and "補上：at lunchtime" in text


def test_contradictions_never_ask_the_ai(fix):
    _, run, calls = fix
    talk, _ = run({}, [CLASH])
    assert talk == [CLASH] and calls == []


def test_non_word_marking_is_not_fixed_by_adding_forms(fix):
    d, run, _ = fix
    problem = {**GATE[0], "question_id": "q02"}
    held = []
    talk, _ = run({"fixes": [{"problem": 1, "fix_in": "answers", "add": ["lunchtime"]}]}, [problem], held=held)
    assert talk == [] and "這題不是逐字比對" in held[0]["reason"] and read_fixes(d) == {}


def test_mixed_problems_split_and_the_report_shows_them(fix):
    d, run, _ = fix
    talk, _ = run({"fixes": [{"problem": 1, "fix_in": "answers", "add": ["at lunchtime"]}]}, [*GATE, CLASH])
    assert talk == [CLASH]
    record = json.loads((d / "answer_fix.json").read_text())
    report = {"set_id": "x", "verdict": "needs_human", "reasons": [], "gate": [], "warnings": [], "ai": None, "answer_fix": record}
    text = to_markdown(report)
    assert "q01：at lunchtime" in text and "q01：答案清單" in text and "q02：對話" in text


def test_second_round_keeps_earlier_forms(fix):
    d, run, _ = fix
    run({"fixes": [{"problem": 1, "fix_in": "answers", "add": ["at lunchtime"]}]})
    run({"fixes": [{"problem": 1, "fix_in": "answers", "add": ["lunchtime near"]}]})
    assert read_fixes(d) == {"q01": ["at lunchtime", "lunchtime near"]}


def set_of(fix_body=None):
    return {"skeleton": {"seed": 1}, "plan": {"p": 1}, "script": {"s": 1}, "paper": {"x": 1}, "check": {"c": 1},
            "ai_review": {"r": 1}, "answer_fix": fix_body, "audio": "sound"}


def states(meta, s):
    return {o["stage"]: o["state"] for o in check_chain(meta, s, None)}


def test_changing_the_fixes_expires_the_review_but_not_the_audio(tmp_path):
    s = set_of({"added": []})
    meta = new_meta(tmp_path, s["skeleton"])
    for stage in ("skeleton", "plan", "script", "paper", "validate", "blind", "ai_review", "speak"):
        stamp(meta, s, stage, {"ok": True, "warnings": 0} if stage in ("validate", "blind") else None)
    assert states(meta, s)["ai_review"] == "ok"
    after = states(meta, set_of({"added": [{"question_id": "q01", "accepted": ["x"]}]}))
    assert after["ai_review"] == "stale" and after["script"] == "ok" and after["speak"] == "ok"


def test_review_stamped_before_this_change_stays_valid(tmp_path):
    s = set_of()
    meta = new_meta(tmp_path, s["skeleton"])
    for stage in ("skeleton", "plan", "script", "paper", "validate", "blind", "ai_review", "speak"):
        stamp(meta, s, stage, {"ok": True, "warnings": 0} if stage in ("validate", "blind") else None)
    del meta["stages"]["ai_review"]["from"]["answer_fix"]
    assert states(meta, s)["ai_review"] == "ok"
