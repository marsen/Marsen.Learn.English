"""和語音模型無關的部分：分段、停頓、播報詞、時間軸、輸出。Kokoro 和混用模型的錄音程式共用。只用 numpy 和標準函式庫。"""
import json
import re
import subprocess
import sys

import numpy as np

SR = 24000
SPELL_RE = re.compile(r"\b(?:[A-Z]-){2,}[A-Z]\b")


def silence(sec):
    return np.zeros(int(SR * sec), dtype=np.float32)


def split_turn(text):
    """把一句話切成 [("say", 文字) | ("spell", ["B", "A", ...])]，拼字前後分開念。"""
    out, last = [], 0
    for m in SPELL_RE.finditer(text):
        pre = text[last:m.start()].strip()
        if pre:
            out.append(("say", pre))
        out.append(("spell", m.group(0).split("-")))
        last = m.end()
    rest = text[last:].lstrip(" .,")
    if rest or not out:
        out.append(("say", rest or text))
    return out


NOT_END = {"Mr", "Mrs", "Ms", "Dr", "St", "Prof", "Mt", "Jr", "Sr", "vs", "e.g", "i.e", "approx", "Dept", "Fig", "Ave", "Rd"}   # 大小寫照寫法比對


def _abbrev(word, after, before=""):
    """句點前的字是不是縮寫（後面不切）。word 是句點前的那個字（不含句點），after 是後面接的文字。
    撇號結尾（don't、let's、sister's）、數字（25s）都不是縮寫；單一字母只在「大寫、前面或後面緊接另一個大寫字母加句點」時
    當名字縮寫（J. K. Rowling），代名詞 I、bus A 這種不算；No. 只在後面接數字時是編號（No. 5），Ha, no. 照樣切。"""
    if word in NOT_END:
        return True
    if word == "No":
        return bool(re.match(r"\d", after))
    return bool(re.fullmatch(r"[A-Z]", word)) and bool(re.match(r"[A-Z]\.", after) or re.search(r"(?:^|\s)[A-Z]\.\s+[A-Z]$", before))


def sentences(text):
    """一句一片（#291）：照句號、問號、驚嘆號切句。後面要接大寫、數字或引號才算句尾；
    縮寫（Mr.、Dr.、St.、No. 5、J. K.）後面不切，不然會切出只有「Mr.」的一片（見 _abbrev）。"""
    out, last = [], 0
    text = text.strip()
    for m in re.finditer(r"(?<=[.!?])\s+(?=[\"'‘“A-Z0-9£$])", text):
        word = re.search(r"(\S+)\.$", text[last:m.start()])
        if word and _abbrev(word.group(1).split("(")[-1], text[m.end():], text[last:m.start() - 1]):
            continue
        out.append(text[last:m.start()])
        last = m.end()
    out.append(text[last:])
    return [s for s in out if s]


def qrange(g):
    return f"{g['first']} and {g['last']}" if g["last"] - g["first"] == 1 else (str(g["first"]) if g["first"] == g["last"] else f"{g['first']} to {g['last']}")


def plan_groups(paper_path, script, min_size=2, max_size=5):
    """由答題卷分段 + 腳本 evidence 推算題組與停頓點。規則：
    1) 每個 section 一組；2) 少於 min_size 題的組併入下一組（最後一組併入前一組）；
    3) 停頓放在該組最後一題證據句之後；證據句順序若與題組衝突則報錯。"""
    paper = json.load(open(paper_path))
    qn, secs = 0, []
    for r in paper["rows"]:
        n = sum(1 for p in r.get("parts", []) if p.get("blank")) if "parts" in r else (1 if r.get("field_id") else 0)
        if not n:
            continue
        sec = r.get("section") or ""
        for _ in range(n):
            qn += 1
            if secs and secs[-1]["section"] == sec:
                secs[-1]["last"] = qn
            else:
                secs.append({"section": sec, "first": qn, "last": qn})
    gs = []
    for g in secs:
        if gs and gs[-1]["last"] - gs[-1]["first"] + 1 < min_size:
            gs[-1].update(last=g["last"], section=gs[-1]["section"] + " + " + g["section"])
        else:
            gs.append(dict(g))
    if len(gs) > 1 and gs[-1]["last"] - gs[-1]["first"] + 1 < min_size:
        last = gs.pop()
        gs[-1].update(last=last["last"])
    idx = {t["id"]: i for i, t in enumerate(script["turns"])}
    ev = {int(e["question_id"][1:]): idx[e["turn"]] for e in script["evidence"]}
    for g in gs:
        g["max_ev"] = max(ev[q] for q in range(g["first"], g["last"] + 1))
        g["min_ev"] = min(ev[q] for q in range(g["first"], g["last"] + 1))
    for k, g in enumerate(gs):
        g["t0"] = 0 if k == 0 else gs[k - 1]["t1"] + 1
        if k < len(gs) - 1:
            if g["max_ev"] >= gs[k + 1]["min_ev"]:
                sys.exit(f"證據句順序與題組衝突：q{g['first']}-{g['last']} 的證據在第 {g['max_ev']+1} 句，下一組最早在第 {gs[k+1]['min_ev']+1} 句")
            g["t1"] = g["max_ev"]
            g["break_after"] = script["turns"][g["t1"]]["id"]
        else:
            g["t1"] = len(script["turns"]) - 1
            g["break_after"] = None
    return gs


def one_group(script, first=1):
    """整場不中斷的題組（Section 4 的演講）：所有題目一組，題號從 first 開始，中間不停下來看題。"""
    return [{"section": "", "first": first, "last": first + len(script["evidence"]) - 1, "t0": 0, "t1": len(script["turns"]) - 1, "break_after": None}]


def block_groups(paper, script, first=1):
    """單選、配對的題組（Section 2、3）：題目卷的每個區塊一組，題號從 first 開始；停頓放在該組最後一題的證據句之後。"""
    idx = {t["id"]: i for i, t in enumerate(script["turns"])}
    ev = {int(e["question_id"][1:]): idx[e["turn"]] for e in script["evidence"]}
    sizes = [len(b["questions"] if b["type"] == "choice" else b["items"]) for b in paper["blocks"]]
    gs, q = [], 1
    for n in sizes:
        turns = [ev[x] for x in range(q, q + n)]
        gs.append({"section": "", "first": first + q - 1, "last": first + q + n - 2, "min_ev": min(turns), "max_ev": max(turns)})
        q += n
    for k, g in enumerate(gs):
        g["t0"] = 0 if k == 0 else gs[k - 1]["t1"] + 1
        if k < len(gs) - 1:
            if g["max_ev"] >= gs[k + 1]["min_ev"]:
                sys.exit(f"證據句順序與題組衝突：q{g['first']}-{g['last']} 的證據在第 {g['max_ev']+1} 句，下一組最早在第 {gs[k+1]['min_ev']+1} 句")
            g["t1"] = g["max_ev"]
            g["break_after"] = script["turns"][g["t1"]]["id"]
        else:
            g["t1"] = len(script["turns"]) - 1
            g["break_after"] = None
    return gs


REST_OF = {2: "talk", 3: "discussion"}          # 「the rest of the …」怎麼稱呼這一段錄音；沒列的 section 用 recording


def build_monologue(script, groups, section, scenario, pause_sec, check_sec, announce, turn, progress=True):
    """Section 1 以外的錄音：播報 → 預告看題 → 看題 → 聽 → 結尾 → 檢查時間。
    只有一組（Section 4 的演講）就整場不中斷；有幾組（Section 2、3 的單選、配對）就每組之間停下來看下一組題目。
    題號範圍取自 groups（由 section 的設定決定，不寫死）。回傳 (音訊, 事件)，事件格式和 build 一樣。"""
    turns = script["turns"]
    parts, events, pos, done = [], [], 0, 0
    total = len(turns) + 2 + 2 * len(groups)
    rest = REST_OF.get(section, "recording")

    def add(audio, ev):
        nonlocal pos, done
        ev = dict(ev, start=round(pos / SR, 2), end=round((pos + len(audio)) / SR, 2))
        events.append(ev)
        parts.append(audio)
        pos += len(audio)
        if progress and ev["type"] in ("turn", "announce"):
            done += 1
            print("  [%d/%d] %s：%s" % (done, total, ev.get("speaker", "播報"), ev["text"][:48]), flush=True)

    def say(id_, text):
        add(announce(text), {"type": "announce", "id": id_, "text": text})

    say("intro", f"Section {section}. {scenario}")
    for i, g in enumerate(groups):
        if i == 0:
            say("look1", f"First you have some time to look at questions {qrange(g)}.")
        add(silence(pause_sec), {"type": "pause", "id": f"pause{i + 1}", "seconds": pause_sec, "questions": [g["first"], g["last"]]})
        say(f"now{i + 1}", f"Now listen carefully and answer questions {qrange(g)}." if i == 0 else f"Now listen to the rest of the {rest} and answer questions {qrange(g)}.")
        for t in turns[g["t0"]:g["t1"] + 1]:
            add(turn(t["text"], t["speaker"], t.get("read_as")), {"type": "turn", "id": t["id"], "speaker": t["speaker"], "text": t["text"], "group": i + 1})
            add(silence(0.6), {"type": "gap"})
        if i < len(groups) - 1:
            say(f"look{i + 2}", f"Before you hear the rest of the {rest}, you have some time to look at questions {qrange(groups[i + 1])}.")
    say("end", f"That is the end of Section {section}. You now have {check_sec:g} seconds to check your answers.")
    add(silence(check_sec), {"type": "pause", "id": "check", "seconds": check_sec, "questions": [groups[0]["first"], groups[-1]["last"]]})
    return np.concatenate(parts), [e for e in events if e["type"] != "gap"]


def build(script, groups, scenario, pause_sec, check_sec, announce, turn, progress=True, first_question=1):
    """照題組排出整份錄音。announce(text) 和 turn(text, speaker, read_as) 回傳音訊（numpy，SR 取樣）。回傳 (音訊, 事件)。
    first_question：這一段的第一題在整份考卷是第幾題（合成完整考卷用）；預設 1，播報和停頓的題號照 groups 原樣。"""
    off = first_question - 1
    groups = [dict(g, first=g["first"] + off, last=g["last"] + off) for g in groups] if off else groups
    turns = script["turns"]
    parts, events, pos, done = [], [], 0, 0
    total = len(turns) + 2 * len(groups) + 2          # 逐字稿每一輪 + 播報詞（開頭、每組各兩句、結尾）

    def add(audio, ev):
        nonlocal pos, done
        ev = dict(ev, start=round(pos / SR, 2), end=round((pos + len(audio)) / SR, 2))
        events.append(ev)
        parts.append(audio)
        pos += len(audio)
        if progress and ev["type"] in ("turn", "announce"):
            done += 1
            print("  [%d/%d] %s：%s" % (done, total, ev.get("speaker", "播報"), ev["text"][:48]), flush=True)

    def say(id_, text):
        add(announce(text), {"type": "announce", "id": id_, "text": text})

    def pause(id_, sec, q):
        add(silence(sec), {"type": "pause", "id": id_, "seconds": sec, "questions": q})

    say("intro", "Section 1. Listen and answer questions %d to %d. " % (first_question, groups[-1]["last"]) + scenario)
    for i, g in enumerate(groups):
        qs = qrange(g)
        if i == 0:
            say("look1", f"First you have some time to look at questions {qs}.")
        pause(f"pause{i+1}", pause_sec, [g["first"], g["last"]])
        say(f"now{i+1}", f"Now listen and answer questions {qs}." if i == 0 else f"Now listen to the rest of the conversation and answer questions {qs}.")
        for t in turns[g["t0"]:g["t1"] + 1]:
            add(turn(t["text"], t["speaker"], t.get("read_as")), {"type": "turn", "id": t["id"], "speaker": t["speaker"], "text": t["text"], "group": i + 1})
            add(silence(0.5 if t["speaker"] == "A" else 0.7), {"type": "gap"})
        if i < len(groups) - 1:
            say(f"look{i+2}", f"Before you hear the rest of the conversation, you have some time to look at questions {qrange(groups[i + 1])}.")
    say("end", "That is the end of Section 1. You now have 30 seconds to check your answers.")
    pause("check", check_sec, [first_question, groups[-1]["last"]])
    return np.concatenate(parts), [e for e in events if e["type"] != "gap"]


def write(out_dir, set_id, audio, events):
    """寫出 full.mp3 和 timing.json，印出長度摘要。"""
    print("合併音檔、轉成 mp3（ffmpeg）…", flush=True)
    pcm = (np.clip(audio, -1, 1) * 32767).astype("<i2").tobytes()
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "s16le", "-ar", str(SR), "-ac", "1", "-i", "-", "-b:a", "64k", f"{out_dir}/full.mp3"], input=pcm, check=True)
    json.dump({"set_id": set_id, "total_seconds": round(len(audio) / SR, 1), "events": events}, open(f"{out_dir}/timing.json", "w"), indent=1, ensure_ascii=False)
    talk = sum(e["end"] - e["start"] for e in events if e["type"] in ("turn", "announce"))
    print("total %.1f s (%.1f min); speech+announce %.1f s; pauses %.1f s" % (len(audio) / SR, len(audio) / SR / 60, talk, sum(e["seconds"] for e in events if e["type"] == "pause")))
