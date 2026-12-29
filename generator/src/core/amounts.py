"""Section 4 講稿裡的大數、小數（#414）：從講稿找出來、抽題時凍結「講法」和同主題用過的數字、給寫稿 AI 的說明、V28 的檢查。

程式抽講法（millions／thousands、measure／percent），數值由 AI 照內容挑；用過的列給它避開，同情境重複的由 V28 擋。
骨架有 amounts 的題組才有這一段；沒有的（之前抽好的、Section 1–3）不查、也不補。
怎樣算年份、數量、有單位的小數，和錄音念法共用 speech/common/spoken.py。小數念不念得對，V28 直接看實際的錄音文字；金額範圍靠規則擋（_UNSUPPORTED）。
"""
import re
from fractions import Fraction
from pathlib import Path

from .jsonio import read_json
from .prng import create_rng
from .read_as import spoken

BIG_STYLES = {"millions": "millions (for example 2.5 million visitors, £340 million)", "thousands": "thousands (for example 48,500 homes)"}
DECIMAL_STYLES = {"measure": "a decimal with a unit (for example 3.7 metres)", "percent": "a decimal percentage (for example 4.5 per cent)"}
BIG_FROM = 1000
SEED_SALT = 0x414                      # 另開一串亂數：陷阱、題號、選角的結果不受影響

_SIZE = {"hundred": 100, "thousand": 10 ** 3, "million": 10 ** 6, "billion": 10 ** 9, "trillion": 10 ** 12}
_ONES = {w: i for i, w in enumerate(spoken.ONES)}
_TENS = {w: i * 10 for i, w in enumerate(spoken.TENS) if i >= 2}
_NUM = re.compile(r"(?<![\w.,:£$€])(?P<cur>[£$€]\s?)?(?P<n>\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(?![.,:]?\d)"
                  r"(?P<half> and a half)?(?:[ -](?P<size>thousand|million|billion|trillion)s?\b)?")
_WORD = rf"(?:{'|'.join([*spoken.ONES, *spoken.TENS[2:]])})"
_WORDS = rf"(?:(?:(?:{_WORD}|a) hundred(?: and)? )?{_WORD}(?:[ -]{_WORD})?|(?:{_WORD}|a) hundred|a)"
_IN_WORDS = re.compile(rf"(?<![\w-])(?:(?P<part>half a|(?:a|one) quarter of a|three[- ]quarters of a)|(?P<head>{_WORDS})(?: point (?P<frac>{_WORD}(?: {_WORD})*)|(?P<half> and a half))?)"
                       rf" (?P<size>thousand|million|billion|trillion)\b(?: (?P<rest>{_WORD}) hundred\b)?", re.IGNORECASE)
_SENTENCE_END = re.compile(r"[.!?][\"'”’)]*\s+")
_UNSUPPORTED = [
    (re.compile(r"[$€]\s?\d[\d,.]*\d|[$€]\s?\d"), "write money in pounds (£2.5 million)"),
    (re.compile(r"(?<![\w.,])£?\d[\d,]*(?:\.\d+)?\s?(?:mn|bn|tn|m|k)\b", re.IGNORECASE), "write the unit in full (2.5 million, 3.7 metres)"),
    (re.compile(r"\d[\d,.]*\s*%"), "write \"per cent\""),
    (re.compile(r"£\d[\d,]*\.(?:\d|\d{3,})(?![\d.]|[ -](?:thousand|million|billion|trillion))"), "write a price with two decimals (£2.50) or with its size (£2.5 million)"),
]
_MONEY = r"£\d{1,3}(?:\.\d+)?"            # 1,000 以上的前一個金額（£500,000 to £2 million）念得對，不擋
_SIZED = r"\d+(?:,\d{3})*(?:\.\d+)?[ -](?:thousand|million|billion|trillion)\b"
_UNSUPPORTED += [
    # 前一個金額沒有量級、後一個才有：錄音會念成 ten pounds to twenty million pounds
    (re.compile(rf"{_MONEY} (?:to|and|or) £{_SIZED}|{_MONEY} to {_SIZED}|\b[Bb]etween {_MONEY} and {_SIZED}"),
     "give both amounts their size (£10 million to £20 million)"),
    (re.compile(r"(?<![\w.,:])£?\d{5,}(?!\d)"), "write a large number with commas (30,000)"),
]
_BROKEN_POINT = re.compile(rf"\S*\w\.(?:{'|'.join([*spoken.ONES, *spoken.TENS[2:]])})\b\S*", re.IGNORECASE)      # 錄音文字裡沒念 point 的小數：one.five、pounds.five；U.S.、a.m. 不算
_DASH_RANGE = re.compile(r"£?\d[\d,.]*\s*[-–—]\s*£?\d[\d,.]*")


def sentences(text):
    """[(開始, 結束)]：一段話切成句子。小數點、千分位不會切開。"""
    cuts = [0, *[m.end() for m in _SENTENCE_END.finditer(text)], len(text)]
    return [(a, b) for a, b in zip(cuts, cuts[1:]) if b > a]


def _word_value(words):
    """three hundred and forty → 340；a、a hundred 也行。"""
    total = 0
    for w in re.findall(r"[a-z]+", words.lower()):
        if w == "hundred":
            total = (total or 1) * 100
        elif w == "a":
            total += 1
        elif w != "and":
            total += _ONES.get(w, _TENS.get(w, 0))
    return total


def _plain(value):
    return int(value) if value.denominator == 1 else float(value)


def _bare_kind(text, m):
    """沒有單位詞、沒有千分位的 4 位以上數字：year 年份｜big 數量｜None 看不出來（編號之類）。跟錄音念法同一套判斷。"""
    def changed(say, look):
        head = say(text[:m.start()]) + m[0]
        return not say(text[:m.end() + look]).startswith(head)
    if changed(spoken.say_years, 12):
        return "year"
    return "big" if changed(spoken.say_quantities, 40) else None


def find_amounts(text):
    """一段文字裡的大數、小數、價格，照出現順序：[{text, value, kind, style, unit, start, end}]。
    kind：big（1,000 以上的數量，金額也算）｜decimal（有小數點的量）｜price（1,000 以下的金額）。style 是它屬於哪種講法。
    不算：年份、年代、時間、小整數、沒有數字的 thousands of。unit 只看小數：後面有沒有單位（沒有的 V28 會擋）。"""
    out = []
    has_unit = {m.start(): unit for m, unit, _ in spoken.decimals(text)}
    for m in _NUM.finditer(text):
        value = Fraction(m["n"].replace(",", "")) + (Fraction(1, 2) if m["half"] else 0)
        value *= _SIZE.get(m["size"], 1)
        point = "." in m["n"]
        if m["size"] or (value >= BIG_FROM and (m["cur"] or "," in m["n"])):
            kind = "big"
        elif m["cur"]:
            kind = "price"
        elif point:
            kind = "decimal"
        elif len(m["n"]) >= 4 and _bare_kind(text, m) == "big":
            kind = "big"
        else:
            continue
        end = m.end("size") if m["size"] else m.end("half") if m["half"] and kind == "big" else m.end("n")
        style = None
        if kind == "big":
            style = "millions" if value >= 10 ** 6 else "thousands"
        elif kind == "decimal":
            style = "percent" if re.match(r"\s*(?:%|per ?cent\b)", text[end:], re.IGNORECASE) else "measure"
        out.append({"text": text[m.start():end], "value": _plain(value), "kind": kind, "style": style,
                    "unit": kind != "decimal" or has_unit.get(m.start("n"), False), "start": m.start(), "end": end})
    for m in _IN_WORDS.finditer(text):
        if m["part"]:
            part = m["part"].lower()
            value = Fraction(1, 2) if part.startswith("half") else Fraction(3, 4) if part.startswith("three") else Fraction(1, 4)
        else:
            value = Fraction(_word_value(m["head"]))
            if m["frac"]:
                value += Fraction("0." + "".join(str(_ONES.get(w, 0)) for w in m["frac"].lower().split()))
            if m["half"]:
                value += Fraction(1, 2)
        value *= _SIZE[m["size"].lower()]
        if m["rest"]:
            value += _word_value(m["rest"]) * 100
        out.append({"text": m[0], "value": _plain(value), "kind": "big", "style": "millions" if value >= 10 ** 6 else "thousands",
                    "unit": True, "start": m.start(), "end": m.end()})
    return sorted(out, key=lambda x: x["start"])


def script_amounts(script):
    """整份講稿的 find_amounts，每個再加 turn 和 sentence（整句，去掉頭尾空白）；start、end 是在那一輪裡的位置。"""
    out = []
    for t in (script or {}).get("turns", []):
        text = t.get("text") or ""
        spans = sentences(text)
        for x in find_amounts(text):
            a, b = next((a, b) for a, b in spans if a <= x["start"] < b)
            out.append({**x, "turn": t.get("id"), "sentence": text[a:b].strip()})
    return out


# ---------------------------------------------------------------- 抽題

def _least_used(styles, counts, rng):
    low = min(counts.get(s, 0) for s in styles)
    return rng.pick([s for s in styles if counts.get(s, 0) == low])


def draw_amounts(seed, topic_id, variant, sets_dir=None, skip=None):
    """骨架的 amounts：{styles: [大數講法, 小數講法], used: [{text, value, sentence, set_id, variant}]}。
    used 是同一個 sets_dir 裡同主題（各情境）講稿用過的，同一套同一個值只留第一次。
    講法挑同情境用得最少的，一樣少才看種子。一套算用過的講法：講稿實際用的，加上它抽到的（抽到但內容不合沒用上的也算，不然會一直抽到同一個）。"""
    used, counts = [], {}
    for f in sorted(Path(sets_dir).glob("*/skeleton.json")) if sets_dir else []:
        d = f.parent
        if skip and d.resolve() == Path(skip).resolve():
            continue
        sk = read_json(f)
        if sk.get("topic") != topic_id:
            continue
        script = read_json(d / "script.json") if (d / "script.json").exists() else None
        found = list({x["value"]: x for x in reversed(script_amounts(script))}.values())[::-1]
        used += [{**{k: x[k] for k in ("text", "value", "sentence")}, "set_id": d.name, "variant": sk.get("variant")} for x in found]
        if sk.get("variant") == variant:
            for style in {x["style"] for x in found if x["style"]} | set((sk.get("amounts") or {}).get("styles", [])):
                counts[style] = counts.get(style, 0) + 1
    rng = create_rng(seed ^ SEED_SALT)
    return {"styles": [_least_used(list(BIG_STYLES), counts, rng), _least_used(list(DECIMAL_STYLES), counts, rng)], "used": used}


# ---------------------------------------------------------------- 給寫稿 AI 的說明

def amounts_note(amounts):
    """接在寫稿 prompt 最後面的說明；骨架沒有 amounts 就是空字串。不寫進 prompt.s4.md：改那個檔，所有 Section 4 題組都會過期。"""
    if not amounts:
        return ""
    big, decimal = amounts["styles"]
    lines = [f"- {x['text']}: \"{x['sentence']}\"" for x in amounts["used"]] or ["(none)"]
    return "\n".join([
        "## Large numbers and decimals in the lecture (a program checks this)",
        "Let the lecturer mention 2 or 3 large numbers or decimals (at least 1, never more than 4), the way a real lecturer does when a figure makes a point clearer. "
        "They are only something to listen to: they are never the answer to a question.",
        f"- For this lecture prefer {BIG_STYLES[big]} and {DECIMAL_STYLES[decimal]}. Use another kind only if these do not fit the content.",
        "- Put each number in a sentence that explains or gives background, at least one whole sentence away from every answer's quote. "
        "Never put one in the sentence that contains an answer or a wrong_value.",
        "- Spread them over different parts of the lecture and bring each one in differently, as part of the point being made. "
        "Do not announce them with a stock phrase such as \"to give you a sense of scale\".",
        "- The noun after the number must not make sense in any blank of the notes.",
        "- The number must be true or realistic for this subject, must not contradict the notes, and must matter to the point being made. "
        "Say \"around\", \"nearly\" or \"just over\" when the real figure is approximate. If you cannot find a natural place for one, choose another fact instead of forcing it in.",
        "- Write: £ for money (£2.5 million); \"million\", \"per cent\" and units in full; a unit straight after every decimal (3.7 metres); ranges as \"1.5 to 2.5 metres\"; times as 7:30; commas in large numbers (30,000). "
        "Give both ends of a money range their size (£10 million to £20 million), and do not put an amount of money in front of a noun: "
        "write \"a plan costing £340 million\", not \"the £340 million plan\". "
        "Do not write $, €, %, 2.5m, 3bn, or a dash between two numbers.",
        "",
        "Numbers already used in other lectures on this topic:",
        *lines,
        "Do not use any of these values again, in any unit or wording (2.5 million is the same as 2,500,000). Do not reuse the same fact or the same sentence pattern either: "
        "if a number above counts how many of something there are, do not count the same thing again in another size or group; "
        "give a number about something else (a cost, a speed, a size, a distance, a share, a length of time). Never change a real figure to a false one just to make it look different.",
    ])


# ---------------------------------------------------------------- V28

def amounts_problems(amounts, variant, script, avoid):
    """V28：[(訊息, 英文說明)]。avoid：[(輪次 id, 開始, 結束, 說明)]，答案的證據句和講出 wrong_value 的句子，數字不能放在裡面。"""
    out = []
    found = script_amounts(script)
    if not any(x["kind"] in ("big", "decimal") for x in found):
        out.append(("講稿沒有大數或小數", "Mention at least one large number (1,000 or more) or one decimal, where it fits the content naturally."))
    used = {}
    for u in amounts["used"]:
        if u["variant"] == variant:
            used.setdefault(u["value"], u)
    for x in found:
        where = f"「{x['text']}」（{x['turn']}）"
        old = used.get(x["value"])
        if old:
            out.append((f"{where}和 {old['set_id']} 用過的「{old['text']}」是同一個值",
                        f"\"{x['text']}\" was already used in another lecture on this situation (\"{old['sentence']}\"). Give a number about a different fact; do not just change the figure."))
        for turn, a, b, what in avoid:
            if turn == x["turn"] and a <= x["start"] < b:
                out.append((f"{where}在{what}", f"Move \"{x['text']}\" to a sentence that contains no answer and no wrong_value, or remove it."))
                break
        if not x["unit"]:
            out.append((f"{where}後面沒有單位", f"Put a unit straight after \"{x['text']}\" (3.7 metres, 4.5 per cent), or remove it. Write a time as 7:30."))
    for t in script["turns"]:
        for bad, fix in _unsupported(t["text"]):
            out.append((f"「{bad}」（{t['id']}）的寫法錄音念不對", f"\"{bad}\": {fix}."))
        said = spoken.say_numbers(spoken.prep(t["text"], t.get("read_as")))
        for m in _BROKEN_POINT.finditer(said):
            around = said[max(0, m.start() - 20):m.end() + 20].strip()
            out.append((f"{t['id']} 有小數念不對，錄音會念成「{around}」",
                        "A decimal here is not read out correctly: put a unit in full straight after it, and write both ends of a range of large numbers in full (1,500 to 2,000 metres)."))
    return out


def _unsupported(text):
    out = [(m[0], fix) for pattern, fix in _UNSUPPORTED for m in pattern.finditer(text)]
    for m in _DASH_RANGE.finditer(text):
        if spoken.say_years(text[:m.end() + 2]).startswith(spoken.say_years(text[:m.start()]) + m[0]):      # 1914–1918 是年份，念得對
            out.append((m[0].rstrip(".,"), "write a range with \"to\" (1.5 to 2.5 metres)"))
    return out
