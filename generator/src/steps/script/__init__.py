"""步驟：script（AI）— 寫對話逐字稿
讀：plan.json、paper.json（組回檔案時補收「some／my＋答案」要看題目卷；skeleton.json 看要不要接數字和念法的說明，#414）　寫：script.json
以答案清單為唯一依據寫對話，並為每個答案標出證據（evidence）。給 AI 的 prompt 樣板在同資料夾的 prompt.md。
"""

from ...core.amounts import amounts_note
from ...core.answer import find_lead_forms
from ...core.choice import is_choice, option_text, paper_text, questions_of
from ...core.jsonio import jn
from ...core.locale import locale_of
from ...core.notes import with_notes
from ...core.read_as import READ_AS_NOTE, has_long_number
from ...core.prompt_kit import fill, label_of, read_step_prompt, speakers_text
from ...core.say_check import SAY_NOTE
from ...core.template import show_template
from ...errors import AssembleError
from ..base import Step
from ..draw import NAME_TYPES


# 每種陷阱在「寫逐字稿」階段的要求（已在 prompt.md 完整說明，這裡只放簡短提醒）
SCRIPT_TRAP = {
    "spelling": "spell it letter by letter, e.g. H-A-R-L-O-W",
    "similar_numbers": "mention the confusable twin number within two turns",
    "self_correction": "say the wrong_value first, then correct to the answer",
    "distractor": "mention the wrong_value nearby, clearly rejected",
    "paraphrase": "do not use the form label's words",
    "none": "state it directly once",
}
# 寫稿指示要求的答案間距比 V11 檢查的（考試設定 min_gap_words）多留幾個字：AI 自己估字數常差 1～4 個字，
# 只差一點就被 V11 擋下重寫（#321）。V11 照樣檢查 min_gap_words，這裡只影響給 AI 的指示。
GAP_MARGIN = 10


def gap_target(profile):
    return jn(profile["min_gap_words"]["value"] + GAP_MARGIN)


# 姓名、地名題不管抽到什麼陷阱都要拼出來（真實考試一定會拼）
SCRIPT_NAME_NONE = "say it once and spell it out letter by letter, e.g. H-A-R-L-O-W; no other tricks"


def what_to_do(a):
    return SCRIPT_NAME_NONE if a["type"] in NAME_TYPES and a["trap"] == "none" else SCRIPT_TRAP[a["trap"]]


CHOICE_SCRIPT_TRAP = {
    "distractor": "mention a wrong option nearby in words close to it, and clearly rule it out",
    "paraphrase": "express the correct option in completely different words",
}


def build_choice_script_prompt(topic, plan, profile):
    """單選、配對：題目卷和每題的安排都在 plan 裡（blocks、design），不看主題的表格。"""
    variant = next(v for v in topic["variants"] if v["id"] == plan["variant"])
    lo, hi = profile["target_words"]["value"]
    paper = {"title": topic["paper_title"], "blocks": plan["blocks"]}
    by_id = {q["question_id"]: q for q in questions_of(paper)}
    lines = []
    for a in plan["answers"]:
        q = by_id[a["question_id"]]
        what = "multiple choice" if a["type"] == "choice" else f"matching item \"{q['text']}\""
        lines.append(f"- {a['question_id']} ({what}): correct answer {a['answer']} = \"{option_text(q, a['answer'])}\"; trap: {a['trap']} ({CHOICE_SCRIPT_TRAP[a['trap']]}); "
                     f"question writer's plan: {(plan.get('design') or {}).get(a['question_id']) or '-'}")
    used = {a["answer"] for a in plan["answers"] if a["type"] == "matching"}
    unused = [f"{o['key']} \"{o['text']}\"" for b in plan["blocks"] if b["type"] == "matching" for o in b["options"] if o["key"] not in used]
    if unused:
        lines.append(f"- Matching options that are NOT the answer to any item (they must not become true of any item): {', '.join(unused)}")
    scenario = plan.get("scenario") or {}
    return fill(read_step_prompt("script", topic.get("section", 1)), {
        "TOPIC_TITLE": f"{topic['title']} ({topic['id']}): {topic['about']}",
        "VARIANT_SETTING": variant["setting"],
        "SETTING": scenario.get("setting") or "",
        "ACCENT": "as listed for each speaker below" if plan.get("cast") else scenario.get("accent") or "en-GB",
        "SPEAKERS": speakers_text(topic, plan.get("cast"), locale_of(plan)),
        "PAPER": paper_text(paper),
        "ANSWERS": "\n".join(lines),
        "TARGET_WORDS": f"{jn(lo)} to {jn(hi)}",
        "WARMUP": jn(profile["min_warmup_turns"]["value"]),
        "MIN_GAP": gap_target(profile),
    })


def build_script_prompt(topic, plan, profile, skeleton=None):
    """骨架有 amounts、say_rules 的（#414），把說明接在最後面；不寫進 prompt*.md，改那些檔舊題組會過期。"""
    skeleton = skeleton or {}
    prompt = build_choice_script_prompt(topic, plan, profile) if is_choice(plan["answers"]) else _fill_in_prompt(topic, plan, profile)
    notes = [n for n in (amounts_note(skeleton.get("amounts")), SAY_NOTE if skeleton.get("say_rules") else "") if n]
    return "\n\n".join([prompt.rstrip(), *notes]) + "\n" if notes else prompt


def _fill_in_prompt(topic, plan, profile):
    topic = with_notes(topic, plan)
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
    if any(has_long_number(a["answer"]) for a in plan["answers"]):     # #310：程式接在答案表後面，不改 prompt.md（改了全部 Section 1 的 script 會過期）
        answers += "\n\n" + READ_AS_NOTE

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
    return fill(read_step_prompt("script", topic.get("section", 1)), {
        "TOPIC_TITLE": f"{topic['title']} ({topic['id']})",
        "VARIANT_SETTING": variant["setting"],
        "SETTING": scenario["setting"] if scenario.get("setting") is not None else "",
        "ACCENT": "as listed for each speaker below" if plan.get("cast") else scenario["accent"] if scenario.get("accent") is not None else "en-GB",
        "SPEAKERS": speakers_text(topic, plan.get("cast"), locale_of(plan)),
        "FORM_TITLE": topic["form"]["title"],
        "FORM_ROWS": "\n".join(lines),
        "ANSWERS": answers,
        "TARGET_WORDS": f"{jn(lo)} to {jn(hi)}",
        "WARMUP": jn(profile["min_warmup_turns"]["value"]),
        "MIN_GAP": gap_target(profile),
    })


def assemble_script(script, set_id, cast=None, plan=None, paper=None):
    """有給 plan、paper 就順便找對話說了「some／my…＋答案」的題，記在 lead_forms（#415）；沒有就不寫這個欄位。"""
    if not isinstance(script.get("turns"), list) or not isinstance(script.get("evidence"), list):
        raise AssembleError("script 需要 turns 與 evidence 兩個陣列")
    if cast:                                                   # 有選角的題組：說話者只能是選了聲音的人，不然錄音沒有聲音可用
        known = [k for k in cast if k != "speller"]
        strangers = sorted({str(t.get("speaker")) for t in script["turns"] if isinstance(t, dict) and t.get("speaker") not in known})
        if strangers:
            raise AssembleError(f"逐字稿的說話者 {'、'.join(strangers)} 不在這套題的名單裡（只能是 {'、'.join(known)}）")
    leads = find_lead_forms(plan, paper, script) if plan and paper else []
    return {"set_id": set_id, "turns": script["turns"], "evidence": script["evidence"], **({"lead_forms": leads} if leads else {})}


def _assemble(load, input, set_id):
    try:
        paper = load("paper.json")
    except FileNotFoundError:                                  # 只跑單步、跳過題目卷時才會遇到；不能默默少補
        raise AssembleError("還沒有題目卷（paper.json），先做 paper 再組逐字稿；AI 的回覆還在 responses/script.json") from None
    return assemble_script(input, set_id, load("skeleton.json").get("cast"), load("plan.json"), paper)


STEP = Step(
    name="script", kind="ai", needs=["plan.json", "paper.json"], produces="script.json", stage="script", chain="script", response="script", retries=True,
    prompt=lambda load, topic, profile: build_script_prompt(topic, load("plan.json"), profile, load("skeleton.json")),
    assemble=_assemble,
)
