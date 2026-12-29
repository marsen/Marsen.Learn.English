"""Section 1 的電話、日期、星期、數字、金額（#406）和文字答案（#409）由程式抽，AI 照用。"""
import json
import re
import shutil
from collections import Counter
from itertools import combinations, product

import pytest

from src.content import OTHER_SECTIONS, content_for, for_section, load_content
from src.core.answer import appears_in, confusable_twins, instruction_limit, matches_answer, number_word_to_digits, over_limit_forms, parse_date
from src.core.locale import cast_for_topic
from src.core.meta import check_chain, load_meta, read_set
from src.core.notes import same_word
from src.core.spelling import spelling_problems
from src.core.values import MONTH_NAMES, WEEKDAYS, WRONG_VALUE_TRAPS, _key, candidates, fill_values, for_set, for_variant, used_values
from src.core.prng import create_rng
from src.errors import AssembleError
from src.steps.draw import _run, draw_from_topic
from src.steps.paper import build_paper
from src.steps.plan import assemble_plan, build_plan_prompt, plan_problems
from src.steps.validate import validate
from src.topic_usage import compare_set

from .test_run import FIX, stamp_ready, stamped_fixture

CONTENT = load_content()
TOPICS = CONTENT["topics"]
PROFILE = CONTENT["profile"]
by_topic = pytest.mark.parametrize("topic", TOPICS, ids=lambda t: t["id"])


def drawn(topic, seed, variant=None, out=None):
    s = draw_from_topic(seed, topic, CONTENT["recipes"], PROFILE, variant)
    return {**s, "slots": fill_values(s, topic, PROFILE, out)}


def run_draw(out, seed, **flags):
    result = _run({"flags": {"seed": seed, "out": str(out), **flags}, "content": CONTENT})
    out.mkdir(parents=True, exist_ok=True)
    skeleton = result["files"]["skeleton.json"]
    (out / "skeleton.json").write_text(json.dumps(skeleton), encoding="utf-8")
    return result["files"]


def fixed(skeleton):
    return [s for s in skeleton["slots"] if s.get("value")]


def reply_to(skeleton):
    """假裝 AI 照用了抽好的值；沒抽的題隨便填。"""
    return {"scenario": {}, "values": [{"question_id": s["question_id"], "answer": s.get("value") or f"Alpha{i}", "accepted": [],
                                        **({"wrong_value": s.get("wrong_value") or f"Beta{i}"} if s["trap"] in WRONG_VALUE_TRAPS else {})}
                                       for i, s in enumerate(skeleton["slots"])]}


# 留給 AI 想的文字欄位（主題, 欄位）→ 理由（#409）
WRITTEN_BY_AI = {("tour-booking", "occasion"): "情境寫明是慶祝紀念日的夫妻，anniversary 以外的答案都和情境矛盾"}
# 真實選項就少、或多放就會和同套別的欄位矛盾的欄位：至少 3 個候選，其他至少 6 個
FEW_CHOICES = {("bike-hire", "frame_size"), ("car-rental", "car_type"), ("car-rental", "insurance"), ("car-rental", "fuel_policy"),
               ("clinic-registration", "contact_method"), ("course-enrolment", "level"), ("flat-rental", "furniture"), ("flat-rental", "contact_time"),
               ("gym-membership", "preferred_time"), ("gym-membership", "visit_frequency"), ("gym-membership", "payment_method"), ("job-agency", "shift"),
               ("library-card", "notification"), ("lost-property", "contact_method"), ("tour-booking", "seat"), ("tour-booking", "insurance")}


def needs_values(topic, f):
    return f["type"] in ("date", "phone", "number") or f["type"] == "word" and (topic["id"], f["field_id"]) not in WRITTEN_BY_AI


def words_of(topic, variant):
    """這個情境抽得到的文字欄位：{欄位: 候選}。"""
    fields = [for_variant(f, variant) for f in topic["fields_pool"] if f.get("values") and variant in f.get("only_variants", [variant])]
    return {f["field_id"]: f["values"]["words"] for f in fields if "words" in f["values"]}


def printed_on(topic, variant=None):
    """整張表印的字和一定會講到的字，不只這個欄位那一列。給了情境就不看別的情境專用的列。"""
    others = {f["field_id"] for f in topic["fields_pool"] if variant and variant not in f.get("only_variants", [variant])}
    rows = [r for r in topic["form"]["rows"] if r.get("field_id") not in others]
    return " | ".join([topic["form"]["title"], *[re.sub(r"\{\w*\}", " | ", " | ".join([r["label"], r.get("section", ""), r.get("printed", ""), r.get("template", ""), *r.get("says", [])]))
                                                 for r in rows]])


def split(text):
    return re.findall(r"[a-z]+", text.lower())


# ---------- 值域 ----------

@by_topic
def test_every_program_drawn_field_has_a_range(topic):
    assert [f["field_id"] for f in topic["fields_pool"] if needs_values(topic, f) != bool(f.get("values"))] == []


@by_topic
def test_every_allowed_trap_has_enough_candidates(topic):
    word_limit = instruction_limit(topic["form"])
    variants, field_ids = {v["id"] for v in topic["variants"]}, {f["field_id"] for f in topic["fields_pool"]}
    for f in topic["fields_pool"]:
        assert set((f.get("values") or {}).get("variants", {})) <= variants, f["field_id"]
        for variant, trap in [(v, t) for v in sorted(variants) for t in f["allowed_traps"]] if f.get("values") else []:
            here = for_variant(f, variant)
            others = here["values"].get("with", {})
            assert set(others) <= field_ids - {f["field_id"]}, f["field_id"]
            pools = [set(candidates(for_set(here, drawn), trap, topic, PROFILE, create_rng(1))) for drawn in ((), *((k,) for k in others))]
            assert min(map(len, pools)) >= 3, (f["field_id"], variant, trap)
            for x in set().union(*pools):
                words = [w for w in x.split() if not w.isdigit()]
                assert len(words) <= word_limit and len(words) + any(w.isdigit() for w in x.split()) <= f["max_words"]
                assert trap != "similar_numbers" or confusable_twins(x)


@by_topic
def test_word_candidates_follow_the_rules(topic):
    printed, rows = printed_on(topic), {r.get("field_id"): r.get("template", "") for r in topic["form"]["rows"]}
    for variant in (v["id"] for v in topic["variants"]):
        for field_id, words in words_of(topic, variant).items():
            where = (topic["id"], variant, field_id)
            assert len(words) >= (3 if where[::2] in FEW_CHOICES else 6), where
            assert [x for x in words if appears_in(x, printed) or any(same_word(x, w) for w in split(printed))] == [], where
            assert [(a, b) for a, b in combinations(words, 2) if same_word(a, b)] == [], where
            assert spelling_problems([(x, x) for x in words], topic["country"]) == [], where
            if re.search(r"\ba \{\}", rows[field_id]):
                assert [x for x in words if x[0].lower() in "aeiou"] == [], where


@by_topic
def test_word_candidates_do_not_clash_with_the_other_fields(topic):
    """同一套的其他欄位：不能有同一個字的另一種寫法。
    兩個字的候選，最後一個字也不能出現在表上或別欄的候選裡：對話一定會講到，V17 會一直擋。"""
    for variant in (v["id"] for v in topic["variants"]):
        fields, printed = words_of(topic, variant), split(printed_on(topic, variant))
        for field_id, words in fields.items():
            others = [x for f, xs in fields.items() if f != field_id for x in xs]
            for a in words:
                rest, last = [b for b in others if b != a], split(a)[-1]
                assert [b for b in rest if same_word(a, b)] == [], (topic["id"], variant, field_id, a)
                assert " " not in a or last not in [*printed, *(w for b in rest for w in split(b))], (topic["id"], variant, field_id, a)


def test_printed_words_and_unknown_specs_are_refused():
    topic = {"form": {"title": "Form", "instruction": "x", "rows": [{"label": "Nights", "field_id": "n", "template": "Stay {} nights, leave before 11 a.m."}]}}
    f = {"field_id": "n", "values": {"range": [10, 12]}}
    assert candidates(f, "none", topic, PROFILE, None) == ["10", "12"]
    with pytest.raises(ValueError, match="看不懂"):
        candidates({**f, "values": {"rnage": [1, 2]}}, "none", topic, PROFILE, None)


# ---------- 抽到的值 ----------

@by_topic
def test_drawn_values_are_well_formed_and_distinct(topic):
    fields = {f["field_id"]: f for f in topic["fields_pool"]}
    for variant in topic["variants"]:
        for seed in range(120):
            s = drawn(topic, seed, variant["id"])
            assert {x["field_id"] for x in fixed(s)} == {x["field_id"] for x in s["slots"] if needs_values(topic, fields[x["field_id"]])}
            values = [v for x in fixed(s) for v in (x["value"], x.get("wrong_value")) if v]
            assert len({_key(v) for v in values}) == len(values)
            for x in fixed(s):
                assert ("wrong_value" in x) == (x["trap"] in WRONG_VALUE_TRAPS)
                for v in filter(None, (x["value"], x.get("wrong_value"))):
                    if x["type"] == "date":
                        day, month = v.split()
                        assert 13 <= int(day) <= 28 and month in MONTH_NAMES and parse_date(v)
                        assert month == x["value"].split()[1]
                    elif x["type"] == "phone":
                        assert re.fullmatch(r"07700 900 \d{3}", v)
                    elif x["type"] == "word":
                        assert v in (words_of(topic, variant["id"]).get(x["field_id"]) or WEEKDAYS)
                    else:
                        spec = for_set(for_variant(fields[x["field_id"]], variant["id"]), {y["field_id"] for y in s["slots"]})["values"]
                        assert "range" not in spec or spec["range"][0] <= int(v) <= spec["range"][1]      # 13 個小孩這種值域外的不出（#407）
                        assert re.fullmatch(r"[1-9]\d*", v) and int(number_word_to_digits(v)) <= x.get("max_value", 10 ** 9)


@by_topic
def test_drawn_values_never_trip_the_format_rules(topic):
    """V5 字數、V6 洩漏、V9 相近數字、V10 同套相同：把答案直接寫進假對話裡驗證，這幾條都不該出現。"""
    for variant in topic["variants"]:
        for seed in range(30):
            s = drawn(topic, seed, variant["id"])
            plan = assemble_plan(s, reply_to(s), "x")
            turns = [{"id": f"t{i}", "speaker": "A", "text": " ".join([a["answer"], a.get("wrong_value", ""), *confusable_twins(a["answer"])])}
                     for i, a in enumerate(plan["answers"])]
            script = {"turns": turns, "evidence": [{"question_id": a["question_id"], "turn": f"t{i}", "quote": a["answer"]} for i, a in enumerate(plan["answers"])]}
            issues = validate(s, plan, script, build_paper(topic, plan), topic, CONTENT["recipes"], PROFILE)["issues"]
            assert [i for i in issues if i["rule"] in ("V5", "V6", "V9", "V10", "V13")] == []


def test_a_variant_replaces_the_whole_range():
    f = {"field_id": "n", "values": {"range": [2, 8], "similar_range": [13, 19], "variants": {"couple": {"range": [2, 4]}}}}
    assert for_variant(f, "couple")["values"] == {"range": [2, 4]}
    assert for_variant(f, "group") is f


# 同一套的數字合起來、數字和情境都要說得通：（說明, 主題, 情境, 欄位, 算式, 下限, 上限），沒有下限或上限寫 None
NUMBERS_THAT_MUST_FIT = [
    ("通勤租車一台總價", "bike-hire", ["local"], ["daily_rate", "hire_days"], lambda rate, days: rate * days, 80, 500),
    ("通勤租車天數", "bike-hire", ["local"], ["hire_days"], lambda days: days, 28, None),
    ("租自行車每台押金", "bike-hire", ["tourist", "local"], ["deposit", "bikes"], lambda deposit, bikes: deposit / bikes, 20, 150),
    ("課程每週學費", "course-enrolment", ["beginner", "returning"], ["fee", "weeks"], lambda fee, weeks: fee / weeks, 9, 45),
    ("搬家每房箱數", "delivery-service", ["family"], ["boxes", "rooms"], lambda boxes, rooms: boxes / rooms, 5, 20),
    ("搬家每房箱數", "delivery-service", ["student"], ["boxes", "rooms"], lambda boxes, rooms: boxes / rooms, 3, 20),
    ("搬家每房報價", "delivery-service", ["family"], ["quote", "rooms"], lambda quote, rooms: quote / rooms, 90, 250),
    ("搬家每房報價", "delivery-service", ["student"], ["quote", "rooms"], lambda quote, rooms: quote / rooms, 50, 250),
    ("搬家每箱報價", "delivery-service", ["family"], ["quote", "boxes"], lambda quote, boxes: quote / boxes, 8, 25),
    ("搬家每箱報價", "delivery-service", ["student"], ["quote", "boxes"], lambda quote, boxes: quote / boxes, 6, 35),
    ("搬家小孩比房間多幾個", "delivery-service", ["family"], ["children", "rooms"], lambda kids, rooms: kids - rooms, None, 1),
    ("搬進宿舍的房間數", "delivery-service", ["student"], ["rooms"], lambda rooms: rooms, None, 4),
    ("租屋每房預算", "flat-rental", ["student", "family"], ["budget", "bedrooms"], lambda budget, rooms: budget / rooms, 250, 750),
    ("租屋每人預算", "flat-rental", ["student"], ["budget", "flatmates"], lambda budget, mates: budget / (mates + 1), 300, 700),
    ("租屋臥室比合租的人多幾間", "flat-rental", ["student"], ["bedrooms", "flatmates"], lambda rooms, mates: rooms - mates, 1, None),
    ("課程結束後多留幾天", "airport-customs", ["student"], ["stay_length", "course_months"], lambda nights, months: nights - 31 * months, 1, 120),
    ("商務停留晚數", "airport-customs", ["business"], ["stay_length"], lambda nights: nights, None, 14),
    ("租屋小孩比臥室多幾個", "flat-rental", ["family"], ["children", "bedrooms"], lambda kids, rooms: kids - rooms, None, 1),
    ("租屋押金週數", "flat-rental", ["student", "family"], ["deposit_weeks"], lambda weeks: weeks, None, 5),
    ("旅館每人房價", "hotel-booking", ["holiday", "business"], ["room_rate", "guests"], lambda rate, guests: rate / guests, 19, 93),
    ("打工學生的年資", "job-agency", ["student"], ["years_experience"], lambda years: years, None, 4),
    ("剛搬來的人住了幾年", "library-card", ["resident"], ["years_resident"], lambda years: years, None, 4),
    ("餐廳訂金佔餐費%", "restaurant-booking", ["birthday", "work"], ["deposit", "guests", "price_per_head"], lambda deposit, guests, price: 100 * deposit / (guests * price), 5, 50),
    ("跟團每天團費", "tour-booking", ["couple", "group"], ["price", "days"], lambda price, days: price / days, 50, 200),
    ("社團人數", "tour-booking", ["group"], ["people"], lambda people: people, 8, None),
    ("社團每人訂金", "tour-booking", ["group"], ["group_deposit", "people"], lambda deposit, people: deposit / people, 40, 125),
    ("社團訂金佔團費%", "tour-booking", ["group"], ["group_deposit", "people", "price"], lambda deposit, people, price: 100 * deposit / (people * price), 5, 30),
]


def numbers_of(topic_id, variant, field_id, drawn=()):
    """這個情境的數字欄位抽得到的全部值；drawn 是同一套還抽到哪些欄位（值域的 with）。"""
    topic = next(t for t in TOPICS if t["id"] == topic_id)
    field = next(f for f in topic["fields_pool"] if f["field_id"] == field_id)
    return [int(x) for x in candidates(for_set(for_variant(field, variant), drawn), "none", topic, PROFILE, None)]


def drawn_together(topic_id, variant, field_ids):
    """這幾個欄位都抽到時，值域 with 寫的其他欄位有沒有一起抽到，每一種情形。"""
    topic = next(t for t in TOPICS if t["id"] == topic_id)
    keys = {k for f in topic["fields_pool"] if f["field_id"] in field_ids for k in for_variant(f, variant)["values"].get("with", {})} - {*field_ids}
    return [{*field_ids, *more} for n in range(len(keys) + 1) for more in combinations(sorted(keys), n)]


@pytest.mark.parametrize("topic_id, variant, field_ids, formula, lo, hi",
                         [pytest.param(topic, v, *rest, id=f"{topic}-{v}-{name}") for name, topic, variants, *rest in NUMBERS_THAT_MUST_FIT for v in variants])
def test_numbers_in_one_set_fit_together(topic_id, variant, field_ids, formula, lo, hi):
    """窮舉每一種搭配；同一套的值互不相同，有相等的不會一起出現，不用查。"""
    combos = [c for drawn in drawn_together(topic_id, variant, field_ids)
              for c in product(*(numbers_of(topic_id, variant, f, drawn) for f in field_ids)) if len(set(c)) == len(c)]
    bad = [c for c in combos if lo is not None and formula(*c) < lo or hi is not None and formula(*c) > hi]
    assert combos and not bad, f"{len(bad)}／{len(combos)} 種搭配超出 {lo}–{hi}，例如 {bad[0]}"


def test_student_flat_alone_and_shared():
    """學生沒提到合租：預算、臥室不會是一大間的；提到合租才是整間的。"""
    def numbers(field_id, *drawn):
        return numbers_of("flat-rental", "student", field_id, drawn)
    assert max(numbers("budget")) <= 1100
    assert max(numbers("bedrooms")) <= 4
    assert 1000 <= min(numbers("budget", "bedrooms")) and max(numbers("budget", "bedrooms")) <= 1500
    assert min(numbers("budget", "flatmates")) >= 1800 and min(numbers("budget", "bedrooms", "flatmates")) >= 1800


def test_student_flat_always_leaves_a_deposit_to_draw():
    """租屋學生的合租、臥室都改口時，一共用掉四個不同的數字，押金還要有值可選。"""
    flatmates, bedrooms, deposit = (numbers_of("flat-rental", "student", f, ("flatmates",)) for f in ("flatmates", "bedrooms", "deposit_weeks"))
    used = [{*a, *b} for a in combinations(flatmates, 2) for b in combinations(bedrooms, 2) if not {*a} & {*b}]
    assert used and [u for u in used if not {*deposit} - u] == []


def test_a_field_drawn_together_replaces_the_whole_range():
    """with：都沒抽到用平常的，抽到一個用那一份，抽到兩個用寫在前面的。"""
    f = {"field_id": "n", "values": {"range": [1, 9], "step": 2, "with": {"b": {"range": [20, 29]}, "a": {"range": [30, 39]}}}}
    assert for_set(f, {"n", "c"}) is f
    assert for_set(f, {"n", "a"})["values"] == {"range": [30, 39]}
    assert for_set(f, {"n", "a", "b"})["values"] == {"range": [20, 29]}
    topic = {"id": "t", "form": {"title": "Form", "instruction": "x", "rows": [{"label": x, "field_id": x} for x in ("n", "a")]}, "fields_pool": [f, {"field_id": "a"}]}
    for others, lo, hi in (([], 1, 9), (["a"], 30, 39)):
        slots = [{"question_id": x, "field_id": x, "type": "number", "trap": "none"} for x in ["n", *others]]
        value = fill_values({"topic": "t", "variant": "v", "seed": 1, "slots": slots}, topic, PROFILE)[0]["value"]
        assert lo <= int(value) <= hi


def test_airport_student_stays_longer_than_the_course():
    """停留晚數一定比課程月數長。"""
    topic = next(t for t in TOPICS if t["id"] == "airport-customs")
    both = 0
    for seed in range(300):
        s = {x["field_id"]: x for x in drawn(topic, seed, "student")["slots"]}
        if "stay_length" in s:
            assert 190 <= int(s["stay_length"]["value"]) <= 230
            if "course_months" in s:
                both += 1
                assert int(s["course_months"]["value"]) * 31 < int(s["stay_length"]["value"])
    assert both


def test_three_digit_number_word_is_marked_and_validated_like_any_other():
    """number_word 的三位數（學生停留晚數）：批改、可接受答案的字數、plan 核對、V3b、V5、V9 都照常。"""
    words = "two hundred and fifteen"
    entry = {"answer": "215", "accepted": [words], "answer_policy": "number_word"}
    assert all(matches_answer("number_word", x, entry) for x in ("215", words, "Two hundred and fifteen"))
    assert not any(matches_answer("number_word", x, entry) for x in ("15", "250", "two hundred and fifty"))
    assert over_limit_forms(entry, 2) == [] and confusable_twins("215") == ["50"]
    topic = next(t for t in TOPICS if t["id"] == "airport-customs")
    s = next(s for s in (drawn(topic, n, "student") for n in range(2000)) if any(x["field_id"] == "stay_length" and x["trap"] == "none" for x in s["slots"]))
    target = next(x for x in s["slots"] if x["field_id"] == "stay_length")
    target.update(value="215", trap="similar_numbers")       # 配方不再出這種陷阱（#407），舊題組還有，V9 要照樣擋
    values = reply_to(s)
    next(v for v in values["values"] if v["question_id"] == target["question_id"])["accepted"] = [words]
    assert plan_problems(s, values, 2) == []
    plan = assemble_plan(s, values, "x", 2)
    answer = next(a for a in plan["answers"] if a["question_id"] == target["question_id"])
    assert (answer["answer"], answer["accepted"]) == ("215", [words]) and "dropped_accepted" not in plan

    def rules(said):
        script = {"turns": [{"id": "t1", "speaker": "B", "text": said}], "evidence": [{"question_id": target["question_id"], "turn": "t1", "quote": said}]}
        issues = validate(s, plan, script, build_paper(topic, plan), topic, CONTENT["recipes"], PROFILE)["issues"]
        return {i["rule"] for i in issues if i.get("question_id") == target["question_id"]} & {"V3b", "V5", "V6", "V9", "V10", "V13", "V25"}
    assert rules("215 nights, not 250.") == set()
    assert rules("215 nights.") == {"V9"}
    assert rules("250 nights.") == {"V3b"}


def test_lost_date_is_before_leaving_date_in_the_same_month():
    topic = next(t for t in TOPICS if t["id"] == "lost-property")
    seen = 0
    for seed in range(300):
        date = {x["field_id"]: parse_date(x["value"]) for x in drawn(topic, seed, "visitor")["slots"] if x["type"] == "date"}
        if len(date) == 2:
            seen += 1
            assert date["lost_date"]["month"] == date["leaving_date"]["month"] and date["lost_date"]["day"] < date["leaving_date"]["day"]
    assert seen


# ---------- 可重現、避開重複 ----------

def test_same_seed_and_same_sets_give_the_same_values(tmp_path):
    topic = TOPICS[0]["id"]
    for folder in ("a", "b"):
        for i in range(3):
            run_draw(tmp_path / folder / f"s1-x-{i}", i, topic=topic)
    a, b = (run_draw(tmp_path / folder / "s1-x-9", 9, topic=topic)["skeleton.json"] for folder in ("a", "b"))
    assert a == b
    assert [x.get("value") for x in drawn(TOPICS[0], 1)["slots"]] == [x.get("value") for x in drawn(TOPICS[0], 1)["slots"]]
    base = draw_from_topic(1, TOPICS[0], CONTENT["recipes"], PROFILE)
    other = [fill_values({**base, "seed": n}, TOPICS[0], PROFILE) for n in range(5)]
    assert len({json.dumps(x) for x in other}) == 5


def test_a_batch_repeats_no_phone_and_spreads_weekdays(tmp_path):
    phones, days, n = [], Counter(), 0
    for topic in TOPICS:
        for variant in topic["variants"]:
            for _ in range(2):
                n += 1
                s = run_draw(tmp_path / f"s1-x-{n:04d}", n, topic=topic["id"], variant=variant["id"])["skeleton.json"]
                phones += [x["value"] for x in s["slots"] if x["type"] == "phone"]
                days.update({x["value"] for x in fixed(s) if x["value"] in WEEKDAYS})
    assert len(phones) > 20 and len(set(phones)) == len(phones)
    assert max(days.values()) <= n / 5


def test_redrawing_a_set_ignores_itself(tmp_path):
    first = run_draw(tmp_path / "s1-x-1", 5)["skeleton.json"]
    assert run_draw(tmp_path / "s1-x-1", 5)["skeleton.json"] == first


def test_counts_old_sets_from_the_plan_but_not_their_weekdays(tmp_path):
    def old(name, extra=None):
        d = tmp_path / name
        d.mkdir()
        slots = [{"question_id": "q01", "field_id": "phone", "type": "phone"}, {"question_id": "q02", "field_id": "guests", "type": "number"},
                 {"question_id": "q03", "field_id": "start_day", "type": "word"}]
        (d / "skeleton.json").write_text(json.dumps({"topic": "t", "slots": slots, **(extra or {})}))
        (d / "plan.json").write_text(json.dumps({"answers": [{"question_id": q, "answer": a} for q, a in (("q01", "07700 900 582"), ("q02", "4"), ("q03", "Thursday"))]}))
    old("s1-a")
    old("s1-b")
    old("s4-a", {"ielts_section": 4})
    (tmp_path / "broken").mkdir()
    (tmp_path / "broken" / "skeleton.json").write_text("{")
    assert used_values(tmp_path) == {"phone": {"07700900582": 2}, ("t", "guests"): {"4": 2}}
    assert used_values(tmp_path, skip=tmp_path / "s1-a") == {"phone": {"07700900582": 1}, ("t", "guests"): {"4": 1}}


def word_set(folder, name, answer, drawn_by_program=False, topic="car-rental", field_id="fuel_policy"):
    """一套只有一題文字題的題組；drawn_by_program 決定答案是骨架抽的，還是 AI 自己想的。"""
    d = folder / name
    d.mkdir(parents=True)
    s = {"question_id": "q01", "field_id": field_id, "type": "word", **({"value": answer} if drawn_by_program else {})}
    (d / "skeleton.json").write_text(json.dumps({"topic": topic, "slots": [s]}))
    (d / "plan.json").write_text(json.dumps({"answers": [{"question_id": "q01", "answer": answer}]}))


def test_words_written_by_ai_count_once_and_drawn_words_count_every_time(tmp_path):
    sets = [("diesel", False), ("diesel", False), ("Diesel", False), ("petrol", False), ("petrol", True), ("hybrid", True), ("hybrid", True)]
    for folder, order in (("a", sets), ("b", sets[::-1])):
        for i, (answer, by_program) in enumerate(order):
            word_set(tmp_path / folder, f"s1-x-{i}", answer, by_program)
        word_set(tmp_path / folder, "s1-y-0", "diesel", field_id="insurance")          # 別的欄位
        word_set(tmp_path / folder, "s1-y-1", "diesel", topic="bike-hire")              # 別的主題
        word_set(tmp_path / folder, "s1-y-2", "Thursday", field_id="pickup_day")        # 舊的星期不算
        word_set(tmp_path / folder, "s1-y-3", "Friday", True, field_id="pickup_day")
        assert used_values(tmp_path / folder) == {("car-rental", "fuel_policy"): {"diesel": 1, "petrol": 2, "hybrid": 2}, ("car-rental", "insurance"): {"diesel": 1},
                                                  ("bike-hire", "fuel_policy"): {"diesel": 1}, "weekday": {"friday": 1}}


def draw_word(folder, i, topic, field_id, variant):
    d = folder / f"s1-new-{i:03d}"
    s = {"topic": topic["id"], "variant": variant, "seed": i, "slots": [{"question_id": "q01", "field_id": field_id, "type": "word", "trap": "none"}]}
    s["slots"] = fill_values(s, topic, PROFILE, d)
    d.mkdir()
    (d / "skeleton.json").write_text(json.dumps(s), encoding="utf-8")
    return s["slots"][0]["value"]


def test_the_old_favourite_waits_one_round_and_then_comes_back(tmp_path):
    """12 套舊題組都是 diesel：先把沒用過的抽過一輪，之後和別的一樣常出現，不會變成一定不是 diesel。"""
    topic = next(t for t in TOPICS if t["id"] == "car-rental")
    for i in range(12):
        word_set(tmp_path, f"s1-old-{i}", "diesel")
    got = [draw_word(tmp_path, i, topic, "fuel_policy", "tourist") for i in range(11)]
    assert set(got[:3]) == {"petrol", "electric", "hybrid"} and Counter(got) == {"petrol": 3, "electric": 3, "hybrid": 3, "diesel": 2}


@by_topic
def test_forty_sets_of_a_topic_spread_every_word_field(topic, tmp_path):
    seen = {}
    for i in range(40):
        for x in run_draw(tmp_path / f"s1-x-{i:04d}", i, topic=topic["id"])["skeleton.json"]["slots"]:
            if x["type"] == "word" and x.get("value") and x["value"] not in WEEKDAYS:
                seen.setdefault(x["field_id"], Counter())[x["value"]] += 1
    often = {f: c for f, c in seen.items() if c.total() >= 8}
    assert often and {f: c for f, c in often.items() if max(c.values()) > 0.4 * c.total()} == {}


@pytest.mark.parametrize("name, text", [("skeleton.json", x) for x in ("{}", "[]", "null", '{"topic": "t", "slots": [{"question_id": "q01"}]}', '{"topic": "t", "slots": null}')]
                         + [("plan.json", x) for x in ("{}", "[]", "null", '{"answers": [{"question_id": "q01"}]}')])
def test_a_malformed_set_is_skipped_whole(tmp_path, name, text):
    skeleton = {"topic": "t", "slots": [{"question_id": "q01", "field_id": "phone", "type": "phone"}, {"question_id": "q02", "field_id": "n", "type": "number", "value": "4"}]}
    for d in ("s1-bad", "s1-good"):
        (tmp_path / d).mkdir()
        (tmp_path / d / "skeleton.json").write_text(json.dumps(skeleton))
    (tmp_path / "s1-bad" / name).write_text(text)
    assert used_values(tmp_path) == {("t", "n"): {"4": 1}}
    assert run_draw(tmp_path / "s1-new", 1)["skeleton.json"]


# ---------- 不出相近數字（#407）、值域夠不夠 ----------

def test_recipes_are_distinct_ten_questions_and_never_ask_for_similar_numbers():
    recipes = CONTENT["recipes"]
    assert all(sum(r["traps"].values()) == 10 and r["traps"]["similar_numbers"] == 0 for r in recipes)
    assert len({json.dumps(r["traps"], sort_keys=True) for r in recipes}) == len(recipes)


@by_topic
def test_every_recipe_can_be_drawn_for_every_variant(topic):
    for recipe in CONTENT["recipes"]:
        for variant in topic["variants"]:
            for seed in range(20):
                s = draw_from_topic(seed, topic, [recipe], PROFILE, variant["id"])
                got = Counter(x["trap"] for x in s["slots"])
                assert len(s["slots"]) == 10 and got == {t: n for t, n in recipe["traps"].items() if n}


@pytest.mark.parametrize("topic_id, field_id", [("job-agency", "hours"), ("gym-membership", "work_floor"), ("tour-booking", "people")])
def test_plain_numbers_use_the_whole_range(tmp_path, topic_id, field_id):
    """值域內的 13–19、30–90 不再避開，值域外的（夫妻 13 人）抽不到。每次都挑沒用過的值，抽「值域大小」次剛好抽完一輪，和種子無關。"""
    topic = next(t for t in TOPICS if t["id"] == topic_id)
    f = next(f for f in topic["fields_pool"] if f["field_id"] == field_id)
    variant = topic["variants"][0]["id"]                     # tour-booking 是 couple
    lo, hi = for_variant(f, variant)["values"]["range"]
    got = []
    for i in range(hi - lo + 1):
        d = tmp_path / f"s1-x-{i}"
        s = {"topic": topic_id, "variant": variant, "seed": i, "slots": [{"question_id": "q01", "field_id": field_id, "type": "number", "trap": "none"}]}
        s["slots"] = fill_values(s, topic, PROFILE, d)
        d.mkdir()
        (d / "skeleton.json").write_text(json.dumps(s), encoding="utf-8")
        got.append(int(s["slots"][0]["value"]))
    assert sorted(got) == list(range(lo, hi + 1))


@by_topic
def test_ranges_are_big_enough_even_if_every_field_is_drawn(topic):
    """比實際更嚴：全部欄位都抽到，任兩題改口，值還是不會用光。"""
    for variant in topic["variants"]:
        fields = [f for f in topic["fields_pool"] if f["type"] == "number" and "digits" not in f["values"] and variant["id"] in f.get("only_variants", [variant["id"]])]
        fixes = [f["field_id"] for f in fields if "self_correction" in f["allowed_traps"]]
        for two in combinations(fixes, 2):
            slots = [{"question_id": f["field_id"], "field_id": f["field_id"], "type": "number", "trap": "self_correction" if f["field_id"] in two else "none"} for f in fields]
            for seed in range(3):
                fill_values({"topic": topic["id"], "variant": variant["id"], "seed": seed, "slots": slots}, topic, PROFILE)


# ---------- 交給 AI、核對 ----------

def slot(**extra):
    return {"question_id": "q01", "field_id": "arrival_date", "type": "date", "trap": "self_correction", "answer_policy": "date_equivalence", "max_words": 2,
            "value": "23 May", "wrong_value": "26 May", **extra}


def test_the_prompt_gives_the_value_instead_of_the_trap():
    topic = next(t for t in TOPICS if t["id"] == "hotel-booking")
    s = {"topic": topic["id"], "variant": "holiday", "slots": [slot()]}
    prompt = build_plan_prompt(topic, s, PROFILE)
    assert 'answer must be exactly "23 May"; wrong_value must be exactly "26 May". Do not add a day of the week' in prompt
    assert "SELF-CORRECTION: also give" not in prompt


@pytest.mark.parametrize("given, key", [({"answer": "24 May", "wrong_value": "26 May"}, "`answer`"), ({"answer": "23 May", "wrong_value": "27 May"}, "`wrong_value`")])
def test_a_reply_that_changes_the_value_is_sent_back(given, key):
    s = {"topic": "hotel-booking", "variant": "holiday", "recipe": "T0", "seed": 1, "slots": [slot()]}
    values = {"values": [{"question_id": "q01", **given}]}
    problems = plan_problems(s, values)
    assert len(problems) == 1 and key in problems[0] and "already chosen" in problems[0]
    with pytest.raises(AssembleError, match="照用程式抽好的"):
        assemble_plan(s, values, "x")
    good = {"values": [{"question_id": "q01", "answer": " 23 May ", "wrong_value": "26 May"}]}
    assert plan_problems(s, good) == [] and assemble_plan(s, good, "x")["answers"][0]["answer"] == "23 May"


def test_a_drawn_word_must_be_used_as_it_is():
    s = {"topic": "hotel-booking", "variant": "holiday", "recipe": "T0", "seed": 1,
         "slots": [slot(field_id="view", type="word", trap="distractor", answer_policy="exact_word", value="lake", wrong_value="castle")]}
    assert 'answer must be exactly "lake"; wrong_value must be exactly "castle".' in build_plan_prompt(next(t for t in TOPICS if t["id"] == "hotel-booking"), s, PROFILE)
    changed = {"values": [{"question_id": "q01", "answer": "harbour", "wrong_value": "castle"}]}
    assert plan_problems(s, changed) == ['q01: the program has already chosen this value; `answer` must be exactly "lake".']
    with pytest.raises(AssembleError, match="照用程式抽好的"):
        assemble_plan(s, changed, "x")
    assert plan_problems(s, {"values": [{"question_id": "q01", "answer": "lake", "wrong_value": "castle"}]}) == []


@pytest.mark.parametrize("kind", ["word", "date"])
@pytest.mark.parametrize("key", ["answer", "wrong_value"])
def test_v13_blocks_a_hand_edited_value(key, kind):
    topic = next(t for t in TOPICS if t["id"] == "hotel-booking")
    s = next(s for s in (drawn(topic, n) for n in range(200)) if any(x.get("wrong_value") and x["type"] == kind for x in s["slots"]))
    plan = assemble_plan(s, reply_to(s), "x")
    target = next(x["question_id"] for x in s["slots"] if x.get("wrong_value") and x["type"] == kind)
    script = {"turns": [], "evidence": []}

    def v13():
        issues = validate(s, plan, script, build_paper(topic, plan), topic, CONTENT["recipes"], PROFILE)["issues"]
        return [(i["question_id"], i["message"]) for i in issues if i["rule"] == "V13"]
    assert v13() == []
    next(a for a in plan["answers"] if a["question_id"] == target)[key] = "手改"
    assert [q for q, m in v13() if key in m] == [target]


# ---------- 舊題組、其他 section 不受影響 ----------

OLD = json.loads((FIX / "set-sample" / "skeleton.json").read_text(encoding="utf-8"))


def test_old_skeletons_keep_their_prompt_and_still_assemble():
    topic = next(t for t in TOPICS if t["id"] == OLD["topic"])
    assert not fixed(OLD)
    assert {s["field_id"] for s in OLD["slots"]} & set(words_of(topic, OLD["variant"]))       # 有現在會抽的文字題（#409）
    prompt = build_plan_prompt(topic, OLD, PROFILE)
    assert "FIXED VALUE" not in prompt
    without_ranges = {**topic, "fields_pool": [{k: v for k, v in f.items() if k != "values"} for f in topic["fields_pool"]]}
    assert build_plan_prompt(without_ranges, OLD, PROFILE) == prompt
    plan = json.loads((FIX / "set-sample" / "plan.json").read_text(encoding="utf-8"))
    assert plan_problems(OLD, {"values": plan["answers"]}) == []
    assert [a["answer"] for a in assemble_plan(OLD, {"values": plan["answers"]}, "x")["answers"]] == [a["answer"] for a in plan["answers"]]


def test_adding_ranges_to_a_topic_does_not_touch_old_sets(tmp_path):
    """快照是加值域之前的主題檔，目前主題檔多了 values：topic-usage 判不受影響，指紋鏈照樣最新。"""
    d = tmp_path / "results" / "sets" / "s1-fix-0001"
    d.parent.mkdir(parents=True)
    shutil.copytree(stamped_fixture(tmp_path / "tmp"), d)
    topic = next(t for t in TOPICS if t["id"] == OLD["topic"])
    before = {**topic, "fields_pool": [{k: v for k, v in f.items() if k != "values"} for f in topic["fields_pool"]]}
    old = {**CONTENT, "topics": [before if t is topic else t for t in TOPICS]}
    (d / "content.json").write_text(json.dumps({"topic": before, "recipes": CONTENT["recipes"], "profile": PROFILE}), encoding="utf-8")
    stamp_ready(d, old)
    r = compare_set(d, TOPICS)
    assert (r["state"], r["redo_from"]) == ("unaffected", None), r
    chain = check_chain(load_meta(d), read_set(d), content_for(d, CONTENT))
    assert all(x["state"] == "ok" for x in chain if x["stage"] in ("skeleton", "plan", "script", "paper")), chain


def test_the_paper_never_shows_the_values(tmp_path):
    files = run_draw(tmp_path / "s1-x-1", 3)
    assert fixed(files["skeleton.json"]) and "value" not in json.dumps(files["paper.json"])


@pytest.mark.parametrize("section", OTHER_SECTIONS)
def test_other_sections_are_not_filled(section):
    rules = for_section(CONTENT, section)
    for topic in rules["topics"][:3]:
        s = draw_from_topic(1, topic, rules["recipes"], rules["profile"])
        s["cast"], s["locale"] = cast_for_topic(s, topic, CONTENT["voices"])
        assert fill_values(s, topic, rules["profile"]) == s["slots"] and not fixed(s)
