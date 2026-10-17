"""只做字串層級的正規化。其他規則一律交給 answer_policy。"""
import re

_APOS = re.compile("[‘’ʼ]")
_WS = re.compile(r"\s+")
_TAIL = re.compile(r"[.,;:!?]+\Z")


def normalize(value):
    s = "" if value is None else str(value)
    s = _APOS.sub("'", s).lower().strip()
    s = _WS.sub(" ", s)
    s = _TAIL.sub("", s)
    return s.strip()
