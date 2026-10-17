"""載入出題用的內容與規則：主題庫（data/topics）、陷阱配方、考試設定。"""
from pathlib import Path

from .core.jsonio import read_json

ROOT = Path(__file__).resolve().parent.parent


def load_content(root=ROOT):
    root = Path(root)
    return {
        "topics": [read_json(p) for p in sorted((root / "data/topics").glob("*.json"))],
        "recipes": read_json(root / "data/recipes/section1.json"),
        "profile": read_json(root / "config/exam-profile.json"),
    }
