"""送進語音引擎前的文字處理：把逐字稿的寫法改成口語念法。逐字稿本身不動。只用標準函式庫，測試不用載入 Kokoro。"""
import re
from itertools import groupby

LETTER = dict(A="ay",B="bee",C="see",D="dee",E="ee",F="eff",G="jee",H="aitch",I="eye",J="jay",K="kay",L="ell",M="em",N="en",O="oh",P="pee",Q="cue",R="ar",S="ess",T="tee",U="you",V="vee",W="double you",X="ex",Y="why",Z="zed")
DIGIT = "zero one two three four five six seven eight nine".split()
PHONE_DIGIT = ["oh", *DIGIT[1:]]
REPEAT = {2: "double", 3: "triple"}

PHONE_RE = re.compile(r"\b\d{5} \d{3} \d{3}\b")
MONEY_RE = re.compile(r"(?P<article>\b[Aa]n? )?£(?P<amount>\d+(?:,\d{3})*)(?:\.(?P<pence>\d{2}))?")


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


def prep(text):
    # 拼字：R-H-I-A -> "ar, aitch, eye, ay."
    text = re.sub(r"\b(?:[A-Z]-){2,}[A-Z]\b", lambda m: "... ".join(LETTER[c] for c in m.group(0).split("-")) + "...,", text)
    # 電話：要在逐位念之前，不然 07700 會先變成 zero seven…
    text = PHONE_RE.sub(lambda m: ", ".join(_phone_part(p) for p in m.group(0).split()), text)
    # 4 位以上純數字（房號、郵遞區號、編號）逐位念
    text = re.sub(r"(?<![\d£$.,])\d{4,}(?![\d,.]\d)", lambda m: " ".join(DIGIT[int(c)] for c in m.group(0)), text)
    # 金額：單位念在數字後面，數字交給語音引擎
    return MONEY_RE.sub(_money, text)
