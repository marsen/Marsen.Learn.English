"""給人看的預覽：題目卷、答案與陷阱、逐字稿（證據句標色）。純函式，回傳 HTML 字串。"""
import re

_ESC = {"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;"}
TRAP_LABEL = {"self_correction": "先講錯再更正", "spelling": "拼字", "similar_numbers": "相近數字", "paraphrase": "同義改寫", "distractor": "干擾選項", "none": "無陷阱"}

_CSS = """body{font:16px/1.6 system-ui,sans-serif;max-width:860px;margin:2rem auto;padding:0 1rem;color:#2b1d26}
h1{font-size:1.4rem}h2{font-size:1.1rem;margin-top:2rem;color:#8f3354}
table{border-collapse:collapse;width:100%}th,td{border:1px solid #e0d4da;padding:.4rem .6rem;text-align:left;vertical-align:top}th{background:#f7f2f4;width:34%}
.meta{color:#6e5c66}td.trap{white-space:nowrap}.blank{font-weight:600}.ans{color:#b4476a}
.script p{margin:.4rem 0}.spk{display:inline-block;width:1.6rem;font-weight:700;color:#b4476a}
mark{padding:0 .2rem;border-radius:3px}sup{font-size:.65em;margin-right:.2rem;font-weight:700}
.t-self_correction{background:#ffe0b2}.t-spelling{background:#c8e6c9}.t-similar_numbers{background:#bbdefb}.t-paraphrase{background:#e1bee7}.t-distractor{background:#ffcdd2}.t-none{background:#eee}
"""


def esc(s):
    return re.sub(r'[&<>"]', lambda m: _ESC[m.group(0)], str(s))


def _js_replace_first(text, pattern, replacement):
    """只換第一個符合的字串；替換字串裡的 $& $` $' $$ 有特殊意義（網頁範本沿用的規則，已有基準資料鎖住）。"""
    i = text.find(pattern)
    if i < 0:
        return text
    before, after = text[:i], text[i + len(pattern):]
    out, k = [], 0
    while k < len(replacement):
        ch = replacement[k]
        if ch == "$" and k + 1 < len(replacement):
            n = replacement[k + 1]
            if n == "$":
                out.append("$"); k += 2; continue
            if n == "&":
                out.append(pattern); k += 2; continue
            if n == "`":
                out.append(before); k += 2; continue
            if n == "'":
                out.append(after); k += 2; continue
        out.append(ch); k += 1
    return before + "".join(out) + after


def render_preview(paper, skeleton, plan=None, script=None, audio=None):
    """audio：錄音檔相對預覽頁的路徑；有給才多一個播放器（沒有錄音時輸出和以前一個字都不差）。"""
    player = f'<h2>錄音</h2><audio controls preload="metadata" src="{esc(audio)}" style="width:100%"></audio>\n' if audio else ""
    ans_of = {a["question_id"]: a for a in ((plan or {}).get("answers") or [])}
    slot_of = {s["question_id"]: s for s in skeleton["slots"]}

    def cell_of(r):
        parts = []
        for p in r["parts"]:
            if not p.get("blank"):
                parts.append(esc(p["text"]))
                continue
            a = ans_of.get(p["blank"])
            num = p["blank"].replace("q0", "", 1).replace("q", "", 1)
            shown = f'<b class="ans">{esc(a["answer"])}</b>' if a else "__________"
            parts.append(f'<span class="blank">{esc(num)} {shown}</span>')
        return " ".join(parts)

    rows = "".join(f"<tr><th>{esc(r['label'])}</th><td>{cell_of(r)}</td></tr>" for r in paper["rows"])

    def qrow(s):
        a = ans_of.get(s["question_id"])
        if a:
            answer = esc(a["answer"]) + (f" <i>（錯誤值：{esc(a['wrong_value'])}）</i>" if a.get("wrong_value") else "")
        else:
            answer = ""
        return (f"<tr><td>{esc(s['question_id'])}</td><td>{esc(s['field_id'])}</td><td>{esc(s['type'])}</td>"
                f"<td class=\"trap t-{s['trap']}\">{esc(TRAP_LABEL.get(s['trap'], 'undefined'))}</td><td>{esc(s['answer_policy'])}</td><td>{answer}</td></tr>")

    qtable = "".join(qrow(s) for s in skeleton["slots"])

    transcript = ""
    if script:
        ev_of = {}
        for e in script["evidence"]:
            ev_of.setdefault(e["turn"], []).append(e)
        paras = []
        for t in script["turns"]:
            html = esc(t["text"])
            for e in ev_of.get(t["id"], []):
                trap = (slot_of.get(e["question_id"]) or {}).get("trap") or "none"
                repl = (f'<mark class="t-{trap}" title="{esc(e["question_id"])} {esc(TRAP_LABEL.get(trap, "undefined"))}">'
                        f'<sup>{esc(e["question_id"])}</sup>{esc(e["quote"])}</mark>')
                html = _js_replace_first(html, esc(e["quote"]), repl)
            paras.append(f'<p><span class="spk">{esc(t["speaker"])}</span> {html}</p>')
        words = sum(len(re.split(r"\s+", t["text"])) for t in script["turns"])
        transcript = f'<h2>逐字稿（{words} 字）</h2><div class="script">{"".join(paras)}</div>'

    return (
        '<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>題目預覽 {esc(skeleton['topic'])}</title>\n<style>\n{_CSS}</style></head><body>\n"
        f"<h1>{esc(paper['title'])}</h1>\n"
        f'<p class="meta">主題 {esc(skeleton["topic"])} ・情境 {esc(skeleton["variant"])} ・配方 {esc(skeleton["recipe"])} ・種子 {esc(skeleton["seed"])}</p>\n'
        f"<p><i>{esc(paper['instruction'])}</i></p>\n"
        f"{player}"
        f"<h2>題目卷（學生看到的）</h2><table>{rows}</table>\n"
        f"<h2>10 題骨架</h2><table><tr><th>題號</th><th>欄位</th><th>類型</th><th>陷阱</th><th>比對規則</th><th>答案</th></tr>{qtable}</table>\n"
        f"{transcript}\n"
        "</body></html>"
    )
