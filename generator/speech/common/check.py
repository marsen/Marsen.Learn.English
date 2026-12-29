"""錄音品質檢查：每段念完用語音辨識聽一次，算漏字率，太快太慢也扣分。測試不用載入模型。
除了標準函式庫只用 cmudict（#348 同音字比發音；speech/mixed 的環境也要裝，見 speech/mixed/requirements.txt）。"""
import re
from collections import Counter
from functools import lru_cache
from itertools import islice, product

import cmudict

from spoken import ONES, TENS, YEAR_CUE, YEAR_LINK, number_words, prep, say_numbers, say_quantities, say_years

RETRY_AT = 0.15            # 分數超過就換亂數種子重念
PACE = (85, 310)           # 每分鐘字數；超出就加 PACE_PENALTY（上限 Marsen 2026-12-06 從 215 放寬到 260：短句很容易算出 220～250；#348 Marsen 2026-12-13 從 260 放寬：281 聽起來正常；#348 Marsen 2026-12-14 從 285 放寬：What can I do for you? 等短句 295～309 聽起來可以；下限 #348 從 100 放寬：開場白句中停頓算進去，最慢 88 聽起來正常）
PACE_PENALTY = 0.2
PACE_MIN_WORDS = 6         # 太短的句子語速不準，不檢查


DIGIT_WORD = {"oh": "zero", "o": "zero"}
REPEAT = {"double": 2, "triple": 3}

# 語氣詞（#348）：稿子和聽到的字都先拿掉再比（稿子 Ha!、Whisper 寫 Huh.；稿子 Ah, yes.、Whisper 寫 Oh yes.；Whisper 常常不寫出來或多寫一個 huh）。
# Marsen 列的 ah、oh、ha、huh、ugh、uh、um、hmm、er、eh，另加 mm、ooh、hm；拉長的寫法（ahh、ohh、umm、hmmm、uhh、mmm、oooh）也算。
# err 不算（是真的字）。oh 前後緊接數字（zero～nine、oh、o、double、triple）時是號碼裡的 0（oh double seven、seven oh four），不拿掉。
FILLER = re.compile(r"^(a+h+|o+h+|ha|h+u+h+|u+g+h+|u+h+|u+m+|h+m+|er|e+h+|m{2,}|o{2,}h+)$")
DIGIT_NEIGHBOR = set(ONES[:10]) | set(DIGIT_WORD) | set(REPEAT)


def is_filler(ws, i):
    """ws[i] 是語氣詞、比對時拿掉（#348）。oh 前後是數字的字（號碼的念法）不算。"""
    w = ws[i]
    if not FILLER.match(w):
        return False
    if w in DIGIT_WORD:
        return not ((i > 0 and ws[i - 1] in DIGIT_NEIGHBOR) or (i + 1 < len(ws) and ws[i + 1] in DIGIT_NEIGHBOR))
    return True

# 英美拼法（#331）：稿子用英式（licence），Whisper 常寫美式（license），比對時兩邊都換成同一個寫法，不算漏字。
# 規則只在兩邊都是真的字、意思不同時才會誤判，所以每條都限制在不會撞到別的字的範圍（見 tests/test_speech_check.py）：
# -our 前面至少 3 個字母（four、hour、your、flour 不動）；-tre／-bre／-gre 前面至少 2 個字母（acre、ogre 不動）；
# -ll- 只在 e、a 後面接 ed／ing／er／or（travelled、cancelling、dialled；filled、holly 不動）。
SPELLING_RULES = [
    (re.compile(r"^(\w{3,})our(s|ed|ing|ite|ites|able|ably|er|ers|ful|less|y|al|hood|hoods)?$"), r"\1or\2"),   # colour, favourite, neighbourhood
    (re.compile(r"^(\w{2,}[tbg])re(s?)$"), r"\1er\2"),                                                       # centre(s), metre, fibre, meagre
    (re.compile(r"^(\w{2,}[tbg])red$"), r"\1ered"),                                                           # centred
    (re.compile(r"^(\w+)ence(s|d)?$"), r"\1ense\2"),                                                         # licence, defence, offence, pretence
    (re.compile(r"^(\w{2,})([iy])s(e|es|ed|ing|ation|ations|er|ers|able)$"), r"\1\2z\3"),                    # organise(d), realisation, analyse
    (re.compile(r"^(\w{2,}[ea])ll(ed|ing|er|ers|or|ors)$"), r"\1l\2"),                                        # travelled, traveller, counsellor
]
SPELLING_WORDS = {
    "jewellery": "jewelry", "programme": "program", "programmes": "programs", "catalogue": "catalog", "catalogues": "catalogs",
    "dialogue": "dialog", "dialogues": "dialogs", "analogue": "analog", "cheque": "check", "cheques": "checks",
    "tyre": "tire", "tyres": "tires", "kerb": "curb", "grey": "gray", "aluminium": "aluminum", "plough": "plow",
    "pyjamas": "pajamas", "storey": "story", "storeys": "stories", "ageing": "aging", "judgement": "judgment",
    "judgements": "judgments", "manoeuvre": "maneuver", "manoeuvres": "maneuvers", "mould": "mold", "mouldy": "moldy",
    "moustache": "mustache", "sceptical": "skeptical", "draught": "draft", "doughnut": "donut", "doughnuts": "donuts",
    "cosy": "cozy", "practise": "practice", "practises": "practices", "practised": "practiced", "practising": "practicing",
    "enrol": "enroll", "enrols": "enrolls", "enrolment": "enrollment", "enrolments": "enrollments", "fulfil": "fulfill",
    "fulfils": "fulfills", "fulfilment": "fulfillment", "instalment": "installment", "instalments": "installments",
    "skilful": "skillful", "wilful": "willful", "distil": "distill", "instil": "instill", "paediatric": "pediatric",
    "encyclopaedia": "encyclopedia", "anaesthetic": "anesthetic", "orthopaedic": "orthopedic", "mediaeval": "medieval",
    "timbre": "timbre",                                     # 不是 timber（-re 規則的例外）
    "ok": "okay",                                           # #356：稿子 OK，Whisper 寫 Okay（O.K. 在 words 先換成 OK）
}
OK_DOTS = re.compile(r"\bO\.K\b\.?", re.IGNORECASE)          # O.K. 不換的話會拆成 o（當成 zero）、k

# #348：Whisper 常見的另一種寫法，比對前兩邊換成同一個寫法（見 tests/test_speech_check.py 的 #348 測試，含不該放過的反例）。
# 只換寫法，字一個都不能少：all right ↔ alright、per cent ↔ percent ↔ %、over-sixties ↔ over 60s、email 的 @ ↔ at、. ↔ dot。
SPLIT_WORDS = {"alright": ["all", "right"], "percent": ["per", "cent"]}     # 一個字拆成稿子的兩個字
PERCENT = re.compile(r"(?<=\d)\s*%")                                        # 10% → 10 per cent
LEADING_POINT = re.compile(r"(?<![\w.,£$])\.(?=\d)")                       # Whisper 寫的 .5 → 0.5（#414）
DECADE = re.compile(r"(?<![\d£$.,])([1-9]0)'?s\b")                           # 60s、60's → sixties（1960s 年份規則先換掉了）
EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")
DOTTED = r"[A-Za-z][\w-]*(?:\.[A-Za-z][\w-]*)+"                             # carol.whitby、example.com（要有字母，2.5 不算）
DOTTED_AT = re.compile(rf"\b{DOTTED}(?=\s+at\b)|(?<=\bat\s){DOTTED}\b", re.IGNORECASE)
DIGIT_RUN = re.compile(r"\d{4,}")
ONE_DIGIT = {w: i for i, w in enumerate(ONES)}                                # zero～nineteen
TEN_DIGIT = {w: i * 10 for i, w in enumerate(TENS) if i >= 2}                # twenty～ninety


def email_words(text):
    """email（#348）：稿子 carol.whitby@example.com，Whisper 常寫 carol.whitby at example.com 或 carol dot whitby at example dot com。
    @ 換成 at，email 和緊接 at 前後的 carol.whitby、example.com 的點換成 dot；兩邊都換，所以 at、dot 少念一樣算漏字。"""
    text = EMAIL.sub(lambda m: m[0].replace("@", " at ").replace(".", " dot "), text)
    return DOTTED_AT.sub(lambda m: m[0].replace(".", " dot "), text)


def decade_words(m):
    return number_words(int(m[1]))[:-1] + "ies"


def digit_runs(ws):
    """一串數字的字接成一個號碼（#348）：稿子 eighteen, one eight（先說 18 再一位一位確認），Whisper 寫成 1818。
    zero～nineteen 照數字，twenty～ninety 後面接 one～nine 的合起來（twenty one → 21，不會變成 201）；hundred、thousand 會斷開。
    只給 miss_rate 在聽到的字有 4 位以上數字時多比一次，數字要一位不差才對得上。"""
    out, run, i = [], "", 0
    while i < len(ws):
        w = ws[i]
        if w in ONE_DIGIT:
            run += str(ONE_DIGIT[w])
        elif w in TEN_DIGIT:
            n = TEN_DIGIT[w]
            if i + 1 < len(ws) and 1 <= ONE_DIGIT.get(ws[i + 1], 0) <= 9:
                n, i = n + ONE_DIGIT[ws[i + 1]], i + 1
            run += str(n)
        else:
            if run:
                out.append(run)
                run = ""
            out.append(w)
        i += 1
    return out + ([run] if run else [])


def us_spelling(w):
    """比對用的拼法：英式換成美式，美式和其他字不動（#331）。只給比對用，稿子和錄音都不改。"""
    if w in SPELLING_WORDS:
        return SPELLING_WORDS[w]
    for pat, rep in SPELLING_RULES:
        if pat.match(w):
            return pat.sub(rep, w)
    return w


CURLY = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"'})   # ‘’“” 換成直的；driver’s 才不會被拆成 driver、s


def unquote(ws):
    """去掉字首字尾的引號（#340）：稿子 more or less 'more light helps plants grow'，Whisper 寫 more light … grow，
    'more、grow' 以前對不上、算漏字。雙引號本來就不算字，這裡只處理單引號。
    縮寫、所有格的單引號在字中間（driver's、it's、don't），不受影響；字尾的 s' 是複數所有格（students'），
    只有前面開過引號還沒關（'the students'）時才當成引號去掉。"""
    out, opened = [], False
    for w in ws:
        if w.startswith("'"):
            opened, w = True, w.lstrip("'")
        if w.endswith("'") and (opened or not w.endswith("s'")):
            opened, w = False, w.rstrip("'")
        if w:
            out.append(w)
    return out


def words(text, loose=False, quantities_first=False):
    """比對用的字。電話的念法統一成一位一位的數字：稿子寫 oh double seven，語音辨識常寫成 07700 或 739-0482。
    loose=True 只給語音辨識那邊用（#313）：沒有提示字的 1914 to 1918 也當年份；4～7 位、開頭不是 0 的也當數量（#315）；小數一律念 point（#414）。稿子那邊一律 strict，跟 prep 的念法一致。"""
    # 年份（#313）、數量（#315）先換：不然 1914-1918 會被接成 8 位號碼，聽到的 1, 450 接成 1450 後也不能再當數量。
    # quantities_first 只給聽到的字用：Whisper 把 around 1,450 寫成 around 1450，around 是年份提示字，先換年份會變成 fourteen fifty
    text = LEADING_POINT.sub("0.", text)
    text = email_words(PERCENT.sub(" per cent", OK_DOTS.sub("OK", text)))
    for step in ((say_quantities, say_years) if quantities_first else (say_years, say_quantities)):
        text = step(text, loose)
    text = DECADE.sub(decade_words, text)
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)
    text = re.sub(r"(?<=\d), (?=\d)", "", text)            # 分組念的號碼（#310）：84, 17, 263 也連起來
    text = re.sub(r"(?<=\d)[- ](?=\d)", "", text)            # 739-0482、07700 900 418 → 連成一串，交給 prep 逐位念
    text = text.translate(CURLY)
    ws = unquote(re.findall(r"[a-z']+", say_numbers(prep(text, quantities=False), loose).lower().replace("-", " ")))
    ws = [w for i, w in enumerate(ws) if not is_filler(ws, i)]
    out, i = [], 0
    while i < len(ws):
        w = ws[i]
        if w in REPEAT and i + 1 < len(ws):
            out += [us_spelling(DIGIT_WORD.get(ws[i + 1], ws[i + 1]))] * REPEAT[w]
            i += 2
            continue
        out += [us_spelling(x) for x in SPLIT_WORDS.get(w, [DIGIT_WORD.get(w, w)])]
        i += 1
    return out


def miss_rate(want, heard):
    """稿子裡的字有多少比例沒被聽到；多念出來的字也算。
    稿子照實際念法（strict）；聽到的字照 heard_words 的幾種讀法各算一次取低的（#313、#315）：念成年份的 (1914–1918)
    Whisper 常寫成 1914 to 1918，要對得上；一位一位念的 Rooms 1205 to 1210 寫成 1-2-0-5 也要對得上；
    念成數量的 around 1,450 寫成 around 1450 也要對得上。
    聽到的字有 4 位以上數字時，兩邊再把數字接成號碼比一次（#348：eighteen, one eight 寫成 1818）。"""
    w = words(want)
    if not w:
        return 0.0
    hs = heard_words(heard, want)
    rate = min(_miss(w, h) for h in hs)
    if DIGIT_RUN.search(heard):
        rate = min(rate, *(_miss(digit_runs(w), digit_runs(h)) for h in hs))
    return rate


def heard_words(heard, want=""):
    """聽到的字的幾種讀法，比對時取對得最好的：strict、loose（#313）、loose 且數量先換（#315）；
    有年份提示字後面的千分位（around 1,500）時，再加一種去掉那個逗號的 strict（#315 review-20261201-01）。
    want 是稿子：Whisper 把念對的 3.7 metres 寫成 3.7m，照稿子有的單位展開（#414）。"""
    out = [ws for full in expand_units(heard, want) for ws in _readings(full)]
    short = words(want).count("pound") if want and "£" in want else 0
    return [_pound(ws, short) for ws in out] if short else out


UNIT_SHORT = re.compile(r"(?<=\d)(?P<gap>\s?|-)(?P<unit>km/h|kmh|kph|mph|km²|m²|km|kg|cm|mm|ml|mn|bn|tn|ft|°C|°|[mM]|g|[kK])(?![\w²/])")
UNIT_FULL = {
    "km/h": r"kilomet(?:re|er)s? (?:an|per) hour", "mph": r"miles? (?:an|per) hour", "km²": r"square kilomet(?:re|er)s?", "m²": r"square met(?:re|er)s?",
    "km": r"kilomet(?:re|er)s?", "kg": r"kilograms?|kilos?", "cm": r"centimet(?:re|er)s?", "mm": r"millimet(?:re|er)s?", "ml": r"millilit(?:re|er)s?",
    "m": r"met(?:re|er)s?|million", "mn": "million", "bn": "billion", "tn": "trillion", "k": "thousand", "g": r"grams?", "ft": r"feet|foot",
    "°C": r"degrees? Celsius|degrees?", "°": r"degrees?",
}
UNIT_FULL.update(M=UNIT_FULL["m"], K=UNIT_FULL["k"])
UNIT_FULL["kmh"] = UNIT_FULL["kph"] = UNIT_FULL["km/h"]


def expand_units(heard, want):
    """聽到的字裡「數字＋單位縮寫」換成稿子用的寫法；稿子沒有那個單位就不換。只補單位、不碰數字，漏念的 point 照樣抓得到。
    同一個縮寫在稿子有兩種意思（3.7 metres、2.5 million）時，每種各給一份。"""
    found = [(m, list(dict.fromkeys(x.lower() for x in re.findall(rf"\b(?:{UNIT_FULL[m['unit']]})\b", want, re.IGNORECASE)))) for m in UNIT_SHORT.finditer(heard)]
    found = [(m, full) for m, full in found if full]
    if not found:
        return [heard]
    out = []
    for pick in islice(product(*(full for _, full in found)), 16):
        text, last = "", 0
        for (m, _), full in zip(found, pick):
            text, last = f"{text}{heard[last:m.start()]} {full}", m.end()
        out.append(text + heard[last:])
    return out


def _pound(ws, short):
    """金額當形容詞念 pound（the £10 deposit），Whisper 會寫成 10 pounds：補到稿子有的個數。"""
    short -= ws.count("pound")
    out = []
    for w in ws:
        if w == "pounds" and short > 0:
            w, short = "pound", short - 1
        out.append(w)
    return out


def _readings(heard):
    out = [words(heard), words(heard, loose=True), words(heard, loose=True, quantities_first=True)]
    plain = _drop_year_commas(heard)
    if plain != heard:
        out.append(words(plain))
    return out


YEAR_COMMA = re.compile(r"(?<![\d£$.,])(?P<n>[12],\d{3})(?![\d,.]\d|\d|[A-Za-z])")


def _drop_year_commas(text):
    """稿子 around 1500 people 照 #313 念年份（fifteen hundred），Whisper 常寫 around 1,500 people。
    只去 1,000～2,099、前面緊接年份提示字的逗號；前一個數去過逗號、中間是 to／and／until／till 的也去
    （from 1,500 to 1,600、between 1,200 and 1,500）。It's 5,218、Rooms 1,205 to 1,210 這種不動，號碼念成數量照樣抓得到。"""
    out, last, prev_end = [], 0, None
    for m in YEAR_COMMA.finditer(text):
        n = int(m["n"].replace(",", ""))
        linked = prev_end is not None and YEAR_LINK.match(text[prev_end:m.start()])
        if 1000 <= n <= 2099 and (YEAR_CUE.search(text[:m.start()]) or linked):
            out += [text[last:m.start()], m["n"].replace(",", "")]
            last = prev_end = m.end()
        else:
            prev_end = None
    return "".join(out) + text[last:]


@lru_cache(maxsize=1)
def _lexicon():
    return cmudict.dict()       # 12 萬多個字，第一次用到才載入（約 0.2 秒）


@lru_cache(maxsize=None)
def sounds(w):
    """字的念法（CMU Pronouncing Dictionary 的音標，含重音），一個字可能有幾種念法；字典查不到回傳空集合（照舊只比拼法）。"""
    return frozenset(tuple(p) for p in _lexicon().get(w, ()))


SKELETON_SAME = (("wh", "w"), ("ph", "f"), ("ck", "k"))


@lru_cache(maxsize=None)
def skeleton(w):
    """子音骨架（#348 人名）：wh→w、ph→f、ck→k，去掉第一個字母之後的母音和 y，重複的字母只留一個。
    Corbin、Corbyn → crbn；whitby、witby → wtb。"""
    for a, b in SKELETON_SAME:
        w = w.replace(a, b)
    w = w[:1] + re.sub(r"[aeiouy]", "", w[1:])
    return re.sub(r"(.)\1+", r"\1", w)


def name_alike(x, y):
    """#348：Whisper 把念對的人名寫成另一種拼法（Corbin／Corbyn、whitby／witby）。
    只在有一邊字典查不到（人名、地名、email 的名字）時才比；兩邊都查得到的一般字照舊比音標（Holt／Ho、court／caught 不放過）。
    兩邊都要 5 個字母以上、骨架 3 個字母以上：短字的骨架太容易撞（there／ther 都是 thr）。"""
    if sounds(x) and sounds(y) or min(len(x), len(y)) < 5:
        return False
    sx = skeleton(x)
    return len(sx) >= 3 and sx == skeleton(y)


def _miss(w, h):
    """bag-of-words：稿子的字一個一個到聽到的字裡找，找不到算漏字；多念的字也算。
    #348 同音字比發音：拼法對不上的稿子的字，和沒被用掉的聽到的字有一種念法（音標含重音）完全一樣，就算對上
    （right／write、mind／mined）。先比拼法，只有對不上的才查字典，全部對上的不會變慢。
    音標不同的照舊不算（writer／right、time／times、court／caught、Holt／Ho）。
    #348 人名：有一邊字典查不到時比子音骨架（name_alike），Corbin／Corbyn、whitby／witby 算對上。"""
    pool = {}
    for x in h:
        pool[x] = pool.get(x, 0) + 1
    left = []
    for x in w:
        if pool.get(x, 0) > 0:
            pool[x] -= 1
        else:
            left.append(x)
    miss = len(left)
    if left:
        rest = [x for x, n in pool.items() for _ in range(n)]
        for x in left:
            sx = sounds(x)
            hit = next((j for j, y in enumerate(rest) if (sx and sx & sounds(y)) or name_alike(x, y)), None)
            if hit is not None:
                rest.pop(hit)
                miss -= 1
    return max(miss / len(w), max(len(h) - len(w), 0) / len(w))


BIG = ("thousand", "million", "billion", "trillion")


def big_numbers_ok(want, heard):
    """大數字（#315）：稿子念到的 thousand／million／billion 一個都不能少。一句裡只漏一個字，漏字率過不了門檻，
    但 one, four hundred and fifty（漏了 thousand）是把數量念錯。聽到的字幾種讀法有一種夠就算對。"""
    need = Counter(x for x in words(want) if x in BIG)
    if not need:
        return True
    return any(all(Counter(h)[x] >= n for x, n in need.items()) for h in heard_words(heard, want))


def _points(ws):
    """數字中間的 point 有幾個（two point five；to the point 不算）。"""
    number = set(ONES) | set(TENS[2:]) | {"hundred", *BIG}
    return sum(1 for a, w, b in zip(ws, ws[1:], ws[2:]) if w == "point" and a in number and b in ONE_DIGIT)


def decimals_ok(want, heard):
    """小數（#414）：稿子念到的 point 一個都不能少。漏了 point（two five million）只差一個字，漏字率過不了門檻。"""
    need = _points(words(want))
    return not need or any(_points(h) >= need for h in heard_words(heard, want))


def spell_ok(letters, heard):
    """拼字只看字母：聽到的字母連起來要和稿子一模一樣。"""
    return "".join(re.findall(r"[a-z]", heard.lower())) == "".join(letters).lower()


def score(kind, want, heard, seconds, pace=True):
    """kind：say（一般說話）或 spell（拼字，want 是字母清單）。回傳 (分數, 說明)；分數越低越好，0 是完美。
    pace=False：語速超出範圍只寫進說明，不扣分（Kokoro 的語速固定，Marsen 確認可以）。"""
    if kind == "spell":
        return (0.0, "") if spell_ok(want, heard) else (1.0, "字母不對")
    s, why = miss_rate(want, heard), []
    if s > 0:
        why.append(f"漏字 {s:.0%}")
    if not big_numbers_ok(want, heard):
        s = max(s, 1.0)
        why.append("大數字沒念對")
    if not decimals_ok(want, heard):
        s = max(s, 1.0)
        why.append("小數沒念對")
    n = len(words(want))
    if n >= PACE_MIN_WORDS and seconds > 0:
        wpm = n / seconds * 60
        if not PACE[0] <= wpm <= PACE[1]:
            s += PACE_PENALTY if pace else 0
            why.append(f"語速 {wpm:.0f} 字／分" + ("" if pace else "（不計）"))
    return s, "、".join(why)


PACE_WHY = re.compile(r"語速 \d+ 字／分(（不計）)?")      # score 寫的語速說明（Kokoro 是「（不計）」）
MISS_WHY = re.compile(r"漏字 \d+%")


def why_parts(why):
    return [p for p in (why or "").split("、") if p]


def recheckable(why):
    """說明裡扣分的只有語速、漏字（沒有大數字、小數、字母不對）：重新判（recheck，#329、#331）只動這種。
    這兩項只靠聽到的字、秒數和稿子就能重算；規則改過（語速上限、英美拼法、引號、#348 的寫法）之後重算的結果才可信。"""
    parts = why_parts(why)
    return bool(parts) and all(PACE_WHY.fullmatch(p) or MISS_WHY.fullmatch(p) for p in parts)


def has_miss(why):
    return any(MISS_WHY.fullmatch(p) for p in why_parts(why))


def best_take(make, hear, kind, want, seeds=3, pace=True, start=0):
    """make(seed) -> (音訊, 秒數)；hear(音訊) -> 聽到的文字。換種子重念到過門檻為止，留分數最低的一次（都沒過也是留最好的，不是最後一次）。
    start：從第幾號種子開始。逐句換（#291）第 n 次重錄從 (n-1)×seeds 開始，才不會念出和前一版一模一樣的聲音。"""
    best, tries = None, 0
    for seed in range(start, start + seeds):
        tries += 1
        audio, sec = make(seed)
        heard = hear(audio)
        s, why = score(kind, want, heard, sec, pace)
        if best is None or s < best["score"]:
            best = {"audio": audio, "heard": heard, "score": s, "why": why, "seed": seed}
        if s <= RETRY_AT:
            break
    return dict(best, tries=tries, ok=best["score"] <= RETRY_AT)
