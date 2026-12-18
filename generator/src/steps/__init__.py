"""步驟清單：流程的順序只在這裡定義。
要新增步驟，建一個檔案（程式步驟）或一個資料夾（AI 步驟：prompt.md ＋ __init__.py），在這裡加一行。
每個步驟都有：name（名稱）、kind（program 程式／ai AI／human 人／provider 提供者）、
needs（需要哪些檔案）、produces（產出哪些檔案）。
"""
from .ai_review import STEP as ai_review
from .blind import STEP as blind
from .blind_compare import STEP as blind_compare
from .bundle import STEP as bundle
from .draw import STEP as draw
from .paper import STEP as paper
from .plan import STEP as plan
from .review_filter import STEP as review_filter
from .script import STEP as script
from .speak import STEP as speak
from .validate import STEP as validate

STEPS = [draw, plan, paper, script, validate, blind, blind_compare, ai_review, review_filter, speak, bundle]

# AI 步驟（用 prompt 種類 plan | script | blind 找）
AI_STEPS = {s.name: s for s in STEPS if s.kind == "ai"}


def step_by_name(name):
    """用 name 或 alias 找步驟。"""
    return next((s for s in STEPS if s.name == name or s.alias == name), None)
