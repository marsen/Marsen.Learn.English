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


OTHER_SECTIONS = (2, 3, 4)


def section_of(topic):
    """主題屬於雅思聽力的哪個 section（1–4）；主題檔的 section 欄位是唯一依據，沒寫當 1。"""
    return topic.get("section", 1)


def for_section(content, section):
    """某個 section 的主題、配方、考試設定。Section 1 就是 content 最上層原本的三項；其他的在 content["sections"]，沒有就回傳 None。"""
    if section == 1:
        return {"topics": content["topics"], "recipes": content["recipes"], "profile": content["profile"]}
    return (content.get("sections") or {}).get(str(section))


def load_content(root=ROOT):
    root = Path(root)
    topics = [read_json(p) for p in sorted((root / "content/topics").glob("*.json"))]
    sections = {}
    for n in OTHER_SECTIONS:                                  # 檔案不存在就略過（凍結的舊題庫沒有這些檔）
        recipes, profile = root / f"content/recipes/section{n}.json", root / f"content/exam-profile-section{n}.json"
        if recipes.exists() and profile.exists():
            sections[str(n)] = {"topics": [t for t in topics if section_of(t) == n], "recipes": read_json(recipes), "profile": read_json(profile)}
    return {
        "topics": [t for t in topics if section_of(t) == 1],   # 最上層維持只有 Section 1：原本讀這三項的程式不用知道有別的 section
        "recipes": read_json(root / "content/recipes/section1.json"),
        "profile": read_json(root / "content/exam-profile.json"),
        "sections": sections,
        "voices": read_json(ROOT / "content/voices.json"),   # 聲音名單不屬於題庫快照
    }
