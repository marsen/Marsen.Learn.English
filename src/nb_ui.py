"""notebook 的互動畫面：停下來等 AI 回覆或審稿時，在儲存格裡顯示該做的事。
畫面只做三件事：顯示、把你貼的東西存成檔案、按鈕觸發同一個 run_step 繼續。狀態不放在畫面裡，都在檔案。
"""
import html
import json
import platform
import re
import shutil
import subprocess
from pathlib import Path

from .core.jsonio import dumps

BLIND_NOTE = "盲答要用「全新的對話」，而且不能附上答案或其他檔案。"


def strip_fences(text):
    """AI 常把 JSON 包在 ``` 裡，去掉。"""
    t = text.strip()
    m = re.match(r"^```[a-zA-Z]*\s*\n(.*?)\n?```\s*$", t, re.S)
    return (m.group(1) if m else t).strip()


def save_response(response_file, text):
    """把貼上的回覆存成 responses/<kind>.json。回傳 (成功與否, 訊息)。格式不對就不存。"""
    body = strip_fences(text)
    if not body:
        return False, "還沒貼上內容"
    try:
        data = json.loads(body)
    except json.JSONDecodeError as e:
        return False, f"不是合法的 JSON：第 {e.lineno} 行第 {e.colno} 欄 — {e.msg}"
    if not isinstance(data, (dict, list)):
        return False, "回覆應該是 JSON 物件，不是單一的字或數字"
    f = Path(response_file)
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(dumps(data) + "\n", encoding="utf-8")
    return True, f"已存成 {f.name}"


def clipboard_command():
    system = platform.system()
    for cmd in ([["pbcopy"]] if system == "Darwin" else [["clip"]] if system == "Windows" else [["wl-copy"], ["xclip", "-selection", "clipboard"]]):
        if shutil.which(cmd[0]):
            return cmd
    return None


def copy_to_clipboard(text):
    """Jupyter 跑在你自己的電腦上，所以可以直接寫入系統剪貼簿。回傳是否成功。"""
    cmd = clipboard_command()
    if not cmd:
        return False
    try:
        subprocess.run(cmd, input=text.encode("utf-8"), check=True, timeout=10)
        return True
    except Exception:
        return False


def _widgets():
    import ipywidgets as w
    return w


def ai_panel(info, rerun):
    """等 AI 回覆：顯示 prompt（可複製）、貼上框、套用並繼續。rerun() 會在套用後以同樣的範圍再跑一次。"""
    w = _widgets()
    prompt = Path(info["prompt_file"]).read_text(encoding="utf-8") if Path(info["prompt_file"]).exists() else ""
    stage = info["stage"]
    hint = BLIND_NOTE if info["response"] == "blind" else "拿去給 AI（建議全新的對話），請它只回 JSON。"
    title = w.HTML(f"<b>⏸ 等 {html.escape(stage)} 的 AI 回覆</b><br>{html.escape(hint)}")
    show = w.Textarea(value=prompt, disabled=False, layout=w.Layout(width="100%", height="140px"), description="prompt")
    show.add_class("qgen-prompt")
    copy_btn = w.Button(description="複製 prompt", icon="copy", disabled=clipboard_command() is None)
    copy_msg = w.Label("" if clipboard_command() else "這台電腦沒有剪貼簿指令，請點上面的框，全選後複製")
    paste = w.Textarea(placeholder="把 AI 的回覆（JSON）貼在這裡", layout=w.Layout(width="100%", height="200px"), description="回覆")
    apply_btn = w.Button(description="套用並繼續", icon="check", button_style="primary")
    msg = w.HTML("")
    out = w.Output()

    def on_copy(_):
        copy_msg.value = "已複製到剪貼簿" if copy_to_clipboard(prompt) else "複製失敗，請點框內全選後複製"

    def on_apply(_):
        ok, m = save_response(info["response_file"], paste.value)
        msg.value = f"<span style='color:{'green' if ok else 'crimson'}'>{html.escape(m)}</span>"
        if not ok:
            return
        apply_btn.disabled = paste.disabled = True
        out.clear_output()
        with out:
            rerun()

    copy_btn.on_click(on_copy)
    apply_btn.on_click(on_apply)
    return w.VBox([title, show, w.HBox([copy_btn, copy_msg]), paste, w.HBox([apply_btn, msg]), out])


def preview_html(d, render):
    """審稿用：把 preview.html 放進一個 iframe（render 負責產生最新的 preview.html）。"""
    render()
    f = Path(d) / "preview.html"
    return f"<iframe srcdoc=\"{html.escape(f.read_text(encoding='utf-8'), quote=True)}\" style='width:100%;height:560px;border:1px solid #ccc'></iframe>"


def review_table_html(plan, script, blind, matches):
    """審稿用的逐題核對表：標準答案、逐字稿裡的證據句（哪一輪）、盲答寫了什麼；盲答對不上的整列標色，先看那幾題。"""
    ev = {e["question_id"]: e for e in (script or {}).get("evidence", [])}
    by_blind = {b["question_id"]: b for b in (blind or {}).get("answers", [])}
    rows, bad = [], 0
    for a in plan["answers"]:
        q = a["question_id"]
        e, b = ev.get(q), by_blind.get(q)
        given = (b or {}).get("answer") or ""
        ok = None if b is None else bool(matches(a["answer_policy"], given, a))
        flag = [] if ok else ["盲答對不上" if b else "沒有盲答"]
        if b and b.get("confidence") == "low":
            flag.append("盲答信心低")
        if not e:
            flag.append("逐字稿沒登記證據句")
        bad += 1 if flag else 0
        style = " style='background:#fff0f0'" if flag else ""
        evid = f"<small>{html.escape(e['turn'])}</small> {html.escape(e['quote'])}" if e else "—"
        rows.append(f"<tr{style}><td>{_qno(q)}</td><td><b>{html.escape(a['answer'])}</b><br><small>{html.escape(a['trap'])}</small></td>"
                    f"<td>{evid}</td><td>{html.escape(given) or '—'}</td><td style='color:crimson'>{html.escape('、'.join(flag))}</td></tr>")
    head = "".join(f"<th style='text-align:left;border-bottom:2px solid #999;padding:2px 8px'>{h}</th>" for h in ["題", "標準答案／陷阱", "逐字稿證據句", "盲答", "要注意"])
    summary = f"<b>逐題核對</b>：{bad} 題需要特別看（標色）" if bad else "<b>逐題核對</b>：每題都有證據句，盲答也都對得上"
    return f"<div style='font-family:sans-serif;font-size:13px'>{summary}<table style='border-collapse:collapse;margin-top:4px'><tr>{head}</tr>{''.join(rows)}</table></div>"


def _review_table(d):
    from .core.answer import matches_answer
    from .core.jsonio import read_json
    d = Path(d)
    if not (d / "plan.json").exists():
        return ""
    load = lambda n: read_json(d / n) if (d / n).exists() else None   # noqa: E731
    return review_table_html(load("plan.json"), load("script.json"), load("check.json"), matches_answer)


def report_html(d):
    """審稿報告（程式示警＋AI 審稿結果）；示警一定列出來，不管有沒有做 AI 審稿。"""
    from .content import content_for, load_content
    from .core.report import VERDICT_LABEL, build_report
    d = Path(d)
    try:
        r = build_report(d, content_for(d, load_content()))
    except Exception as e:      # 報告只是輔助畫面，出錯不能擋住審稿
        return f"<small>（報告產生失敗：{html.escape(str(e))}）</small>"
    if not r:
        return ""
    color = {"pass": "green", "needs_human": "crimson", "not_run": "#b36b00"}[r["verdict"]]
    rulings = {x.get("id"): x for x in (r["ai"] or {}).get("warning_resolutions", [])}
    rows = []
    for w_ in r["warnings"]:
        ru = rulings.get(w_["id"])
        ai = "AI 還沒裁決" if not ru else f"AI：{'沒問題' if ru['ruling'] == 'ok' else '<b style=color:crimson>有問題</b>'}，{html.escape(str(ru.get('reason', '')))}"
        rows.append(f"<tr><td>{w_['id']}</td><td>{html.escape(w_['rule'])}</td><td>{html.escape(w_.get('question_id') or '')}</td><td>{html.escape(w_['message'])}</td><td>{ai}</td></tr>")
    table = f"<table style='border-collapse:collapse'>{''.join(rows)}</table>" if rows else "（沒有示警）"
    finds = "".join(f"<li>[{html.escape(str(f.get('severity')))}] {html.escape(str(f.get('question_id') or ''))} {html.escape(str(f.get('message', '')))}</li>" for f in (r["ai"] or {}).get("findings", []))
    why = "".join(f"<li>{html.escape(x)}</li>" for x in r["reasons"])
    return (f"<div style='font-family:sans-serif;font-size:13px'><b>審稿報告</b>　結論：<b style='color:{color}'>{VERDICT_LABEL[r['verdict']]}</b>"
            f"{'<ul>' + why + '</ul>' if why else ''}<b>程式示警 {len(r['warnings'])} 條</b>{table}"
            f"{'<b>AI 發現</b><ul>' + finds + '</ul>' if finds else ''}<small>完整報告：{html.escape(str(d / 'review-report.md'))}</small></div>")


def review_panel(d, render, rerun_with):
    """審稿：看題目卷與逐字稿，輸入姓名按「通過」才會登記審核；也可以明確選擇略過（成品標未審）。"""
    w = _widgets()
    title = w.HTML("<b>⏸ 等人工審稿</b><br>讀完題目卷與逐字稿再按「通過」。沒審就別按；要略過請按右邊的按鈕，成品會標「未審」。")
    view = w.HTML(preview_html(d, render))
    table = w.HTML(report_html(d) + _review_table(d))
    name = w.Text(placeholder="審稿人姓名", description="姓名")
    ok_btn = w.Button(description="通過並繼續", icon="check", button_style="primary")
    skip_btn = w.Button(description="略過審稿（成品標未審）", icon="forward")
    msg = w.HTML("")
    out = w.Output()

    def go(**flags):
        ok_btn.disabled = skip_btn.disabled = name.disabled = True
        out.clear_output()
        with out:
            rerun_with(**flags)

    def on_ok(_):
        if not name.value.strip():
            msg.value = "<span style='color:crimson'>請先輸入姓名</span>"
            return
        go(by=name.value.strip())

    ok_btn.on_click(on_ok)
    skip_btn.on_click(lambda _: go(allow_unreviewed=True))
    return w.VBox([title, table, view, w.HBox([name, ok_btn, skip_btn]), msg, out])


KIND_LABEL = {"program": "程式", "ai": "AI", "human": "人工", "provider": "語音提供者", "command": "指令"}


class StepBanner:
    """每一格最上面的一條：步驟名稱、類型、輸入檔、輸出檔、目前狀態；執行中每秒更新「已執行幾秒」，結束後留下結果與總秒數。"""

    def __init__(self, title, kind, needs, produces, note, set_name=None):
        import threading
        import time
        w = _widgets()
        self._time, self._threading = time, threading
        self.widget = w.HTML()
        self.title, self.kind, self.note = title, kind, note
        self.set_name = set_name
        self.io = ""
        if needs or produces:
            self.io = f"<br><small style='opacity:.75'>輸入：{html.escape('、'.join(needs) or '—')}　→　輸出：{html.escape('、'.join(produces) or '—')}</small>"
        self.t0 = time.time()
        self._stop = threading.Event()
        self._thread = None
        self._render("<span style='color:#b36b00'>⏳ 執行中　已 0 秒</span>")

    def _render(self, status):
        tag = f" <span style='opacity:.6'>· {html.escape(self.set_name)}</span>" if self.set_name else ""
        self.widget.value = (f"<div style='padding:4px 8px;border-left:4px solid #888'><b>▶ {html.escape(self.title)}</b>"
                             f"{tag}"
                             f" <span style='opacity:.7'>［{html.escape(KIND_LABEL.get(self.kind, self.kind))}］</span>"
                             f"{self.io}<br><small>執行前狀態：{html.escape(self.note)}</small><br>{status}</div>")

    def start(self):
        def tick():
            while not self._stop.wait(1):
                self._render(f"<span style='color:#b36b00'>⏳ 執行中　已 {int(self._time.time() - self.t0)} 秒</span>")

        self._thread = self._threading.Thread(target=tick, daemon=True)
        self._thread.start()

    def finish(self, label, color):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=2)
        self._render(f"<span style='color:{color}'>{html.escape(label)}　（{int(self._time.time() - self.t0)} 秒）</span>")


def _qno(qid):
    return int(qid[1:]) if re.fullmatch(r"q\d+", qid) else qid


def _instruction_html(text):
    """說明文字裡的全大寫片語（NO MORE THAN TWO WORDS AND/OR A NUMBER）照雅思格式加粗。"""
    out, last = [], 0
    for m in re.finditer(r"[A-Z][A-Z/]+(?: [A-Z/]+)*", text):
        out.append(html.escape(text[last:m.start()]))
        out.append(f"<b>{html.escape(m.group(0))}</b>")
        last = m.end()
    out.append(html.escape(text[last:]))
    return "".join(out)


_NUM = ("<span style='display:inline-flex;align-items:center;justify-content:center;width:1.7rem;height:1.7rem;border-radius:50%;"
        "background:#1a5fd0;color:#fff;font-size:.85rem;font-weight:700;margin:0 .35rem;vertical-align:middle'>{n}</span>")
_BLANK = "<span style='display:inline-block;min-width:9rem;border-bottom:1px solid currentColor;padding:0 .3rem;vertical-align:bottom'>&nbsp;</span>"
_FILLED = ("<span style='display:inline-block;min-width:9rem;border-bottom:1px solid currentColor;padding:0 .3rem;vertical-align:bottom;"
           "background:rgba(46,125,50,.22)'><b>{answer}</b></span>")


def paper_html(paper, answers, show_answers):
    """題目卷，照網站上雅思答題卷的樣子：標題置中、說明斜體、分段標題；
    list 段是一行一行的筆記（前面有 •），paragraph 段連成一小段文字；空格是「編號圓圈＋底線欄位」。
    勾選「顯示答案」時，底線欄位直接填上標準答案（綠底）。"""
    by_id = {a["question_id"]: a for a in answers}
    total = sum(1 for r in paper["rows"] for p in r["parts"] if "blank" in p)
    body, n, section, para = [], 0, None, False
    for row in paper["rows"]:
        if row.get("section") and row["section"] != section:
            if para:
                body.append("</p>")
            section = row["section"]
            para = (paper.get("section_styles") or {}).get(section) == "paragraph"
            body.append(f"<div style='font-weight:bold;margin:1.3rem 0 .3rem'>{html.escape(section)}</div>")
            body.append("<p style='margin:.4rem 0;line-height:2.4'>" if para else "")
        parts = []
        if not row.get("inline"):
            parts.append(f"{html.escape(row['label'])}: ")
        for i, part in enumerate(row["parts"]):
            if "text" in part:
                parts.append(html.escape(part["text"]) + " ")
                continue
            n += 1
            a = by_id.get(part["blank"])
            parts.append(_NUM.format(n=n) + (_FILLED.format(answer=html.escape(a["answer"])) if show_answers and a else _BLANK) + " ")
        if para:
            body.append("<span>" + "".join(parts) + "</span> ")
        else:
            bullet = "• " if section else ""
            body.append(f"<div style='margin:.55rem 0'>{bullet}{''.join(parts)}</div>")
    if para:
        body.append("</p>")
    return (f"<div style='max-width:820px;font:16px/1.7 system-ui,sans-serif'>"
            f"<div style='font-weight:bold'>Questions 1–{total}</div>"
            f"<div style='font-style:italic;margin:.2rem 0 .8rem'>{_instruction_html(paper['instruction'])}</div>"
            f"<div style='border:1px solid rgba(128,128,128,.5);border-radius:6px;padding:1rem 1.2rem'>"
            f"<div style='text-align:center;font-weight:bold;margin:.4rem 0 1rem'>{html.escape(paper['title'])}</div>"
            f"{''.join(body)}</div></div>")


def answers_html(answers, blind, matches):
    """答案核對表：題號、標準答案、可接受寫法、陷阱，以及盲答寫了什麼、對不對。"""
    by_blind = {b["question_id"]: b for b in (blind or {}).get("answers", [])}
    rows = []
    for a in answers:
        b = by_blind.get(a["question_id"])
        if b is None:
            verdict, given = ("（沒有盲答）", "")
        else:
            given = b.get("answer") or ""
            ok = matches(a["answer_policy"], given, a)
            verdict = "✓" if ok else "✗"
            given = html.escape(given) + (f"<br><small>備選：{html.escape('、'.join(b['alternatives']))}</small>" if b.get("alternatives") else "")
        color = {"✓": "green", "✗": "crimson"}.get(verdict, "gray")
        rows.append(f"<tr><td>{_qno(a['question_id'])}</td><td><b>{html.escape(a['answer'])}</b></td>"
                    f"<td>{html.escape('、'.join(a.get('accepted') or []) or '—')}</td><td>{html.escape(a['trap'])}"
                    f"{('（錯誤值：' + html.escape(str(a['wrong_value'])) + '）') if a.get('wrong_value') else ''}</td>"
                    f"<td>{given}</td><td style='color:{color}'><b>{verdict}</b></td></tr>")
    head = "".join(f"<th style='text-align:left;border-bottom:2px solid #999;padding:2px 8px'>{h}</th>" for h in ["題", "標準答案", "可接受", "陷阱", "盲答", "盲答結果"])
    return f"<table style='border-collapse:collapse;font-family:sans-serif'><tr>{head}</tr>{''.join(rows)}</table>"


def transcript_html(script, speakers=None):
    names = speakers or {}
    return "<div style='font-family:sans-serif;line-height:1.5'>" + "".join(
        f"<p style='margin:4px 0'><b>{html.escape(names.get(t['speaker'], t['speaker']))}</b>：{html.escape(t['text'])}</p>" for t in script["turns"]) + "</div>"


def result_view(d, matches):
    """試做／檢查：題目卷、錄音播放器、答案、盲答核對、逐字稿放在同一個畫面，方便一邊聽一邊對。"""
    from .core.jsonio import read_json
    w = _widgets()
    d = Path(d)
    missing = [f for f in ("paper.json", "plan.json", "audio/full.mp3") if not (d / f).exists()]
    if missing:
        return w.HTML(f"<b>還不能試做：</b>缺少 {html.escape('、'.join(missing))}。先把上面的步驟跑完（錄音在 speak 那一格）。")
    paper, plan = read_json(d / "paper.json"), read_json(d / "plan.json")
    script = read_json(d / "script.json") if (d / "script.json").exists() else None
    blind = read_json(d / "check.json") if (d / "check.json").exists() else None
    total = ""
    if (d / "audio" / "timing.json").exists():
        sec = int(read_json(d / "audio" / "timing.json").get("total_seconds", 0))
        total = f"　全長 {sec // 60}:{sec % 60:02d}"
    audio = w.Audio(value=(d / "audio" / "full.mp3").read_bytes(), format="mp3", autoplay=False, controls=True)
    show = w.Checkbox(value=True, description="顯示答案", indent=False)
    sheet = w.HTML(paper_html(paper, plan["answers"], True))
    check = w.HTML(answers_html(plan["answers"], blind, matches))
    tabs = [("答案核對（含盲答）", check)] + ([("逐字稿", w.HTML(transcript_html(script)))] if script else [])
    acc = w.Accordion(children=[t for _, t in tabs], selected_index=0)
    for i, (title, _) in enumerate(tabs):
        acc.set_title(i, title)

    def toggle(change):
        sheet.value = paper_html(paper, plan["answers"], change["new"])
        acc.layout.display = "" if change["new"] else "none"

    show.observe(toggle, names="value")
    head = w.HTML(f"<b>試做：{html.escape(d.name)}</b>{total}　<span style='opacity:.7'>先聽錄音、填一遍，再勾選「顯示答案」核對。</span>")
    return w.VBox([head, audio, show, sheet, acc])


def picker_panel(state, content):
    """最上面的控制區：題組下拉選單（附進度）、🎲 抽新題（可指定主題）、AI 回覆方式。"""
    import ipywidgets as w
    from .providers.text.claude_cli import available

    topics = [("🎲 隨機主題", None)] + [(f"{t['title']}（{t['id']}）", t["id"]) for t in content["topics"]]
    dd = w.Dropdown(description="題組", layout=w.Layout(width="520px"))
    topic = w.Dropdown(options=topics, description="主題", layout=w.Layout(width="320px"))
    new_btn = w.Button(description="🎲 抽新題", button_style="primary")
    mode = w.RadioButtons(options=[("自動（claude -p，不用貼）", "claude"), ("手動（停下來貼 AI 回覆）", "manual")], value=state.text_mode(), description="AI 回覆", layout=w.Layout(width="auto"))
    review = w.RadioButtons(options=[("人工審稿（預設）", "human"), ("AI 審稿：通過才由 AI 放行，否則停下來等我", "ai")], value=state.review_mode(), description="審稿", layout=w.Layout(width="auto"))
    review.observe(lambda c: state.save_state(review=c["new"]), names="value")
    if not available():
        mode.options = [("手動（停下來貼 AI 回覆）", "manual")]
        mode.value = "manual"
    info = w.HTML("")
    out = w.Output()
    busy = {"on": False}

    def labels():
        return [(f"{n}　［{state.describe_set(n)}］", state.set_ref(n)) for n in state.list_sets()]

    def refresh(select=None):
        busy["on"] = True
        dd.options = labels() or [("（還沒有題組，按右邊「🎲 抽新題」）", None)]
        dd.value = select if select in [v for _, v in dd.options] else (state.current_set() if state.current_set() in [v for _, v in dd.options] else dd.options[0][1])
        busy["on"] = False
        show_current()

    def show_current():
        cur = dd.value
        info.value = (f"<b>目前題組：</b>{html.escape(cur)}　<span style='opacity:.7'>下面每一步都對它執行</span>" if cur
                      else "<span style='color:#b36b00'>還沒有題組：按「🎲 抽新題」。</span>")

    def on_select(change):
        if busy["on"] or change["new"] is None:
            return
        state.save_state(current=change["new"])
        show_current()

    def on_new(_):
        new_btn.disabled = True
        out.clear_output()
        try:
            name = state.new_set(topic=topic.value)
            refresh(select=state.set_ref(name))
            with out:
                print(f"已抽出新題組 {name}，往下按 ▶▶ Run All，或一格一格跑。")
        except Exception as e:  # 讓畫面顯示原因，不吃掉
            with out:
                print(f"抽新題失敗：{e}")
        finally:
            new_btn.disabled = False

    dd.observe(on_select, names="value")
    mode.observe(lambda c: state.save_state(text=c["new"]), names="value")
    new_btn.on_click(on_new)
    refresh()
    return w.VBox([w.HBox([dd, new_btn]), topic, mode, review, info, out])
