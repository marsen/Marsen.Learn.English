"""回歸測試：Python 版對一批固定輸入，輸出必須和 tests/golden/*.json 的基準資料一致。
基準資料是 Node 版當時的輸出（凍結快照），用來確保改寫後行為不變（亂數序列、雜湊、答案比對、驗證規則、預覽、指紋鏈）。
產生它的 Node 版已移除，可在 git tag node-final 找回（在該 tag 裡的路徑是 tests_py/golden/make_golden.mjs）。
tests/golden_local/（不進版控）若存在，會一併檢查，內容是當時本機 sets/ 的題組。"""
import json
from pathlib import Path

import pytest

from src.content import load_content
from src.core import answer as A
from src.core.artifact import hash_of, make_artifact_info
from src.core.grade import grade, grade_answers
from src.core.meta import check_chain, prompt_hash
from src.core.normalize import normalize
from src.core.preview import render_preview
from src.core.prng import create_rng
from src.steps.blind import build_blind_prompt
from src.steps.blind_compare import compare_blind
from src.steps.bundle import sanitize_timing
from src.steps.draw import draw, draw_from_topic
from src.steps.paper import build_paper
from src.steps.plan import assemble_plan, build_plan_prompt
from src.steps.script import assemble_script, build_script_prompt
from src.steps.validate import validate

HERE = Path(__file__).resolve().parent
CONTENT = load_content(HERE / "golden")  # 凍結的題庫：基準資料是用這份產生的，content/ 之後新增主題不影響
TOPICS = {t["id"]: t for t in CONTENT["topics"]}
RECIPES, PROFILE = CONTENT["recipes"], CONTENT["profile"]


def norm(x):
    """JSON 比對用：整數值的浮點數視同整數（JavaScript 沒有 15.0）。"""
    if isinstance(x, float) and x.is_integer():
        return int(x)
    if isinstance(x, list):
        return [norm(i) for i in x]
    if isinstance(x, dict):
        return {k: norm(v) for k, v in x.items()}
    return x


def attempt(fn):
    try:
        return {"value": fn()}
    except Exception as e:  # noqa: BLE001  對照 JS 的 try/catch：只比訊息
        return {"error": str(e)}


def expect(case):
    o = case["output"]
    return o


def run_prng(c):
    seed = c["input"]["seed"]
    r = create_rng(seed)
    nexts = [r.next() for _ in range(30)]
    r2 = create_rng(seed)
    ints = [r2.int(7) for _ in range(10)]
    r3 = create_rng(seed)
    return {"nexts": nexts, "ints": ints, "shuffle": r3.shuffle(list(range(1, 11))), "pick": r3.pick(["a", "b", "c", "d"])}


def run_hash(c):
    i = c["id"]
    if i.startswith("prompt-hash:"):
        return prompt_hash(c["input"])
    if i == "artifact":
        return make_artifact_info(TOPICS[c["input"]["topic"]], RECIPES, PROFILE)
    return hash_of(c["input"])


def run_draw(c):
    i, inp = c["id"], c["input"]
    if i.startswith("draw-topic:"):
        return attempt(lambda: draw_from_topic(inp["seed"], TOPICS[inp["topic"]], RECIPES, PROFILE, variant_id=inp["variant"]))
    if i == "draw:unknown-variant":
        return attempt(lambda: draw_from_topic(inp["seed"], CONTENT["topics"][0], RECIPES, PROFILE, variant_id=inp["variant"]))
    if i == "draw:no-candidate":
        t = CONTENT["topics"][0]
        poor = {**t, "fields_pool": [{**f, "allowed_traps": [x for x in f["allowed_traps"] if x != "spelling"]} for f in t["fields_pool"]]}
        return attempt(lambda: draw_from_topic(inp["seed"], poor, [RECIPES[0]], PROFILE, variant_id=t["variants"][0]["id"]))
    if i.startswith("draw-prev:"):
        return attempt(lambda: draw(inp["seed"], CONTENT["topics"], RECIPES, PROFILE, previous_recipe=inp["previousRecipe"]))
    return attempt(lambda: draw(inp["seed"], CONTENT["topics"], RECIPES, PROFILE))


def run_answer(c):
    i, inp = c["id"], c["input"]
    if i.startswith("match:"):
        return attempt(lambda: A.matches_answer(inp["policy"], inp["given"], inp["entry"]))
    if i.startswith("find:"):
        return attempt(lambda: A.find_in_text(inp["policy"], inp["entry"], inp["text"]))
    if i == "spelled":
        return A.find_spelled(inp["text"])
    if i == "dates":
        return A.find_dates(inp["text"])
    if i.startswith("parseDate:"):
        return A.parse_date(inp["s"])
    if i.startswith("nw:"):
        return A.number_word_to_digits(inp["s"])
    if i == "norm":
        return normalize(inp["s"])
    if i.startswith("grade:"):
        return {"grade": grade(inp["plan"], inp["answers"]), "answers": grade_answers(inp["plan"], inp["answers"])}
    raise AssertionError(i)


def without_message_en(r):
    """英文訊息（message_en）、V16、V17、V25（#320）、V26（#310）是後來新增的，不在舊基準裡；比對時拿掉；拿掉 V17、V25、V26 時 ok 照剩下的重算。"""
    if isinstance(r, dict) and isinstance(r.get("issues"), list):
        issues = [{k: v for k, v in i.items() if k != "message_en"} for i in r["issues"] if i.get("rule") not in ("V16", "V17", "V25", "V26")]
        v17 = any(i["rule"] in ("V17", "V25", "V26") for i in r["issues"])
        return {**r, "issues": issues, **({"ok": not any(i["level"] == "block" for i in issues)} if v17 else {})}
    if isinstance(r, dict) and "value" in r:
        return {**r, "value": without_message_en(r["value"])}
    return r


def run_validate(c):
    inp = c["input"]
    return without_message_en(attempt(lambda: validate(inp["skeleton"], inp["plan"], inp["script"], inp["paper"], TOPICS[inp["topic"]], RECIPES, PROFILE)))


def run_blind(c):
    return without_message_en(attempt(lambda: compare_blind(c["input"]["plan"], c["input"]["check"])))


def run_render(c):
    i, inp = c["id"], c["input"]
    if i.startswith("paper:plan:"):
        return attempt(lambda: build_paper(TOPICS[inp["topic"]], plan=inp["plan"]))
    if i.startswith("paper:skeleton:"):
        return attempt(lambda: build_paper(TOPICS[inp["topic"]], skeleton=inp["skeleton"]))
    if i.startswith("preview:"):
        return render_preview(inp["paper"], inp["skeleton"], inp.get("plan"), inp.get("script"))
    if i.startswith("prompt:plan:"):
        return attempt(lambda: build_plan_prompt(TOPICS[inp["topic"]], inp["skeleton"], PROFILE))
    if i.startswith("prompt:script:"):
        return attempt(lambda: build_script_prompt(TOPICS[inp["topic"]], inp["plan"], PROFILE))
    if i.startswith("prompt:blind:"):
        return attempt(lambda: build_blind_prompt(inp["paper"], inp["script"]))
    if i.startswith("assemble:plan"):
        return attempt(lambda: assemble_plan(inp["skeleton"], inp["values"], inp["setId"]))
    if i.startswith("assemble:script"):
        return attempt(lambda: assemble_script(inp["script"], inp["setId"]))
    if i == "sanitize-timing":
        return sanitize_timing(inp)
    raise AssertionError(i)


def run_chain(c):
    import copy
    inp = c["input"]
    chain = check_chain(copy.deepcopy(inp["meta"]), inp["set"], CONTENT)
    chain = [o for o in chain if o["stage"] not in ("speak", "ai_review", "review_filter", "review")]   # 錄音、AI 審稿、篩選意見進指紋鏈是後來新增的，不在舊基準裡
    return {"chain": chain}   # status 不比：進度規則已改成「走到第幾步」（見 tests/test_status.py），和舊基準的算法不同


RUNNERS = {"prng": run_prng, "hash": run_hash, "draw": run_draw, "answer": run_answer, "validate": run_validate,
           "blind_compare": run_blind, "render": run_render, "chain": run_chain}
def golden_files():
    out = []
    for d in ("golden", "golden_local"):
        for name in RUNNERS:
            p = HERE / d / f"{name}.json"
            if p.exists():
                out.append(pytest.param(d, name, id=f"{d}/{name}"))
    return out


def is_attempt(expected):
    return isinstance(expected, dict) and len(expected) <= 1 and (set(expected) <= {"value", "error"})


def same(expected, actual):
    """比較一組案例。Node 的 attempt 把結果包成 {value}／{error}（value 為 undefined 時整個欄位消失）；其餘直接比輸出。"""
    if not is_attempt(expected):
        return norm(expected) == norm(actual)
    if "error" in expected:
        return isinstance(actual, dict) and "error" in actual and expected["error"] == actual["error"]
    return isinstance(actual, dict) and "error" not in actual and norm(expected.get("value")) == norm(actual.get("value"))


@pytest.mark.parametrize("folder,name", golden_files())
def test_golden(folder, name):
    data = json.loads((HERE / folder / f"{name}.json").read_text(encoding="utf-8"))
    run = RUNNERS[name]
    failures = []
    for c in data["cases"]:
        expected = c["output"]
        if name == "chain":      # 舊基準還有人工審稿階段，這個專案已經沒有了
            expected = {"chain": [o for o in expected["chain"] if o["stage"] != "review"]}
        actual = run(c)
        if not same(expected, actual):
            failures.append((c["id"], expected, actual))
    assert not failures, f"{len(failures)}/{len(data['cases'])} 組不一致，前 3 組：\n" + "\n".join(
        f"- {i}\n  node  : {str(e)[:400]}\n  python: {str(a)[:400]}" for i, e, a in failures[:3])
