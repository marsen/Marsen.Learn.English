"""送進語音引擎前的文字處理：把逐字稿的寫法改成口語念法。逐字稿本身不動。只用標準函式庫，測試不用載入 Kokoro。"""
import re
from itertools import groupby

DIGIT = "zero one two three four five six seven eight nine".split()
PHONE_DIGIT = ["oh", *DIGIT[1:]]
REPEAT = {2: "double", 3: "triple"}

PHONE_RE = re.compile(r"\b\d{5} \d{3} \d{3}\b")
LONG_NUMBER = r"(?<![\d£$.,])\d{4,}(?![\d,.]\d)"      # 4 位以上的獨立號碼（不含電話段、金額、小數）；validate 的 V26 也用這個
GROUPS_RE = re.compile(r"^\d{1,3}(?:-\d{1,3})+$")    # read_as 的分組寫法：84-17-263
MONEY_RE = re.compile(r"(?P<article>\b[Aa]n? )?£(?P<amount>\d+(?:,\d{3})*)(?:\.(?P<pence>\d{2}))?")


def letter_text(letter):
    """拼字的一個字母。直接給字母本身，語音引擎才念得對（ay 會念成 I，eff 會念成 E-F-F）。美式聲音的 Z 會念 zee，統一念 zed。"""
    return "zed." if letter == "Z" else f"{letter}."


def _phone_part(part):
    """一段電話：連續相同的數字念 double、triple，超過三個就拆開。"""
    words = []
    for digit, run in groupby(part):
        word, left = PHONE_DIGIT[int(digit)], len(list(run))
        while left:
            n = min(left, 3)
            words.append(f"{REPEAT[n]} {word}" if n > 1 else word)
            left -= n
    return " ".join(words)


def _money(m):
    article, amount, pence = m["article"] or "", m["amount"], m["pence"]
    unit = "pound" if article or amount == "1" else "pounds"     # a £10 deposit 的金額當形容詞用，單位不加 s
    tail = f" {int(pence)}" if pence and int(pence) else ""
    return f"{article}{amount} {unit}{tail}"


def group_words(groups):
    """稿子寫明的分組念法（#310）：84-17-263 → eighty-four, seventeen, two six three。
    1 位念數字（0 念 oh）；2 位當一個數念，開頭是 0 就一位一位；3 位照電話段念法。"""
    def one(g):
        if len(g) == 2 and g[0] != "0":
            return number_words(int(g))
        return _phone_part(g)
    return ", ".join(one(g) for g in groups.split("-"))


def apply_read_as(text, read_as):
    """把 read_as 指定的號碼換成分組念法；只換獨立的號碼，電話段、金額碰不到。"""
    for number, groups in (read_as or {}).items():
        text = re.sub(LONG_NUMBER.replace(r"\d{4,}", re.escape(number) + r"(?!\d)"), lambda m, g=groups: group_words(g), text)
    return text


def prep(text, read_as=None):
    # 稿子寫明的念法（#310）要最先套：換成英文字之後，下面的規則都碰不到
    text = apply_read_as(text, read_as)
    # 拼字：R-H-I-A -> "R. H. I. A."（錄音時由 make_audio 一個字母一個字母念）
    text = re.sub(r"\b(?:[A-Z]-){2,}[A-Z]\b", lambda m: " ".join(letter_text(c) for c in m.group(0).split("-")), text)
    # 電話：要在逐位念之前，不然 07700 會先變成 zero seven…
    text = PHONE_RE.sub(lambda m: ", ".join(_phone_part(p) for p in m.group(0).split()), text)
    # 年份（#313）：要在逐位念之前，不然 1970s 會念成 one nine seven zeros
    text = say_years(text)
    # 4 位以上純數字（房號、郵遞區號、編號）逐位念
    text = re.sub(LONG_NUMBER, lambda m: " ".join(DIGIT[int(c)] for c in m.group(0)), text)
    # 金額：單位念在數字後面，數字交給語音引擎
    return MONEY_RE.sub(_money, text)


ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
ORD = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth", "twelve": "twelfth"}


def number_words(n):
    """0 到 9999 的英式念法：480 → four hundred and eighty。"""
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + ("-" + ONES[n % 10] if n % 10 else "")
    if n < 1000:
        return ONES[n // 100] + " hundred" + (" and " + number_words(n % 100) if n % 100 else "")
    return number_words(n // 1000) + " thousand" + ((" and " if n % 1000 < 100 else " ") + number_words(n % 1000) if n % 1000 else "")


def ordinal_words(n):
    words = number_words(n)
    head, sep, last = words.rpartition("-") if "-" in words.split(" ")[-1] else words.rpartition(" ")
    if last.endswith("y"):
        last = last[:-1] + "ieth"
    else:
        last = ORD.get(last, last + "th")
    return head + sep + last


YEAR_RE = re.compile(r"(?<![\d£$.,])(?P<y>1\d{3}|20\d{2})"
                     r"(?:(?P<dec>'?s)\b|(?P<sep>\s*[-–]\s*)(?P<y2>\d{4}|\d{2})\b)?(?![\d,.]\d|\d)")
YEAR_CUE = re.compile(r"(?:\b(?:in|since|until|till|by|from|before|after|during|between|around|circa|year|early|mid|late)\s+"
                      r"|\bc\.\s*|\bmid-)$", re.IGNORECASE)
YEAR_DATE = re.compile(r"(?:\b(?:January|February|March|April|May|June|July|August|September|October|November|December)"
                       r"|\b(?i:spring|summer|autumn|winter))(?:\s+of|\s+\d{1,2}(?:st|nd|rd|th)?,?)?\s+$")
YEAR_LINK = re.compile(r"^\s+(?:to|and|until|till)\s+$")      # 接在年份後面的範圍：to、and、until
YEAR_TO = re.compile(r"\s+(?:to|and|until|till)\s+(?P<y>1\d{3}|20\d{2})\b(?![\d,.]\d)")     # 1914 to 1918：只給錄音檢查比對用（loose）


def year_words(n, decade=False):
    """年份的英式念法（#313）：1970 → nineteen seventy、1905 → nineteen oh five、2005 → two thousand and five、2010 → twenty ten。
    decade=True 是年代：最後一個字變複數，1970s → nineteen seventies。"""
    hi, lo = divmod(n, 100)
    if hi % 10 == 0 and lo < 10:                 # 1000～1009、2000～2009 當一般數字念
        words = number_words(n)
    elif lo == 0:
        words = number_words(hi) + " hundred"
    else:
        words = number_words(hi) + (" oh " + ONES[lo] if lo < 10 else " " + number_words(lo))
    if decade:
        words = words[:-1] + "ies" if words.endswith("y") else words + "s"
    return words


def say_years(text, loose=False):
    """把看得出是年份的 4 位數（1000～2099）換成年份念法；看不出來的不動，留給後面一位一位念。
    算年份的條件（要有證據，寧可漏判，不要把證件號碼念成年份）：
    ① 年代：個位是 0、後面接 s 或 's（1970s）
    ② 前面緊接時間的字（in、since、until、from、early、the year…）
    ③ 前面是月份或季節（May 2010、3 May 2010、May 3rd, 2010、the summer of 1969）
    ④ 範圍：1914–1918、(1914-18)（後面比前面大、差不到 100）；或前一個年份後面接 to／and／until（from 1914 to 1918）。
       只有連字號、沒有其他證據的（1990-1995）不算；逗號、or 後面的數不接（In 2005, 1847 members、in 1914 or 1205）
    loose=True 只給錄音檢查聽到的字用：沒有提示字、用 to／and 連的 1914 to 1918（差不到 100）也算年份。
    check.miss_rate 的稿子那邊不放寬（跟念法一致）；聽到的字放寬、不放寬各算一次取漏字率低的，
    Whisper 把念成年份的 (1914–1918) 寫成 1914 to 1918 才對得上。念的時候（prep）不放寬，Rooms 1205 to 1210 照舊一位一位念。"""
    out, last, prev_end = [], 0, None
    for m in YEAR_RE.finditer(text):
        y, before = int(m["y"]), text[:m.start()]
        end = y // 100 * 100 + int(m["y2"]) if m["y2"] and len(m["y2"]) == 2 else int(m["y2"]) if m["y2"] else None
        is_range = end is not None and 0 < end - y < 100
        # 連字號單獨不算證據（Reference 1990-1995、Order 2010-15 是編號）：要 en dash、括號或其他證據
        dash_range = is_range and ("–" in m["sep"] or (before.endswith("(") and text.startswith(")", m.end())))
        to = YEAR_TO.match(text, m.end()) if loose and not m["sep"] and not m["dec"] else None
        evidence = (YEAR_CUE.search(before) or YEAR_DATE.search(before) or dash_range or (to and 0 < int(to["y"]) - y < 100)
                    or (prev_end is not None and YEAR_LINK.match(text[prev_end:m.start()])))
        if m["dec"]:
            said = year_words(y, decade=True) if y % 10 == 0 else None
        elif not evidence:
            said = None
        elif is_range:
            said = year_words(y) + " to " + year_words(end)
        else:
            said = year_words(y) + (m["sep"] + m["y2"] if m["sep"] else "")
        if said is None:
            continue
        out += [text[last:m.start()], said]
        last = prev_end = m.end()
    return "".join(out) + text[last:]


def say_numbers(text):
    """把 prep 之後還留著的阿拉伯數字改成英文字。新的語音模型看到數字常念錯，Kokoro 不需要。"""
    def clock(m):
        h, mm = int(m[1]), int(m[2])
        return number_words(h) + (" o'clock" if mm == 0 else " oh " + number_words(mm) if mm < 10 else " " + number_words(mm))
    text = re.sub(r"\b(\d{1,2}):(\d{2})\b", clock, text)
    text = re.sub(r"\b(\d+)(?:st|nd|rd|th)\b", lambda m: ordinal_words(int(m[1])), text)
    return re.sub(r"\b\d+\b", lambda m: number_words(int(m[0])), text)
