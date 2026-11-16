"""路徑只在這裡定義。其他程式要知道題庫、題組、輸出在哪裡，都問這裡。

  content/   原料與規則（主題庫、陷阱配方、考試設定）  — 你維護，進版控
  results/   產物（製作中的題組、打包輸出）            — 跑出來的，不進版控
環境變數 QG_RESULTS 可以把 results/ 換到別的地方（例如私有 repo 或雲端硬碟）。
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def content_dir():
    return ROOT / "content"


def results_dir():
    env = os.environ.get("QG_RESULTS")
    return Path(env).expanduser().resolve() if env else ROOT / "results"


def sets_dir():
    return results_dir() / "sets"


def out_dir():
    return results_dir() / "out"


def exams_dir():
    """合成完整考卷的工作資料夾（成品在 out_dir() / "exams"）。"""
    return results_dir() / "exams"


def ref(p):
    """路徑的記錄寫法：在專案根目錄底下就存相對路徑（搬動整個專案也不會壞），不在底下就存絕對路徑。"""
    p = Path(p).resolve()
    try:
        return str(p.relative_to(ROOT))
    except ValueError:
        return str(p)


def resolve(p):
    """ref() 的反向：相對路徑一律以專案根目錄為準，不受目前工作目錄影響。"""
    p = Path(p)
    return p if p.is_absolute() else ROOT / p
