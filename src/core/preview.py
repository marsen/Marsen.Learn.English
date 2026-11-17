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


def _player(audio):
    return f'<h2>錄音</h2><audio controls preload="metadata" src="{esc(audio)}" style="width:100%"></audio>\n' if audio else ""


def _pieces(paper, skeleton, plan=None, script=None):
    """題目卷的表格列、題目骨架表的列、逐字稿，三段 HTML。單一題組的預覽和完整考卷的預覽共用。"""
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
    return rows, qtable, transcript


_QTABLE_HEAD = "<tr><th>題號</th><th>欄位</th><th>類型</th><th>陷阱</th><th>比對規則</th><th>答案</th></tr>"


def _block_html(block, rows, ans_of):
    """完整考卷的一個區塊：form 用現有的表格；choice、matching 列出題目與選項，答案標出來。"""
    if block["type"] == "form":
        return f"<p><i>{esc(block['form']['instruction'])}</i></p><table>{rows}</table>\n"

    def num(q):
        return esc(q["question_id"].replace("q0", "", 1).replace("q", "", 1))

    def key_of(q):
        return (ans_of.get(q["question_id"]) or {}).get("answer")
    if block["type"] == "choice":
        def option(q, o):
            tag = 'b class="ans"' if o["key"] == key_of(q) else "span"
            return f"<{tag}>{esc(o['key'])} {esc(o['text'])}</{tag.split()[0]}>"
        qs = "".join(f"<p><b>{num(q)}</b> {esc(q['stem'])}<br>" + "<br>".join(option(q, o) for o in q["options"]) + "</p>" for q in block["questions"])
        return f"<p><i>{esc(block['instruction'])}</i></p>{qs}\n"
    options = "".join(f"<tr><th>{esc(o['key'])}</th><td>{esc(o['text'])}</td></tr>" for o in block["options"])
    items = "".join(f"<tr><th>{num(q)} {esc(q['text'])}</th><td><b class='ans'>{esc(key_of(q) or '')}</b></td></tr>" for q in block["items"])
    return f"<p><i>{esc(block['instruction'])}</i></p><table>{options}</table><table>{items}</table>\n"


def render_exam_preview(exam, audio=None):
    """完整考卷（3.0）的預覽頁：整段錄音的播放器，各段的題目卷、答案、逐字稿。沿用單一題組預覽的畫法。"""
    out = []
    for s in exam["sections"]:
        answers = s["answers"]
        ans_of = {a["question_id"]: a for a in answers["answers"]}
        form = next((b["form"] for b in s["paper"]["blocks"] if b["type"] == "form"), {"rows": []})
        rows, qtable, transcript = _pieces(form, {"slots": answers["answers"]}, answers, s["transcript"])
        verdict = (s["provenance"].get("ai_review") or {}).get("verdict")
        out.append(
            f"<hr><h1>Section {esc(s['ielts_section'])}：{esc(s['title'])}</h1>\n"
            f'<p class="meta">第 {esc(s["first_question"])}–{esc(s["last_question"])} 題 ・來自題組 {esc(s["source_set_id"])} ・主題 {esc(s["topic"])} ・AI 審稿 {esc(verdict)}</p>\n'
            "<h2>題目卷（學生看到的）</h2>" + "".join(_block_html(b, rows, ans_of) for b in s["paper"]["blocks"])
            + f"<h2>答案</h2><table>{_QTABLE_HEAD}{qtable}</table>\n{transcript}\n")
    return (
        '<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>完整考卷預覽 {esc(exam['set_id'])}</title>\n<style>\n{_CSS}</style></head><body>\n"
        f"<h1>{esc(exam['title'])}</h1>\n"
        f'<p class="meta">考卷 {esc(exam["set_id"])} ・{esc(exam["question_count"])} 題 ・錄音 {esc(round(exam["audio"]["seconds"] / 60, 1))} 分鐘 ・AI 審稿結論 {esc(exam["ai_review_verdict"])} ・格式 {esc(exam["schema_version"])}.{esc(exam["schema_minor"])}（草案，不得上傳）</p>\n'
        f"{_player(audio)}" + "".join(out) + "</body></html>"
    )


def render_preview(paper, skeleton, plan=None, script=None, audio=None):
    """audio：錄音檔相對預覽頁的路徑；有給才多一個播放器（沒有錄音時輸出和以前一個字都不差）。"""
    player = _player(audio)
    blocks = paper.get("blocks")                    # 單選、配對的題目卷（Section 2、3）；填空的題目卷沒有這一項，輸出不變
    rows, qtable, transcript = _pieces({"rows": []} if blocks else paper, skeleton, plan, script)
    if blocks:
        ans_of = {a["question_id"]: a for a in ((plan or {}).get("answers") or [])}
        return (
            '<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f"<title>題目預覽 {esc(skeleton['topic'])}</title>\n<style>\n{_CSS}</style></head><body>\n"
            f"<h1>{esc(paper['title'])}</h1>\n"
            f'<p class="meta">主題 {esc(skeleton["topic"])} ・情境 {esc(skeleton["variant"])} ・配方 {esc(skeleton["recipe"])} ・種子 {esc(skeleton["seed"])}</p>\n'
            f"{player}"
            "<h2>題目卷（學生看到的）</h2>" + "".join(_block_html(b, "", ans_of) for b in blocks)
            + f"<h2>10 題骨架</h2><table>{_QTABLE_HEAD}{qtable}</table>\n{transcript}\n</body></html>"
        )
    return (
        '<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>題目預覽 {esc(skeleton['topic'])}</title>\n<style>\n{_CSS}</style></head><body>\n"
        f"<h1>{esc(paper['title'])}</h1>\n"
        f'<p class="meta">主題 {esc(skeleton["topic"])} ・情境 {esc(skeleton["variant"])} ・配方 {esc(skeleton["recipe"])} ・種子 {esc(skeleton["seed"])}</p>\n'
        f"<p><i>{esc(paper['instruction'])}</i></p>\n"
        f"{player}"
        f"<h2>題目卷（學生看到的）</h2><table>{rows}</table>\n"
        f"<h2>10 題骨架</h2><table>{_QTABLE_HEAD}{qtable}</table>\n"
        f"{transcript}\n"
        "</body></html>"
    )
