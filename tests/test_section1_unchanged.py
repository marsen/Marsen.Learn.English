"""Section 1 的出題結果不能因為加了別的 section 而改變：
tests/fixtures/section1-draw-baseline.json 是加 Section 4 之前，用真題庫、種子 1–50 抽到的主題、情境、配方、欄位、陷阱與選角。"""
import json
from pathlib import Path

from src.content import load_content
from src.core.cast import assign_cast
from src.steps.draw import draw

BASELINE = json.loads((Path(__file__).parent / "fixtures" / "section1-draw-baseline.json").read_text(encoding="utf-8"))


def test_section1_draws_are_the_same_as_before_section4():
    c = load_content()
    for want in BASELINE:
        sk = draw(want["seed"], c["topics"], c["recipes"], c["profile"])
        cast = assign_cast(sk, c["voices"])
        got = {"seed": want["seed"], "topic": sk["topic"], "variant": sk["variant"], "recipe": sk["recipe"],
               "slots": [[s["field_id"], s["trap"]] for s in sk["slots"]], "cast": [cast["A"]["id"], cast["B"]["id"], cast["speller"]]}
        assert got == want
        assert "ielts_section" not in sk                     # Section 1 的骨架一個字都不變
