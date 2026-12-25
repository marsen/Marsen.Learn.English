"""三個 AI 步驟（plan、script、blind）共用的 prompt 零件：填樣板、把欄位轉成學生看到的那行字。"""
import re
from pathlib import Path

from .cast import cast_note, describe
from .locale import locale_note
from .jsonio import read_text
from .notes import ai_notes
from .template import fields_of, show_template


STEPS_DIR = Path(__file__).resolve().parent.parent / "steps"


def prompt_file(step_dir, section=1):
    """某個步驟給 AI 的指示檔。Section 1 用 prompt.md；其他 section 有專用檔 prompt.s<N>.md 就用它，沒有就沿用 prompt.md。
    section 也可以是 prompt_key 給的「4-notes」：先找 prompt.s4-notes.md，沒有就照 Section 4 找（#405）。"""
    step_dir, key = Path(step_dir), str(section)
    names = [f"prompt.s{k}.md" for k in dict.fromkeys([key, key.split("-")[0]]) if k != "1"]
    return next((step_dir / n for n in names if (step_dir / n).exists()), step_dir / "prompt.md")


def section_of(skeleton):
    """題組是雅思聽力的哪個 section：骨架的 ielts_section，沒寫（Section 1 和舊題組）就是 1。"""
    return (skeleton or {}).get("ielts_section", 1)


def prompt_key(skeleton):
    """選指示檔用的鍵：筆記表由 AI 寫的 Section 4（#405）是 "4-notes"，其他就是 section。
    只用來找指示檔和算它的指紋；題組是哪個 section（打包、選角）一律看 section_of。"""
    return "4-notes" if ai_notes(skeleton) else section_of(skeleton)


def step_prompt_file(name, section=1):
    """AI 步驟 name 這次用的指示檔。步驟讀檔（read_step_prompt）和算指紋（meta.prompt_hash、events.usage_event）
    都只走這裡，讀的和記的才會是同一個檔：新增專用檔時題組會跟著過期（#304）。"""
    return prompt_file(STEPS_DIR / name, section)


def read_step_prompt(name, section=1):
    """讀 AI 步驟 name 的指示檔（見 step_prompt_file）。"""
    return read_text(step_prompt_file(name, section))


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


def prompt_part(name, heading, section=1):
    """AI 步驟 name 指示檔（見 step_prompt_file）裡「## heading」那一節的內文（不含標題，去掉頭尾空白）。
    給別的步驟共用同一段規則（例如 review_filter 用 ai_review 的〈How answers are marked〉），文字只在一個地方維護。找不到就報錯。"""
    text = read_step_prompt(name, section)
    m = re.search(rf"^## {re.escape(heading)}[ \t]*\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    if not m:
        raise ValueError(f"{step_prompt_file(name, section)} 沒有「## {heading}」這一節")
    return m.group(1).strip()
