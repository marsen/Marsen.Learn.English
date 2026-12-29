"""V29 念法（#414）：確定念得對的寫法才放行，其他在寫稿時就擋下重寫。允許清單，不是黑名單：沒列到的一律擋。

三道都過才放行，每一道都看錄音時真正切出來的那一片（spoken.split_turn、spoken.sentences）：
1. 每個含數字的片段要是認得的寫法，而且知道該怎麼念
2. 每個字要是一般的字；縮寫、全大寫只有清單內的可以
3. 照 1 算出該念的字，要和送進語音引擎的文字（spoken.prep → say_numbers）完全一樣
骨架有 say_rules 的題組才查。以後規則加嚴就把 SAY_RULES 加 1、舊的照原本那一版跑，已抽好的題組結果才不會變。
"""
import re

from .read_as import spoken

SAY_RULES = 1

CAPS = {"OK", "ID", "UK", "US", "EU", "BBC", "SIM", "GP", "HR", "CV", "GPS", "TV", "NHS", "REM", "BC", "AD", "DVD", "DNA"}
MIXED = {"PhD"}
DOTTED = {"a.m.", "p.m.", "U.K.", "U.S.", "O.K."}
TITLES = {"mr", "mrs", "ms", "dr"}
NO_VOWEL = {"hmm", "hm", "mm", "mmm", "shh"}
SHORTENED = {"etc", "approx", "prof", "vol", "fig", "dept", "est", "ave", "incl", "excl", "misc", "max", "min", "mins", "sec", "secs"}
UNIT_LETTERS = {"m", "g", "l", "k", "p", "c", "f", "w", "v", "b", "mm", "oz", "gal", "am", "lb", "lbs"}
_MARK = "\ue000"                         # 認得的片段先換成這個記號，念法另外記；後面才看得出它黏著什麼字
_NUM = r"(?:[1-9]\d{0,2}(?:,\d{3})+|0|[1-9]\d{0,2})"
_COMMA = r"[1-9]\d{0,2}(?:,\d{3})+"
_TAIL = r"(?P<tail>(?:-[a-z]+)*)"
_SIZE = spoken.MAGNITUDE
_CHUNK = re.compile(r"[^\s—]*\d[^\s—]*")
_LEAD = "\"'“‘(["
_TRAIL = ".,!?;:)]\"'”’"

_TIME = re.compile(r"(?P<h>\d{1,2}):(?P<m>[0-5]\d)")
_ORDINAL = re.compile(rf"(?P<head>(?:mid|late|early)-)?(?P<n>[1-9]\d{{0,2}})(?:st|nd|rd|th){_TAIL}")
_MONEY = re.compile(rf"£(?P<n>{_NUM}|[1-9]\d{{3,6}})(?P<frac>\.\d+)?(?:-(?P<size>{_SIZE}))?(?P<tail>-(?!(?:an?|per|odd|plus|worth|off|ish|or)\b)[a-z]+)?")
_DECIMAL = re.compile(rf"(?P<n>{_NUM}|[1-9]\d{{3,6}})\.(?P<frac>\d+){_TAIL}")
_WHOLE = re.compile(rf"(?P<head>[A-Za-z]?[a-z]{{2,}}-)?(?P<n>{_NUM})(?P<to>-to-(?P<n2>[1-9]\d{{0,2}}))?{_TAIL}")
_HANGING = re.compile(r"(?P<n>[1-9]\d{0,2})-")                        # 5- to 7-year-olds 的前一半
_LONG = re.compile(rf"(?P<n>\d{{4,}}){_TAIL}")

_ID_CUE = re.compile(r"\b(?:(?:number|code)(?! of)|reference|ID|card|licen[cs]e|passport|account|membership|policy|invoice)\b"
                     r"|\b(?:it's|it is|says|that|that's)(?:,? (?:um|er|uh|only|just))?,? $"
                     r"|\b(?:ends? in|digits are) $", re.IGNORECASE)
_LONG_ID_CUE = re.compile(r"(?:\bis |^[\"'“‘(]*|[,:;] )$")                     # 5 位以上沒寫逗號的，單獨講也看得出是編號（Sorry, 582937.）
_EMERGENCY = re.compile(r"\b(?:call|dial|ring|phone|NHS)(?:ing|led|ed)? $", re.IGNORECASE)
_NOUN_OR_NOT = {"change", "return", "off", "cash", "right", "people", "children", "women", "men"}      # the £10 return／the £10 people pay：可能是名詞也可能不是
_CLOCK_LIKE = re.compile(r"(?:[1-9]|1\d|2[0-4])\.[0-5]\d")
_CLOCK_UNIT = re.compile(r"[ -](?:hours?|minutes?|seconds?|days?|weeks?|months?|years?|times|out of|points?|pounds?|per (?!cent\b))")
_SURE_YEAR = re.compile(r"\b(?:year|early|mid|late|circa) $|\bmid-$", re.IGNORECASE)
_HEDGED = r"(?: (?:up|or so|right|all the way|perhaps|maybe))?"
_SMALL_FIRST = re.compile(rf"£(?P<a>\d{{1,3}})(?:\.\d+)?(?:{_HEDGED},? to(?: [a-z]+){{0,3}}|(?<=\d) (?:and|or)(?: (?:up to|around|about|nearly|almost|over|roughly|perhaps|maybe|some|even|as much as|"
                          rf"approximately|possibly|just under|just over))?) £\d[\d,.]*[ -]{_SIZE}\b"
                          rf"|£\d{{1,3}}(?:\.\d+)?{_HEDGED} to(?: [a-z]+){{0,3}} \d[\d,.]*[ -]{_SIZE}\b"
                          rf"|\bbetween(?: [a-z]+){{0,3}} £\d{{1,3}}(?:\.\d+)? and(?: [a-z]+){{0,3}} £?\d[\d,.]*[ -]{_SIZE}\b", re.IGNORECASE)
_BIG_CASE = re.compile(rf"£\d[\d,.]*[ -]?(?!{_SIZE}\b)(?i:{_SIZE})\b")
_SIZE_AFTER = re.compile(rf" (?P<size>{_SIZE})(?![\w-])")
_REGNAL = re.compile(r"\b(?:Elizabeth|Charles|James|William|George|Henry|Edward|Richard|Mary|Louis|War|Part|Phase|Type) (?:I(?=[.,;:!?)]|$)|V\b|X\b)")

ADD_UNIT = "put a unit in full straight after a decimal (3.7 metres, 4.5 per cent), or write it in words (six point five); write a time as 7:30"
READ_AS_FIX = 'say it at the end of a sentence with "number" or "it\'s" ("The number is 38165.")'
HINTS = [      # (看起來像, 說明, 怎麼寫)；只用來挑說明，擋不擋和這裡無關
    (r"[$€¥]", "貨幣符號", 'write money in pounds (£500), or write the currency in words ("500 dollars")'),
    (r"%|‰", "百分號", 'write "per cent" (4.5 per cent)'),
    (r"£\d[\d,]*(?:\.\d+)?(?:mn|bn|tn|m|k)\b|^\d[\d,]*(?:\.\d+)?(?:mn|bn|tn|k)$", "量級縮寫", 'write the size in full with a space (£2.5 million, 5,000)'),
    (r"£", "金額", "write a price as £2.50 or £3 with nothing attached, 1,000 or more as £3,000, a large amount as £2.5 million, and less than a pound in words (fifty pence)"),
    (r"°", "度數符號", 'write "degrees" (20 degrees, 20 degrees Celsius)'),
    (r"^'?\d0'?s$", "年代", "write a decade as the 1960s or in words (the sixties)"),
    (r"^(?:under|over)-\d+s$", "年齡層", "write it in words (under-sixteens)"),
    (r"\d[-–]\d", "用橫線連起來的數字", 'write a range with "to" (5 to 10 minutes, from 1914 to 1918)'),
    (r"^[-–−+±]\d", "正負號", 'write "minus" or "plus" as a word (minus 5 degrees)'),
    (r"\d/\d|[½¼¾⅓⅔]", "斜線或分數", 'write it in words ("half", "two thirds", "24 hours a day", "2019 to 2020")'),
    (r"\d:\d", "時間或比例", "write a time as 7:30 or 7 a.m., from 1:00 to 23:59; write a ratio in words (three to one)"),
    (r"^\d+\.\d+\.", "多個小數點", 'write it in words ("two point five point one")'),
    (r"^0\d", "0 開頭的數字", "write a phone number as 07700 900 123; write any other code in words, digit by digit (zero four eight)"),
    (r"^\d{1,3}[A-Z]$", "數字黏著字母", "write it in words (flat four B)"),
    (r"^\d[\d,.]*[a-z]+$", "數字黏著單位", "write the unit in full after a space (3.7 metres, 30 miles an hour, 50 pence, 8 a.m.)"),
    (r"^[A-Za-z]+-?\d", "字母黏著數字", 'write it in words ("carbon dioxide", "bus number 4", a postcode as "S W one")'),
]


def _reading_digits(n):
    return " ".join(spoken.DIGIT[int(c)] for c in n)


def _value(n):
    return int(n.replace(",", ""))


def _words(text):
    return re.findall(r"[a-zà-öø-ÿ']+", text.replace("’", "'").lower())


def _hint(core):
    return next(((what, fix) for pattern, what, fix in HINTS if re.search(pattern, core)),
                ("這個數字的寫法", "write it a simpler way, or put the number in words"))


class _Slice:
    """一片錄音的檢查。replace() 把認得的片段換成記號、記下念法；bad() 記問題。"""

    def __init__(self, text):
        self.text, self.said, self.out = text, [], []

    def bad(self, piece, what, fix):
        self.out.append((f"「{piece}」（{what}）錄音不確定念得對", f'"{piece}": {fix}.'))

    def expected(self):
        said = iter(self.said)
        return re.sub(_MARK, lambda _: next(said), self.text)

    def replace(self, spans):
        """spans：[(開始, 結束, 念法)]。記號照文字裡的順序對到念法，所以每次都整句重排。"""
        old = iter(self.said)
        items = sorted([(m.start(), m.end(), None) for m in re.finditer(_MARK, self.text)] + list(spans))
        out, said, last = [], [], 0
        for a, b, words in items:
            out += [self.text[last:a], _MARK]
            said.append(next(old) if words is None else words)
            last = b
        self.text, self.said = "".join(out) + self.text[last:], said


def _fixed_forms(s, read_as):
    """拼字、email、電話、read_as：念法由 spoken 決定，不看前後文。"""
    for number, groups in (read_as or {}).items():
        if isinstance(groups, str) and spoken.GROUPS_RE.match(groups):
            pattern = spoken.LONG_NUMBER.replace(r"\d{4,}", re.escape(str(number)) + r"(?!\d)")
            s.replace([(m.start(), m.end(), spoken.group_words(groups)) for m in re.finditer(pattern, s.text)])
    spans = []
    for m in spoken.EMAIL_RE.finditer(s.text):
        if not all(re.fullmatch(r"[A-Za-z]", p) or re.fullmatch(r"[A-Za-z]*[aeiouyAEIOUY][A-Za-z]*", p) for p in re.split(r"[._@]", m[0])):
            s.bad(m[0], "email", "use only plain words, single letters and dots before the @ (j.whitby@example.com)")
        spans.append((m.start(), m.end(), spoken.email_words(m)))
    s.replace(spans)
    s.replace([(m.start(), m.end(), " ".join(m[0].split("-"))) for m in spoken.SPELL_RE.finditer(s.text)])
    s.replace([(m.start(), m.end(), " ".join(spoken._phone_part(p) for p in m[0].split())) for m in spoken.PHONE_RE.finditer(s.text)])


def _next_word(text, end):
    m = re.match(r"[ -]([A-Za-z][\w'’]*)", text[end:])
    return m[1] if m else ""


def _years(s):
    spans = spoken.year_spans(s.text)
    converted = {a for a, _, _ in spans}
    for a, b, said in spans:
        piece, after = s.text[a:b], s.text[b:]
        joined_to = re.match(r"(?: (?:to|and|or|until|till) |-|–)(\d[\d,.]*)", after)
        word = _next_word(s.text, b)
        if re.search(r"[-–]\d", piece) and " to " not in said:
            s.bad(piece, "年份範圍", 'write a range of years with "to" (from 1995 to 1998)')
        elif joined_to and b + joined_to.start(1) not in converted and len(joined_to[1]) >= 4:
            s.bad(piece + joined_to[0], "看不出是年份還是數量", "write quantities with a comma (1,450 to 2,000 metres)")
        elif s.text[:a][-1:].isalnum() or re.match(r"\w|-[^a-z]|[’']", after):
            s.bad(piece, "年份黏著別的字", "leave a space on both sides of a year")
        elif not piece.endswith("s") and (spoken.QTY_UNIT.match(after) or spoken.DECIMAL_UNIT.match(after)):
            s.bad(f"{piece} {word}", "看不出是年份還是數量", "write a quantity with a comma (1,450 homes, 1,450 per cent)")
        elif piece.endswith("s") or _SURE_YEAR.search(s.text[:a]) or spoken.YEAR_DATE.search(s.text[:a]):
            pass
        elif after.startswith("-") or (word.islower() and spoken.takes_noun(word)):
            s.bad(f"{piece} {word}", "看不出是年份還是數量", "write a quantity with a comma (1,450 homes), or put a comma straight after a year (in 1995, homes were ...)")
    s.replace(spans)


def _money(s, a, b, m):
    """£ 後面的念法；認不得回傳 None。b 是片段的結尾，量級寫在後面時會往後延。回傳 (結尾, 念法)。"""
    size, tail = m["size"], m["tail"] or ""
    if not size and not tail:
        after = _SIZE_AFTER.match(s.text, b)
        if after:
            size, b = after["size"], after.end()
    if not size and m["frac"] and len(m["frac"]) != 3 or (m["n"] == "0") or (size and tail):
        return None
    big = bool(size)
    if re.match(r" and (?:a|one|three) (?:half|quarter)", s.text[b:]):
        s.bad(s.text[a:b] + " and a half", "金額接分數", "write the amount as a decimal (£2.5 million, £2.50)")
    adjective = bool(tail) or spoken.money_as_adjective(s.text, a, b, joined=big and m["size"] is not None)
    word = _next_word(s.text, b)
    word = "" if re.fullmatch(_SIZE, word, re.IGNORECASE) else word            # £10 Million 由 _BIG_CASE 報
    piece = s.text[a:b] + (f" {word}" if word else "")
    single = adjective or (m["n"] == "1" and not big)
    article = re.search(r"\b[Aa]n? $", s.text[:a])
    if word and not single and spoken.takes_noun(word):
        s.bad(piece, "看不出金額是不是在形容後面的字",
              'put "a", "the" or "each" straight before the amount if it describes the next word (the £3 ticket), or keep the two apart ("the ticket costs £3", "at £3, it")')
    elif word and not article and not tail and (adjective or spoken.after_determiner(s.text[:a])) and (
            word.lower() in _NOUN_OR_NOT or word[0].isupper() and word != "I" or adjective and re.search(r"(?:[^s'’]s|ed)$", word.lower())):
        s.bad(piece, "看不出金額是不是在形容後面的字", 'keep the amount and the next word apart ("notes worth £5", "the £20 million that was spent")')
    unit = "pound" if single else "pounds"
    if big:
        said = f"{_decimal_words(m['n'], (m['frac'] or '.')[1:])} {size} {unit}"
    else:
        pence = int(m["frac"][1:]) if m["frac"] else 0
        said = f"{spoken.number_words(_value(m['n']))} {unit}" + (f" {spoken.number_words(pence)}" if pence else "")
    return b, said + tail


def _decimal_words(n, frac):
    return spoken.number_words(_value(n)) + (f" point {_reading_digits(frac)}" if frac else "")


def _whole(s, a, b, core, m):
    before, after, n = s.text[:a], s.text[b:], _value(m["n"])
    if re.search(r"\b[Nn]o\. $", before):
        s.bad(f"No. {core}", "編號縮寫", 'write "number" (number 5)')
    elif 100 <= n <= 999 and _EMERGENCY.search(before) and not (re.match(r" [a-z]", after) and spoken.takes_noun(_next_word(s.text, b))):
        s.bad(core, "電話號碼", "write a short phone number in words, digit by digit (nine nine nine)")
    to = f" to {spoken.number_words(_value(m['n2']))}" if m["to"] else ""
    return (m["head"] or "") + spoken.number_words(n) + to + m["tail"]


def _long(s, a, b, core, m, quantities):
    """沒有逗號的 4 位以上數字，不是年份的：看得出是數量，或是句子最後的編號，才知道怎麼念。"""
    n, after = m["n"], s.text[b:]
    year_like = len(n) == 4 and 1000 <= int(n) <= 2099
    if a in quantities:
        if year_like and not spoken.QTY_UNIT.match(after) and not m["tail"]:
            s.bad(core, "看不出是年份還是數量", f"write a quantity with a comma ({int(n):,}), or a year as \"in {n}\"")
        return quantities[a] + m["tail"]
    ends = not after or re.match(r"[.,!?;:)\"'”’]", after)
    is_code = _ID_CUE.search(s.text[:a]) or (len(n) >= 5 and _LONG_ID_CUE.search(s.text[:a]))
    if m["tail"] or not ends or not is_code or year_like or n.endswith("00"):
        groups = "-".join(n)
        year = f'; write a year with "in" or a month (in {n}, August {n})' if year_like else ""
        year = f"; write this year in words ({spoken.year_words(int(n))})" if len(n) == 4 and 2100 <= int(n) <= 2199 else year
        s.bad(core, "4 位以上、沒有逗號的數字",
              f'if it is a quantity, write it with a comma ({int(n):,}){year}; if it is a code, {READ_AS_FIX} or add "read_as": {{"{n}": "{groups}"}} to this turn')
    return _reading_digits(n)


def _numbers(s):
    text, spans = s.text, []
    quantities = {}
    for a, b, said in spoken.quantity_spans(text):
        quantities[b] = said
    says_point = {m.start(): say for m, say in spoken.decimals(text)}
    for chunk in _CHUNK.finditer(text):
        raw = chunk[0]
        a = chunk.start() + len(raw) - len(raw.lstrip(_LEAD))
        core = text[a:chunk.end()].rstrip(_TRAIL)
        b = a + len(core)
        if spans and a < spans[-1][1]:
            continue
        said = None
        if m := _TIME.fullmatch(core):
            h, mm = int(m["h"]), int(m["m"])
            half_day = re.match(r"\s*[ap]\.m", text[b:])
            if (1 <= h <= 12 or 13 <= h <= 23 and mm) and not (half_day and (mm == 0 or h > 12)):
                said = spoken.number_words(h) + (" o'clock" if mm == 0 else (" oh " if mm < 10 else " ") + spoken.number_words(mm))
        elif m := _ORDINAL.fullmatch(core):
            said = (m["head"] or "") + spoken.ordinal_words(int(m["n"])) + m["tail"]
        elif core.startswith("£"):
            if m := _MONEY.fullmatch(core):
                found = _money(s, a, b, m)
                if found:
                    b, said = found
        elif m := _DECIMAL.fullmatch(core):
            said = _decimal_words(m["n"], m["frac"]) + m["tail"]
            if not says_point.get(a):
                s.bad(core, "看不出是小數還是時間", ADD_UNIT)
            elif _CLOCK_LIKE.fullmatch(core) and _CLOCK_UNIT.match(text[b:]):
                s.bad(core + _CLOCK_UNIT.match(text[b:])[0], "看不出是小數、時間還是金額", 'write a time as 7:30, a price as £3.50, and a length of time in words ("an hour and a quarter")')
            elif re.search(r"\b[Aa] $", text[:a]) and re.match(r"2\.[12] degree(?:[.,;)?!]|$| in\b| from\b)", text[a:]):
                s.bad(f"{core} degree", "學位等級", 'write "an upper second" or "a lower second"')
        elif m := _WHOLE.fullmatch(core):
            said = _whole(s, a, b, core, m)
        elif _HANGING.fullmatch(core) and re.match(r"(?: (?:to|and|or)|,) \d", text[b:]):
            said = spoken.number_words(int(core[:-1])) + "-"
        elif m := _LONG.fullmatch(core):
            said = _long(s, a, b, core, m, {a: quantities[a + len(m["n"])]} if a + len(m["n"]) in quantities else {})
        if said is None:
            s.bad(core, *_hint(core))
            said = " "
        spans.append((a, b, said))
        next_number = re.match(r" (£?\d\S*)", text[b:])
        if next_number and not _TIME.fullmatch(core):
            s.bad(f"{core} {next_number[1]}", "兩個數字連在一起", "put a word or a comma between two numbers; write a code without spaces (528416073)")
        for part in re.findall(r"-([a-z]+)", core):
            if part in UNIT_LETTERS or not _part_ok(part):
                s.bad(core, "單位縮寫", "write the unit in full (a 5-kilometre walk)")
    s.replace(spans)


def _part_ok(part):
    """連字號隔開的一段字：一般的字、單一大寫字母、清單內的縮寫。"""
    if not re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿ']+", part):
        return False
    word = re.sub(r"(?<=.)'?s$", "", part) if re.match(r"[A-Z]+'?s$", part) else part
    if len(word) == 1:
        return word.isupper() or word == "a"
    if word.isupper():
        return word in CAPS
    if word in MIXED or word.lower() in TITLES | NO_VOWEL:
        return True
    if not re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿ]?[a-zß-öø-ÿ']+|(?:Mc|Mac|O'|D')[A-Z][a-z]+(?:'s)?|(?:[A-Z][a-z]{2,}){2,}(?:'s)?", word):
        return False
    return bool(re.search(r"[aeiouyà-öø-ÿ]", word.lower())) and word.lower() not in SHORTENED


def _check_words(s):
    text = s.text.replace("’", "'").replace("‘", "'")
    for m in re.finditer(r"[^\s—]+", text):
        token = m[0].lstrip(_LEAD).rstrip(",!?;:)]\"'”")
        token = token if token.endswith("..") else re.sub(r"[.,!?;:)\]\"'”]+(?=\.$)|(?<=[!?])['\"]*$", "", token).rstrip("!?'\"")
        dotted = re.sub(r"\.+$", ".", token)
        if not token or token in "–-":
            continue
        if token[0] in "-–":
            s.bad(token.replace(_MARK, "…"), "橫線", "put a space on both sides of a dash, and write \"minus\" as a word")
            continue
        if dotted in DOTTED or f"{dotted}." in DOTTED:
            continue
        ends_with_dot = token.endswith(".")
        word = token.rstrip(".").rstrip("'\"”)")
        after = text[m.end():]
        if ends_with_dot and re.match(r" [a-z]", after) and word.lower() not in TITLES and word != "St" and not re.fullmatch(r"[A-Z]", word) and "..." not in token:
            s.bad(token.replace(_MARK, "…"), "縮寫", "write the word in full, without a full stop in the middle of the sentence")
            continue
        if word == "St" and re.match(r" [A-Z]", after) and not re.search(r"\S [A-Z][\w']* $", text[:m.start()]):
            continue
        after_number = re.search(_MARK + r"(?:[a-z-]*) $", text[:m.start()]) and not text[:m.start()].endswith("- ")
        if after_number and (word.lower() in UNIT_LETTERS and not (word.isupper() and word in CAPS) or (word == "in" and re.match(r"[.,;)]|$", text[m.end() - (len(m[0]) - len(token)):]))):
            s.bad(f"{word}", "單位縮寫", "write the unit in full (metres, kilograms, minutes, 8 a.m.)")
            continue
        for i, part in enumerate(word.split("-")):
            if part == "e" and i == 0 and "-" in word or part in ("", _MARK) or part == _MARK + "'s":
                continue
            if not _part_ok(part):
                shown = word.replace(_MARK, "…")
                s.bad(shown, "縮寫或不是一般的字",
                      "write it in full as ordinary words (kilometres, doctor, \"and\", \"for example\", Henry the Eighth); "
                      f"the only abbreviations allowed are {', '.join(sorted(CAPS | MIXED))}, a.m., p.m., Mr, Mrs, Ms and Dr")
                break
    m = _REGNAL.search(text)
    if m:
        s.bad(m[0], "羅馬數字", "write the number as a word (Henry the Fifth, the First World War)")


_PLAIN = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ.,!?;:'\"“”‘’() -]")


def _slice_problems(text, read_as):
    s = _Slice(text)
    for m in _BIG_CASE.finditer(text):
        s.bad(m[0], "量級大寫", "write the size in small letters (£10 million)")
    for m in _SMALL_FIRST.finditer(text):
        s.bad(m[0], "只有後一個金額有量級", "give both amounts their size (£10 million to £20 million)")
    for m in re.finditer(r"\d\S* +[-–—] +£?\d[\d,.]*|\d—£?\d[\d,.]*", text):
        s.bad(m[0], "用橫線連起來的數字", 'write a range with "to" (5 to 10 minutes)')
    if re.search(r"[^\S ]|  ", text):
        s.bad("空白", "不是一個普通的空格", "use exactly one ordinary space between words, no line breaks")
    _fixed_forms(s, read_as)
    _years(s)
    _numbers(s)
    _check_words(s)
    said = spoken.say_numbers(spoken.prep(text, read_as))
    odd = {c for c in re.sub(r"(?<=\s)[–—](?=\s)", "", said) if not _PLAIN.match(c) and not c.isdigit()}
    left = [c for c in sorted(odd) if not any(c in message for message, _ in s.out)]
    if left:
        s.bad(" ".join(left), "符號", "use only words and ordinary punctuation, with a space on both sides of a dash")
    if not s.out and _words(s.expected()) != _words(said):
        s.bad(text, "錄音文字和該念的不一樣", f'it would be read out as "{said}"; write the numbers a simpler way or in words')
    return s.out


def say_problems(text, read_as=None):
    """一輪講稿裡不確定念得對的寫法：[(訊息, 給 AI 的英文說明)]。"""
    out = []
    for m in re.finditer(r"\bno\. \d+", text):
        out.append((f"「{m[0]}」（編號縮寫）錄音不確定念得對", f'"{m[0]}": write "number" (number 5).'))
    for kind, piece in spoken.split_turn(text):
        for part in spoken.sentences(piece) if kind == "say" else ():
            out += _slice_problems(part, read_as)
    return list(dict.fromkeys(out))


def script_say_problems(script):
    """V29：整份講稿，每個問題加上輪次。"""
    return [(f"{t['id']} {message}", f"{t['id']}: {fix}") for t in script["turns"]
            for message, fix in say_problems(t["text"], t["read_as"] if isinstance(t.get("read_as"), dict) else None)]


SAY_NOTE = "\n".join([
    "## How to write numbers and abbreviations (a program checks every turn)",
    "The transcript is turned into speech by a machine, so write only forms it is sure to read correctly:",
    "- Quantities of 1,000 or more: with commas (1,450 homes; 48,500). Up to 999: plain digits. Very large ones: 2.5 million.",
    "- Decimals: with a unit in full straight after (3.7 metres, 4.5 per cent); any other decimal in words (a score of eight point one). A length of time with a fraction in words (an hour and a quarter).",
    "- Money: £3, £2.50, £3,000, £2.5 million (small letters, one space). Both ends of a range get their size: £10 million to £20 million. Less than a pound: fifty pence. "
    "If the amount describes the next noun, put \"a\" or \"the\" straight before it (the £3 ticket). Never put a verb or another noun straight after an amount in any other case: "
    "\"at £4.99, it looks cheap\", not \"£4.99 looks cheap\".",
    "- Years: with \"in\", \"since\", \"from ... to\" or a month before them (in 1987, May 2010, from 1914 to 1918), and a comma after them if a noun or a verb comes next. Say \"a study in 2012\" or \"the flood of August 1987\", never \"a 2012 study\" or \"the 1987 flood\". Decades: the 1960s, or \"the sixties\". From 2100 on: in words.",
    "- Times: 7:30, or 7 a.m. (never 7.30, 7am, 7:00 a.m. or 14:00). Dates: 23 May, the 23rd of May.",
    "- Phone numbers: 07700 900 123. Any other number of 4 or more digits that is a code: no comma or spaces, at the end of a sentence that says what it is (\"The number is 38165.\"). "
    "If the code is between 1000 and 2099 or ends in 00, also add \"read_as\" to that turn, for example \"read_as\": {\"1384\": \"1-3-8-4\"}.",
    "- An answer that is an amount of money is written exactly as given, with £ in front and no comma added (£1450).",
    "- Ranges with \"to\" (5 to 10 minutes), never a dash or slash between numbers. Ages: \"5-year-old\", \"under-sixteens\".",
    f"- Units and abbreviations in full (kilometres, minutes, number 5, for example, and so on). The only abbreviations allowed: {', '.join(sorted(CAPS | MIXED))}, a.m., p.m., Mr, Mrs, Ms, Dr. "
    "Anything else in words (\"carbon dioxide\", \"the American space agency\", \"Henry the Eighth\"); no capitals for emphasis.",
    "- No symbols: $, €, %, &, /, °, +, *, …. Put a space on both sides of a dash.",
    "If the checker rejects something, change only how it is written or the wording around it. Never change an answer or a real figure to get past it.",
])
