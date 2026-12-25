"""步驟：paper（程式）— 組題目卷
讀：plan.json、主題庫　寫：paper.json
依主題與答案組出考生看的題目卷（表格、空格、分段、句型），不含答案。
"""
from pathlib import Path

from ..core.choice import CHOICE_INSTRUCTION, is_choice
from ..core.jsonio import dumps, read_json
from ..core.notes import BLANK, ai_notes, notes_form, with_notes
from ..core.template import fields_of, split_template
from ..errors import StepError
from .base import Step


def build_choice_paper(topic, plan=None, skeleton=None):
    """單選、配對的題目卷：{set_id, type: "blocks", title, blocks}。題目和選項是 plan 那一步出的，直接取用；
    骨架階段還沒有題目，先排出空的區塊（只有題號）。"""
    if plan:
        return {"set_id": plan.get("set_id"), "type": "blocks", "title": topic["paper_title"], "blocks": plan["blocks"]}
    blocks = []
    for s in skeleton["slots"]:
        if not blocks or blocks[-1]["type"] != s["type"]:
            blocks.append({"type": "choice", "instruction": CHOICE_INSTRUCTION, "questions": []} if s["type"] == "choice"
                          else {"type": "matching", "instruction": "", "options": [], "items": []})
        if s["type"] == "choice":
            blocks[-1]["questions"].append({"question_id": s["question_id"], "stem": "", "options": []})
        else:
            blocks[-1]["items"].append({"question_id": s["question_id"], "text": ""})
    return {"set_id": skeleton.get("set_id"), "type": "blocks", "title": topic["paper_title"], "blocks": blocks}


def build_paper(topic, plan=None, skeleton=None):
    """題目卷：機械轉換，不用 AI。沒被抽到的欄位整列拿掉。
    每列可帶 section（分段標題）；有 template 的列是行內句子（inline: true），句子裡印出的事實原樣保留。
    整份的 section_styles 指定每段是 list（每列一行，前面有圓點）還是 paragraph（連成一小段文字）。
    骨架階段還沒有答案，題目卷的空格只需要題號與欄位，所以 plan 或 skeleton 都能用。"""
    items = plan["answers"] if plan else skeleton["slots"]
    if is_choice(items):
        return build_choice_paper(topic, plan, skeleton)
    if ai_notes(skeleton) and not plan:               # 筆記由 plan 寫（#405）：還沒寫之前排出只有題號的空列
        plan_form = notes_form([{"field_id": s["field_id"], "section": "", "note": BLANK} for s in items])
        topic = with_notes(topic, {"form": plan_form})
    topic = with_notes(topic, plan)
    qid_by_field = {a["field_id"]: a["question_id"] for a in items}
    rows = []
    for row in topic["form"]["rows"]:
        if "printed" in row:
            out = {"label": row["label"], "parts": [{"text": row["printed"]}]}
            if row.get("says") is not None:
                out["says"] = row["says"]
        elif row.get("field_id") in qid_by_field:
            missing = [f for f in fields_of(row) if f not in qid_by_field]
            if missing:
                raise ValueError(f"句型列 {row['label']} 需要的欄位沒被抽到：{'、'.join(missing)}（它們必須放在同一個 group）")
            if row.get("template"):
                parts = [p if "text" in p else {"blank": qid_by_field.get(p["field"]), "field_id": p["field"]} for p in split_template(row)]
            else:
                parts = [{"blank": qid_by_field[row["field_id"]], "field_id": row["field_id"]}]
            out = {"label": row["label"], "field_id": row["field_id"], "parts": parts}
            if row.get("template"):
                out["inline"] = True
            if row.get("says") is not None:
                out["says"] = row["says"]
        else:
            continue
        if row.get("section"):
            out["section"] = row["section"]
        rows.append(out)
    set_id = (plan or {}).get("set_id")
    if set_id is None:
        set_id = (skeleton or {}).get("set_id")
    paper = {"set_id": set_id, "type": "form_table", "title": topic["form"]["title"], "instruction": topic["form"]["instruction"], "rows": rows}
    if topic["form"].get("section_styles") is not None:
        paper["section_styles"] = topic["form"]["section_styles"]
    return paper


def _run(ctx):
    d = Path(ctx["args"][0]).resolve()
    plan = read_json(d / "plan.json")
    topic = next((t for t in ctx["content"]["topics"] if t["id"] == plan["topic"]), None)
    if not topic:
        raise StepError(f"主題庫沒有 {plan['topic']}", 2)
    paper = build_paper(topic=topic, plan=plan)
    return {"dir": d, "files": {"paper.json": paper}, "stamps": [{"stage": "paper"}], "stdout": dumps(paper)}


STEP = Step(name="paper", kind="program", needs=["plan.json"], produces=["paper.json"], chain="paper", run=_run)
