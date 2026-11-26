"""三個 AI 步驟（plan、script、blind）共用的 prompt 零件：填樣板、把欄位轉成學生看到的那行字。"""
import re
from pathlib import Path

from .cast import cast_note, describe
from .locale import locale_note
from .jsonio import read_text
from .template import fields_of, show_template


def prompt_file(step_dir, section=1):
    """某個步驟給 AI 的指示檔。Section 1 用 prompt.md；其他 section 有專用檔 prompt.s<N>.md 就用它，沒有就沿用 prompt.md。"""
    own = Path(step_dir) / f"prompt.s{section}.md"
    return own if section != 1 and own.exists() else Path(step_dir) / "prompt.md"


def read_prompt(step_dir, section=1):
    """讀某個步驟資料夾裡的指示檔（見 prompt_file）。"""
    return read_text(prompt_file(step_dir, section))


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


def speakers_text(topic, cast=None, locale=None):
    """說話者區塊：角色、聲音（性別、年齡、口音）、選角說明；有 locale 再加國家、Host、拼法、用詞（#284）。"""
    if not cast:
        return "\n".join(f"  - {s['id']}: {s['role']}" for s in topic["speakers"])
    lines = [f"  - {s['id']}: {s['role']} ({describe(cast[s['id']])})" for s in topic["speakers"]]
    note = locale_note(locale, cast, topic.get("section", 1))
    return "\n".join([*lines, cast_note(cast), *([note] if note else [])])


def printed_text(topic):
    lines = [f"  - {r['label']}: {r['printed']}" for r in topic["form"]["rows"] if r.get("printed") is not None]
    return "\n".join(lines) or "  (none)"
