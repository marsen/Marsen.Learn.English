"""notebook 的「目前題組」與「AI 回覆方式」：存在 results/sets/.ui.json（results/ 不進版控），不放在變數裡，
所以重開 notebook、重啟 kernel、亂序執行都不會忘記你選了哪一題。
也負責「抽新題」：隨機抽、自動取名（s<section>-<主題>-0001、0002…）、建立題組資料夾。"""
import contextlib
import io
import json
import time

from .content import content_for, load_content
from .core.meta import check_chain, derive_status, has_meta, load_meta, read_set
from .paths import out_dir, ref, resolve, sets_dir
from .providers.text.claude_cli import available
from .runner import run_step as run_command
from .steps import step_by_name
from .steps.draw import draw, pick_section

STATUS_LABEL = {"none": "未開始", "drawn": "已抽籤", "planned": "plan 完成", "scripted": "逐字稿完成", "papered": "題目卷完成",
                "validated": "驗證通過", "blind_passed": "盲答完成", "ai_reviewed": "AI 審稿完成", "voiced": "已錄音", "bundled": "已打包"}


def set_ref(name):
    """題組的記錄寫法（存在 .ui.json、放在下拉選單的值）：results/sets/<name>。"""
    return ref(sets_dir() / name)


def _state_file():
    return sets_dir() / ".ui.json"


def load_state():
    try:
        return json.loads(_state_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(**changes):
    sets_dir().mkdir(parents=True, exist_ok=True)
    _state_file().write_text(json.dumps({**load_state(), **changes}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def current_set():
    """目前選的題組（相對專案根目錄的路徑，例如 results/sets/s1-x-0001）；沒選或資料夾不見了回傳 None。"""
    rel = load_state().get("current")
    return rel if rel and (resolve(rel) / "skeleton.json").exists() else None


def text_mode():
    """AI 回覆方式：claude（自動）或 manual（手動）。沒有 claude 指令時一律手動。"""
    mode = load_state().get("text") or "claude"
    return mode if mode == "manual" or available() else "manual"


def list_sets():
    """所有題組，最近動過的在前。"""
    d = sets_dir()
    found = [p for p in d.glob("*/skeleton.json")] if d.exists() else []
    return [p.parent.name for p in sorted(found, key=lambda p: (p.parent / "meta.json").stat().st_mtime if (p.parent / "meta.json").exists() else p.stat().st_mtime, reverse=True)]


def describe_set(name):
    """一句話：這套題走到哪一步（一條龍，只會停在一處）。"""
    d = sets_dir() / name
    if not has_meta(d):
        return "未登記"
    meta = load_meta(d)
    status = derive_status(check_chain(meta, read_set(d), content_for(d, load_content())))
    if status == "voiced" and (out_dir() / name / "set.json").exists():
        status = "bundled"
    return STATUS_LABEL.get(status, "進行中")


def next_name(topic_id, section=1):
    """s<section>-<主題簡稱>-<4 位數流水號>：同主題已有的最大號碼 + 1。"""
    short = topic_id.split("-")[0]
    top = 0
    for n in list_sets():
        if n.startswith(f"s{section}-{short}-") and n.rsplit("-", 1)[-1].isdigit():
            top = max(top, int(n.rsplit("-", 1)[-1]))
    return f"s{section}-{short}-{top + 1:04d}"


def new_set(topic=None, seed=None, content=None, section=None, variant=None, select=True):
    """隨機抽一題（可指定主題）、自動取名、建立題組並設為目前題組。回傳題組名稱。
    section 沒給就由主題推出來，都沒有就是 Section 1（notebook 只抽 Section 1）。select=False 不動 notebook 的目前題組。"""
    content = content or load_content()
    seed = int(seed) if seed is not None else int(time.time() * 1000) % 2 ** 31
    section, topics, recipes, profile = pick_section(content, topic, section)
    chosen = draw(seed, topics, recipes, profile, variant_id=variant)["topic"]
    name = next_name(chosen, section)
    flags = {"seed": str(seed), "topic": chosen, "out": str(sets_dir() / name), **({"variant": variant} if variant else {})}
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        code = run_command(step_by_name("draw"), {"args": [], "flags": flags, "content": content})
    if code != 0:
        raise RuntimeError(f"抽籤失敗（結束碼 {code}）")
    if select:
        save_state(current=set_ref(name))
    return name
