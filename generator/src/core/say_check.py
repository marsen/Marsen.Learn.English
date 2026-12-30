"""V29 念法（#414）：確定念得對的寫法才放行，其他在寫稿時就擋下重寫。允許清單，不是黑名單：沒列到的一律擋。

三道都過才放行，每一道都看錄音時真正切出來的那一片（spoken.split_turn、spoken.sentences）：
1. 每個含數字的片段要是認得的寫法，而且知道該怎麼念
2. 短的字、緊接數字的字要在詞表（say_words.txt）裡；縮寫、全大寫只有清單內的可以
3. 照 1 算出該念的字，要和送進語音引擎的文字（spoken.prep → say_numbers）完全一樣
另外兩條通則（#417）：日期只准 the 18th of June（_dates）；數字前的 a／an 要照念法用對（_article）。
骨架有 say_rules 的題組才查。以後規則加嚴、已有題組用到時，就把 SAY_RULES 加 1、舊的照原本那一版跑，已抽好的題組結果才不會變。
"""
import re
from pathlib import Path

from .read_as import spoken

SAY_RULES = 1

CAPS = {"OK", "ID", "UK", "US", "EU", "BBC", "SIM", "GP", "HR", "CV", "GPS", "TV", "NHS", "REM", "BC", "AD", "DVD", "DNA"}
MIXED = {"PhD"}
DOTTED = {"a.m.", "p.m.", "U.K.", "U.S.", "O.K."}
TITLES = {"mr", "mrs", "ms", "dr"}
_LISTED = set(Path(__file__).with_name("say_words.txt").read_text(encoding="utf-8").split())
WORDS = {w for w in _LISTED if w.islower()}
NAMES = _LISTED - WORDS                  # 句中大寫的短字要在這裡：the Hall、York；on Sat 不在
SHORT = 4
AFTER_NUMBER = set("a add age ago aid aim air all an and any are arm art as ask at ate bad bag bat bay bed bee bid big bit bow box boy bus but buy by cab can cap car cat cow cry cup cut dam day did dig do "
                   "dog dry due dug eat egg end era eye fan far fat fed fee few fit fix fly for fox fun gap gas get god got gun guy gym had has he hen her his hit hop hot how i ice if ill in ink is it "
                   "jam jar jet job jog joy key kid kit lab law lay led leg let lie lot low mad man map may men met mix mud mug my new nor not now nut oak of off oh oil old on one or our out owe own pan "
                   "pay pen per pet pie pig pop pot put ran raw red rid rob rot row rub rug run sad sat saw say sea see set she shy sit six ski sky so sum tax tea ten the tie tip to toe too top toy "
                   "try tub two up us use van via war was way we web wet who why win won yes yet you zoo".split())
# 詞表不查的長字、和該套自己的字裡，仍然要擋的縮寫
ABBREVIATIONS = set("approx assoc assn attn blvd capt cmdr corp dept govt incl excl intl natl mgmt prof secy sched thurs tues weds wedn sept "
                    "mon tue wed thu thur fri sat sun jan feb mar apr jun jul aug sep oct nov dec "
                    "km kms cm mm kg kgs mg ml ft yd yds lb lbs oz ha hr hrs min mins sec secs yr yrs wk wks mth mths deg temp max est ext tel ref no nos vol fig ave rd sq hwy apt etc misc am pm pp vs".split())
_WORD_PREFIX = {"co", "de", "eco", "ex", "mid", "multi", "non", "pre", "re", "semi", "sub", "un"}
_MARK = "\ue000"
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
_HANGING = re.compile(r"(?P<n>[1-9]\d{0,2})-")
_LONG = re.compile(rf"(?P<n>\d{{4,}}){_TAIL}")
_YEAR_LIKE = re.compile(r"1\d{3}|20\d{2}")

_WHOSE = "the my your our his her their its whose what which a this that these those any and or correct right wrong new old same full is".split()
_ID_KIND = ("booking order customer ticket student serial flight membership member card reference licence license passport account policy invoice ID phone telephone mobile product model tracking catalogue registration "
            "part confirmation staff employee patient library contact case claim parcel delivery room locker security insurance loyalty student's insurer's").split()
_ID_NOUN = (rf"(?:(?:^|[.,:;?!] |\b(?:{'|'.join(_WHOSE + _ID_KIND)}) )numbers?\b(?! of\b)|\bcodes?\b(?! of\b)|\b(?:reference|ID|card|licen[cs]e|passport|account|policy|invoice)\b)")
_WHERE_IT_IS = ("on in under above below at of the my your our his her this that it you I we they he she need needs want wanted have to for quote give gave given printed written shown see got front back top bottom left right side name names "
                "letter form screen booking order report claim case parcel item card reference licence passport account policy invoice email label ticket receipt box here there just again actually also then so number code membership").split()
_ID_BEFORE = re.compile(rf"{_ID_NOUN}[,:]? $|{_ID_NOUN}(?: (?:{'|'.join(_WHERE_IT_IS)})(?:'ll|'re|'ve|'d)?\b){{0,6}},? is(?:,? (?:um|er|uh))?,? $", re.IGNORECASE)
_HOW_MANY = re.compile(r"\b(?:numbers? of|total|average|population|how many)\b", re.IGNORECASE)
_ID_MENTION = re.compile(rf"{_ID_NOUN}|\bmembership\b", re.IGNORECASE)
_ID_POINTER = re.compile(r"(?:\b(?:it's|it is|that's|that is|it says|was that|is that|(?:ends?|ending|ended) in|no,|sorry,)(?:,? (?:um|er|uh|only|just))?,? |^[\"'“‘(]*)$", re.IGNORECASE)
_ENDS_IN = re.compile(r"\b(?:ends?|ending|ended) in $", re.IGNORECASE)
_EXTENSION = re.compile(r"\bextension(?: number)?(?:'s| is)? $", re.IGNORECASE)
_SERVICE = {"call", "calls", "caller", "callers", "line", "number", "operator", "operators", "service", "services", "team"}

# 金額念 pound 還是 pounds（_unit）：自己列，不用 spoken 的判斷，兩邊才會真的互相核對。
# _PRICED 只收單數可數名詞（和幾個不會當動詞的複數）：the £10 後面接它，不可能讀成「某某花了那 £10」。不可數的（cost、money、research）、複數的人不收；
# 動作（building、painting）也不收：an extra £50 painting the fence 是「花 £50 去漆」
_PRICED = set("ticket tickets deposit fee fare charge fine bill coin coins note notes voucher vouchers prize grant loan budget bonus discount refund penalty pass "
              "room seat meal book shirt bottle bag dress jacket phone laptop bicycle bike car house flat gift hamper "
              "membership wing breakfast lunch package option rate price payment donation upgrade hotel library theatre gallery stadium harbour reservoir "
              "project scheme programme contract bridge museum factory railway tunnel dam road station ship plant centre campaign fund tour course workshop "
              "menu supplement surcharge subscription scholarship subsidy award bargain guidebook map lamp sofa coat jumper watch necklace vase kettle camera computer tablet television headset helmet tent guitar "
              "suite studio cottage cabin cinema restaurant café aquarium laboratory lab school hospital airport port pier marina park garden lighthouse barrier breakwater barrage lagoon wall farm "
              "platform prototype turbine generator battery cable pipeline pump reactor satellite rocket telescope probe mission expedition survey trial system network plan deal refit extension statue sculpture boat ferry yacht "
              "cake desk clock candle suitcase umbrella dish razor mattress massage steak pizza sandwich salad burger dessert drink cup mug plate bowl chair table mirror rug carpet blanket pillow towel scarf belt wallet "
              "handbag backpack rucksack skirt sweater pen notebook toy game puzzle kit basket box jar printer speaker toaster blender microwave fridge machine device gadget keyboard charger "
              "pair guide cushion badge scanner microscope hall salary allowance bursary cheque legacy key textbook festival figure footpath version model item product alternative lesson session permit licence fountain".split())
_PRICED_KIND = set("bus train taxi coach ferry parking cloakroom entry entrance admission registration booking cleaning delivery membership key day daily weekly monthly annual yearly quarterly "
                   "student adult child family gift cash government research railway restoration refundable "
                   "wind tidal wave sea flood storm visitor heritage arts sports science energy lottery council new large small double twin standard basic premium late set starter concert football swimming leather steel concrete".split())
_ACTIVITY_PRICE = set("fee charge fine deposit ticket pass bill penalty surcharge supplement permit membership course lesson session package subscription".split())      # the £10 parking fee；an extra £10 booking tickets 不算
_OWNER = r"(?:the|(?<!\bis )(?<!\bwas )(?:this|that)|its|their|our|your|my|his|her|each|every|another)"
_BETWEEN = (r"(?:additional|annual|average|basic|current|entire|estimated|extra|final|first|flat|full|further|huge|initial|massive|maximum|minimum|modest|new|normal|one-off|optional|"
            r"original|planned|proposed|refundable|non-refundable|second|separate|single|small|special|standard|total|usual|whole)")
_OWNED = re.compile(rf"\b{_OWNER} (?:{_BETWEEN} )?$|\b[Aa]n? {_BETWEEN} $", re.IGNORECASE)
_ARTICLE = re.compile(r"\b[Aa]n? $")
_NOT_A_NOUN = set("is isn't was wasn't were weren't are aren't will won't would wouldn't has hasn't had hadn't have haven't can can't could couldn't may might must should does doesn't did didn't do don't "
                  "for of to from in on at by with within without into towards toward between until below above after before under over during through against because "
                  "and or but that which who when while where whereas if as than so it i you we they he she the its their our your my his her this these those "
                  "applies goes went came fell grew took gave bought buys includes lasts means".split())
_PER = {"a", "an", "per", "each", "every"}
_LOOSE = _NOT_A_NOUN | _PER | set("last least worth left all both once twice early straight sounds seems looks covers gets makes takes gives pays comes counts helps more less altogether apart today tonight "
                                  "tomorrow yesterday now then up down out back upfront instead about not plus even just only again either there here how what why "
                                  "depending including compared overall".split())
_BEFORE_A_THING = set("the a an its their his her our your my these those this".split())
_SPENT = set("spent raised paid borrowed owed earned saved awarded invested".split())
_MAYBE_KIND = set("extra total off cash change return single cheaper later hourly daily weekly monthly quarterly yearly early family".split())
# 金額後面的「名詞」也可能是主詞或動詞（For an extra £3 dessert is included、the £500 fund the trip），所以再看兩件事：
# 追加的金額一律不當形容詞；其他的，名詞後面接的字要能證明它真的是名詞
_ADDED = re.compile(r"\b(?:another|\w+ (?:extra|additional|further|first|second|final)) $", re.IGNORECASE)
_AFTER_A_THING = set("for of to from in on at by with within without into towards toward until before after under over during through against because near beside behind above below across along around between among as than like despite since "
                     "and or but nor that which who whose when while where if so although though unless whereas once i we they he she "
                     "is isn't was wasn't has hasn't had hadn't will won't would wouldn't can can't could couldn't may might must should does doesn't did didn't "
                     "applies covers includes goes comes lasts means buys looks seems sounds feels works starts begins ends opens closes runs helps allows offers entitles contains depends remains stands "
                     "covered included lasted went came began became fell grew looked seemed turned started ended opened reopened closed failed collapsed arrived survived remained stood ran helped allowed attracted won proved "
                     "changed worked built designed sold bought finished completed launched described mentioned called broke sank led "
                     "now then today yesterday tomorrow tonight last next again alone itself too also still never always only just even already soon later here there instead not actually really finally eventually usually "
                     "simply probably clearly quickly barely nearly completely really ever almost far first mostly largely partly easily rarely often sometimes suddenly immediately "
                     "gets holds changes supports provides produces attracts spans sells surprises puts matters proves lies led sat felt surprised provided supported produced improved disappeared replaced increased reduced encouraged caused "
                     "encourages reduces increases improves".split())
_MONEY_VERBS = set("costs brings makes takes gives needs saves earns raises pays loses cost brought made took gave needed saved earned raised paid lost said thought".split())      # 那 £10 可以是這些字的受詞，名詞不用冠詞時（the £10 school raised）就分不清
_AFTER_THINGS = {"are", "aren't", "were", "weren't", "have", "haven't"}
_BASE_VERBS = set("be keep matter do have fund make give take pay bring attract need get include cover go come last apply buy mean work start begin end open help allow offer seem look sound feel change".split())
_VERB_TOO = set("fund book house park ship bridge charge tour bill fine plant upgrade refund".split())
_NEEDS_NO_ARTICLE = set("book park ship upgrade refund drink breakfast lunch dessert membership school hospital tickets coins notes vouchers".split())      # for the £10 breakfast is…、did the £20 upgrade to…
_VERB_NEXT = re.compile(r"\b(?:for|with|from|did|do|does|would|will|could|can|should|might|may|must|let|help|helped|make|made|see|saw) \w+ (?:\w+ )?$", re.IGNORECASE)
_ASKED = re.compile(r"\b(?:did|do|does|would|will|could|can|should|might|may|must) \w+ (?:\w+ )?$", re.IGNORECASE)
_SAME_THING = re.compile(rf"£[\d,.]+(?: {spoken.MAGNITUDE})?(?: [a-z]+)? (?:{'|'.join(sorted(_PRICED))})\b.* (?:or|than|and|not|to|for) the $", re.IGNORECASE)      # the £45 room or the £60
_WORD_NEXT = re.compile(r" ([A-Za-z][\w'’-]*)")
_THEN_ANOTHER = re.compile(rf"(?:,? (?:or|not|rather than|instead of|versus)| (?:and|to|than|nor|plus))(?P<owner> (?:an?|{_OWNER})(?: {_BETWEEN})?)? £", re.IGNORECASE)      # the £45 or the £60 room：第一個也可能是 room
_FURTHER_ON = re.compile(rf"(?:,(?= (?:or|but|not|nor|rather|instead|maybe|perhaps)\b))?(?! (?:that|which)\b)(?: [a-z][\w'’-]*){{1,6}}? (?:an?|{_OWNER})(?: {_BETWEEN})? £\d[\d,.]*(?:[ -]{_SIZE})? (?P<thing>[a-z][\w'’-]*)", re.IGNORECASE)      # the £45 over the £60 room
_ENDS_HERE = re.compile(r"[.,;:!?)\"'”’…—]|$| [–—(]")
UNSURE_AMOUNT = ('move the thing to the front ("the cake at £28", "the room at £45 or the one at £60", "an extra fee of £10", "at £4.99, it looks cheap"); "the" + the amount + a noun is only sure for common nouns (the £45 room, the £2.5 million project); '
                 'if the money is spent on doing something, put a comma or "on" after the amount ("an extra £50 on painting the fence"), and otherwise put "that was" after the amount ("the £90 million that was set aside")')
_CLOCK_LIKE = re.compile(r"(?:[1-9]|1\d|2[0-4])\.[0-5]\d")
_CLOCK_UNIT = re.compile(r"[ -](?:hours?|minutes?|seconds?|days?|weeks?|months?|years?|times|out of|points?|pounds?|per (?!cent\b))")
_WEAK_CUE = re.compile(r"\b(from|by|between|around) $", re.IGNORECASE)          # 後面也可能是數量：rose from 1250 to 1870
_ABOUT_QUANTITY = re.compile(r"\b(?:r[io]s(?:e|es|en|ing)|rose|f[ae]ll(?:s|en|ing)?|(?:in|de)creas(?:e|es|ed|ing)|drop(?:s|ped|ping)?|gr[eo]w(?:s|n|ing|th)?|climb(?:s|ed|ing)?|shr[aiu]nk(?:s|ing|age)?|cut(?:s|ting)?|"
                             r"(?:double|reduce|decline|range|cost|price|sale|figure|number|count|vary|varie|change)(?:s|d)?|(?:doubl|reduc|declin|rang|cost|vary|chang|count)ing|reductions?|jump(?:s|ed|ing)?|went|"
                             r"(?:soar|expand|recover|plung|slip|halv|surg|mov|rais|dipp?|swell|swoll|tripl)(?:e|es|ed|en|s|ing)?|expansion|recovery|hold(?:s|ing)?|sells?|sold|selling|"
                             r"enrolments?|attendances?|membership|capacity|turnout|audiences?|visitors|(?:is|are|was|were|be|been) (?:up|down)|"
                             r"there (?:is|are|was|were|had been|have been|has been|will be))\b", re.IGNORECASE)
_SURE_YEAR = re.compile(r"\b(?:year|early|mid|late|circa) $|\bmid-$", re.IGNORECASE)
_HEDGED = r"(?: (?:up|or so|right|all the way|perhaps|maybe)){0,3}"
_SMALL_FIRST = re.compile(rf"£(?P<a>\d{{1,3}})(?:\.\d+)?(?:{_HEDGED},? to(?: [a-z]+){{0,3}}|(?<=\d) (?:and|or)(?: (?:up to|around|about|nearly|almost|over|roughly|perhaps|maybe|some|even|as much as|"
                          rf"approximately|possibly|just under|just over))?) £\d[\d,.]*[ -]{_SIZE}\b"
                          rf"|£\d{{1,3}}(?:\.\d+)?{_HEDGED} to(?: [a-z]+){{0,3}} \d[\d,.]*[ -]{_SIZE}\b"
                          rf"|\bbetween(?: [a-z]+){{0,3}} £\d{{1,3}}(?:\.\d+)? and(?: [a-z]+){{0,3}} £?\d[\d,.]*[ -]{_SIZE}\b", re.IGNORECASE)
_BIG_CASE = re.compile(rf"£\d[\d,.]*[ -]?(?!{_SIZE}\b)(?i:{_SIZE})\b")
_SIZE_AFTER = re.compile(rf" (?P<size>{_SIZE})(?![\w-])")
_REGNAL = re.compile(r"\b(?:Elizabeth|Charles|James|William|George|Henry|Edward|Richard|Mary|Louis|War|Mark|Part|Phase|Type|Chapter|Volume|Act|Stage|Class) (?:I(?!['’\w])|V\b|X\b)")

_MONTH = r"(?:January|February|March|April|May|June|July|August|September|October|November|December)\b"
_DAY = r"(?:3[01]|[12]\d|0?[1-9])"
_NTH = rf"{_DAY}(?:st|nd|rd|th)"
_DAY_LINK = r"(?:(?<=[a-z]),(?: and| or)?| to| and| or| until| till) "          # 逗號只接在 18th 後面：room 5, the 20th of June 的 5 不是日期
_DAY_THEN_MONTH = re.compile(rf"(?<![\w£$€])(?<!\d[.,:/])(?:[Tt]he )?(?:{_NTH}|{_DAY})(?:{_DAY_LINK}(?:the )?(?:{_NTH}|{_DAY}))*(?: of)? {_MONTH}")
_MONTH_THEN_DAY = re.compile(rf"\b{_MONTH}(?: the)? (?:{_NTH}|{_DAY})(?!\w|[.,:/]\d|-[a-z])")
_SAID_DATE = re.compile(rf"[Tt]he {_NTH}(?:{_DAY_LINK}(?:the )?{_NTH})* of {_MONTH}")
DATE_FIX = ('say a date as "the 18th of June" (a range: "from the 18th to the 20th of June"; not "the 18 June flight" but "the flight on the 18th of June"), even when the answer is written as 18 June, and leave the answer itself as it is; '
            'if it is not a date, put a comma between the month and the number ("in June, 18 people came") or reword it')

ADD_UNIT = "put a unit in full straight after a decimal (3.7 metres, 4.5 per cent), or write it in words (six point five); write a time as 7:30"
READ_AS_FIX = 'say what it is just before it, at the end of a sentence ("The number is 38165.")'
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
    (r"\d:\d", "時間或比例", "write a time as 7:30 or 7 a.m., and a ratio in words (three to one)"),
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

    def __init__(self, text, before="", known=frozenset()):
        self.text, self.before, self.known, self.said, self.out, self.after_year = text, before, known, [], [], set()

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


def _surely_a_year(before, piece, after):
    """from／by／between／around 後面的數，有別的證據才算年份。"""
    cue = _WEAK_CUE.search(before)
    if not cue:
        return True
    head, cue = before[:cue.start()], cue[1].lower()
    if re.search(r"\b(?:years?|dat(?:e|es|ed|ing)) $", head):
        return True
    if _ABOUT_QUANTITY.search(head) or _HOW_MANY.search(head):
        return False
    starts = not head.strip("\"'“‘( ")
    if cue in ("by", "from") and (starts or re.search(r"[,;] (?:and |but )?$", head)) or re.search(r"\bin $", head):
        return True
    to = re.match(r" to (\d{4})\b", after)
    to = to or cue == "between" and re.match(r" and (\d{4})\b", after)
    if cue in ("from", "between") and to and 0 < int(to[1]) - int(piece[:4]) <= 100:
        return True
    return starts and bool(re.match(r"(?: and \d{4})?,", after))


def _dates(s):
    found = [m for m in _DAY_THEN_MONTH.finditer(s.text) if not _SAID_DATE.fullmatch(m[0])] + list(_MONTH_THEN_DAY.finditer(s.text))
    for m in sorted(found, key=lambda m: m.start()):
        s.bad(m[0], "日期", DATE_FIX)


def _article_before(before):
    m = re.search(r"(?<![\w'’-])([Aa])n? $", before)
    return m if m and (m[1] == "a" or _STARTS.search(before[:m.start()])) else None


def _article(s, a, piece, said):
    """數字前的 a／an 要配念法：an £8、an 11-day、an 1800s；£1,100 念 one thousand，是 a。"""
    m = _article_before(s.text[:a])
    if not m or piece[0] not in "£0123456789" or not said.strip() or _YEAR_LIKE.fullmatch(piece):      # 1870 由 _long 報
        return
    right = m[1] + ("n" if said.startswith(("eight", "eleven")) else "")
    if m[0].strip() != right:
        s.bad(f"{m[0]}{piece}", "a／an 用錯", f'write "{right} {piece}"')


def _years(s):
    spans = spoken.year_spans(s.text)
    converted = {a for a, _, _ in spans}
    for a, b, said in spans:
        piece, after = s.text[a:b], s.text[b:]
        _article(s, a, piece, said)
        joined_to = re.match(r"(?: (?:to|and|or|until|till) |-|–)(\d[\d,.]*)", after)
        word = _next_word(s.text, b)
        if piece.endswith("s") and (piece == "1000s" or after.startswith(" of ") and not re.search(r"\b(?:the|early|mid|late)[ -]$", s.text[:a])):
            s.bad(piece, "看不出是年代還是數量", 'write a quantity in words ("thousands of people"), and a decade as the 1960s')
        elif joined_to and re.search(r"\b(?:from|between) $", s.text[:a], re.IGNORECASE) and re.match(r" (?:to|and) \d{4} (?:each|every|per|a) (?:day|week|month|year|night)\b", after):
            s.bad(piece + joined_to[0], "看不出是年份還是數量", f"write a quantity with a comma ({int(piece[:4]):,} {joined_to[0].split()[0]} {int(joined_to[1][:4]):,} each day)")
        elif _ENDS_IN.search(s.text[:a]) and not piece.endswith("s"):
            s.bad(piece, "看不出是年份還是編號", f'if it is a code, add "read_as": {{"{piece}": "{"-".join(piece)}"}} to this turn; if it is a year, use another verb (it finished in {piece})')
        elif re.match(r" of (?:them|these|those|the|us|you)\b", after):
            s.bad(f"{piece} of", "看不出是年份還是數量", f"write a quantity with a comma ({int(piece[:4]):,} of them)")
        elif re.search(r"[-–]\d", piece) and " to " not in said:
            s.bad(piece, "年份範圍", 'write a range of years with "to" (from 1995 to 1998)')
        elif joined_to and b + joined_to.start(1) not in converted and len(joined_to[1]) >= 4:
            s.bad(piece + joined_to[0], "看不出是年份還是數量", "write quantities with a comma (1,450 to 2,000 metres)")
        elif not piece.endswith("s") and not _surely_a_year(s.text[:a], piece, after):
            last = joined_to and joined_to[1][:4]
            comma = f"{int(piece[:4]):,} {joined_to[0].split()[0]} {int(last):,}" if last else f"{int(piece[:4]):,}"
            years = f"the year {piece[:4]} {joined_to[0].split()[0]} the year {last}" if last else f"the year {piece[:4]}"
            s.bad(piece + (joined_to[0] if joined_to else ""), "看不出是年份還是數量", f"if it is a quantity, write it with a comma ({comma}); if it is a year, say so ({years})")
        elif s.text[:a][-1:].isalnum() or re.match(r"\w|-[^a-z]|[’']", after):
            s.bad(piece, "年份黏著別的字", "leave a space on both sides of a year")
        elif not piece.endswith("s") and (spoken.QTY_UNIT.match(after) or spoken.DECIMAL_UNIT.match(after)):
            s.bad(f"{piece} {word}", "看不出是年份還是數量", "write a quantity with a comma (1,450 homes, 1,450 per cent)")
        elif piece.endswith("s") or _SURE_YEAR.search(s.text[:a]) or spoken.YEAR_DATE.search(s.text[:a]):
            pass
        elif word[:1].isupper() and not _after_number_ok(word):
            s.after_year.add(word)
            s.bad(f"{piece} {word}", "年份後面少逗號", f"put a comma straight after the year ({piece}, {word})")
        elif after.startswith("-") or (word.islower() and spoken.takes_noun(word)):
            s.bad(f"{piece} {word}", "看不出是年份還是數量", "write a quantity with a comma (1,450 homes), or put a comma straight after a year (in 1995, homes were ...)")
    s.replace(spans)


def _really_a_thing(before, noun, after):
    """£N 後面的 noun 確定是被形容的東西，不是主詞或動詞；after 是 noun 後面的文字。"""
    if _ADDED.search(before) or noun in _NEEDS_NO_ARTICLE and _VERB_NEXT.search(before) or noun in _VERB_TOO and _ASKED.search(before):
        return False
    m = _WORD_NEXT.match(after)
    if not m:
        return bool(_ENDS_HERE.match(after))
    word = "I" if m[1] == "I" else m[1].replace("’", "'")
    return (word.lower() if word == "I" else word) in _AFTER_A_THING or noun.endswith("s") and word in _AFTER_THINGS \
        or word in _MONEY_VERBS and noun not in _NEEDS_NO_ARTICLE or word == "you" and noun not in _VERB_TOO or word in _BASE_VERBS and bool(_ASKED.search(before))


def _unit(before, after, joined=False):
    """金額念 pound、pounds，還是看不出來（None）。只認表列的寫法；joined 是 £2.5-million bridge。"""
    words = []
    article, owned = _ARTICLE.search(before), _OWNED.search(before)
    another = _THEN_ANOTHER.match(after)
    if owned and another and (another["owner"] or not re.match(r"an? ", owned[0], re.IGNORECASE)):
        return None
    rest = [after]
    while len(words) < 3 and (m := _WORD_NEXT.match(rest[-1])):
        words.append(m[1] if m[1][0].isupper() and m[1] != "I" else m[1].replace("’", "'").lower())
        rest.append(rest[-1][m.end():])
    word, second, third = [*words, "", "", ""][:3]
    if article:
        return "pound" if word and word.lower() not in _LOOSE else None
    if owned and word not in _PRICED | _PRICED_KIND and not _ADDED.search(before) and (later := _FURTHER_ON.match(after)) and later["thing"].lower() not in _LOOSE:
        return None
    if _SAME_THING.search(before) and word not in _PRICED | _PRICED_KIND:
        return None
    if owned or joined:
        noun, then = (word, rest[1]) if word in _PRICED else (second, rest[2]) if word in _PRICED_KIND and second else ("", "")
        listed = _ACTIVITY_PRICE if word in _PRICED_KIND and word.endswith("ing") else _PRICED
        if noun in listed and (joined or _really_a_thing(before, noun, then)):
            return "pound"
        if joined:
            return None
    if not word:
        return "pounds" if _ENDS_HERE.match(after) else None
    if word in _NOT_A_NOUN:
        return "pounds"
    if word in _SPENT:
        return "pounds" if not second or second in _LOOSE else None
    if word in _PER and owned:
        return "pounds" if not third or second in _NOT_A_NOUN or third in _LOOSE else None
    if owned:
        return None
    if word in _MAYBE_KIND or word.endswith("ly"):
        return "pounds" if not second or second in _LOOSE | _SPENT else None
    if word.endswith("ing") and second in _BEFORE_A_THING:
        return "pounds"
    things = _PRICED | _PRICED_KIND
    if word in _LOOSE and (word in _PER or second not in things) and (second in _LOOSE or third not in things):
        return "pounds"
    return None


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
    word = _next_word(s.text, b)
    if re.fullmatch(_SIZE, word, re.IGNORECASE):            # £10 Million 由 _BIG_CASE 報
        unit = "pounds"
    elif m["n"] == "1" and not big and not tail:
        unit = "pound"
    else:
        unit = None if tail else _unit(s.text[:a], s.text[b:], joined=m["size"] is not None)
    if unit is None:
        s.bad(s.text[a:b] + (f" {word}" if word else ""), "看不出金額是不是在形容後面的字", UNSURE_AMOUNT)
        unit = "pounds"
    if big:
        said = f"{_decimal_words(m['n'], (m['frac'] or '.')[1:])} {size} {unit}"
    else:
        pence = int(m["frac"][1:]) if m["frac"] else 0
        said = f"{spoken.number_words(_value(m['n']))} {unit}" + (f" {spoken.number_words(pence)}" if pence else "")
    return b, said + tail


def _decimal_words(n, frac):
    return spoken.number_words(_value(n)) + (f" point {_reading_digits(frac)}" if frac else "")


def _counts_something(text, b):
    word = _next_word(text, b)
    return bool(word) and word.lower() not in _SERVICE and (word[0].isupper() or spoken.takes_noun(word))


def _whole(s, a, b, core, m):
    before, n = s.text[:a], _value(m["n"])
    if re.search(r"\b[Nn]o\. $", before):
        s.bad(f"No. {core}", "編號縮寫", 'write "number" (number 5)')
    elif (_EXTENSION.search(before) or core in ("101", "111", "112", "999")) and not _counts_something(s.text, b):
        s.bad(core, "電話號碼", f"write a short phone number in words, digit by digit ({_reading_digits(core)})")
    to = f" to {spoken.number_words(_value(m['n2']))}" if m["to"] else ""
    return (m["head"] or "") + spoken.number_words(n) + to + m["tail"]


def _long(s, a, b, core, m, quantities):
    """沒有逗號的 4 位以上數字，不是年份的：看得出是數量，或是句子最後的編號，才知道怎麼念。"""
    n, after = m["n"], s.text[b:]
    article = _article_before(s.text[:a])
    if article and _YEAR_LIKE.fullmatch(core):
        s.bad(article[0] + core, "看不出是年份還是數量", f'if it is a quantity, write it with a comma ({article[1]} {int(n):,}); if it is a year, put it after the noun ("a building from the year {n}", "built in {n}")')
        return _reading_digits(n)
    if _EXTENSION.search(s.text[:a]):
        s.bad(core, "電話號碼", f"write an extension in words, digit by digit ({_reading_digits(n)})")
        return _reading_digits(n)
    if n[0] == "0" and _ID_BEFORE.search(s.text[:a]) is None and _ID_POINTER.search(s.text[:a]) is None or re.search(r"\d $", s.text[:a]) or re.match(r" \d", after):
        s.bad(core, "電話號碼", f'write a phone number as 07700 900 123, or write the digits in words ({_reading_digits(n)})')
        return _reading_digits(n)
    year_like = len(n) == 4 and 1000 <= int(n) <= 2099
    if a in quantities:
        if year_like and not spoken.QTY_UNIT.match(after) and not m["tail"]:
            s.bad(core, "看不出是年份還是數量", f"write a quantity with a comma ({int(n):,}), or a year as \"in {n}\"")
        return quantities[a] + m["tail"]
    ends = not after or re.match(r"[.,!?;:)\"'”’]", after)
    before = s.text[:a]
    is_code = _ID_BEFORE.search(before) and not _HOW_MANY.search(before) or _ID_POINTER.search(before) and _ID_MENTION.search(s.before + before)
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
            elif h <= 23 and (h or mm):
                clock = f"{(h - 1) % 12 + 1}{'' if mm == 0 else ':' + m['m']} {'a' if h < 12 else 'p'}.m."
                s.bad(core, "時間", f"write {clock}")
                said = " "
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
        _article(s, a, text[a:b], said)
        spans.append((a, b, said))
        next_number = re.match(r" (£?\d\S*)", text[b:])
        if next_number and not _TIME.fullmatch(core):
            s.bad(f"{core} {next_number[1]}", "兩個數字連在一起", "put a word or a comma between two numbers; write a code without spaces (528416073)")
        for part in re.findall(r"-([a-z]+)", core):
            if not _after_number_ok(part):
                s.bad(core, "單位縮寫", f'write "{part}" in full, or use another word (a 5-kilometre walk)')
    s.replace(spans)


def _stem(word):
    """don't、she's、York's 拿掉後面，只查前面的字。"""
    word = re.sub(r"(?<=[a-zé])n't$", "", word) if word.lower() not in ("can't", "won't", "shan't", "ain't") else "not"
    return re.sub(r"(?<=.)'(?:s|d|ll|ve|re|m)?$", "", word)


def _after_number_ok(word, followed_by_name=False):
    word = _stem(word)
    if word == "I" or word in CAPS | MIXED or word.rstrip("s") in CAPS or word in NAMES:
        return True
    if word[:1].isupper() and len(word) > SHORT:
        return followed_by_name or word.lower() in WORDS and word.lower() not in ABBREVIATIONS
    return word in AFTER_NUMBER if len(word) < SHORT else word in WORDS


def _part_ok(s, part, starts, before="", prefix=False):
    """連字號隔開的一段字：短的要在詞表、人名地名或這一套自己的字裡；長的只擋縮寫清單。"""
    if not re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿ']+", part):
        return False
    word = re.sub(r"(?<=.)'?s$", "", part) if re.match(r"[A-Z]+'?s$", part) else part
    if len(_stem(word)) == 1:
        return word[0].isupper() or word == "a"
    if word.isupper():
        return word in CAPS
    if word in MIXED or word in ("Mr", "Mrs", "Ms", "Dr") or word.lower() in ("o'clock", "ma'am"):
        return True
    if not re.fullmatch(r"[A-Za-zÀ-ÖØ-öø-ÿ]?[a-zß-öø-ÿ']+|(?:Mc|Mac|O'|D')[A-Z][a-z]+(?:'s)?|(?:[A-Z][a-z]{2,}){2,}(?:'s)?", word):
        return False
    word = _stem(word)
    if starts and word == "Ha":
        return True
    if word.lower() in ABBREVIATIONS and word.lower() not in ("no", "sat", "sun", "am"):
        return False
    if len(word) > SHORT or prefix and word.lower() in _WORD_PREFIX or word in s.known:
        return True
    if word in ("Sun", "Sat"):
        return word == "Sun" and bool(re.search(r"\b(?:the|our) $", before, re.IGNORECASE))
    return word in NAMES or word.lower() in WORDS and (starts or word.islower())


_STARTS = re.compile(r"(?:^|[.!?:…] |[\"“‘(\[]|(?:^|\s)'|[–—] )[\"'“‘(\[]*$")


def _check_words(s):
    text = s.text.replace("’", "'").replace("‘", "'")
    for m in re.finditer(r"[^\s—]+", text):
        lead = m[0][:len(m[0]) - len(m[0].lstrip(_LEAD))]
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
        before, after = text[:m.start()], text[m.end():]
        if ends_with_dot and re.match(r" [a-z]", after) and word.lower() not in TITLES and word != "St" and not re.fullmatch(r"[A-Z]", word) and "..." not in token:
            s.bad(token.replace(_MARK, "…"), "縮寫", "write the word in full, without a full stop in the middle of the sentence")
            continue
        if word == "St" and re.match(r" [A-Z]", after) and not re.search(r"\S [A-Z][\w']* $", before):
            continue
        after_number = not lead and word[0] != _MARK and re.search(_MARK + r"(?:[a-z-]*) $", before) and not before.endswith("- ") and word != "o'clock"
        inches = word == "in" and re.match(r"[.,;)]|$", text[m.end() - (len(m[0]) - len(token)):])
        if after_number and word in s.after_year:
            continue
        if after_number and (inches or not _after_number_ok(word.split("-")[0], re.match(r" [A-Z]", after))):
            s.bad(word, "單位縮寫", f'"{word}" straight after a number may be an abbreviation: write it in full (metres, kilometres, minutes, 8 a.m.) or use another word')
            continue
        parts = word.split("-")
        for i, part in enumerate(parts):
            if part == "e" and i == 0 and "-" in word or part in ("", _MARK) or part == _MARK + "'s":
                continue
            starts = i > 0 or bool(lead) or bool(_STARTS.search(before))
            if not _part_ok(s, part, starts, before, prefix=i < len(parts) - 1):
                shown = word.replace(_MARK, "…")
                s.bad(shown, "縮寫或不是一般的字",
                      "it may be an abbreviation or a name the voice does not know: write it in full as ordinary words (kilometres, Monday, doctor, \"for example\", Henry the Eighth) or use another word; "
                      f"the only abbreviations allowed are {', '.join(sorted(CAPS | MIXED))}, a.m., p.m., Mr, Mrs, Ms and Dr")
                break
    m = _REGNAL.search(text)
    if m:
        s.bad(m[0], "羅馬數字", "write the number as a word (Henry the Fifth, the First World War, part one); if it is the word I, put \"that\" or a comma before it (I told Mark that I agreed)")


_PLAIN = re.compile(r"[A-Za-zÀ-ÖØ-öø-ÿ.,!?;:'\"“”‘’() -]")


def _slice_problems(text, read_as, before="", known=frozenset()):
    s = _Slice(text, before, known)
    for m in _BIG_CASE.finditer(text):
        s.bad(m[0], "量級大寫", "write the size in small letters (£10 million)")
    for m in _SMALL_FIRST.finditer(text):
        s.bad(m[0], "只有後一個金額有量級", "give both amounts their size (£10 million to £20 million)")
    for m in re.finditer(r"\d\S* +[-–—] +£?\d[\d,.]*|\d—£?\d[\d,.]*", text):
        s.bad(m[0], "用橫線連起來的數字", 'write a range with "to" (5 to 10 minutes)')
    if re.search(r"[^\S ]|  ", text):
        s.bad("空白", "不是一個普通的空格", "use exactly one ordinary space between words, no line breaks")
    _dates(s)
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
        same_but_unit = [re.sub(r"\bpounds\b", "pound", " ".join(_words(x))) for x in (s.expected(), said)]
        s.bad(text, "錄音文字和該念的不一樣", UNSURE_AMOUNT if same_but_unit[0] == same_but_unit[1] else
              f'it would be read out as "{said}"; write the numbers a simpler way or in words')
    return s.out


def say_problems(text, read_as=None, before="", known=frozenset()):
    """一輪講稿裡不確定念得對的寫法：[(訊息, 給 AI 的英文說明)]。before：前幾輪的話；known：這一套自己的字。"""
    out = []
    for m in re.finditer(r"\bno\. \d+", text):
        out.append((f"「{m[0]}」（編號縮寫）錄音不確定念得對", f'"{m[0]}": write "number" (number 5).'))
    for kind, piece in spoken.split_turn(text):
        for part in spoken.sentences(piece) if kind == "say" else ():
            out += _slice_problems(part, read_as, f"{before} ", known)
            before += f" {part}"
    return list(dict.fromkeys(out))


_NOT_SAID = {"accepted", "answer_policy", "artifact", "cast", "field_id", "locale", "question_id", "recipe", "set_id", "topic", "trap", "type", "variant"}


def set_words(plan):
    """這一套的答案、筆記、題目、情境裡的字；縮寫和緊接數字的不算。"""
    def texts(value):
        if isinstance(value, dict):
            return [x for k, v in value.items() if k not in _NOT_SAID for x in texts(v)]
        return [x for v in value for x in texts(v)] if isinstance(value, list) else [value] if isinstance(value, str) else []
    found = {w for x in texts(plan) for w in re.findall(r"(?<![\w.])(?<!\d )[A-Za-zÀ-ÖØ-öø-ÿ]{2,}(?![\w.]*[@.]\w)", x)}
    return frozenset(w for w in found if w.lower() not in ABBREVIATIONS)


def script_say_problems(script, plan=None):
    """V29：整份講稿，每個問題加上輪次。"""
    known, turns = set_words(plan or {}), script["turns"]
    return [(f"{t['id']} {message}", f"{t['id']}: {fix}") for i, t in enumerate(turns)
            for message, fix in say_problems(t["text"], t["read_as"] if isinstance(t.get("read_as"), dict) else None,
                                             " ".join(x["text"] for x in turns[max(0, i - 4):i]), known)]


SAY_NOTE = "\n".join([
    "## How to write numbers and abbreviations (a program checks every turn)",
    "The transcript is turned into speech by a machine, so write only forms it is sure to read correctly:",
    "- Quantities of 1,000 or more: with commas (1,450 homes; 48,500). Up to 999: plain digits. Very large ones: 2.5 million.",
    "- Decimals: with a unit in full straight after (3.7 metres, 4.5 per cent); any other decimal in words (a score of eight point one). A length of time with a fraction in words (an hour and a quarter).",
    "- Money: £3, £2.50, £3,000, £2.5 million (small letters, one space). Both ends of a range get their size: £10 million to £20 million. Less than a pound: fifty pence. "
    "A price straight before a thing: \"a\" or \"the\" + the amount + one plain noun (a £10 deposit, the £45 room, the £2.5 million project). "
    "Otherwise follow the amount with a comma, a full stop, \"is\", \"was\", \"for\", \"per\" or \"a\" (£10 per person, £10 a week). Not \"the £60 one\" but \"the one at £60\"; "
    "not \"the £90 million set aside\" but \"the £90 million that was set aside\"; not \"the £10 extra fee\" but \"an extra fee of £10\"; not \"£4.99 looks cheap\" but \"at £4.99, it looks cheap\".",
    "- Years: with \"in\", \"since\" or a month before them (in 1987, May 2010), and a comma after them if a noun or a verb comes next. A range of up to 100 years: from 1914 to 1918, between 1939 and 1945. "
    "With \"by\" or \"around\", or in a longer range: \"the year\" (by the year 1850, from the year 1200 to the year 1500), or at the start of the sentence with a comma after it (By 1850, ...). Say \"a study in 2012\" or \"the flood of August 1987\", never \"a 2012 study\" or \"the 1987 flood\". Decades: the 1960s, or \"the sixties\". From 2100 on: in words.",
    "- Times: 7:30, or 7 a.m. (never 7.30, 7am, 7:00 a.m. or 14:00).",
    "- Dates: always \"the 23rd of May\" (a range: from the 23rd to the 25th of May; with a year: the 23rd of May 2025), never 23 May, May 23 or 23rd May. "
    "When an answer or a wrong value is written as 23 May, the speaker still says \"the 23rd of May\" (this counts as saying it exactly); leave the answer itself as it is.",
    "- \"a\" or \"an\" before a number goes by how the number is said: an £8 fee, an £11 bottle, an 18-year-old, a £1 coin, a £100 fee.",
    "- Phone numbers: 07700 900 123. Any other number of 4 or more digits that is a code: no comma or spaces, at the end of a sentence that says what it is (\"The number is 38165.\"). "
    "Short service numbers and extensions: in words, digit by digit (one one one, extension two one four). "
    "If the code is between 1000 and 2099 or ends in 00, also add \"read_as\" to that turn, for example \"read_as\": {\"1384\": \"1-3-8-4\"}.",
    "- An answer that is an amount of money is written exactly as given, with £ in front and no comma added (£1450).",
    "- Ranges with \"to\" (5 to 10 minutes), never a dash or slash between numbers. Ages: \"5-year-old\", \"under-sixteens\".",
    f"- Units and abbreviations in full (kilometres, minutes, number 5, Monday, September, for example, and so on). The only abbreviations allowed: {', '.join(sorted(CAPS | MIXED))}, a.m., p.m., Mr, Mrs, Ms, Dr. "
    "Anything else in words (\"carbon dioxide\", \"the American space agency\", \"Henry the Eighth\"); no capitals for emphasis.",
    "- No symbols: $, €, %, &, /, °, +, *, …. Put a space on both sides of a dash.",
    "If the checker rejects something, change only how it is written or the wording around it. Never change an answer or a real figure to get past it.",
])
