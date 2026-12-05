"""答題卷「行」的共用小工具。一列（form.rows[] 的一項）可以是：
  - 固定列：{ label, printed }
  - 一般空格列：{ label, field_id }  → 顯示「label: ____」
  - 句型列：{ label, field_id, also?, template, says? }
      template 是一句完整的話，{} 代表 field_id 的空格，{別的欄位} 代表 also 裡的空格；
      句子裡其他的字是「印出的事實」，逐字稿必須講到 says 列的關鍵字。
"""
import re


def fields_of(row):
    return [row["field_id"], *row.get("also", [])] if row.get("field_id") else []


def field_order(topic):
    """欄位在表格中的先後：列的順序，同一列內照 field_id、also 的順序。"""
    order = {}
    for i, row in enumerate(topic["form"]["rows"]):
        for k, f in enumerate(fields_of(row)):
            order[f] = i * 10 + k
    return order


_SLOT = re.compile(r"\{([a-z_]*)\}")


def split_template(row):
    """把句型拆成片段：{"text": ...} 或 {"field": ...}（field 是欄位 id）。"""
    out = []
    last = 0
    tpl = row["template"]
    for m in _SLOT.finditer(tpl):
        before = tpl[last:m.start()]
        if before.strip():
            out.append({"text": before.strip()})
        out.append({"field": m.group(1) or row["field_id"]})
        last = m.end()
    rest = tpl[last:]
    if rest.strip():
        out.append({"text": rest.strip()})
    return out


def show_template(row, mark=lambda f: "____"):
    """給 AI 看的版本：句型裡的空格換成 ____ 或指定文字。"""
    return " ".join(p["text"] if "text" in p else mark(p["field"]) for p in split_template(row))
