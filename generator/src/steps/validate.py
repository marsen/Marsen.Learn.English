"""步驟：validate（程式）— 驗證 V1–V29
讀：skeleton、plan、script、paper、主題庫、配方、考試設定　寫：驗證結果登記進 meta.json
「擋」級問題不通過，要帶原因讓 AI 重寫；「警示」級只提醒。每條規則（V1–V15）在下面各函式的註解與訊息裡說明。
"""
import re
from pathlib import Path

from ..core.amounts import amounts_problems, sentences
from ..core.choice import CHOICE_KEYS, MATCHING_EXTRA, option_text, questions_of
from ..core.answer import appears_in, bare_last_word_turns, confusable_twins, drop_over_limit, find_in_text, find_spelled, instruction_limit, note_of
from ..core.jsonio import jn, read_json
from ..core.locale import host_of, locale_of
from ..core.normalize import normalize
from ..core.notes import ai_notes, notes_of, notes_problems
from ..core.read_as import read_as_problems
from ..core.say_check import script_say_problems
from ..core.spelling import describe_problems, paper_texts, spelling_problems
from ..core.template import field_order
from ..core.values import changed_values
from .base import Step
from .draw import NAME_TYPES

TRAPS = ["self_correction", "spelling", "similar_numbers", "paraphrase", "distractor", "none"]
NUM_WORD_PAIRS = {"thirteen": "13", "fourteen": "14", "fifteen": "15", "sixteen": "16", "seventeen": "17", "eighteen": "18", "nineteen": "19",
                  "thirty": "30", "forty": "40", "fifty": "50", "sixty": "60", "seventy": "70", "eighty": "80", "ninety": "90"}
_DIGITS = re.compile(r"[0-9](?:[0-9\s-]*[0-9])?")
SPELLED = re.compile(r"\b(?:[A-Z]-){2,}[A-Z]\b")


def _words(s):
    return [w for w in re.split(r"\s+", str(s).strip()) if w]


def _same_set(a, b):
    return len(a) == len(b) and all(x in b for x in a)


def skeleton_topic_problems(skeleton, topic):
    """V13 裡「骨架對主題」那段：抽到的欄位還在欄位池、陷阱還允許、屬於這個情境、type／answer_policy／max_words 一樣、
    題號順序照表格列、成組欄位沒被拆開。回傳 [(訊息, 題號或 None)]，照檢查順序。
    validate 和 topic-usage（主題檔改過後，舊題組的骨架還合不合）共用這一份規則。
    筆記表由 AI 寫的題組（#405）不從欄位池抽，沒有東西可以對；筆記本身由 V27 查。"""
    if ai_notes(skeleton):
        return []
    out = []
    row_index = field_order(topic)
    for i, s in enumerate(skeleton["slots"]):
        f = next((x for x in topic["fields_pool"] if x["field_id"] == s["field_id"]), None)
        if not f:
            out.append((f"骨架的欄位 {s['field_id']} 不在主題欄位池", s["question_id"]))
            continue
        if s["trap"] not in f["allowed_traps"]:
            out.append((f"欄位 {s['field_id']} 不允許陷阱 {s['trap']}", s["question_id"]))
        if f.get("only_variants") and skeleton["variant"] not in f["only_variants"]:
            out.append((f"欄位 {s['field_id']} 不屬於情境 {skeleton['variant']}", s["question_id"]))
        for k in ["type", "answer_policy", "max_words"]:
            if s.get(k) != f.get(k):
                out.append((f"骨架 {s['question_id']} 的 {k} 與主題欄位不一致", s["question_id"]))
        if i > 0:
            cur, prev = row_index.get(s["field_id"]), row_index.get(skeleton["slots"][i - 1]["field_id"])
            if cur is not None and prev is not None and cur < prev:
                out.append((f"骨架題號順序與表格列順序不一致（{s['question_id']}）", s["question_id"]))
    chosen = {s["field_id"] for s in skeleton["slots"]}

    def in_variant(f):
        return not f.get("only_variants") or skeleton["variant"] in f["only_variants"]

    groups = list(dict.fromkeys(f["group"] for f in topic["fields_pool"] if f.get("group") and in_variant(f)))
    for g in groups:
        members = [f for f in topic["fields_pool"] if f.get("group") == g and in_variant(f)]
        n = sum(1 for f in members if f["field_id"] in chosen)
        if n != 0 and n != len(members):
            out.append((f"成組欄位 {g} 被拆開", None))
    return out


def _check_consistency(skeleton, plan, topic, recipes, total, slot_of, block):
    """V13 骨架與 plan、配方、主題一致（題數、陷阱配額、欄位池、順序、成組欄位、plan 對骨架，含程式抽好的值 #406）。"""
    recipe = next((r for r in recipes if r["id"] == skeleton["recipe"]), None)
    if not recipe:
        block("V13", f"找不到配方 {skeleton['recipe']}")
    if len(skeleton["slots"]) != total:
        block("V13", f"骨架題數 {len(skeleton['slots'])}，應該是 {total}")
    counts = {}
    for s in skeleton["slots"]:
        counts[s["trap"]] = counts.get(s["trap"], 0) + 1
    if recipe:
        for t in TRAPS:
            if counts.get(t, 0) != recipe["traps"].get(t, 0):
                block("V13", f"陷阱 {t} 有 {counts.get(t, 0)} 題，配方 {recipe['id']} 要 {recipe['traps'].get(t, 0)}")
    for message, qid in skeleton_topic_problems(skeleton, topic):
        block("V13", message, qid)
    for a in plan["answers"]:
        s = slot_of.get(a["question_id"])
        if not s:
            block("V13", f"plan 的 {a['question_id']} 不在骨架裡", a["question_id"])
            continue
        for k in ["field_id", "type", "trap", "answer_policy"]:
            if a.get(k) != s.get(k):
                block("V13", f"{a['question_id']} 的 {k} 與骨架不一致（plan: {a.get(k)}，骨架: {s.get(k)}）", a["question_id"])
        for k, want in changed_values(s, a):
            block("V13", f"{a['question_id']} 的 {k} 不是程式抽好的值（plan: {a.get(k)}，骨架: {want}）", a["question_id"])


def _check_choice(skeleton, plan, script, paper, recipes, evidence_span, block, warn):
    """單選、配對專用的規則（V19–V22），以及骨架對 plan、配方的一致（V13 裡不靠欄位池的部分）。"""
    recipe = next((r for r in recipes if r["id"] == skeleton["recipe"]), None)
    if not recipe:
        block("V13", f"找不到配方 {skeleton['recipe']}")
    counts = {}
    for s in skeleton["slots"]:
        counts[s["trap"]] = counts.get(s["trap"], 0) + 1
    for t in sorted(set(counts) | set((recipe or {}).get("traps", {}))):
        if recipe and counts.get(t, 0) != recipe["traps"].get(t, 0):
            block("V13", f"陷阱 {t} 有 {counts.get(t, 0)} 題，配方 {recipe['id']} 要 {recipe['traps'].get(t, 0)}")
    slot_of = {s["question_id"]: s for s in skeleton["slots"]}
    on_paper = {q["question_id"]: q for q in questions_of(paper)}
    for a in plan["answers"]:
        s, q = slot_of.get(a["question_id"]), on_paper.get(a["question_id"])
        if not s:
            block("V13", f"plan 的 {a['question_id']} 不在骨架裡", a["question_id"])
            continue
        for k in ["field_id", "type", "trap", "answer_policy"]:
            if a.get(k) != s.get(k):
                block("V13", f"{a['question_id']} 的 {k} 與骨架不一致（plan: {a.get(k)}，骨架: {s.get(k)}）", a["question_id"])
        if not q:
            continue
        if q["type"] != a["type"]:
            block("V19", f"{a['question_id']} 在題目卷是 {q['type']}，答案卡是 {a['type']}", a["question_id"])
        keys = [o["key"] for o in q["options"]]
        # ---- V19 答案是選項的字母、選項數對 ----
        if a["answer"] not in keys or a["answer_policy"] != "letter":
            block("V19", f"答案「{a['answer']}」不是這題選項的字母（{'、'.join(keys)}），或比對規則不是 letter", a["question_id"])
        if q["type"] == "choice":
            if keys != CHOICE_KEYS:
                block("V19", f"單選題要剛好 {'、'.join(CHOICE_KEYS)} 三個選項，現在是 {'、'.join(keys) or '沒有選項'}", a["question_id"])
            # ---- V20 選項之間不重複 ----
            texts = [normalize(o["text"]) for o in q["options"]]
            if len(set(texts)) != len(texts) or not all(texts):
                block("V20", "選項的文字重複或是空的", a["question_id"])
        if not normalize(q["text"]):
            block("V19", "題目的文字是空的", a["question_id"])
        # ---- V21 正確選項的文字原封不動出現在證據句（要換句話說；只警示）----
        span = evidence_span.get(a["question_id"])
        text = normalize(option_text(q, a["answer"]) or "").rstrip(".")
        if span and text and text in normalize(script["turns"][span["ti"]]["text"][span["start"]:span["end"]]):
            warn("V21", f"正確選項「{option_text(q, a['answer'])}」原封不動出現在證據句，沒有換句話說", a["question_id"],
                 message_en=f"The correct option \"{option_text(q, a['answer'])}\" appears word for word in the evidence sentence instead of being paraphrased.")
    blocks = [b for b in paper["blocks"] if b["type"] in ("choice", "matching")]
    for b in blocks:
        if b["type"] != "matching":
            continue
        keys, texts = [o["key"] for o in b["options"]], [normalize(o["text"]) for o in b["options"]]
        if len(set(keys)) != len(keys) or len(keys) < len(b["items"]) + MATCHING_EXTRA or any(not re.fullmatch(r"[A-Z]", k) for k in keys):
            block("V19", f"配對題的選項要是不重複的大寫字母，而且至少比題目多 {MATCHING_EXTRA} 個（選項 {len(keys)}、題目 {len(b['items'])}）")
        if len(set(texts)) != len(texts) or not all(texts):
            block("V20", "配對題選項的文字重複或是空的")
        used = [a["answer"] for a in plan["answers"] if a["question_id"] in {i["question_id"] for i in b["items"]}]
        for k in sorted({k for k in used if used.count(k) > 1}):
            block("V19", f"配對題的選項 {k} 是不只一題的答案，一個選項最多用一次")
    # ---- V22 兩個區塊中間要停下來看題：前一塊最後一題的證據，要在後一塊第一題的證據之前，而且不同一輪 ----
    ids = [[q["question_id"] for q in (b["questions"] if b["type"] == "choice" else b["items"])] for b in blocks]
    for prev, nxt in zip(ids, ids[1:]):
        last = max((evidence_span[q]["ti"] for q in prev if q in evidence_span), default=None)
        first = min((evidence_span[q]["ti"] for q in nxt if q in evidence_span), default=None)
        if last is not None and first is not None and last >= first:
            block("V22", f"{prev[-1]} 和 {nxt[0]} 的證據要在不同輪次（中間要停下來看題），而且前一組的證據要全部在 {nxt[0]} 之前", nxt[0])


def _check_read_as(script, section, block, warn):
    """V26 號碼念法（#310）：對話拿號碼的分組念法說事（seventeen／seventy）時，那一輪要寫 read_as，錄音才會照分組念。
    規則在 core/read_as.py。Section 1 擋下；Section 2～4 只警示：講稿常有大數字、年份（12000 visitors 旁邊講 twenty years），
    很容易剛好對上，擋下會白白重寫。沒有 ielts_section 的舊題組當 Section 1。"""
    for tid, message in read_as_problems(script["turns"]):
        if section == 1:
            block("V26", message)
        else:
            warn("V26", message, message_en=f"{tid}: a long number sits next to a two-digit number that is part of it; "
                                             "check whether the talk depends on how the number is grouped when spoken (read_as)")


def _answer_sentences(plan, script, evidence_span):
    """數字不能放的地方（V28）：答案的證據句（整句），和前後兩輪內講出 wrong_value 的句子。[(輪次 id, 開始, 結束, 說明)]"""
    out = []
    for a in plan["answers"]:
        span = evidence_span.get(a["question_id"])
        if not span:
            continue
        for ti in range(max(0, span["ti"] - 2), min(len(script["turns"]), span["ti"] + 3)):
            t = script["turns"][ti]
            for x, y in sentences(t["text"]):
                if ti == span["ti"] and x < span["end"] and y > span["start"]:
                    out.append((t["id"], x, y, f" {a['question_id']} 答案的證據句裡"))
                elif a.get("wrong_value") and find_in_text(a["answer_policy"], {"answer": a["wrong_value"], "accepted": []}, t["text"][x:y]):
                    out.append((t["id"], x, y, f"講出 {a['question_id']} 干擾值「{a['wrong_value']}」的句子裡"))
    return out


def validate(skeleton, plan, script, paper, topic, recipes, profile):
    issues = []
    choice = "blocks" in (paper or {})                # 單選、配對的題目卷（Section 2、3）：填空專用的規則跳過，另有 V19–V22

    def add(rule, level, message, question_id=None, message_en=None):
        issue = {"rule": rule, "level": level, "message": message}
        if question_id:
            issue["question_id"] = question_id
        if message_en:
            issue["message_en"] = message_en
        issues.append(issue)

    def block(rule, message, qid=None):
        add(rule, "block", message, qid)

    def warn(rule, message, qid=None, message_en=None):
        # warn 級會打包進 set.json 給網站上的老師看，所以要附英文 message_en
        add(rule, "warn", message, qid, message_en)

    total = profile["question_count"]["value"]

    # ---- V1 結構與 ID 一致 ----
    struct_ok = [True]

    def need(obj, keys, where):
        for k in keys:
            if obj is None or k not in obj:
                block("V1", f"{where} 缺少欄位 {k}")
                struct_ok[0] = False

    need(plan, ["set_id", "answers"], "plan")
    need(script, ["turns", "evidence"], "script")
    need(paper, ["title", "blocks"] if choice else ["title", "instruction", "rows"], "paper")
    need(skeleton, ["slots", "recipe", "topic", "variant"], "skeleton")
    if not struct_ok[0]:
        return _finish(issues)
    for a in plan["answers"]:
        need(a, ["question_id", "field_id", "answer", "type", "trap", "answer_policy"], f"plan 題目 {a.get('question_id', '?')}")
    for t in script["turns"]:
        need(t, ["id", "speaker", "text"], f"script 輪次 {t.get('id', '?')}")
    for e in script["evidence"]:
        need(e, ["question_id", "turn", "quote"], f"evidence {e.get('question_id', '?')}")
    if not struct_ok[0]:
        return _finish(issues)

    if choice:
        field_of = {a["question_id"]: a["field_id"] for a in plan["answers"]}
        blanks = [{"qid": q["question_id"], "field_id": field_of.get(q["question_id"])} for q in questions_of(paper)]
    else:
        blanks = [{"qid": p["blank"], "field_id": p.get("field_id", r.get("field_id"))} for r in paper["rows"] for p in r["parts"] if p.get("blank")]
    plan_ids = [a["question_id"] for a in plan["answers"]]
    if not _same_set(plan_ids, [e["question_id"] for e in script["evidence"]]):
        block("V1", "plan 與 evidence 的 question_id 不一致")
    if not _same_set(plan_ids, [b["qid"] for b in blanks]):
        block("V1", "plan 與 paper 的 question_id 不一致")
    for b in blanks:
        a = next((x for x in plan["answers"] if x["question_id"] == b["qid"]), None)
        if a and a["field_id"] != b["field_id"]:
            block("V1", f"paper 的 {b['qid']} 欄位是 {b['field_id']}，plan 是 {a['field_id']}", b["qid"])

    # ---- V2 剛好 10 題、題號 q01..q10 ----
    expected_ids = [f"q{i + 1:02d}" for i in range(total)]
    if len(plan["answers"]) != total:
        block("V2", f"題數是 {len(plan['answers'])}，應該是 {total}")
    if len(set(plan_ids)) != len(plan_ids):
        block("V2", "question_id 有重複")
    elif len(plan["answers"]) == total and not _same_set(plan_ids, expected_ids):
        block("V2", f"question_id 必須是 {expected_ids[0]} 到 {expected_ids[-1]}")

    turn_idx = {t["id"]: i for i, t in enumerate(script["turns"])}
    slot_of = {s["question_id"]: s for s in skeleton["slots"]}
    evidence_of = {e["question_id"]: e for e in script["evidence"]}
    row_of_field = {}
    for r in paper.get("rows", []):
        for p in r["parts"]:
            if p.get("blank"):
                row_of_field[p.get("field_id", r.get("field_id"))] = r

    # ---- V3a / V3b 證據 ----
    evidence_span = {}  # qid -> {ti, start, end}（quote 在輪次文字中的位置）
    for a in plan["answers"]:
        e = evidence_of.get(a["question_id"])
        if not e:
            continue
        ti = turn_idx.get(e["turn"])
        if ti is None:
            block("V3a", f"evidence 指到不存在的輪次 {e['turn']}", a["question_id"])
            continue
        text = script["turns"][ti]["text"]
        at = text.find(e["quote"])
        if at < 0:
            block("V3a", f"quote 不是 {e['turn']} 的原文子字串", a["question_id"])
            continue
        qend = at + len(e["quote"])
        evidence_span[a["question_id"]] = {"ti": ti, "start": at, "end": qend}
        left = max([0, *[m.start() + 2 for m in re.finditer(r"[.!?]\s", text[:at])]])
        right_m = re.search(r"[.!?](\s|\Z)", text[qend - 1:])
        right = qend - 1 + right_m.start() + 1 if right_m else len(text)
        sentence = text[min(left, at):max(right, qend)]
        if not choice and not find_in_text(a["answer_policy"], a, sentence):
            block("V3b", f"答案「{a['answer']}」沒有出現在證據句：{sentence.strip()}", a["question_id"])

    # ---- V4 順序 ----
    ordered = sorted(plan["answers"], key=lambda x: x["question_id"])
    for i in range(1, len(ordered)):
        p, q = evidence_span.get(ordered[i - 1]["question_id"]), evidence_span.get(ordered[i]["question_id"])
        if p and q and (q["ti"] < p["ti"] or (q["ti"] == p["ti"] and q["start"] < p["start"])):
            block("V4", f"{ordered[i]['question_id']} 的證據排在 {ordered[i - 1]['question_id']} 前面", ordered[i]["question_id"])

    # ---- V5 字數 ----
    word_limit = instruction_limit(paper)
    fill_in = [] if choice else plan["answers"]       # 填空專用的規則（V5–V10、V17）只看填空題
    for a in fill_in:
        toks = _words(a["answer"])
        numeric = any(re.fullmatch(r"[0-9]+", t) for t in toks)
        word_count = sum(1 for t in toks if not re.fullmatch(r"[0-9]+", t))
        slot = slot_of.get(a["question_id"])
        field_max = slot["max_words"] if slot and slot.get("max_words") is not None else float("inf")
        if word_count > word_limit:
            block("V5", f"答案「{a['answer']}」超過說明的字數上限", a["question_id"])
        if word_count + (1 if numeric else 0) > field_max:
            block("V5", f"答案「{a['answer']}」超過欄位上限 {jn(field_max)}", a["question_id"])

    # ---- V25 可接受答案超過說明的字數上限（#309）：抓手改 plan 和舊題組 ----
    # 標準答案在上限內的，打包時會直接剔除那個寫法（drop_over_limit），不用擋；標準答案本身也超過才擋
    for q, x in drop_over_limit({"answers": fill_in}, word_limit)[2]:
        block("V25", f"可接受答案「{x}」超過說明的字數上限（{jn(word_limit)} 字，冠詞也算），標準答案本身也超過", q)

    # ---- V6 洩漏：只看學生看得到的文字 ----
    for a in fill_in:
        row = row_of_field.get(a["field_id"])
        visible = " | ".join(x for x in [paper["title"], paper["instruction"], row.get("label") if row else None,
                                         *[p.get("text") for p in (row["parts"] if row else [])]] if x)
        if appears_in(a["answer"], visible):
            block("V6", f"答案「{a['answer']}」出現在題目卷：{visible}", a["question_id"])

    # ---- V7 / V8 / V9 陷阱 ----
    def window_text(ti, before, after):
        return " ".join(t["text"] for t in script["turns"][max(0, ti - before):ti + after + 1])

    for a in fill_in:
        span = evidence_span.get(a["question_id"])
        if not span:
            continue
        qid = a["question_id"]
        if a["trap"] == "self_correction":
            if not a.get("wrong_value"):
                block("V7", "self_correction 需要 wrong_value", qid)
                continue
            correct = find_in_text(a["answer_policy"], a, script["turns"][span["ti"]]["text"][span["start"]:span["end"]])
            correct_pos = span["start"] + correct["index"] if correct else span["start"]
            found = False
            for ti in range(max(0, span["ti"] - 2), span["ti"] + 1):
                hit = find_in_text(a["answer_policy"], {"answer": a["wrong_value"], "accepted": []}, script["turns"][ti]["text"])
                if hit and (ti < span["ti"] or hit["index"] < correct_pos):
                    found = True
            if not found:
                block("V7", f"錯誤值「{a['wrong_value']}」沒有出現在正確答案之前（證據當輪或前兩輪）", qid)
        elif a["trap"] == "distractor":
            if not a.get("wrong_value"):
                block("V7", "distractor 需要 wrong_value", qid)
                continue
            found = False
            for ti in range(max(0, span["ti"] - 2), min(len(script["turns"]) - 1, span["ti"] + 2) + 1):
                if find_in_text(a["answer_policy"], {"answer": a["wrong_value"], "accepted": []}, script["turns"][ti]["text"]):
                    found = True
            if not found:
                block("V7", f"干擾值「{a['wrong_value']}」沒有出現在證據前後各兩輪內", qid)
        elif a["trap"] == "similar_numbers":
            counter = confusable_twins(a["answer"])
            if not counter:
                block("V9", f"答案「{a['answer']}」裡沒有可混淆的數字（如 13 與 30）", qid)
                continue
            win = window_text(span["ti"], 2, 2)
            runs = [re.sub(r"[\s-]", "", m.group(0)) for m in _DIGITS.finditer(win)]
            for w, n in NUM_WORD_PAIRS.items():
                if re.search(rf"\b{w}\b", win, re.IGNORECASE | re.ASCII):
                    runs.append(n)
            if not any(c in r for c in counter for r in runs):
                block("V9", f"前後各兩輪內沒有出現容易混淆的對應數字（{'、'.join(counter)}）", qid)
        # V8 姓名、地名題不管抽到什麼陷阱都要拼出來；spelling 陷阱也走這條
        if a["trap"] == "spelling" or a["type"] in NAME_TYPES:
            win = window_text(span["ti"], 1, 1)
            target = re.sub(r"[^a-z ]", "", normalize(a["answer"]))
            ok = any(sp["letters"] == target.replace(" ", "") or sp["letters"] in target.split(" ") for sp in find_spelled(win))
            if not ok:
                block("V8", f"找不到拼出「{a['answer']}」的逐字母格式", qid)

    # ---- V10 同一題語境的碰撞 ----
    def norm_dash(x):
        return normalize(x).replace("-", " ")

    for i in range(len(fill_in)):
        for j in range(i + 1, len(fill_in)):
            a, b = fill_in[i], fill_in[j]
            if a["type"] != b["type"]:
                continue
            set_a = [norm_dash(x) for x in [a["answer"], *(a.get("accepted") or [])]]
            set_b = [norm_dash(x) for x in [b["answer"], *(b.get("accepted") or [])]]
            if any(x in set_b for x in set_a):
                block("V10", f"{a['question_id']} 與 {b['question_id']} 同類型且答案相同，容易混淆", b["question_id"])

    # ---- V11 長度、間距、暖身 ----
    lo, hi = profile["target_words"]["value"]
    tol = profile["length_tolerance"]["value"]
    total_words = sum(len(_words(t["text"])) for t in script["turns"])
    if total_words < lo * (1 - tol) or total_words > hi * (1 + tol):
        warn("V11", f"全文 {total_words} 字，目標 {jn(lo)} 到 {jn(hi)}（±{jn(tol * 100)}%）",
             message_en=f"The transcript has {total_words} words; the target is {jn(lo)} to {jn(hi)} (±{jn(tol * 100)}%).")

    def words_before(ti, ch):
        return sum(len(_words(t["text"])) for t in script["turns"][:ti]) + len(_words(script["turns"][ti]["text"][:ch]))

    pos = []
    for a in ordered:
        s = evidence_span.get(a["question_id"])
        pos.append({"start": words_before(s["ti"], s["start"]), "end": words_before(s["ti"], s["end"])} if s else None)
    min_gap = profile["min_gap_words"]["value"]
    for i in range(1, len(pos)):
        if pos[i - 1] and pos[i] and pos[i]["start"] - pos[i - 1]["end"] < min_gap:
            block("V11", f"{ordered[i - 1]['question_id']} 與 {ordered[i]['question_id']} 只隔 {pos[i]['start'] - pos[i - 1]['end']} 個字，至少要 {jn(min_gap)}", ordered[i]["question_id"])
    first = evidence_span.get(ordered[0]["question_id"]) if ordered else None
    min_warm = profile["min_warmup_turns"]["value"]
    if first and first["ti"] < min_warm:
        block("V11", f"第 1 題前只有 {first['ti']} 輪暖身，至少要 {jn(min_warm)}")

    # ---- V16 陷阱題要有備註（不影響答案，只示警）----
    for a in plan["answers"]:
        if a["trap"] != "none" and not note_of(a, evidence_of.get(a["question_id"])):
            warn("V16", f"{a['question_id']} 是陷阱題，沒有備註", a["question_id"],
                 message_en=f"{a['question_id']} has a trap but no note explaining it.")

    # ---- V17 兩個字的答案，最後一個字不能單獨講（否則填那個字也說得通，答案不唯一）----
    for a in fill_in:
        turns = bare_last_word_turns(a, script["turns"])
        if turns:
            last = normalize(a["answer"]).split()[-1]
            block("V17", f"答案是「{a['answer']}」，但 {'、'.join(turns)} 單獨講了「{last}」，考生填它也說得通：這個字只能跟整個答案一起講", a["question_id"])

    # ---- V12 虛構資料 ----
    fiction = profile["fiction"]
    everything = "\n".join([*[t["text"] for t in script["turns"]], *[a["answer"] for a in plan["answers"]]])
    for m in re.finditer(r"(?:\+44|0)[0-9][0-9\s-]{8,}[0-9]", everything):
        d = re.sub(r"[\s+-]", "", m.group(0))
        if not d.startswith(fiction["phone_prefix"]):
            block("V12", f"電話號碼不是虛構號段：{m.group(0)}")
    for m in re.finditer(r"[A-Za-z0-9_.+-]+@([a-z0-9-]+(?:\.[a-z0-9-]+)+)", everything, re.IGNORECASE):
        if m.group(1).lower() != fiction["email_domain"]:
            block("V12", f"email 不是 {fiction['email_domain']}：{m.group(0)}")
    for name in fiction["name_blacklist"]:
        if name.lower() in everything.lower():
            block("V12", f"使用了黑名單人名：{name}")

    # ---- V14 題目卷印出的事實，逐字稿一定要講到（says 的每個關鍵字都要出現）----
    spoken = " ".join(t["text"] for t in script["turns"]).lower()
    for r in paper.get("rows", []):
        for k in r.get("says") or []:
            if str(k).lower() not in spoken:
                shown = " ".join(p["text"] if p.get("text") is not None else "____" for p in r["parts"])
                block("V14", f"題目卷印出「{shown}」，逐字稿沒有講到「{k}」")

    # ---- V15 專有名詞類答案（人名、街名、地名）不能太多，最多 profile.max_name_questions 題 ----
    max_names = (profile.get("max_name_questions") or {}).get("value")
    if max_names is not None:
        if "second_name_chance" in profile:      # 抽題時偶爾放寬一題，驗證的上限跟著放寬
            max_names += 1
        names = [a for a in plan["answers"] if a["type"] in ("name_spelled", "place")]
        if len(names) > max_names:
            block("V15", f"專有名詞類答案有 {len(names)} 題（{'、'.join(a['question_id'] for a in names)}），最多 {jn(max_names)} 題")

    speller = (skeleton.get("cast") or {}).get("speller")
    if speller:
        for t in script["turns"]:
            if t["speaker"] != speller and SPELLED.search(t["text"]):
                block("V18", f"{t['id']} 由 {t['speaker']} 拼字，但這個角色的聲音念字母不清楚，只有 {speller} 能拼字")

    # ---- V23 拼法跟著這份題目的國家（#284）：題目卷和逐字稿都查。只查有 locale 的題組（舊題組重新驗證不會被擋）----
    country = (skeleton.get("locale") or {}).get("country")
    if country:
        found = spelling_problems([*paper_texts(paper), *[(t["id"], t["text"]) for t in script["turns"]]], country)
        for line in describe_problems(found, country):
            block("V23", line)

    # ---- V24 Section 3 由 Host 先開口（#303）：逐字稿第一輪（播報不在逐字稿裡，是錄音時另外加的）要是 Host 說的。
    # Host 照骨架的 locale；舊題組沒有 locale 就照 locale_of 反推（A），再沒有就用主題的 host ----
    if skeleton.get("ielts_section") == 3 and script["turns"]:
        host = (locale_of(skeleton) or {}).get("host") or host_of(topic)
        first = script["turns"][0]
        if first["speaker"] != host:
            block("V24", f"Section 3 要由 Host（{host}）先開口，逐字稿第一輪 {first['id']} 是 {first['speaker']} 說的")

    _check_read_as(script, skeleton.get("ielts_section") or 1, block, warn)

    # ---- V27 AI 寫的筆記表合規則（#405）：plan 收回覆時查過，這裡抓手改 plan.json 的。
    # 不查和問過的句子重不重複：那是出題時的要求，題組做好之後不因此擋下 ----
    if ai_notes(skeleton):
        notes = notes_of(plan, None)
        ids = [s["question_id"] for s in skeleton["slots"]]
        for problem in notes_problems(notes, ids, [paper["title"], paper["instruction"]], country):
            block("V27", f"筆記表不合規則：{problem}")

    # ---- V28 講稿裡的大數、小數（#414）：至少一個、和同情境的舊講稿不重複、不在答案旁邊。骨架有 amounts 才查 ----
    if skeleton.get("amounts"):
        for message, fix in amounts_problems(skeleton["amounts"], skeleton["variant"], script, _answer_sentences(plan, script, evidence_span)):
            block("V28", f"{message}。{fix}")

    # ---- V29 確定念得對的寫法才放行（#414）。骨架有 say_rules 才查，舊題組結果不變 ----
    if skeleton.get("say_rules"):
        for message, fix in script_say_problems(script, plan):
            block("V29", f"{message}。{fix}")

    if choice:
        _check_choice(skeleton, plan, script, paper, recipes, evidence_span, block, warn)
    else:
        _check_consistency(skeleton, plan, topic, recipes, total, slot_of, block)

    return _finish(issues)


def _finish(issues):
    return {"ok": not any(i["level"] == "block" for i in issues), "issues": issues}


def _run(ctx):
    d = Path(ctx["args"][0] if ctx["args"] else ".").resolve()

    def load(n):
        return read_json(d / n)

    content = ctx["content"]
    skeleton = load("skeleton.json")
    topic = next((t for t in content["topics"] if t["id"] == skeleton["topic"]), None)
    result = validate(skeleton, load("plan.json"), load("script.json"), load("paper.json"), topic, content["recipes"], content["profile"])
    lines = [f"{'擋' if i['level'] == 'block' else '警示'}  {i['rule']}{' ' + i['question_id'] if i.get('question_id') else ''}  {i['message']}" for i in result["issues"]]
    lines.append("通過（沒有「擋」級問題）" if result["ok"] else "未通過")
    return {
        "dir": d, "stdout": "\n".join(lines), "exit_code": 0 if result["ok"] else 1,
        "stamps": [{"stage": "validate", "extra": {
            "ok": result["ok"],
            "block": sum(1 for i in result["issues"] if i["level"] == "block"),
            "warn": sum(1 for i in result["issues"] if i["level"] != "block"),
        }}],
        "event": {"rules": sorted({i["rule"] for i in result["issues"]})} if result["issues"] else {},
    }


STEP = Step(name="validate", kind="program", needs=["skeleton.json", "plan.json", "script.json", "paper.json"], produces=[], chain="validate", run=_run)
