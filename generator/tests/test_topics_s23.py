"""#301：Section 2、3 的主題庫撐得起 28 套完整考卷（每個主題 2 個情境，28 套剛好用一輪）。"""
import json

import pytest

from src.content import for_section, load_content
from src.steps.draw import STEP as DRAW

C = load_content()
SECTIONS = {2: 1, 3: 2}      # section → 說話者人數


def topics(section):
    return for_section(C, section)["topics"]


@pytest.mark.parametrize("section", [2, 3])
def test_each_section_has_fourteen_topics_with_two_variants_each(section):
    assert len(topics(section)) >= 14
    assert sum(len(t["variants"]) for t in topics(section)) >= 28
    for t in topics(section):
        assert len(t["variants"]) >= 2, t["id"]
        assert len({v["id"] for v in t["variants"]}) == len(t["variants"]), t["id"]


@pytest.mark.parametrize("section", [2, 3])
def test_first_word_of_topic_id_is_unique_within_a_section(section):
    """題組名稱是 s<section>-<主題 id 第一個字>-0001，第一個字撞了編號會混在一起。"""
    firsts = [t["id"].split("-")[0] for t in topics(section)]
    assert len(firsts) == len(set(firsts)), sorted(firsts)


@pytest.mark.parametrize("section", [2, 3])
def test_speakers_country_and_host_follow_the_section(section):
    for t in topics(section):
        assert len(t["speakers"]) == SECTIONS[section], t["id"]
        assert t["country"] == "GB" and t.get("host", "A") == "A", t["id"]
        assert t["about"] and t["announce"] and t["paper_title"], t["id"]


def test_section3_variant_ids_do_not_pick_up_customer_ages():
    """B 的年齡依 voices.json 的 customer_ages[情境 id]；Section 3 的情境不能剛好叫 student、parent…"""
    ages = set(C["voices"]["customer_ages"])
    for t in topics(3):
        assert not ages & {v["id"] for v in t["variants"]}, t["id"]


@pytest.mark.parametrize("topic_id,variant", [(t["id"], v["id"]) for n in (2, 3) for t in for_section(C, n)["topics"] for v in t["variants"]])
def test_every_variant_can_be_drawn_and_cast(topic_id, variant):
    out = DRAW.run({"flags": {"seed": 7, "topic": topic_id, "variant": variant}, "content": C})
    sk = json.loads(out["stdout"])
    assert sk["topic"] == topic_id and sk["variant"] == variant
    assert sk["locale"] == {"country": "GB", "host": "A"}
    assert sk["cast"]["A"]["accent"] == "en-GB"
