"""步驟：script（AI）— 寫對話逐字稿
讀：plan.json　寫：script.json
以答案清單為唯一依據寫對話，並為每個答案標出證據（evidence）。給 AI 的 prompt 樣板在同資料夾的 prompt.md。
"""
from pathlib import Path

from ...core.jsonio import jn
from ...core.prompt_kit import fill, label_of, read_prompt, speakers_text
from ...core.template import show_template
from ...errors import AssembleError
from ..base import Step
from ..draw import NAME_TYPES

HERE = Path(__file__).resolve().parent

# 每種陷阱在「寫逐字稿」階段的要求（已在 prompt.md 完整說明，這裡只放簡短提醒）
SCRIPT_TRAP = {
    "spelling": "spell it letter by letter, e.g. H-A-R-L-O-W",
    "similar_numbers": "mention the confusable twin number within two turns",
    "self_correction": "say the wrong_value first, then correct to the answer",
    "distractor": "mention the wrong_value nearby, clearly rejected",
    "paraphrase": "do not use the form label's words",
    "none": "state it directly once",
}
# 姓名、地名題不管抽到什麼陷阱都要拼出來（真實考試一定會拼）
SCRIPT_NAME_NONE = "say it once and spell it out letter by letter, e.g. H-A-R-L-O-W; no other tricks"


def what_to_do(a):
    return SCRIPT_NAME_NONE if a["type"] in NAME_TYPES and a["trap"] == "none" else SCRIPT_TRAP[a["trap"]]


def build_script_prompt(topic, plan, profile):
    variant = next(v for v in topic["variants"] if v["id"] == plan["variant"])
    lo, hi = profile["target_words"]["value"]

    def wrong(a):
        return a["wrong_value"] if a.get("wrong_value") is not None else "-"

    answers = "\n".join([
        "| question_id | form label | answer | accepted | wrong_value | trap | what to do |",
        "|---|---|---|---|---|---|---|",
        *[f"| {a['question_id']} | {label_of(topic, a['field_id'])} | {a['answer']} | {' / '.join(a.get('accepted') or []) or '-'} | {wrong(a)} | {a['trap']} | {what_to_do(a)} |"
          for a in plan["answers"]],
    ])

    def qid_of(f):
        return next((a["question_id"] for a in plan["answers"] if a["field_id"] == f), "undefined")

    lines = []
    for r in topic["form"]["rows"]:
        if "printed" not in r and not any(a["field_id"] == r.get("field_id") for a in plan["answers"]):
            continue
        if "printed" in r:
            lines.append(f"  - {r['label']}: {r['printed']}")
            continue
        section = f"[{r['section']}] " if r.get("section") else ""
        if not r.get("template"):
            lines.append(f"  - {section}{r['label']}: (question {qid_of(r['field_id'])})")
            continue
        must = f"   <- the conversation MUST say: {', '.join(r['says'])}" if r.get("says") else ""
        lines.append(f"  - {section}{show_template(r, lambda f: f'(question {qid_of(f)})')}{must}")
    scenario = plan.get("scenario") or {}
    return fill(read_prompt(HERE, topic.get("section", 1)), {
        "TOPIC_TITLE": f"{topic['title']} ({topic['id']})",
        "VARIANT_SETTING": variant["setting"],
        "SETTING": scenario["setting"] if scenario.get("setting") is not None else "",
        "ACCENT": "as listed for each speaker below" if plan.get("cast") else scenario["accent"] if scenario.get("accent") is not None else "en-GB",
        "SPEAKERS": speakers_text(topic, plan.get("cast")),
        "FORM_TITLE": topic["form"]["title"],
        "FORM_ROWS": "\n".join(lines),
        "ANSWERS": answers,
        "TARGET_WORDS": f"{jn(lo)} to {jn(hi)}",
        "WARMUP": jn(profile["min_warmup_turns"]["value"]),
        "MIN_GAP": jn(profile["min_gap_words"]["value"]),
    })


def assemble_script(script, set_id, cast=None):
    if not isinstance(script.get("turns"), list) or not isinstance(script.get("evidence"), list):
        raise AssembleError("script 需要 turns 與 evidence 兩個陣列")
    if cast:                                                   # 有選角的題組：說話者只能是選了聲音的人，不然錄音沒有聲音可用
        known = [k for k in cast if k != "speller"]
        strangers = sorted({str(t.get("speaker")) for t in script["turns"] if isinstance(t, dict) and t.get("speaker") not in known})
        if strangers:
            raise AssembleError(f"逐字稿的說話者 {'、'.join(strangers)} 不在這套題的名單裡（只能是 {'、'.join(known)}）")
    return {"set_id": set_id, "turns": script["turns"], "evidence": script["evidence"]}


STEP = Step(
    name="script", kind="ai", needs=["plan.json"], produces="script.json", stage="script", chain="script", response="script", retries=True,
    prompt=lambda load, topic, profile: build_script_prompt(topic, load("plan.json"), profile),
    assemble=lambda load, input, set_id: assemble_script(input, set_id, load("skeleton.json").get("cast")),
)
