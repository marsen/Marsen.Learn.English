"""#314：Section 4 的主題庫撐得起 28 套完整考卷（14 個主題 × 2 個情境）。
#405 起筆記表由 AI 每套自己寫；主題檔的 form.rows 是「已經問過的句子」和句型示範，新主題可以不寫，有寫才查。"""
import json

import pytest

from src.content import for_section, load_content
from src.steps.draw import STEP as DRAW
from src.steps.draw import draw, pick_section
from src.steps.paper import build_paper
from tests.test_run import without_ai_notes

C = load_content()
S4 = for_section(C, 4)["topics"]
VARIANTS = [(t["id"], v["id"]) for t in S4 for v in t["variants"]]
WITH_ROWS = [t for t in S4 if t["form"].get("rows")]
OWN_NOTES = [(t["id"], v["id"]) for t in WITH_ROWS for v in t["variants"]]


def topic(tid):
    return next(t for t in S4 if t["id"] == tid)


def test_fourteen_topics_with_two_variants_each():
    assert len(S4) >= 14
    for t in S4:
        assert len(t["variants"]) >= 2, t["id"]
        assert len({v["id"] for v in t["variants"]}) == len(t["variants"]), t["id"]


def test_first_word_of_topic_id_is_unique_across_all_sections():
    """題組名稱是 s<section>-<主題 id 第一個字>-0001；Section 4 內不能撞，也不和其他 section 撞，完整考卷裡比較好認。"""
    firsts = [t["id"].split("-")[0] for t in S4]
    assert len(firsts) == len(set(firsts)), sorted(firsts)
    others = {t["id"].split("-")[0] for n in (1, 2, 3) for t in for_section(C, n)["topics"]}
    assert not set(firsts) & others


def test_one_lecturer_country_and_host():
    for t in S4:
        assert [s["id"] for s in t["speakers"]] == ["A"], t["id"]
        assert t["country"] == "GB" and t["host"] == "A", t["id"]
        assert t["about"] and t["title"] and t["form"]["title"], t["id"]


def test_every_variant_is_a_university_class_with_its_own_announcement():
    """#284：開場要像大學講課，不能是對一般民眾的公開講座；情境 id 也不用 customer_ages 的鍵。"""
    ages = set(C["voices"]["customer_ages"])
    for t in S4:
        for v in t["variants"]:
            assert v["id"] != "public" and v["id"] not in ages, (t["id"], v["id"])
            assert "大學" in v["setting"] and "民眾" not in v["setting"], (t["id"], v["id"])
            assert v["announce"].startswith("You will hear a lecture about "), (t["id"], v["id"])


def test_each_variant_has_its_own_notes():
    """有寫筆記列的主題：每個欄位只屬於一個情境，問過的句子才分得出是哪個情境的。"""
    for t in WITH_ROWS:
        vids = {v["id"] for v in t["variants"]}
        rows = {r["field_id"]: r for r in t["form"]["rows"]}
        assert {f["field_id"] for f in t["fields_pool"]} == set(rows), t["id"]
        sections_of = {}
        for f in t["fields_pool"]:
            assert len(f.get("only_variants") or []) == 1 and f["only_variants"][0] in vids, (t["id"], f["field_id"])
            assert f["type"] == "word" and f["max_words"] == 1 and f["answer_policy"] == "exact_word", (t["id"], f["field_id"])
            sections_of.setdefault(f["only_variants"][0], set()).add(rows[f["field_id"]]["section"])
        for vid in vids:
            assert sum(1 for f in t["fields_pool"] if f["only_variants"] == [vid]) >= 10, (t["id"], vid)
        heads = list(sections_of.values())
        assert not set.intersection(*heads), t["id"]                                    # 兩個情境的段標題不同
        assert set().union(*heads) == set(t["form"]["section_styles"]), t["id"]


@pytest.mark.parametrize("topic_id,variant", OWN_NOTES)
def test_every_variant_draws_ten_questions_from_its_own_notes(topic_id, variant):
    """沒有 notes_source 的設定（#405 以前的快照）照舊從主題檔的筆記抽。"""
    t = topic(topic_id)
    own = {f["field_id"] for f in t["fields_pool"] if f["only_variants"] == [variant]}
    _, topics, recipes, profile = pick_section(without_ai_notes(C), topic_id)
    for seed in range(1, 21):
        sk = draw(seed, topics, recipes, profile, variant_id=variant)
        assert sk["variant"] == variant and len(sk["slots"]) == 10
        assert {s["field_id"] for s in sk["slots"]} <= own
        paper = build_paper(topic=t, skeleton=sk)
        assert len(paper["rows"]) == 10 and all(r["field_id"] in own for r in paper["rows"])


@pytest.mark.parametrize("topic_id,variant", VARIANTS)
def test_every_variant_can_be_drawn_and_cast(topic_id, variant):
    out = DRAW.run({"flags": {"seed": 7, "topic": topic_id, "variant": variant}, "content": C})
    sk = json.loads(out["stdout"])
    assert sk["topic"] == topic_id and sk["variant"] == variant and sk["ielts_section"] == 4
    assert sk["locale"] == {"country": "GB", "host": "A"}
    assert sk["cast"]["A"]["accent"] == "en-GB" and not set(sk["cast"]) - {"A", "speller"}      # 講者一人；speller 是不出聲的固定欄位
