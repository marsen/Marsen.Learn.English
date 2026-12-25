"""Section 1 的出題結果不能因為加了別的 section 而改變：
tests/fixtures/section1-draw-baseline.json 是加 Section 4 之前，用真題庫、種子 1–50 抽到的主題、情境、配方、欄位、陷阱與選角。
#284（2026-11-26）：Host（店員 A）的口音改成跟著主題的國家選，選角那一欄照新規則重產（50 筆變了 46 筆）；
主題、情境、配方、欄位、陷阱一個都沒變。
#321（2026-12-01）：住宿、公司、雇主、分館、校區這些專有名詞欄位從 word 改成 name_spelled／place（要拼字），
抽到這幾個主題的 7 筆照新規則重產：6 筆（種子 2、3、5、10、31、33）欄位、陷阱換了；種子 20 欄位、陷阱沒變，
只有選角換了（branch 改成 place 後要有人拼字，B 的聲音跟著換）。主題、情境、配方都沒變。
#373（2026-12-13）：對話不再選 Kokoro 的聲音，選角那一欄照新規則重產（50 筆變了 42 筆）；誰拼字、主題、情境、配方、欄位、陷阱都沒變。
#407（2026-12-26）：配方 T2、T4、T5、T6 不再出相近數字，抽到這幾個配方的 33 筆照新規則重產：29 筆只有陷阱換了，4 筆（種子 3、11、20、32）欄位也換了；
主題、情境、配方、選角都沒變。"""
import json
from pathlib import Path

from src.content import load_content
from src.core.locale import cast_for_topic
from src.steps.draw import draw

BASELINE = json.loads((Path(__file__).parent / "fixtures" / "section1-draw-baseline.json").read_text(encoding="utf-8"))


def test_section1_draws_are_the_same_as_before_section4():
    c = load_content()
    for want in BASELINE:
        sk = draw(want["seed"], c["topics"], c["recipes"], c["profile"])
        topic = next(t for t in c["topics"] if t["id"] == sk["topic"])
        cast, locale = cast_for_topic(sk, topic, c["voices"])
        assert cast["A"]["accent"] == "en-GB" and locale == {"country": "GB", "host": "A"}
        got = {"seed": want["seed"], "topic": sk["topic"], "variant": sk["variant"], "recipe": sk["recipe"],
               "slots": [[s["field_id"], s["trap"]] for s in sk["slots"]], "cast": [cast["A"]["id"], cast["B"]["id"], cast["speller"]]}
        assert got == want
        assert "ielts_section" not in sk                     # Section 1 的骨架一個字都不變
