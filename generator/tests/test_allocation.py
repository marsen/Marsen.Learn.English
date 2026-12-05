"""#314：完整考卷的分配表（content/allocation.json）和主題庫對得上、不撞題材。新增主題時要擴充這張表。"""
import json
from collections import Counter
from pathlib import Path

from src.content import for_section, load_content

ROOT = Path(__file__).resolve().parent.parent
C = load_content()
PLAN = json.loads((ROOT / "content" / "allocation.json").read_text(encoding="utf-8"))
TOPICS = {n: {t["id"]: t for t in for_section(C, n)["topics"]} for n in (1, 2, 3, 4)}


def ids_of(s):
    """這套用到的主題 id；待補（null，#323 刪主題留下的）的格子跳過。"""
    return [t for t in (s["s1"], *(c[0] if c else None for c in (s[f"s{n}"] for n in (2, 3, 4)))) if t]


def test_sets_are_numbered_from_one_and_cover_28_exams():
    assert [s["set"] for s in PLAN["sets"]] == list(range(1, len(PLAN["sets"]) + 1))
    assert len(PLAN["sets"]) >= 28


def test_every_entry_is_a_real_topic_and_variant_of_that_section():
    for s in PLAN["sets"]:
        assert s["s1"] is None or s["s1"] in TOPICS[1], s
        for n in (2, 3, 4):
            if s[f"s{n}"] is None:
                continue
            tid, vid = s[f"s{n}"]
            assert tid in TOPICS[n], (s["set"], tid)
            assert vid in {v["id"] for v in TOPICS[n][tid]["variants"]}, (s["set"], tid, vid)


def test_a_variant_is_used_at_most_once():
    """同一個情境不重複用；要多出幾套，先替主題加新情境。"""
    for n in (2, 3, 4):
        used = Counter(tuple(s[f"s{n}"]) for s in PLAN["sets"] if s[f"s{n}"])
        assert not [k for k, c in used.items() if c > 1], n


def test_every_topic_in_the_library_is_in_the_plan():
    """新增主題後要擴充分配表，不然它在量產時不會被用到。"""
    for n in (1, 2, 3, 4):
        used = {s["s1"] for s in PLAN["sets"]} if n == 1 else {s[f"s{n}"][0] for s in PLAN["sets"] if s[f"s{n}"]}
        assert set(TOPICS[n]) <= used, (n, sorted(set(TOPICS[n]) - used))


def test_topics_kept_apart_never_share_an_exam():
    everything = {tid for ts in TOPICS.values() for tid in ts}
    for a, b in PLAN["apart"]:
        assert a in everything and b in everything, (a, b)
    for s in PLAN["sets"]:
        ids = set(ids_of(s))
        clash = [p for p in PLAN["apart"] if set(p) <= ids]
        assert not clash, (s["set"], clash)
