"""答案比對：評分（使用者填的字對不對）與驗證（答案有沒有出現在逐字稿）共用同一套規則。"""
import re
from pathlib import Path

from .jsonio import read_json
from .normalize import normalize
from .spelling import spellings

MONTHS = {
    "january": 1, "jan": 1, "february": 2, "feb": 2, "march": 3, "mar": 3, "april": 4, "apr": 4, "may": 5,
    "june": 6, "jun": 6, "july": 7, "jul": 7, "august": 8, "aug": 8, "september": 9, "sep": 9, "sept": 9,
    "october": 10, "oct": 10, "november": 11, "nov": 11, "december": 12, "dec": 12,
}
NUMBER_WORDS = {
    "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14, "fifteen": 15, "sixteen": 16,
    "seventeen": 17, "eighteen": 18, "nineteen": 19, "twenty": 20,
}
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
_MONEY = re.compile(r"^£\s*|\s*pounds?$")
_MONTH_RE = "|".join(MONTHS)
_F = re.IGNORECASE | re.ASCII
DATE_DM = re.compile(rf"\b([0-9]{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MONTH_RE})\b(?:\s+([0-9]{{4}}))?", _F)
DATE_MD = re.compile(rf"\b({_MONTH_RE})\s+([0-9]{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+([0-9]{{4}}))?", _F)
_SPELLED = re.compile(r"\b(?:[A-Za-z]-){2,}[A-Za-z]\b", re.ASCII)
_DIGIT_RUN = re.compile(r"[0-9](?:[0-9\s-]*[0-9])?")
_NUM_WORD_RE = re.compile(rf"\b([0-9]+|{'|'.join(NUMBER_WORDS)})\b", _F)
# 字母或數字（\w 去掉底線）
_NOT_WORDCHAR_BEFORE = r"(?<![^\W_])"
_NOT_WORDCHAR_AFTER = r"(?![^\W_])"


INSTRUCTION_LIMITS = {"ONE": 1, "TWO": 2, "THREE": 3}
ARTICLES = ("a", "an", "the")
NOT_NOUNS = ("once", "twice", "thrice")
# 客人常在答案前面多說的字（some cheese、my cousins），照寫意思一樣，自動補收（#415）
LEAD_WORDS = ("some", "my", "your", "our", "his", "her")
# 認得、但不補收：判斷「前面已經有這種字」時一起看
DETERMINERS = (*ARTICLES, *LEAD_WORDS, "their")
# 答案後面接這些字，答案本身就是完整的名詞（some medicine in there）；接別的字可能還沒說完（our harbour shop），不補
AFTER_ANSWER = ("in", "at", "on", "for", "to", "from", "with", "of", "over", "back", "here", "there", "who", "told", "said", "recommended", "went", "is", "are", "was", "were")
# 題目句空格後面印了這種週期，次數就看得出來，times 可以省略（#421）。週期後面要是句尾或標點，a year ago、a day trip 不是週期
_PERIOD_AFTER = re.compile(r"\s*(?:a|per|each|every)\s+(?:day|week|month|year)\s*(?:\Z|[.,;:!?()…–—]|-\s)", re.IGNORECASE)
ARTICLE_RULE = "a leading a/an/the is also right if the whole answer stays within the word limit"
TIMES_RULE = "the form already prints the period, so the count alone, in words or digits, is also right by rule even if it reads less smoothly: do not report it"


def instruction_limit(paper):
    """題目卷說明寫的字數上限（數字不算）；沒寫就是沒有上限。"""
    m = re.search(r"NO MORE THAN (ONE|TWO|THREE) WORD|\b(ONE|TWO|THREE) WORDS? ONLY", paper.get("instruction") or "", re.IGNORECASE)   # 單選、配對的題目卷沒有整份的說明
    return INSTRUCTION_LIMITS[(m.group(1) or m.group(2)).upper()] if m else float("inf")


# 雅思「AND/OR A NUMBER」的數字：阿拉伯數字，可帶貨幣符號、小數點／千分位／時間的分隔、序數字尾或百分比（17、17th、£50、7:30、1,200、20%）
_NUMBER_TOKEN = re.compile(r"[£$€]?[0-9]+(?:[.,:/][0-9]+)*(?:st|nd|rd|th|%)?", re.IGNORECASE)
NUMBER_POLICIES = ("digits_only", "number_word")


def count_words(s):
    """算字數上限用的字數（雅思慣例）：用空白分開，數字不算字（17、17th、£50 都是「數字」），
    其他都算，冠詞、介系詞、月份也算；有連字號的算 1 字。
    例：17 November、17th November、November 17th 都是 1 字＋數字；the 17th of November 是 3 字＋數字。"""
    return sum(1 for t in str(s).split() if not _NUMBER_TOKEN.fullmatch(t))


def answer_words(form, policy):
    """一個寫法佔幾個字（#309）。數字題（digits_only、number_word）整個寫成英文的數字（eighty-four、one hundred and six）算一個數字，不算字。"""
    if policy in NUMBER_POLICIES and number_word_to_digits(form) is not None:
        return 0
    return count_words(form)


def over_limit_forms(answer, limit):
    """可接受答案裡超過說明字數上限的寫法（#309）。每種題型都看（日期、數字也是：可接受答案就是學生寫得出來的寫法，
    寫了超字數的答案在考試裡不算對）；只有單選、配對（letter）不看，那是選項字母。字數照 answer_words。"""
    policy = answer.get("answer_policy")
    if policy == "letter":
        return []
    return [x for x in answer.get("accepted") or [] if answer_words(x, policy) > limit]


def drop_over_limit(key, limit):
    """把答案清單裡超字數的可接受答案剔除（#309）。只有標準答案本身在上限內才剔除：剔掉的寫法在考試裡本來就不算對，
    標準答案還在，不會少掉合格答案。標準答案本身就超過上限的題不動，列在 stuck，由呼叫的人擋下。
    回傳 (新的答案清單, dropped=[{question_id, form, words, limit}], stuck=[(題號, 寫法)])；不改動傳進來的 key。"""
    answers, dropped, stuck = [], [], []
    for a in key["answers"]:
        over = over_limit_forms(a, limit)
        if over and answer_words(a["answer"], a.get("answer_policy")) <= limit:
            a = {**a, "accepted": [x for x in a["accepted"] if x not in over]}
            dropped += [{"question_id": a["question_id"], "form": x, "words": answer_words(x, a.get("answer_policy")), "limit": limit} for x in over]
        elif over:
            stuck += [(a["question_id"], x) for x in over]
        answers.append(a)
    return {**key, "answers": answers}, dropped, stuck


def dropped_text(x):
    """剔除紀錄給人看的一行。"""
    return f"{x['question_id']} 剔除可接受答案「{x['form']}」：{x['words']} 字，超過說明的字數上限 {x['limit']} 字"


def article_variants(answer, limit):
    """多寫冠詞也算對的寫法。加上冠詞後超過字數就不算；結尾是 s 的多半是複數，不加 a／an。
    大寫開頭（星期、專有名詞）、含數字、次數副詞前面不會有冠詞，不補。"""
    words = answer.split()
    if not words or words[0].lower() in DETERMINERS or count_words(answer) + 1 > limit:
        return []
    if answer[0].isupper() or re.search(r"[0-9]", answer) or answer.lower() in NOT_NOUNS or _count_of(answer) is not None:
        return []
    out = [f"the {answer}"]
    if not answer.lower().endswith("s"):
        out.append(f"{'an' if answer[0].lower() in 'aeiou' else 'a'} {answer}")
    return out


def _count_of(s):
    """次數的數值：three times、3 times、three、3 都是 3；不是整個寫成次數就是 None。"""
    n = number_word_to_digits(re.sub(r"\s+times\Z", "", normalize(s)))
    return None if n is None else int(n)


def _printed_after(paper, qid):
    """題目卷上空格後面印的字；後面還有別的空格就用底線占位。"""
    for r in paper.get("rows") or []:
        parts = r.get("parts") or []
        for i, p in enumerate(parts, 1):
            if p.get("blank") == qid:
                return " ".join("____" if x.get("blank") else str(x.get("text") or "") for x in parts[i:])
    return ""


def times_variants(a, paper):
    """答案是「數字＋times」、空格後面印了週期（____ a month）：英文或阿拉伯數字、帶不帶 times 都算對（#421）。
    只從標準答案推；twice、once 不推。"""
    answer = normalize(a["answer"])
    n = _count_of(answer)
    if a["answer_policy"] != "exact_word" or n is None or not answer.endswith(" times") or not _PERIOD_AFTER.match(_printed_after(paper, a["question_id"])):
        return []
    if a.get("wrong_value") and _count_of(a["wrong_value"]) == n:
        return []
    tens = {v: k for k, v in TENS.items()}
    words = next((w for w, v in NUMBER_WORDS.items() if v == n), None) or (tens.get(n) or f"{tens[n // 10 * 10]}-{list(NUMBER_WORDS)[n % 10]}" if n < 100 else None)
    given = answer.removesuffix(" times")
    spelled = words or (given if re.search(r"[a-z]", given) else None)
    limit = instruction_limit(paper)
    return [x for w in (str(n), spelled) if w for x in (f"{w} times", w) if count_words(x) <= limit]


def read_fixes(d):
    """answer_fix.json 裡 AI 補上的可接受答案：{題號: [寫法]}。"""
    f = Path(d) / "answer_fix.json"
    fixes = {}
    for x in read_json(f)["added"] if f.exists() else []:                  # 人手加的可能同一題另寫一筆
        fixes[x["question_id"]] = [*fixes.get(x["question_id"], []), *x["accepted"]]
    return fixes


def takes_article(a):
    return a["type"] == "word" and a["answer_policy"] == "exact_word"


_AFTER_OK = re.compile(rf"""\s*(?:$|[.,;:!?…)"”–—])|\s+-\s|\s+(?:{'|'.join(AFTER_ANSWER)})(?![\w-])""", re.IGNORECASE)
_DENIED = re.compile(r"(?:(?<![\w'-])not|n't)\s+\Z", re.IGNORECASE)
_PRINTED_DETERMINER = re.compile(rf"(?:(?<![\w'-])(?:{'|'.join((*DETERMINERS, 'any', 'no', 'this', 'that', 'these', 'those'))})|\w's|s')\s*$", re.IGNORECASE)


def _same_word_key(s):
    """比對用：不分大小寫、連字號和英美拼法。"""
    return [spellings(w)[0] for w in _dash_to_space(s).split()]


def _spoken_lead(text, forms):
    """對話這一輪緊接在答案前面的前導字。沒說、說了兩種、說的是「不是」（not my car）、或答案後面還沒說完，都是 None。"""
    text = re.sub("[‘’ʼ]", "'", text)
    leads, complete, denied = set(), False, False
    for form in forms:
        words = r"[\s-]+".join(f"(?:{'|'.join(map(re.escape, spellings(w)))})" for w in _dash_to_space(form).split())
        for m in re.finditer(rf"(?<![\w'-])({'|'.join((*LEAD_WORDS, 'their'))})\s+{words}(?![\w'-])", text, re.IGNORECASE):
            leads.add(m.group(1).lower())
            complete = complete or bool(_AFTER_OK.match(text, m.end()))
            denied = denied or bool(_DENIED.search(text, 0, m.start()))
    lead = leads.pop() if len(leads) == 1 and complete and not denied else None
    return lead if lead in LEAD_WORDS else None


def _takes_lead(form):
    """這個寫法前面能不能加前導字：大寫開頭（專有名詞）、含數字、已經有冠詞或前導字的不能。"""
    words = form.split()
    return bool(words) and not form.strip()[0].isupper() and not re.search(r"[0-9]", form) and words[0].lower() not in DETERMINERS


def _printed_before(paper, qid):
    """題目卷上空格前面緊接著印的字；空格在最前面時是那一列的標題（整句的列不印標題）。"""
    for r in paper.get("rows") or []:
        before = "" if r.get("inline") else str(r.get("label") or "")
        for p in r.get("parts") or []:
            if p.get("blank") == qid:
                return before
            before = str(p.get("text") or "")
    return ""


def _evidence_text(script):
    """{題號: 證據那一輪說的話}。AI 回覆可能缺欄位（之後驗證會擋），缺的就不收。"""
    said = {t.get("id"): t["text"] for t in script["turns"] if isinstance(t, dict) and isinstance(t.get("id"), str) and isinstance(t.get("text"), str)}
    return {e.get("question_id"): said[e.get("turn")] for e in script.get("evidence") or []
            if isinstance(e, dict) and isinstance(e.get("question_id"), str) and isinstance(e.get("turn"), str) and e["turn"] in said}


def find_lead_forms(plan, paper, script):
    """對話真的說出「前導字＋答案」、照寫又沒超過字數的寫法（#415）：[{question_id, accepted}]，只列有的題。
    拿不準的一律不補，留給 AI 審稿。"""
    limit, said, out = instruction_limit(paper), _evidence_text(script), []
    for a in plan["answers"]:
        q = a["question_id"]
        if not takes_article(a) or q not in said or _PRINTED_DETERMINER.search(re.sub("[‘’ʼ]", "'", _printed_before(paper, q))):
            continue
        known = [a["answer"], *(a.get("accepted") or [])]
        wrong = _same_word_key(a.get("wrong_value") or "")
        wrong = wrong[1:] if wrong and wrong[0] in DETERMINERS else wrong
        forms = [x for x in known if _takes_lead(x)]
        lead = _spoken_lead(said[q], forms)
        found = [f"{lead} {x}" for x in forms if lead and _same_word_key(x) != wrong and _spoken_lead(said[q], [x])]
        have = {normalize(x) for x in known}
        found = [x for x in dict.fromkeys(found) if normalize(x) not in have and count_words(x) <= limit]
        if found:
            out.append({"question_id": q, "accepted": found})
    return out


def read_added(d):
    """plan 以外補收的寫法：AI 補的（answer_fix.json）＋對話說了前導字的（script.json 的 lead_forms）：{題號: [寫法]}。
    稿子可能手改過，lead_forms 只收對話現在還有說的。沒有 lead_forms 的舊題組就是 read_fixes。"""
    added, f = read_fixes(d), Path(d) / "script.json"
    script = read_json(f) if f.exists() else {}
    if not script.get("lead_forms"):
        return added
    said = _evidence_text(script)
    for x in script["lead_forms"]:
        q = x["question_id"]
        still = [form for form in x["accepted"] if _spoken_lead(said.get(q, ""), [form.split(" ", 1)[1]]) == form.split(" ", 1)[0]]
        if still:
            added[q] = [*added.get(q, []), *still]
    return added


def full_key(plan, paper, fixes, articles=True):
    """完整的答案清單：plan 的可接受答案，加上補收的（fixes，見 read_added），再加上一般文字答案的冠詞寫法、次數省略 times 的寫法。不改動傳進來的 plan。
    articles=False 給 AI 看：冠詞用一句規則說明就好，一條條列出來它會去挑 `a posture` 這種寫法的毛病。"""
    limit = instruction_limit(paper)
    answers = []
    for a in plan["answers"]:
        accepted = [*(a.get("accepted") or []), *fixes.get(a["question_id"], [])]
        if articles and takes_article(a):
            accepted += [v for c in [a["answer"], *accepted] for v in article_variants(c, limit)]
        accepted += times_variants(a, paper)
        known, unique = {normalize(a["answer"])}, []
        for x in accepted:
            if normalize(x) not in known:
                known.add(normalize(x))
                unique.append(x)
        answers.append({**a, "accepted": unique})
    return {**plan, "answers": answers}


def note_of(answer, evidence):
    """這題要給人看的備註。新題組：陷阱題取 evidence 的 note；舊題組：沿用 plan 的 note。"""
    new = (evidence or {}).get("note") if answer["trap"] != "none" else None
    return new or answer.get("note")


def confusable_twins(answer):
    """答案裡容易聽錯的數字對應的另一個：含 13 就是 30，含 40 就是 14。沒有就是空清單（similar_numbers 陷阱用不了）。"""
    digits = re.sub(r"\D", "", answer, flags=re.ASCII)
    twins = {}
    for x, y in zip(digits, digits[1:]):
        if x == "1" and y in "3456789":
            twins[f"{y}0"] = True
        if y == "0" and x in "3456789":
            twins[f"1{x}"] = True
    return list(twins)


def appears_in(answer, printed):
    """答案有沒有整個字出現在題目卷印出來的文字裡（洩漏）。"""
    a = normalize(answer)
    return a in printed.lower() and bool(re.search(_NOT_WORDCHAR_BEFORE + re.escape(a) + _NOT_WORDCHAR_AFTER, printed, re.IGNORECASE))


def _dash_to_space(s):
    return re.sub(r"\s+", " ", normalize(s).replace("-", " "))


def parse_date(s):
    s = str(s)
    hits = find_dates(s)
    if len(hits) != 1:
        return None
    h = hits[0]
    return h if h["end"] - h["index"] >= len(s.strip()) - 1 else None


def find_dates(text):
    out = []
    for m in DATE_DM.finditer(text):
        out.append({"index": m.start(), "end": m.end(), "day": int(m.group(1)), "month": MONTHS[m.group(2).lower()], "year": int(m.group(3)) if m.group(3) else None})
    for m in DATE_MD.finditer(text):
        out.append({"index": m.start(), "end": m.end(), "day": int(m.group(2)), "month": MONTHS[m.group(1).lower()], "year": int(m.group(3)) if m.group(3) else None})
    return sorted(out, key=lambda d: d["index"])


def _same_date(a, b):
    return a["day"] == b["day"] and a["month"] == b["month"] and (a["year"] is None or b["year"] is None or a["year"] == b["year"])


def _spelled_number(t):
    """one hundred and sixteen -> 116、thirty-seven -> 37；只處理到 999，其他回傳 None。"""
    words = [w for w in t.replace("-", " ").split(" ") if w != "and"]
    hundreds = 0
    if len(words) >= 2 and words[1] == "hundred":
        if words[0] != "a" and NUMBER_WORDS.get(words[0], 0) not in range(1, 10):
            return None
        hundreds = 1 if words[0] == "a" else NUMBER_WORDS[words[0]]
        words = words[2:]
        if not words:
            return hundreds * 100
    if len(words) == 1 and words[0] in NUMBER_WORDS:
        return hundreds * 100 + NUMBER_WORDS[words[0]]
    if len(words) == 1 and words[0] in TENS:
        return hundreds * 100 + TENS[words[0]]
    if len(words) == 2 and words[0] in TENS and NUMBER_WORDS.get(words[1], 0) in range(1, 10):
        return hundreds * 100 + TENS[words[0]] + NUMBER_WORDS[words[1]]
    return None


def number_word_to_digits(token):
    t = normalize(token)
    if re.fullmatch(r"[0-9]+", t):
        return str(int(t))
    n = _spelled_number(t)
    return None if n is None else str(n)


def find_spelled(text):
    """出現在逐字稿中的拼字（H-A-R-L-O-W），回傳 [{index, end, letters}]。"""
    return [{"index": m.start(), "end": m.end(), "letters": m.group(0).replace("-", "").lower()} for m in _SPELLED.finditer(text)]


def _slash_dates(s):
    """28/5 這種寫法的所有合理讀法（日／月、月／日）。不是這種寫法就回傳空清單。"""
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})", s)
    if not m:
        return []
    a, b = int(m.group(1)), int(m.group(2))
    return [{"day": d, "month": mo, "year": None} for d, mo in ((a, b), (b, a)) if 1 <= d <= 31 and 1 <= mo <= 12]


def _candidates(entry):
    return [entry["answer"], *(entry.get("accepted") or [])]


def matches_answer(policy, given, entry):
    """評分：使用者填的字是否等於標準答案（或可接受寫法）。"""
    g = normalize(given)
    if not g:
        return False
    if policy == "exact_word":
        return any(_dash_to_space(c) == _dash_to_space(given) for c in _candidates(entry))
    if policy == "letter":                       # 單選、配對：只比選項的字母，大小寫和前後空白不算
        return given.strip().upper() == entry["answer"].strip().upper()
    if policy == "date_equivalence":
        readings = _slash_dates(g) or [d for d in [parse_date(given)] if d]
        return any(cd and _same_date(cd, gd) for gd in readings for cd in map(parse_date, _candidates(entry)))
    if policy == "digits_only":
        amount = _MONEY.sub("", g).strip()
        gd = number_word_to_digits(amount) if re.search(r"[a-z]", amount) else re.sub(r"[\s-]", "", amount)
        return gd is not None and any(re.sub(r"[\s-]", "", c) == gd for c in _candidates(entry))
    if policy == "number_word":
        gn = number_word_to_digits(given)
        return gn is not None and any(number_word_to_digits(c) == gn for c in _candidates(entry))
    raise ValueError(f"unknown answer_policy: {policy}")


def find_in_text(policy, entry, text):
    """驗證：答案是否出現在一段逐字稿裡。回傳第一個命中的 {index, end}，沒有則 None。"""
    hits = []
    if policy == "exact_word":
        hay = text.lower().replace("-", " ")
        for c in _candidates(entry):
            needle = _dash_to_space(c)
            if not needle:
                continue
            pat = _NOT_WORDCHAR_BEFORE + re.escape(needle).replace("\\ ", r"\s+") + _NOT_WORDCHAR_AFTER
            for m in re.finditer(pat, hay, re.IGNORECASE):
                hits.append({"index": m.start(), "end": m.end()})
            letters = re.sub(r"[^a-z]", "", needle)
            words = [re.sub(r"[^a-z]", "", w) for w in needle.split(" ")]
            for sp in find_spelled(text):
                if sp["letters"] == letters or sp["letters"] in words:
                    hits.append({"index": sp["index"], "end": sp["end"]})
    elif policy == "date_equivalence":
        targets = [d for d in (parse_date(c) for c in _candidates(entry)) if d]
        for d in find_dates(text):
            if any(_same_date(t, d) for t in targets):
                hits.append({"index": d["index"], "end": d["end"]})
    elif policy == "digits_only":
        targets = [re.sub(r"[\s-]", "", c) for c in _candidates(entry)]
        for m in _DIGIT_RUN.finditer(text):
            if re.sub(r"[\s-]", "", m.group(0)) in targets:
                hits.append({"index": m.start(), "end": m.end()})
    elif policy == "number_word":
        targets = [t for t in (number_word_to_digits(c) for c in _candidates(entry)) if t is not None]
        for m in _NUM_WORD_RE.finditer(text):
            if number_word_to_digits(m.group(0)) in targets:
                hits.append({"index": m.start(), "end": m.end()})
    else:
        raise ValueError(f"unknown answer_policy: {policy}")
    if not hits:
        return None
    return sorted(hits, key=lambda h: h["index"])[0]


def bare_last_word_turns(answer, turns):
    """兩個字以上的文字答案：回傳最後一個字單獨講過的輪次。考生寫那個字也說得通，答案就不唯一。"""
    words = normalize(answer["answer"]).split()
    if answer["type"] != "word" or len(words) < 2:
        return []
    said = [answer["answer"], *answer.get("accepted", []), answer.get("wrong_value")]
    phrases = sorted({normalize(p) for p in said if p}, key=len, reverse=True)
    bare = re.compile(rf"(?<![\w-]){re.escape(words[-1])}(?![\w-])")
    found = []
    for t in turns:
        text = normalize(t["text"])
        for p in phrases:
            text = text.replace(p, " ")
        if bare.search(text):
            found.append(t["id"])
    return found
