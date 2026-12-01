"""錄音品質檢查：每段念完用語音辨識聽一次，算漏字率，太快太慢也扣分。只用標準函式庫，測試不用載入模型。"""
import re

from spoken import prep, say_numbers, say_years

RETRY_AT = 0.15            # 分數超過就換亂數種子重念
PACE = (100, 215)          # 每分鐘字數；超出就加 PACE_PENALTY
PACE_PENALTY = 0.2
PACE_MIN_WORDS = 6         # 太短的句子語速不準，不檢查


DIGIT_WORD = {"oh": "zero", "o": "zero"}
REPEAT = {"double": 2, "triple": 3}


def words(text, loose=False):
    """比對用的字。電話的念法統一成一位一位的數字：稿子寫 oh double seven，語音辨識常寫成 07700 或 739-0482。
    loose=True 只給語音辨識那邊用（#313）：沒有提示字的 1914 to 1918 也當年份。稿子那邊一律 strict，跟 prep 的念法一致。"""
    text = say_years(text, loose)                            # 年份（#313）先換：不然 1914-1918 會被接成 8 位號碼
    text = re.sub(r"(?<=\d),(?=\d{3})", "", text)
    text = re.sub(r"(?<=\d), (?=\d)", "", text)            # 分組念的號碼（#310）：84, 17, 263 也連起來
    text = re.sub(r"(?<=\d)[- ](?=\d)", "", text)            # 739-0482、07700 900 418 → 連成一串，交給 prep 逐位念
    out, ws = [], re.findall(r"[a-z']+", say_numbers(prep(text)).lower().replace("-", " "))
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
    稿子照實際念法（strict）；聽到的字 strict、loose 各算一次取低的（#313）：念成年份的 (1914–1918)
    Whisper 常寫成 1914 to 1918，要對得上；一位一位念的 Rooms 1205 to 1210 寫成 1-2-0-5 也要對得上。"""
    w = words(want)
    if not w:
        return 0.0
    return min(_miss(w, words(heard)), _miss(w, words(heard, loose=True)))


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
    n = len(words(want))
    if n >= PACE_MIN_WORDS and seconds > 0:
        wpm = n / seconds * 60
        if not PACE[0] <= wpm <= PACE[1]:
            s += PACE_PENALTY if pace else 0
            why.append(f"語速 {wpm:.0f} 字／分" + ("" if pace else "（不計）"))
    return s, "、".join(why)


def best_take(make, hear, kind, want, seeds=3, pace=True):
    """make(seed) -> (音訊, 秒數)；hear(音訊) -> 聽到的文字。換種子重念到過門檻為止，留分數最低的一次。"""
    best, tries = None, 0
    for seed in range(seeds):
        tries += 1
        audio, sec = make(seed)
        heard = hear(audio)
        s, why = score(kind, want, heard, sec, pace)
        if best is None or s < best["score"]:
            best = {"audio": audio, "heard": heard, "score": s, "why": why, "seed": seed}
        if s <= RETRY_AT:
            break
    return dict(best, tries=tries, ok=best["score"] <= RETRY_AT)
