"""錄音品質檢查：每段念完用語音辨識聽一次，算漏字率，太快太慢也扣分。只用標準函式庫，測試不用載入模型。"""
import re
from collections import Counter

from spoken import YEAR_CUE, YEAR_LINK, prep, say_numbers, say_quantities, say_years

RETRY_AT = 0.15            # 分數超過就換亂數種子重念
PACE = (100, 260)          # 每分鐘字數；超出就加 PACE_PENALTY（上限 Marsen 2026-12-06 從 215 放寬：短句很容易算出 220～250）
PACE_PENALTY = 0.2
PACE_MIN_WORDS = 6         # 太短的句子語速不準，不檢查


DIGIT_WORD = {"oh": "zero", "o": "zero"}
REPEAT = {"double": 2, "triple": 3}


def words(text, loose=False, quantities_first=False):
    """比對用的字。電話的念法統一成一位一位的數字：稿子寫 oh double seven，語音辨識常寫成 07700 或 739-0482。
    loose=True 只給語音辨識那邊用（#313）：沒有提示字的 1914 to 1918 也當年份；4～7 位、開頭不是 0 的也當數量（#315）。稿子那邊一律 strict，跟 prep 的念法一致。"""
    # 年份（#313）、數量（#315）先換：不然 1914-1918 會被接成 8 位號碼，聽到的 1, 450 接成 1450 後也不能再當數量。
    # quantities_first 只給聽到的字用：Whisper 把 around 1,450 寫成 around 1450，around 是年份提示字，先換年份會變成 fourteen fifty
    for step in ((say_quantities, say_years) if quantities_first else (say_years, say_quantities)):
        text = step(text, loose)
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)
    text = re.sub(r"(?<=\d), (?=\d)", "", text)            # 分組念的號碼（#310）：84, 17, 263 也連起來
    text = re.sub(r"(?<=\d)[- ](?=\d)", "", text)            # 739-0482、07700 900 418 → 連成一串，交給 prep 逐位念
    out, ws = [], re.findall(r"[a-z']+", say_numbers(prep(text, quantities=False)).lower().replace("-", " "))
    i = 0
    while i < len(ws):
        w = ws[i]
        if w in REPEAT and i + 1 < len(ws):
            out += [DIGIT_WORD.get(ws[i + 1], ws[i + 1])] * REPEAT[w]
            i += 2
            continue
        out.append(DIGIT_WORD.get(w, w))
        i += 1
    return out


def miss_rate(want, heard):
    """稿子裡的字有多少比例沒被聽到；多念出來的字也算。
    稿子照實際念法（strict）；聽到的字照 heard_words 的幾種讀法各算一次取低的（#313、#315）：念成年份的 (1914–1918)
    Whisper 常寫成 1914 to 1918，要對得上；一位一位念的 Rooms 1205 to 1210 寫成 1-2-0-5 也要對得上；
    念成數量的 around 1,450 寫成 around 1450 也要對得上。"""
    w = words(want)
    if not w:
        return 0.0
    return min(_miss(w, h) for h in heard_words(heard))


def heard_words(heard):
    """聽到的字的幾種讀法，比對時取對得最好的：strict、loose（#313）、loose 且數量先換（#315）；
    有年份提示字後面的千分位（around 1,500）時，再加一種去掉那個逗號的 strict（#315 review-20261201-01）。"""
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


def _miss(w, h):
    pool = {}
    for x in h:
        pool[x] = pool.get(x, 0) + 1
    miss = 0
    for x in w:
        if pool.get(x, 0) > 0:
            pool[x] -= 1
        else:
            miss += 1
    return max(miss / len(w), max(len(h) - len(w), 0) / len(w))


BIG = ("thousand", "million", "billion")


def big_numbers_ok(want, heard):
    """大數字（#315）：稿子念到的 thousand／million／billion 一個都不能少。一句裡只漏一個字，漏字率過不了門檻，
    但 one, four hundred and fifty（漏了 thousand）是把數量念錯。聽到的字幾種讀法有一種夠就算對。"""
    need = Counter(x for x in words(want) if x in BIG)
    if not need:
        return True
    return any(all(Counter(h)[x] >= n for x, n in need.items()) for h in heard_words(heard))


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
    n = len(words(want))
    if n >= PACE_MIN_WORDS and seconds > 0:
        wpm = n / seconds * 60
        if not PACE[0] <= wpm <= PACE[1]:
            s += PACE_PENALTY if pace else 0
            why.append(f"語速 {wpm:.0f} 字／分" + ("" if pace else "（不計）"))
    return s, "、".join(why)


PACE_WHY = re.compile(r"語速 \d+ 字／分")      # score 寫的語速說明（扣分的那種；「（不計）」不算）


def pace_only(why):
    """說明裡只有語速一項扣分（沒有漏字、大數字、字母不對）：重新判語速（#329）只動這種。"""
    parts = [p for p in (why or "").split("、") if p]
    return bool(parts) and all(PACE_WHY.fullmatch(p) for p in parts)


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
