"""送進語音引擎前的文字處理：把逐字稿的寫法改成口語念法。逐字稿本身不動。只用標準函式庫，測試不用載入 Kokoro。"""
import re
from itertools import groupby

DIGIT = "zero one two three four five six seven eight nine".split()
PHONE_DIGIT = ["oh", *DIGIT[1:]]
REPEAT = {2: "double", 3: "triple"}

PHONE_RE = re.compile(r"\b\d{5} \d{3} \d{3}\b")
LONG_NUMBER = r"(?<![\d£$.,])\d{4,}(?![\d,.]\d)"      # 4 位以上的獨立號碼（不含電話段、金額、小數）；validate 的 V26 也用這個
GROUPS_RE = re.compile(r"^\d{1,3}(?:-\d{1,3})+$")    # read_as 的分組寫法：84-17-263
SPELL_RE = re.compile(r"\b(?:[A-Z]-){2,}[A-Z]\b")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")          # carol.whitby@example.com；錄音檢查（check.py）比對時也認這種寫法
MAGNITUDE = r"(?:thousand|million|billion|trillion)"
BIG_MONEY_RE = re.compile(r"£(?P<amount>\d+(?:,\d{3})*(?:\.\d+)?)(?P<gap>[ -]?)(?P<size>" + MAGNITUDE + r")\b")
MONEY_RE = re.compile(r"£(?P<amount>\d+(?:,\d{3})*)(?:\.(?P<pence>\d{2}))?")

# 金額後面接這些字時，金額不是在形容後面的名詞（the £12 applies、£5 per person），單位念 pounds
AFTER_POUNDS = frozenset("""
a about above across after again ago all aside already also although altogether always an and annually any apart are as at away back because been before below
between but by can cash change cheaper could did do does down during each either else even ever every except extra for from had has have he her here hers him his
how however i if in including inside instead into is it its itself just last later least left less like maybe me might more most much must my never next no nor not now
of off on once one only onto or our out over overall per perhaps please plus quite rather really return right she should since so some still such than that the their them
then there these they this those though through throughout to today together tomorrow tonight too total towards under unless until up upwards upfront very via
was we were what when where whereas wherever whether which while who whole whose why will with within without worth would yesterday yet you your
applies buys comes counts covers gets gives goes helps includes lasts makes means pays sounds takes
awarded borrowed bought brought built came earned fell found gave given got grew grows invested kept lent lost made needed owed paid raised saved
sold spent taken took went won
""".split())
_DETERMINER = r"(?:the|(?<!\bis )(?<!\bwas )(?:this|that)|its|their|our|your|my|his|her|each|every|another)"
_MIDDLE = (r"(?:additional|annual|average|basic|current|entire|estimated|extra|final|first|flat|full|further|huge|initial|massive|maximum|minimum|modest|new|normal|"
           r"one-off|optional|original|planned|proposed|refundable|non-refundable|second|separate|single|small|special|standard|total|usual|whole)")
_ARTICLE = re.compile(r"\b[Aa]n? $")
_BEFORE_ADJECTIVE = re.compile(rf"\b{_DETERMINER} (?:{_MIDDLE} )?$|\b[Aa]n? {_MIDDLE} $", re.IGNORECASE)
_NEXT_WORD = re.compile(r" ([A-Za-z][\w'’]*)")
_PERIOD = {"hourly", "daily", "weekly", "monthly", "quarterly", "yearly", "early", "family"}


def takes_noun(word):
    """金額後面這個字是不是（看起來像）被金額形容的名詞。"""
    w = word.lower()
    return w not in AFTER_POUNDS and (w in _PERIOD or not w.endswith("ly"))


def money_as_adjective(text, start, end, joined=False):
    """text[start:end] 的金額是不是形容詞：a £10 deposit、the £2.5 million project、£2.5-million bridge（joined），單位念 pound。"""
    before, follow = text[:start], _NEXT_WORD.match(text, end)
    if _ARTICLE.search(before):
        return True
    noun = bool(follow and takes_noun(follow[1]))
    return noun and (joined or after_determiner(before))


def after_determiner(before):
    return bool(_BEFORE_ADJECTIVE.search(before))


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
    amount, pence = m["amount"], m["pence"]
    joined = re.match(r"-(?!an?\b|per\b)([a-z]+)", m.string[m.end():])
    adjective = bool(joined) or money_as_adjective(m.string, m.start(), m.end())
    tail = f" {int(pence)}" if pence and int(pence) else ""
    return f"{amount} {'pound' if adjective or amount == '1' else 'pounds'}{tail}"


def _big_money(m):
    adjective = money_as_adjective(m.string, m.start(), m.end(), joined=m["gap"] == "-")
    return f"{m['amount']} {m['size']} {'pound' if adjective else 'pounds'}"


def group_words(groups):
    """稿子寫明的分組念法（#310）：84-17-263 → eighty-four, seventeen, two six three。
    1 位念數字（0 念 oh）；2 位當一個數念，開頭是 0 就一位一位；3 位照電話段念法。"""
    def one(g):
        if len(g) == 2 and g[0] != "0":
            return number_words(int(g))
        return _phone_part(g)
    return ", ".join(one(g) for g in groups.split("-"))


def email_words(m):
    """email（#348）：carol.whitby@example.com → carol dot whitby at example dot com。"""
    return m[0].replace("@", " at ").replace(".", " dot ").replace("_", " underscore ")


def apply_read_as(text, read_as):
    """把 read_as 指定的號碼換成分組念法；只換獨立的號碼，電話段、金額碰不到。"""
    for number, groups in (read_as or {}).items():
        text = re.sub(LONG_NUMBER.replace(r"\d{4,}", re.escape(number) + r"(?!\d)"), lambda m, g=groups: group_words(g), text)
    return text


def prep(text, read_as=None, quantities=True):
    """quantities=False 只給錄音檢查用（check.words 已經先換過數量，接起來的號碼不能再當數量）。"""
    # 稿子寫明的念法（#310）要最先套：換成英文字之後，下面的規則都碰不到
    text = apply_read_as(text, read_as)
    # email（#348）：照口語念 dot、at，不交給語音引擎猜
    text = EMAIL_RE.sub(email_words, text)
    # 拼字：R-H-I-A -> "R. H. I. A."（錄音時由 make_audio 一個字母一個字母念）
    text = SPELL_RE.sub(lambda m: " ".join(letter_text(c) for c in m.group(0).split("-")), text)
    # 電話：要在逐位念之前，不然 07700 會先變成 zero seven…
    text = PHONE_RE.sub(lambda m: ", ".join(_phone_part(p) for p in m.group(0).split()), text)
    # 年份（#313）：要在逐位念之前，不然 1970s 會念成 one nine seven zeros
    text = say_years(text)
    # 數量（#315）：千分位、後面接單位名詞、前面有 about／over…；要在逐位念之前，看不出是數量的不動
    if quantities:
        text = say_quantities(text)
    # 4 位以上純數字（房號、郵遞區號、編號）逐位念
    text = re.sub(LONG_NUMBER, lambda m: " ".join(DIGIT[int(c)] for c in m.group(0)), text)
    # 帶 million 的金額要先換（#414），不然會變成 2 pounds.5 million
    text = BIG_MONEY_RE.sub(_big_money, text)
    return MONEY_RE.sub(_money, text)


ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()
ORD = {"one": "first", "two": "second", "three": "third", "five": "fifth", "eight": "eighth", "nine": "ninth", "twelve": "twelfth"}


BIG = [(10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand")]


def number_words(n):
    """英式念法：480 → four hundred and eighty、1450 → one thousand four hundred and fifty、12000 → twelve thousand。"""
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + ("-" + ONES[n % 10] if n % 10 else "")
    if n < 1000:
        return ONES[n // 100] + " hundred" + (" and " + number_words(n % 100) if n % 100 else "")
    size, name = next((size, name) for size, name in BIG if n >= size)
    rest = n % size
    return number_words(n // size) + " " + name + ((" and " if rest < 100 else " ") + number_words(rest) if rest else "")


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


def year_spans(text, loose=False):
    """看得出是年份的 4 位數（1000～2099）：[(開始, 結束, 念法)]；看不出來的不列，留給後面一位一位念。
    算年份的條件（要有證據，寧可漏判，不要把證件號碼念成年份）：
    ① 年代：個位是 0、後面接 s 或 's（1970s）
    ② 前面緊接時間的字（in、since、until、from、early、the year…）
    ③ 前面是月份或季節（May 2010、3 May 2010、May 3rd, 2010、the summer of 1969）
    ④ 範圍：1914–1918、(1914-18)（後面比前面大、差不到 100）；或前一個年份後面接 to／and／until（from 1914 to 1918）。
       只有連字號、沒有其他證據的（1990-1995）不算；逗號、or 後面的數不接（In 2005, 1847 members、in 1914 or 1205）
    loose=True 只給錄音檢查聽到的字用：沒有提示字、用 to／and 連的 1914 to 1918（差不到 100）也算年份。
    check.miss_rate 的稿子那邊不放寬（跟念法一致）；聽到的字放寬、不放寬各算一次取漏字率低的，
    Whisper 把念成年份的 (1914–1918) 寫成 1914 to 1918 才對得上。念的時候（prep）不放寬，Rooms 1205 to 1210 照舊一位一位念。"""
    out, prev_end = [], None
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
        out.append((m.start(), m.end(), said))
        prev_end = m.end()
    return out


def _replace(text, spans):
    out, last = [], 0
    for a, b, said in spans:
        out += [text[last:a], said]
        last = b
    return "".join(out) + text[last:]


def say_years(text, loose=False):
    """把看得出是年份的 4 位數換成年份念法，規則見 year_spans。"""
    return _replace(text, year_spans(text, loose))


COMMA_NUMBER = r"[1-9]\d{0,2}(?:,\d{3})+"            # 千分位：1,450、12,000
QTY_RE = re.compile(r"(?<![\d£$.,A-Za-z#])(?:(?P<comma>" + COMMA_NUMBER + r")|(?P<n>[1-9]\d{3,6}))(?![\d,.]\d|\d|[A-Za-z])")     # 後面黏字母的（1,450kg、1,001st、1,000s）不動
QTY_UNIT = re.compile(r"(?:\s+|-)(?:people|persons?|visitors?|tourists?|students?|pupils?|children|adults?|residents?|members?|"
                      r"participants?|volunteers?|respondents?|patients?|workers?|employees?|staff|users?|customers?|households?|"
                      r"families|homes?|houses?|species|animals?|birds?|trees?|plants?|insects?|bees?|cells?|samples?|specimens?|"
                      r"cases?|deaths?|jobs?|cars?|vehicles?|ships?|boats?|seats?|buildings?|islands?|languages?|years?|days?|"
                      r"times?|words?|pages?|books?|copies|items?|objects?|articles?|letters?|photos?|images?|records?|"
                      r"kilometres?|kilometers?|km|metres?|meters?|miles?|feet|foot|degrees?|tonnes?|tons?|litres?|liters?|"
                      r"kilograms?|kilos?|kg|hectares?|acres?|square|cubic|calories?)\b", re.IGNORECASE)
QTY_CUE = re.compile(r"\b(?:(?<!what )(?<!how )about|around|approximately|roughly|nearly|almost|over|more than|less than|"
                     r"fewer than|up to|at least|as many as|as much as|a total of|an estimated|estimated|population of|"
                     r"reached|reaching|totalled|totaled|totalling|totaling)\s+$", re.IGNORECASE)
QTY_LINK = re.compile(r"\s*(?:to|and|or|[-–])\s*$")
QTY_DASH = re.compile(r"\s*[-–]\s*$")


def quantity_spans(text, loose=False):
    """看得出是數量的大數字（#315）：[(開始, 結束, 念法)]。1,450 → one thousand four hundred and fifty、12000 visitors → twelve thousand visitors。
    算數量的條件（要有證據，看不出來的不動，留給後面一位一位念；寧可漏判，不要把房號、證件號碼念成數量）：
    ① 有千分位逗號（1,450、12,000）；前面是 £、$ 的是金額，不動
    ② 4～7 位、開頭不是 0，後面緊接單位或可數名詞（12000 visitors、1450 degrees、a 2000-word essay）
    ③ 4～7 位、開頭不是 0，前面緊接 about、over、nearly、more than、a total of、reached… （what about 1205、how about 1205 不算）
    ④ 範圍：後面的數已經判成數量、用 to／and／or／連字號接起來、前面比後面小（12000 to 15000 visitors）；
       兩個都是數量、中間是 - 或 – 的念 to（3000-4000 species → three thousand to four thousand species）
    年份（say_years）先換，1000～2099 有時間提示字的照年份念，這裡碰不到。
    loose=True 只給錄音檢查聽到的字用：4～7 位、開頭不是 0 的都當數量（Whisper 常把 1,450 寫成 1450）。"""
    ms = list(QTY_RE.finditer(text))
    ok = [bool(m["comma"]) or loose or bool(QTY_UNIT.match(text, m.end()) or QTY_CUE.search(text[max(0, m.start() - 30):m.start()]))
          for m in ms]
    for i in range(len(ms) - 2, -1, -1):
        a, b = ms[i], ms[i + 1]
        if not ok[i] and ok[i + 1] and QTY_LINK.match(text[a.end():b.start()]) and _int(a) < _int(b):
            ok[i] = True
    out, prev = [], None
    for m, good in zip(ms, ok):
        if not good:
            prev = None
            continue
        a, said = m.start(), number_words(_int(m))
        if prev is not None and QTY_DASH.match(text[prev.end():a]):
            a, said = prev.end(), " to " + said                     # 引擎不會把字中間的連字號念成 to
        out.append((a, m.end(), said))
        prev = m
    return out


def say_quantities(text, loose=False):
    """把看得出是數量的大數字換成英文字，規則見 quantity_spans。"""
    return _replace(text, quantity_spans(text, loose))


def _int(m):
    return int(m[0].replace(",", ""))


DECIMAL_RE = re.compile(r"(?<![\w£$€.,:])(?P<int>\d{1,3}(?:,\d{3})+|\d+)\.(?P<frac>\d+)(?![.,:]?\d)(?![A-Za-z])")
PERCENT_SIGN = re.compile(r"\s*%")
DECIMAL_UNIT = re.compile(
    r"\s*[%°]|(?:\s+|-)(?:per|percent|percentage|out of|times|fold|points?|" + MAGNITUDE + r"|"
    r"(?:kilo|centi|milli|micro|nano)?met(?:re|er)s?|km|cm|mm|microns?|miles?|yards?|feet|foot|inch(?:es)?|light[- ]years?|"
    r"(?:kilo|milli|micro)?grams?|kilos?|kg|tonnes?|tons?|pounds?|ounces?|(?:milli)?lit(?:re|er)s?|pints?|gallons?|"
    r"(?:milli)?seconds?|minutes?|hours?|days?|weeks?|months?|years?|decades?|centur(?:y|ies)|"
    r"square|cubic|hectares?|acres?|degrees?|(?:kilo)?calories?|knots?|decibels?|(?:kilo|mega)?hertz|"
    r"(?:kilo|mega|giga)?(?:watts?|watt-hours?|joules?|volts?)|(?:kilo|mega)?pascals?)\b", re.IGNORECASE)

INT_AFTER_LINK = re.compile(r"\s*(?:to|and|or|[-–])\s*\d{1,3}(?![.,:]?\d)")      # 1.5 to 2 metres 的「to 2」；2,000、2000 不認：prep 會先換成英文字，念的時候就看不到了


def decimals(text):
    """文字裡的小數（#414）：[(match, 念的時候要不要念 point)]。金額、時間 7:30、版本號 2.5.1 不算。
    要有證據才念 point，沒證據的不動（7.30 可能是時間，a 4.3 drawn from 2,000 這種舊稿照舊）：
    ① 後面有單位、量級、per cent、times（3.7 metres、2.5 million、a 2.5-metre wave）
    ② 0 開頭、有千分位、小數 3 位以上（0.5、12,000.5、1.125）
    ③ 前面有 about、over…，而且寫法不像時間（about 2.5；about 7.30 不算）
    ④ 用 to／and／or 接的後一個數已經算（from 1.4 to 3.7 metres 的 1.4；後面有單位也跟著算有）
    ⑤ 後一個數是整數、後面有單位（1.5 to 2 metres、between 0.5 and 1 per cent）；前一個像時間的不套用（7.30 to 9 days）"""
    ms = list(DECIMAL_RE.finditer(text))
    unit, say = [], []
    for m in ms:
        timey = bool(re.fullmatch(r"[1-9]|1\d|2[0-4]", m["int"]) and re.fullmatch(r"[0-5]\d", m["frac"]))
        whole = not timey and INT_AFTER_LINK.match(text, m.end())
        ends = [m.end(), *([whole.end()] if whole else [])]
        unit.append(any(DECIMAL_UNIT.match(text, e) or (not timey and QTY_UNIT.match(text, e)) for e in ends))   # At 7.30 students arrive 是時間
        cue = not timey and QTY_CUE.search(text[max(0, m.start() - 30):m.start()])
        say.append(bool(unit[-1] or m["int"] == "0" or "," in m["int"] or len(m["frac"]) > 2 or cue))
    for i in range(len(ms) - 2, -1, -1):
        if QTY_LINK.match(text[ms[i].end():ms[i + 1].start()]):
            unit[i], say[i] = unit[i] or unit[i + 1], say[i] or say[i + 1]
    return list(zip(ms, say))


def say_decimals(text, loose=False):
    """3.7 metres → three point seven metres、2.05 per cent → two point zero five per cent、4.5% → four point five per cent。
    loose=True 只給錄音檢查聽到的字用：每個小數都念 point。"""
    out, last = [], 0
    for m, say in decimals(text):
        if say or loose:
            out += [text[last:m.start()], number_words(int(m["int"].replace(",", ""))), " point ", " ".join(DIGIT[int(c)] for c in m["frac"])]
            last = m.end()
            percent = PERCENT_SIGN.match(text, last)
            if percent:
                out.append(" per cent")
                last = percent.end()
    return "".join(out) + text[last:]


def say_numbers(text, loose=False):
    """把 prep 之後還留著的阿拉伯數字改成英文字。新的語音模型看到數字常念錯，Kokoro 不需要。loose 見 say_decimals。"""
    def clock(m):
        h, mm = int(m[1]), int(m[2])
        return number_words(h) + (" o'clock" if mm == 0 else " oh " + number_words(mm) if mm < 10 else " " + number_words(mm))
    text = say_decimals(text, loose)                       # 要在千分位、整數之前，不然 3.7 會變成 three.seven（#414）
    text = re.sub(r"\b(\d{1,2}):(\d{2})\b", clock, text)
    text = re.sub(r"\b(\d+)(?:st|nd|rd|th)\b", lambda m: ordinal_words(int(m[1])), text)
    text = re.sub(r"\b" + COMMA_NUMBER + r"\b(?!\.\d)", lambda m: number_words(int(m[0].replace(",", ""))), text)     # 金額留下的 1,250 pounds（#315）
    return re.sub(r"\b\d+\b", lambda m: number_words(int(m[0])), text)


# ---------------------------------------------------------------- 錄音切片：一輪切成一片一片，每一片各自套 prep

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
