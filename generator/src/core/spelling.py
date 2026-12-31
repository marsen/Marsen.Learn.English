"""拼法和國家對不上的檢查（V23，#284）。

只收「另一國幾乎不用」的字形，逐字列出（不用字尾規則，免得誤中 size、prize、meter 這類字）。
兩國都通的不收：license（英國當動詞）、practice（名詞）、meter（儀表）、tire（動詞）、check、judgment、aging、learned。
"""
import re

# (英式, 美式)
PAIRS = [
    *[(f"{b}our{s}", f"{b}or{s}") for b in ("col", "neighb", "fav", "hon", "behavi", "lab", "harb", "flav", "hum", "rum", "vap")
      for s in ("", "s")],
    ("coloured", "colored"), ("colourful", "colorful"), ("favourite", "favorite"), ("favourites", "favorites"),
    ("neighbourhood", "neighborhood"), ("neighbourhoods", "neighborhoods"), ("neighbouring", "neighboring"),
    ("honoured", "honored"), ("behavioural", "behavioral"), ("endeavour", "endeavor"), ("savoury", "savory"),
    ("centre", "center"), ("centres", "centers"), ("centred", "centered"), ("theatre", "theater"), ("theatres", "theaters"),
    ("litre", "liter"), ("litres", "liters"), ("fibre", "fiber"), ("fibres", "fibers"),
    ("kilometre", "kilometer"), ("kilometres", "kilometers"), ("centimetre", "centimeter"), ("centimetres", "centimeters"),
    ("millimetre", "millimeter"), ("millimetres", "millimeters"),
    ("catalogue", "catalog"), ("catalogues", "catalogs"),
    ("programme", "program"), ("programmes", "programs"),
    *[(f"{b}is{s}", f"{b}iz{s}") for b in ("organ", "real", "recogn", "apolog", "special", "priorit", "summar", "emphas",
                                           "minim", "maxim", "final", "critic", "categor", "memor", "custom", "standard")
      for s in ("e", "ed", "es", "ing")],
    ("organisation", "organization"), ("organisations", "organizations"), ("organiser", "organizer"), ("organisers", "organizers"),
    ("realisation", "realization"),
    ("analyse", "analyze"), ("analysed", "analyzed"), ("analysing", "analyzing"),        # analyses 也是 analysis 的複數，不收
    ("travelled", "traveled"), ("travelling", "traveling"), ("traveller", "traveler"), ("travellers", "travelers"),
    ("cancelled", "canceled"), ("cancelling", "canceling"), ("labelled", "labeled"), ("labelling", "labeling"),
    ("modelling", "modeling"), ("fuelled", "fueled"), ("counselling", "counseling"), ("counsellor", "counselor"),
    ("enrol", "enroll"), ("enrols", "enrolls"), ("enrolment", "enrollment"), ("enrolments", "enrollments"),
    ("fulfil", "fulfill"), ("skilful", "skillful"),
    ("defence", "defense"), ("offence", "offense"), ("pretence", "pretense"),
    ("grey", "gray"), ("pyjamas", "pajamas"), ("jewellery", "jewelry"), ("aluminium", "aluminum"),
    ("mould", "mold"), ("mouldy", "moldy"), ("plough", "plow"), ("sceptical", "skeptical"),
    ("cheque", None), ("cheques", None), ("tyre", None), ("tyres", None), ("kerb", None), ("manoeuvre", "maneuver"),
    ("paediatric", "pediatric"), ("anaesthetic", "anesthetic"), ("oestrogen", "estrogen"), ("encyclopaedia", "encyclopedia"),
]
# 英美拼法不同、但兩國都看得到的字：只給 answer_fix 比對「錄音有沒有說過」（same_word）。
# 不能放進 PAIRS，不然 V23 會多擋、前導字的比對也會變。只收念法一樣的；意思會變的（story／storey）由 AI 判
SOUND_ALIKE = [
    *[(f"{gb}{s}", f"{us}{s}") for gb, us in (("licence", "license"), ("practice", "practise"), ("tyre", "tire"), ("cheque", "check"), ("yoghurt", "yogurt"),
                                             ("kerb", "curb"), ("draught", "draft"), ("metre", "meter"), ("disc", "disk"), ("judgement", "judgment"),
                                             ("doughnut", "donut"), ("instalment", "installment"), ("dialogue", "dialog"), ("jeweller", "jeweler")) for s in ("", "s")],
    ("practiced", "practised"), ("practicing", "practising"), ("storey", "story"), ("storeys", "stories"), ("draughty", "drafty"),
    ("ageing", "aging"), ("cosy", "cozy"), ("woollen", "woolen"), ("marvellous", "marvelous"),
]
# 英國寫電腦程式也用 program：同一句有這些字就不擋
COMPUTING = {"computer", "computers", "software", "app", "apps", "code", "coding", "laptop", "install", "installed", "download",
             "downloaded", "website", "online", "spreadsheet", "programmer", "programmers", "programming", "coded"}
_GB = {gb: us for gb, us in PAIRS}
_US = {us: gb for gb, us in PAIRS if us}
_ALIKE = {us: gb for gb, us in SOUND_ALIKE}
WORD = re.compile(r"[A-Za-z]+")
SENTENCE = re.compile(r"[^.!?]+[.!?]?")


def foreign_words(country):
    """在這個國家的題組裡不該出現的拼法 → 建議的寫法。"""
    return _US if country == "GB" else _GB if country == "US" else {}


def spellings(word):
    """這個字的英美兩種拼法（小寫、英式在前）；沒有另一種拼法就只有它自己。"""
    w = word.lower()
    gb = _US.get(w, w)
    us = _GB.get(gb)
    return [gb, us] if us else [gb]


def same_word(word):
    """聽起來分不出英美拼法的字，都換成同一個寫法（含 SOUND_ALIKE）。"""
    gb = spellings(word)[0]
    return _ALIKE.get(gb, gb)


def spelling_problems(texts, country):
    """texts：[(位置, 文字)]。回傳 [(位置, 寫錯的字, 建議的寫法)]，同一個位置同一個字只報一次。"""
    bad = foreign_words(country)
    out, seen = [], set()
    for where, text in texts:
        for sentence in SENTENCE.findall(str(text or "")):
            words = WORD.findall(sentence)
            lower = {w.lower() for w in words}
            for w in words:
                k = w.lower()
                if k not in bad or (where, k) in seen:
                    continue
                if country == "GB" and k in ("program", "programs") and lower & COMPUTING:
                    continue
                seen.add((where, k))
                fix = bad[k]
                out.append((where, w, _match_case(fix, w) if fix else None))
    return out


def paper_texts(paper):
    """題目卷上考生看得到的字：[(位置, 文字)]。填空的表單（rows）和單選、配對的區塊（blocks）都可以。"""
    out = [("題目卷標題", paper.get("title")), ("題目卷說明", paper.get("instruction"))]
    for r in paper.get("rows") or []:
        out.append((f"題目卷「{r.get('label')}」", " ".join([str(r.get("label") or ""), str(r.get("section") or ""),
                                                          *[str(p.get("text") or "") for p in r.get("parts") or []]])))
    for b in paper.get("blocks") or []:
        out.append(("題目卷說明", b.get("instruction")))
        for q in b.get("questions") or []:
            out.append((q["question_id"], " ".join([q.get("stem") or "", *[o["text"] for o in q.get("options") or []]])))
        out += [(f"配對選項 {o['key']}", o["text"]) for o in b.get("options") or []]
        out += [(q["question_id"], q.get("text")) for q in b.get("items") or []]
    return [(w, t) for w, t in out if t]


def _match_case(fix, original):
    return fix.capitalize() if original[:1].isupper() else fix


def describe_problems(problems, country):
    """給驗證報告和 AI 重寫用的一行一句（中文，附英文字）。"""
    from .locale import COUNTRIES
    spelling = COUNTRIES[country]["spelling"]
    return [f"{where} 的 {w}：拼法要照 {country}（{spelling} spelling）" + (f"，改成 {fix}" if fix else "，換一個說法") for where, w, fix in problems]
