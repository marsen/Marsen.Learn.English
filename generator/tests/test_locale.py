"""#284：國家、Host、口音、用詞、拼法。"""
import json

import pytest

from src.content import for_section, load_content
from src.core.locale import COUNTRIES, cast_for_topic, declared_country, host_of, locale_note, locale_of
from src.core.spelling import paper_texts, spelling_problems
from src.steps.bundle import answers_with_notes
from src.steps.draw import STEP as DRAW
from src.steps.paper import build_paper
from src.steps.plan import assemble_plan, build_plan_prompt, plan_problems
from src.steps.script import build_script_prompt
from src.steps.validate import validate

from .test_choice import a_set, values
from .test_run import ROOT

C = load_content()
ALL_TOPICS = [t for n in (1, 2, 3, 4) for t in for_section(C, n)["topics"]]


def drawn(topic_id, seed):
    out = DRAW.run({"flags": {"seed": seed, "topic": topic_id}, "content": C})
    return json.loads(out["stdout"])


# ---- 主題檔 ----

def test_every_topic_declares_a_country_with_voices_and_a_host_who_speaks():
    for t in ALL_TOPICS:
        assert t["country"] in COUNTRIES, t["id"]
        assert host_of(t) in [s["id"] for s in t["speakers"]], t["id"]


def topic_texts(t):
    """主題檔裡會印在題目卷、或念在播報裡的字。"""
    texts = [t.get("about"), t.get("announce"), t.get("paper_title"), *[v.get("announce") for v in t["variants"]]]
    form = t.get("form") or {}
    texts += [form.get("title"), form.get("instruction")]
    for r in form.get("rows", []):
        texts += [r.get("label"), r.get("printed"), r.get("template"), r.get("section"), *(r.get("says") or [])]
    return [(t["id"], x) for x in texts if x]


def test_every_topic_prints_spelling_of_its_own_country():
    """填空題的題目卷來自主題檔：寫錯是題庫的錯，重寫稿子修不到，所以在這裡擋。"""
    for t in ALL_TOPICS:
        assert spelling_problems(topic_texts(t), t["country"]) == [], t["id"]


def test_variant_country_overrides_topic_and_unknown_country_is_refused():
    t = {"id": "x", "country": "GB", "variants": [{"id": "a"}, {"id": "b", "country": "US"}], "speakers": [{"id": "A"}]}
    assert declared_country(t, "a") == "GB" and declared_country(t, "b") == "US"
    assert declared_country({"id": "y", "variants": []}) is None
    with pytest.raises(ValueError):
        declared_country({"id": "z", "country": "AU", "variants": []})


# ---- 選角：Host 的口音跟著國家，其他人哪一國都可以 ----

@pytest.mark.parametrize("topic_id", ["car-rental", "volunteer-programme", "study-spaces-project", "coral-reefs"])
def test_host_accent_follows_the_country_and_locale_is_written(topic_id):
    others = set()
    for seed in range(60):
        sk = drawn(topic_id, seed)
        assert sk["locale"] == {"country": "GB", "host": "A"}
        assert sk["cast"]["A"]["accent"] == "en-GB"
        if "B" in sk["cast"]:
            others.add(sk["cast"]["B"]["accent"])
    if topic_id in ("car-rental", "study-spaces-project"):
        assert others == {"en-GB", "en-US"}                 # 客人、學生不限國家


def test_topic_without_country_takes_the_country_of_the_host_voice():
    topic = {**next(t for t in ALL_TOPICS if t["id"] == "car-rental")}
    del topic["country"]
    seen = set()
    for seed in range(40):
        sk = {"seed": seed, "variant": "tourist", "slots": [{"type": "word", "trap": "none"}]}
        cast, locale = cast_for_topic(sk, topic, C["voices"])
        assert locale["country"] == {"en-GB": "GB", "en-US": "US"}[cast["A"]["accent"]]
        seen.add(locale["country"])
    assert seen == {"GB", "US"}


def test_old_sets_without_locale_take_the_country_from_speaker_a():
    assert locale_of({"cast": {"A": {"accent": "en-US"}}})["country"] == "US"
    assert locale_of({"cast": None}) is None and locale_of(None) is None


# ---- 給 AI 的說明 ----

def test_section1_prompts_tell_the_writer_country_spelling_and_word_choice():
    sk = drawn("car-rental", 4)
    topic = next(t for t in ALL_TOPICS if t["id"] == "car-rental")
    text = build_plan_prompt(topic, sk, C["profile"])
    assert "this set takes place in the United Kingdom" in text and "Speaker A is the host" in text
    assert "use British spelling" in text and "the flat, sorry, the apartment" in text
    assert "speaks first" not in text                         # 只有 Section 3 要


def test_section3_host_speaks_first_and_section2_has_no_dialogue_rule():
    s3 = locale_note({"country": "GB", "host": "A"}, {"A": {}, "B": {}, "speller": None}, 3)
    assert "Speaker A speaks first." in s3
    s2 = locale_note({"country": "GB", "host": "A"}, {"A": {}, "speller": None}, 2)
    assert "the flat, sorry" not in s2 and "use British spelling" in s2
    us = locale_note({"country": "US", "host": "A"}, {"A": {}, "speller": None}, 4)
    assert "use American spelling" in us and "Never mix in British spellings" in us


def test_choice_script_prompt_carries_the_locale_from_the_plan():
    sk = drawn("volunteer-programme", 2)
    s = for_section(C, 2)
    topic = next(t for t in s["topics"] if t["id"] == "volunteer-programme")
    plan = assemble_plan(sk, values(), "s2-x")
    assert plan["locale"] == {"country": "GB", "host": "A"}
    assert "use British spelling" in build_script_prompt(topic, plan, s["profile"])


# ---- AC-F：plan 指示只點名一個誘答 ----

@pytest.mark.parametrize("section", [2, 3])
def test_plan_prompt_names_one_tempting_option_only(section):
    text = (ROOT / f"src/steps/plan/prompt.s{section}.md").read_text()
    assert "EACH wrong option" not in text
    assert "which ONE wrong option (the most tempting) will be named" in text
    assert "the other wrong option is NOT named" in text


# ---- 拼法檢查：validate 的 V23、單選配對的 plan ----

def test_v23_blocks_american_spelling_in_a_british_set():
    sk, plan, script, paper, topic, s = a_set(2)
    sk = {**sk, "locale": {"country": "GB", "host": "A"}}
    assert validate(sk, plan, script, paper, topic, s["recipes"], s["profile"])["ok"]
    script["turns"][0]["text"] += " Meet me at the center, it's my favorite color."
    result = validate(sk, plan, script, paper, topic, s["recipes"], s["profile"])
    v23 = [i["message"] for i in result["issues"] if i["rule"] == "V23"]
    assert not result["ok"] and len(v23) == 3 and any("改成 centre" in m for m in v23)


def test_v23_skips_sets_without_locale():
    sk, plan, script, paper, topic, s = a_set(2)
    script["turns"][0]["text"] += " Meet me at the center."
    assert not any(i["rule"] == "V23" for i in validate(sk, plan, script, paper, topic, s["recipes"], s["profile"])["issues"])


def test_v23_checks_the_printed_paper_too():
    sk, plan, script, paper, topic, s = a_set(2)
    sk = {**sk, "locale": {"country": "GB", "host": "A"}}
    paper["blocks"][0]["questions"][0]["options"][0]["text"] = "the neighborhood"
    assert any(i["rule"] == "V23" and "neighborhood" in i["message"] for i in validate(sk, plan, script, paper, topic, s["recipes"], s["profile"])["issues"])


def test_choice_plan_with_wrong_spelling_is_sent_back():
    sk = drawn("volunteer-programme", 2)
    v = values()
    v["choice"][0]["options"]["A"] = "organize the program"
    problems = plan_problems(sk, v)
    assert any("organize" in p and "British" in p for p in problems) and any("\"program\"" in p for p in problems)
    assert plan_problems({**sk, "locale": None}, v) == []


def test_locale_is_not_bundled():
    plan = {"set_id": "x", "topic": "t", "answers": [], "cast": {}, "locale": {"country": "GB", "host": "A"}}
    assert "locale" not in answers_with_notes(plan, {"evidence": []})


def test_paper_texts_reads_forms_and_blocks():
    topic = next(t for t in ALL_TOPICS if t["id"] == "car-rental")
    sk = drawn("car-rental", 4)
    texts = " ".join(t for _, t in paper_texts(build_paper(topic=topic, skeleton=sk)))
    assert "Car Rental Booking Form" in texts and "Driving licence" in texts


# ---- V24 Section 3 由 Host 先開口（#303）----

def _v24(sk, plan, script, paper, topic, s):
    return [i for i in validate(sk, plan, script, paper, topic, s["recipes"], s["profile"])["issues"] if i["rule"] == "V24"]


def test_v24_passes_when_the_host_speaks_first():
    sk, plan, script, paper, topic, s = a_set(3)
    sk = {**sk, "locale": {"country": "GB", "host": "A"}}
    assert script["turns"][0]["speaker"] == "A"
    assert validate(sk, plan, script, paper, topic, s["recipes"], s["profile"])["ok"]
    assert not _v24(sk, plan, script, paper, topic, s)


def test_v24_blocks_section3_when_another_speaker_opens():
    sk, plan, script, paper, topic, s = a_set(3)
    sk = {**sk, "locale": {"country": "GB", "host": "A"}}
    script["turns"][0]["speaker"] = "B"
    result = validate(sk, plan, script, paper, topic, s["recipes"], s["profile"])
    v24 = _v24(sk, plan, script, paper, topic, s)
    assert not result["ok"] and len(v24) == 1 and v24[0]["level"] == "block"
    assert "t1" in v24[0]["message"] and "B" in v24[0]["message"] and "A" in v24[0]["message"]


def test_v24_follows_the_host_named_in_the_locale():
    sk, plan, script, paper, topic, s = a_set(3)
    sk = {**sk, "locale": {"country": "GB", "host": "B"}}
    assert _v24(sk, plan, script, paper, topic, s)                     # A 先開口，但 Host 是 B
    script["turns"][0]["speaker"] = "B"
    assert not _v24(sk, plan, script, paper, topic, s)


def test_v24_old_sets_without_locale_take_a_as_host():
    sk, plan, script, paper, topic, s = a_set(3)
    sk.pop("locale", None)
    script["turns"][0]["speaker"] = "B"
    assert _v24(sk, plan, script, paper, topic, s)


def test_v24_only_checks_section3():
    sk, plan, script, paper, topic, s = a_set(2)
    sk = {**sk, "locale": {"country": "GB", "host": "A"}}
    script["turns"][0]["speaker"] = "B"
    assert not _v24(sk, plan, script, paper, topic, s)
