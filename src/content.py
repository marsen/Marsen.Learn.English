"""載入出題用的內容與規則：主題庫（content/topics）、陷阱配方、考試設定。"""
from pathlib import Path

from .core.jsonio import read_json
from .paths import ROOT


SNAPSHOT = "content.json"


def snapshot_of(topic, recipes, profile):
    """抽題當下用到的主題、配方、設定。複製進題組資料夾，題組從此自給自足。"""
    return {"topic": topic, "recipes": recipes, "profile": profile}


def content_for(set_dir, content):
    """這套題該用的內容：有快照就用快照（改題庫不影響進行中的題組），沒有（舊題組）就用目前的題庫。"""
    f = Path(set_dir) / SNAPSHOT
    if not f.exists():
        return content
    snap = read_json(f)
    return {**content, "topics": [snap["topic"]], "recipes": snap["recipes"], "profile": snap["profile"]}


def load_content(root=ROOT):
    root = Path(root)
    return {
        "topics": [read_json(p) for p in sorted((root / "content/topics").glob("*.json"))],
        "recipes": read_json(root / "content/recipes/section1.json"),
        "profile": read_json(root / "content/exam-profile.json"),
        "voices": read_json(ROOT / "content/voices.json"),   # 聲音名單不屬於題庫快照
    }
