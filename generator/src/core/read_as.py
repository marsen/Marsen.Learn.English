"""稿子寫明的號碼念法（#310）：逐字稿照寫數字，script.json 的一輪可以帶 "read_as": {"8417263": "84-17-263"}，錄音照分組念。
念法規則只有一份，在 speech/common/spoken.py（只用標準函式庫，錄音和這裡共用）；這裡做 V26 檢查、寫稿說明、給 AI 審稿看的念法。"""
import importlib.util
import re
from pathlib import Path

_path = Path(__file__).resolve().parents[2] / "speech" / "common" / "spoken.py"
_spec = importlib.util.spec_from_file_location("qg_spoken", _path)
spoken = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(spoken)

LONG_NUMBER = re.compile(spoken.LONG_NUMBER)
_ONES = "one two three four five six seven eight nine".split()
_TEENS = "ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_WORD_RE = re.compile(rf"\b(?:({'|'.join(_TEENS)})|({'|'.join(_TENS)})(?:[- ]({'|'.join(_ONES)}))?)\b", re.IGNORECASE)
_TWO_DIGITS = re.compile(r"(?<![\d£$.,:-])\b\d{2}\b(?![\d:]|[.,]\d|-\d)")

READ_AS_NOTE = (
    "Long numbers (4 or more digits, not phone numbers) are read digit by digit in the recording "
    "(\"8417263\" = eight four one seven two six three). If the conversation depends on how such a number is grouped when spoken, "
    "for example a correction like \"Seventeen, not seventy\" or \"It ends in sixteen\", add "
    "\"read_as\": {\"8417263\": \"84-17-263\"} to every turn that says it, giving the digit groups as spoken "
    "(1 to 3 digits per group; a two-digit group is said as one number, so 17 = seventeen). "
    "Do the same for the misheard number (\"8470263\": \"84-70-263\"). Keep the digits in `text` unchanged. A program checks this."
)


def long_numbers(text):
    """一輪裡會被一位一位念的號碼（電話段、金額不算）。"""
    return LONG_NUMBER.findall(spoken.PHONE_RE.sub(" ", text))


def has_long_number(value):
    return bool(long_numbers(str(value)))


def _mentions(text):
    """講到的兩位數：teen／ty 的字（含 thirty-four 這種）或獨立的兩位數字。"""
    out = set()
    for m in _WORD_RE.finditer(text):
        teen, tens, one = (x.lower() if x else x for x in m.groups())
        out.add(str(10 + _TEENS.index(teen)) if teen else str(20 + 10 * _TENS.index(tens) + (_ONES.index(one) + 1 if one else 0)))
    out |= set(_TWO_DIGITS.findall(spoken.PHONE_RE.sub(" ", text)))
    return out


def grouped_mentions(turns, i):
    """第 i 輪的每個號碼（4 位以上，年份、數量照念不算，#313、#315）→ 前後各兩輪講到的、剛好是它一段的兩位數。
    例：t12 的 8417263，t14 講了 seventeen → {"8417263": {"17"}}。V26 和聽錄音作答（#307）共用。"""
    window = " ".join(x.get("text") or "" for x in turns[max(0, i - 2): i + 3])
    heard = _mentions(window)
    text = turns[i].get("text") or ""
    return {number: {n for n in heard if n in number} for number in dict.fromkeys(long_numbers(spoken.say_quantities(spoken.say_years(text))))}


_DIGIT_RUN = re.compile(r"\d+(?:(?:,\s*|\s*[-–]\s*|\s+)\d+)*")


def heard_grouping(heard, number):
    """聽到的文字（Whisper）裡這個號碼是怎麼分組的（#307）。Whisper 把念出來的數字寫回阿拉伯數字，但分隔方式留著念法：
    一位一位念寫成 8 4 7 0 2 6 3、8-4-1-7-2-6-3；照分組念寫成 84 17 263、84, 17, 263。
    回傳每一次出現的分組（list of list），例如 [["84", "17", "263"]]；沒聽到這個號碼回傳 []。"""
    out = []
    for m in _DIGIT_RUN.finditer(heard or ""):
        chunks = re.findall(r"\d+", m.group())
        for a in range(len(chunks)):
            joined = ""
            for b in range(a, len(chunks)):
                joined += chunks[b]
                if joined == number:
                    out.append(chunks[a:b + 1])
                if len(joined) >= len(number):
                    break
    return out


def read_as_problems(turns):
    """V26：回傳 [(輪次 id, 訊息)]。
    1) 格式：read_as 的號碼要以獨立號碼出現在這一輪；分組只能是 84-17-263 這種寫法，接起來要等於號碼。
    2) 該寫沒寫：一輪有 4 位以上的號碼，前後各兩輪內講到的兩位數剛好是號碼的一段（seventeen 和 8417263），
       錄音一位一位念就聽不出那一段，這一輪要寫 read_as，而且分組裡要有那一組。"""
    out = []
    for i, t in enumerate(turns):
        text, read_as = t.get("text") or "", t.get("read_as")
        if read_as is None:
            read_as = {}
        if not isinstance(read_as, dict):
            out.append((t.get("id"), "read_as 要是 {號碼: 分組} 的物件，例如 {\"8417263\": \"84-17-263\"}"))
            continue
        said = long_numbers(text)
        for number, groups in read_as.items():
            if number not in said:
                out.append((t.get("id"), f"read_as 的 {number} 沒有以 4 位以上的獨立號碼出現在 {t.get('id')}（電話、金額不能寫念法）"))
            elif not isinstance(groups, str) or not spoken.GROUPS_RE.match(groups) or groups.replace("-", "") != number:
                out.append((t.get("id"), f"read_as 的 {number} 分組寫成「{groups}」：要是用連字號分開的數字（每組 1～3 位），接起來等於 {number}"))
        for number, mentioned in grouped_mentions(turns, i).items():
            groups = read_as.get(number)
            parts = groups.split("-") if isinstance(groups, str) else []
            missing = "、".join(sorted(n for n in mentioned if n not in parts))
            if missing:
                out.append((t.get("id"), f"{t.get('id')} 的 {number} 要寫念法：前後兩輪講到 {missing}，錄音會一位一位念，聽不出來。"
                                         f"在這一輪加 \"read_as\": {{\"{number}\": \"…\"}}，分組裡要有 {missing} 這幾組"))
    return out


def spoken_hint(turn):
    """給 AI 審稿看的念法：有 read_as 的輪次後面加 [spoken as: …]；沒有就是空字串。"""
    ra = turn.get("read_as")
    if not isinstance(ra, dict) or not ra:
        return ""
    return " [spoken as: " + "; ".join(f"{n} = {spoken.group_words(g)}" for n, g in ra.items() if isinstance(g, str) and spoken.GROUPS_RE.match(g)) + "]"
