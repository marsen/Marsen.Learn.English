"""三個 AI 步驟（plan、script、blind）共用的 prompt 零件：填樣板、把欄位轉成學生看到的那行字。"""
import re
from pathlib import Path

from .cast import cast_note, describe
from .jsonio import read_text
from .template import fields_of, show_template


def read_prompt(step_dir):
    """讀某個步驟資料夾裡的 prompt.md。"""
    return read_text(Path(step_dir) / "prompt.md")


def fill(tpl, variables):
    def sub(m):
        k = m.group(1)
        if k not in variables:
            raise ValueError(f"prompt 範本有未填的變數：{k}")
        return variables[k]

    return re.sub(r"\{\{([A-Za-z0-9_]+)\}\}", sub, tpl)


def row_of_field(topic, field_id):
    return next((r for r in topic["form"]["rows"] if field_id in fields_of(r)), None)


def label_of(topic, field_id):
    """學生在答題卷上看到的那一行字：句型列顯示整句，一般列顯示標籤。"""
    r = row_of_field(topic, field_id)
    if not r:
        return field_id
    if r.get("template"):
        return show_template(r, lambda f: "____" if f == field_id else "(another blank)")
    return r["label"]


def speakers_text(topic, cast=None):
    if not cast:
        return "\n".join(f"  - {s['id']}: {s['role']}" for s in topic["speakers"])
    lines = [f"  - {s['id']}: {s['role']} ({describe(cast[s['id']])})" for s in topic["speakers"]]
    return "\n".join([*lines, cast_note(cast)])


def printed_text(topic):
    lines = [f"  - {r['label']}: {r['printed']}" for r in topic["form"]["rows"] if r.get("printed") is not None]
    return "\n".join(lines) or "  (none)"
