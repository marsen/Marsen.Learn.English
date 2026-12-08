"""聽錄音作答（#307）的比對：純邏輯，不讀檔、不呼叫模型。
輸入是逐字稿（script）、答案（plan，已補好可接受答案）、Whisper 一輪一輪聽到的文字（heard）、時間軸秒數，以及 AI 聽完的作答。
輸出兩種發現：
  A（L1～L3）：AI 只聽錄音作答，答錯、有備選、信心低（和盲答的 B1～B3 同一套判斷）
  C（C1～C3）：答案所在的句子逐句比對逐字稿和聽到的字
    C1 答案聽不到（warn）：沿用驗證找答案的 find_in_text，再用錄音檢查的 check.words 多種讀法補一次
    C2 號碼分組聽不出來（warn／info）：V26 的條件（號碼前後兩輪講到它的一段），看聽到的寫法有沒有那一組
    C3 整句漏字（info）：錄音檢查的 miss_rate、big_numbers_ok
只有和答案直接有關的（A、C1、C2 一位一位念）是 warn；整句漏字、號碼連成一串分不出念法只是 info，請人聽那一秒。"""
import importlib.util
import re
import sys
from pathlib import Path

from .answer import find_in_text, find_spelled, matches_answer
from .read_as import grouped_mentions, heard_grouping, long_numbers

_COMMON = Path(__file__).resolve().parents[2] / "speech" / "common"
if str(_COMMON) not in sys.path:
    sys.path.insert(0, str(_COMMON))          # check.py 用 from spoken import …
_spec = importlib.util.spec_from_file_location("qg_speech_check", _COMMON / "check.py")
speech_check = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(speech_check)

FILLER = {"the", "of", "a", "an"}
_ORDINAL = re.compile(r"(?<=\d)(?:st|nd|rd|th)\b", re.IGNORECASE)


def clock(sec):
    """秒數寫成 2:46.5。"""
    m, s = divmod(round(float(sec), 1), 60)
    return f"{int(m)}:{s:04.1f}"


def _said_in(candidate, heard):
    """答案的口語字（check.words）是不是連續出現在聽到的字裡（聽到的字照 heard_words 的幾種讀法，有一種對得上就算）。
    日期的 14th／14、the／of 這種寫法差異先去掉。"""
    want = [w for w in speech_check.words(_ORDINAL.sub("", candidate)) if w not in FILLER]
    if not want:
        return True
    for h in speech_check.heard_words(_ORDINAL.sub("", heard)):
        h = [w for w in h if w not in FILLER]
        if any(h[i:i + len(want)] == want for i in range(len(h) - len(want) + 1)):
            return True
    return False


def answer_heard(entry, heard):
    """C1：答案（或任一可接受寫法）聽不聽得到。"""
    policy = entry["answer_policy"]
    if policy == "letter":
        return True
    if heard and find_in_text(policy, entry, heard):
        return True
    words = {re.sub(r"[^a-z]", "", w) for c in [entry["answer"], *(entry.get("accepted") or [])] for w in [c.lower(), *c.lower().split()]}
    if words & set(heard_spellings(heard)):       # 拼對了就算聽到：拼字用點寫（H. A. L. D. E. N.）、名字又聽成同音別字時
        return True
    return any(_said_in(c, heard or "") for c in [entry["answer"], *(entry.get("accepted") or [])])


_ZED = re.compile(r"(?<![\w'’])zed(?![\w'’])", re.IGNORECASE)
_HEARD_SPELLING = re.compile(r"(?<![\w'’])[A-Za-z](?:[\s.,-]+[A-Za-z](?![\w'’])){2,}")      # That's 的 s 不算


def heard_spellings(heard):
    """聽到的字裡一個一個念的字母：Whisper 寫成 W-I-T-T、W. I. T. T、W, I, T, T 都算。回傳小寫字母串的清單。"""
    heard = _ZED.sub("Z", heard or "")        # 錄音把 Z 念成 zed（spoken.letter_text），Whisper 會照寫 zed／Zed
    return [re.sub(r"[^a-z]", "", m.group().lower()) for m in _HEARD_SPELLING.finditer(heard)]


def spelled_answer(entry, text):
    """逐字稿這一輪拼出來的答案字母（H-A-R-L-O-W）；沒有拼這一題的答案回傳 None。"""
    words = {re.sub(r"[^a-z]", "", w) for c in [entry["answer"], *(entry.get("accepted") or [])] for w in [c.lower(), *c.lower().split()]}
    return next((sp["letters"] for sp in find_spelled(text) if sp["letters"] in words), None)


def answer_turns(entry, evidence, turns):
    """這一題的答案句：evidence 那一輪、逐字稿講到答案（或可接受寫法、陷阱的錯誤值）的輪次。照逐字稿順序。"""
    ids = set()
    if evidence and evidence.get("turn"):
        ids.add(evidence["turn"])
    if entry["answer_policy"] != "letter":
        wrong = {**entry, "answer": entry["wrong_value"], "accepted": []} if entry.get("wrong_value") else None
        for t in turns:
            if find_in_text(entry["answer_policy"], entry, t["text"]) or (wrong and find_in_text(entry["answer_policy"], wrong, t["text"])):
                ids.add(t["id"])
    return [t["id"] for t in turns if t["id"] in ids]


def _grouping_state(heard, number, group):
    """C2 一輪的狀態：ok（聽得到那一組）、digits（一位一位或分成別的組）、joined（連成一串，分不出念法）、missing（沒聽到這個號碼）。"""
    found = heard_grouping(heard, number)
    if not found:
        return "missing"
    if any(group in chunks for chunks in found):
        return "ok"
    if all(len(chunks) == 1 for chunks in found):
        return "joined"
    return "digits"


def find_mismatches(plan, script, heard_of):
    """C1～C3。plan：已補好可接受答案的答案清單；heard_of：{輪次 id: {"heard", "start", "end"}}（輪次 id 不帶段落前綴）。"""
    turns = script["turns"]
    index = {t["id"]: i for i, t in enumerate(turns)}
    evidence = {e["question_id"]: e for e in script.get("evidence", [])}
    out, seen = [], set()

    def add(q, check, level, ids, why):
        key = (check, tuple(ids), why)
        if key in seen:
            return
        seen.add(key)
        out.append({"question_id": q, "check": check, "level": level, "turns": ids, "why": why})

    for a in plan["answers"]:
        q = a["question_id"]
        ids = [i for i in answer_turns(a, evidence.get(q), turns) if i in heard_of]
        if not ids:
            continue
        if a["answer_policy"] != "letter" and not any(answer_heard(a, heard_of[i]["heard"]) for i in ids):
            add(q, "C1", "warn", ids, f"答案「{a['answer']}」在錄音裡聽不到")
        for i in ids:
            letters = spelled_answer(a, turns[index[i]]["text"]) if a["answer_policy"] == "exact_word" else None
            if not letters:
                continue
            heard_letters = heard_spellings(heard_of[i]["heard"])
            if heard_letters and letters not in heard_letters:
                add(q, "C1", "warn", [i], f"拼字是 {'-'.join(letters.upper())}，錄音聽起來是 {'、'.join('-'.join(x.upper()) for x in heard_letters)}")
            elif not heard_letters:
                add(q, "C1", "info", [i], f"拼字 {'-'.join(letters.upper())} 沒有聽到一個一個的字母，請聽這一段")
        for i in ids:
            for number, groups in grouped_mentions(turns, index[i]).items():
                for g in sorted(groups):
                    said = [j for j in ids if number in long_numbers(turns[index[j]]["text"])]
                    states = {j: _grouping_state(heard_of[j]["heard"], number, g) for j in said}
                    if not states or "ok" in states.values():
                        continue
                    bad = [j for j, s in states.items() if s == "digits"]
                    if bad:
                        add(q, "C2", "warn", bad, f"對話講到 {g}（號碼 {number} 的一段），錄音沒有照這一組念，聽不出來")
                    else:
                        add(q, "C2", "info", list(states), f"對話講到 {g}（號碼 {number} 的一段），聽到的寫法分不出怎麼念，請聽這一段")
        for i in ids:
            want, heard = turns[index[i]]["text"], heard_of[i]["heard"]
            miss = speech_check.miss_rate(want, heard)
            if miss > speech_check.RETRY_AT:
                add(q, "C3", "info", [i], f"整句漏字 {miss:.0%}")
            elif not speech_check.big_numbers_ok(want, heard):
                add(q, "C3", "info", [i], "大數字沒念對")
    return out


def wrong_answers(plan, reply):
    """L1～L3：AI 只聽錄音作答的結果和答案比。reply 是 AI 的回覆（{answers: [...]}）。"""
    by_id = {x.get("question_id"): x for x in (reply.get("answers") or []) if isinstance(x, dict)}
    out = []
    for a in plan["answers"]:
        q, b = a["question_id"], by_id.get(a["question_id"])
        if not b:
            out.append({"question_id": q, "check": "L1", "level": "warn", "given": None, "why": "沒有回答這一題"})
            continue
        given = b.get("answer") if isinstance(b.get("answer"), str) else ""
        base = {"question_id": q, "given": given, "heard_in": [x for x in (b.get("heard_in") or []) if isinstance(x, str)],
                "note": b.get("note") if isinstance(b.get("note"), str) else ""}
        if not matches_answer(a["answer_policy"], given, a):
            out.append({**base, "check": "L1", "level": "warn", "why": f"聽錄音作答寫「{given}」，答案是「{a['answer']}」"})
        real = [x for x in (b.get("alternatives") or []) if isinstance(x, str) and x.strip() and not matches_answer(a["answer_policy"], x, a)]
        if real:
            out.append({**base, "check": "L2", "level": "warn", "why": f"聽錄音作答認為還有可能的答案：{'、'.join(real)}"})
        if b.get("confidence") == "low":
            out.append({**base, "check": "L3", "level": "info", "why": "聽錄音作答信心低"})
    return out


def describe(findings, script, heard_of, evidence, prefix=""):
    """每一筆發現補上：逐字稿寫什麼、錄音聽到什麼、在錄音的第幾秒（AC-2）。L 類沒指定輪次時用 evidence 那一輪＋AI 說聽到的輪次。"""
    text_of = {t["id"]: t["text"] for t in script["turns"]}
    out = []
    for f in findings:
        ids = f.get("turns")
        if ids is None:
            ev = (evidence.get(f["question_id"]) or {}).get("turn")
            ids = list(dict.fromkeys([*([ev] if ev else []), *[x.removeprefix(prefix) for x in f.get("heard_in", [])]]))
        ids = [i for i in ids if i in heard_of]
        lines = [{"turn": prefix + i, "transcript": text_of.get(i, ""), "heard": heard_of[i]["heard"],
                  "start": heard_of[i]["start"], "end": heard_of[i]["end"],
                  "at": f"{clock(heard_of[i]['start'])}–{clock(heard_of[i]['end'])}"} for i in ids]
        out.append({**{k: v for k, v in f.items() if k != "turns"}, "lines": lines})
    return out


def unclear_of(reply, heard_of, prefix=""):
    """AI 回報聽起來怪的地方，補上秒數。"""
    out = []
    for u in reply.get("unclear") or []:
        if not isinstance(u, dict):
            continue
        t = str(u.get("turn") or "").removeprefix(prefix)
        h = heard_of.get(t)
        out.append({"turn": prefix + t if t else "", "what": str(u.get("what") or ""),
                    **({"start": h["start"], "end": h["end"], "at": f"{clock(h['start'])}–{clock(h['end'])}"} if h else {})})
    return out


def section_heard(heard_turns, section=None):
    """heard.json 的 turns → {不帶段落前綴的輪次 id: 那一輪}。完整考卷只取這一段。"""
    out = {}
    for t in heard_turns:
        if section is not None and t.get("section") != section:
            continue
        out[re.sub(r"^s\d+-", "", t["id"]) if section is not None else t["id"]] = t
    return out
