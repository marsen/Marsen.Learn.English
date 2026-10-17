"""給 notebook 用的薄薄一層：每個儲存格只呼叫 run_step(...)，狀態都在檔案裡（由指紋鏈判斷），
不在變數裡傳東西，所以儲存格可以亂序重跑、只跑一格、從某格往下跑，結果都不會和檔案對不上。

  run_step("results/sets/s1-x-0001", "plan")                         只跑 plan 這一步
  run_step("results/sets/s1-x-0001", frm="script", until="validate") 跑一段
  run_step("results/sets/s1-x-0001")                                 全部（沒做的才做；遇到要人做的就停）
  旗標用關鍵字傳：seed=42、topic="airport-customs"、by="姓名"、allow_unreviewed=True、out="results/out"（不給就用 results/out）、force=True、dry_run=True

停下來等 AI 回覆或審稿時，儲存格底下會出現貼上框／審稿畫面，按鈕按下去會繼續往下跑。
其他停下來的原因（過期、驗證沒過、失敗）只顯示說明。停下來時一律丟 StopRun，Run All 會在這一格停住。
"""
import contextlib
import io
import sys
from pathlib import Path

from . import nb_state
from .commands import preview as preview_cmd
from .commands import status as status_cmd
from .content import content_for, load_content
from .paths import resolve
from .orchestrator import NAMES, STAGES, decide, run_stages
from .steps import step_by_name
from .runner import run_step as _run_cmd

__all__ = ["step", "picker", "run_step", "status", "show_result", "StopRun", "NAMES"]


class StopRun(Exception):
    """流程在這一步停下來了。訊息就是原因，不顯示一長串 traceback。"""

    def _render_traceback_(self):
        return [f"⏸ {self}"]


def _path(set_dir):
    p = Path(set_dir)
    return resolve(p)


def _clean_flags(flags):
    flags = {k.replace("_", "-"): v for k, v in flags.items() if v is not False and v is not None}
    return {k: (str(v) if not isinstance(v, bool) else v) for k, v in flags.items()}


class _Tee:
    """寫到「呼叫當下」的輸出（儲存格或按鈕下的輸出區），讓長時間的步驟（例如等 AI）邊跑邊顯示。"""

    def __init__(self, stream):
        self.stream = stream

    def write(self, s):
        n = self.stream.write(s)
        self.stream.flush()
        return n

    def flush(self):
        self.stream.flush()


def _execute(set_dir, frm, until, flags):
    """跑一次，兩條輸出合在一起即時印出。回傳 (結束碼, 停下來的原因)。"""
    info = {}
    tee = _Tee(sys.stdout)
    with contextlib.redirect_stdout(tee), contextlib.redirect_stderr(tee):
        try:
            code = run_stages(_path(set_dir), load_content(), frm, until, flags, dry_run=flags.get("dry-run") is True, out=print, info=info)
        except Exception as e:  # 用法錯誤等
            code = getattr(e, "exit_code", 1)
            print(e)
    return code, info


def _widgets_available():
    try:
        import ipywidgets  # noqa: F401
        from IPython import get_ipython
        return get_ipython() is not None
    except ImportError:
        return False


def _banner(set_dir, frm, until, flags):
    """這一格的標頭：名稱、類型、輸入輸出、執行前狀態。回傳 (標頭, 預期是不是略過)。"""
    from . import nb_ui
    if frm and frm == until:
        stage = next(st for st in STAGES if st["name"] == frm)
        step = step_by_name(stage["step"])
        produces = [step.produces] if isinstance(step.produces, str) else list(step.produces)
        action, reason = decide(_path(set_dir), stage, content_for(_path(set_dir), load_content()), flags)
        note = {"skip": "已是最新", "run": "還沒做", "apply": "有新的回覆檔", "stale": "過期", "blocked": "卡住", "human": "等人"}[action] + (f"（{reason}）" if reason and action not in ("skip",) else "")
        return nb_ui.StepBanner(frm, stage["kind"], list(step.needs), produces, note, set_name=_path(set_dir).name), action == "skip"
    title = f"{frm or NAMES[0]} → {until or NAMES[-1]}"
    return nb_ui.StepBanner(title, "command", [], [], "依序檢查每一步", set_name=_path(set_dir).name), False


def run_step(set_dir, name=None, *, frm=None, until=None, ui=None, **flags):
    """ui：是否顯示互動畫面與計時標頭。預設有 ipywidgets 且在 notebook 裡就顯示。"""
    if name is not None:
        frm = until = name
    flags = _clean_flags(flags)
    if isinstance(flags.get("out"), str):
        flags["out"] = str(_path(flags["out"]))      # 相對路徑一律以專案根目錄為準，不受 notebook 所在資料夾影響
    use_ui = _widgets_available() if ui is None else ui
    banner, will_skip = None, False
    if use_ui:
        from IPython.display import display
    if use_ui and not flags.get("dry-run"):
        try:
            banner, will_skip = _banner(set_dir, frm, until, flags)
        except Exception:
            banner = None   # 標頭只是輔助資訊，查不到（例如還沒有這套題）不影響執行
        if banner:
            display(banner.widget)
            banner.start()
    try:
        code, info = _execute(set_dir, frm, until, flags)
    except BaseException:           # 例如你按了 Interrupt：計時要停，標頭要標「已中斷」
        if banner:
            banner.finish("■ 已中斷", "crimson")
        raise
    if banner:
        banner.finish(*(("⏸ 等你處理", "#b36b00") if code == 3 else ("✗ 失敗／停住", "crimson") if code else ("－ 略過", "gray") if will_skip else ("✓ 完成", "green")))
    if code == 3 and info.get("kind") in ("ai", "human") and use_ui:
        from . import nb_ui

        def rerun_with(**extra):
            try:
                run_step(set_dir, frm=frm, until=until, ui=ui, **{**flags, **_clean_flags(extra)})
            except StopRun:
                pass   # 原因已顯示在畫面上（新的貼上框或審稿畫面）

        def render_preview():
            _run_cmd(preview_cmd, {"args": [str(_path(set_dir))], "flags": {}, "content": load_content()})

        if info["kind"] == "ai":
            display(nb_ui.ai_panel(info, rerun_with))
        else:
            display(nb_ui.review_panel(_path(set_dir), render_preview, rerun_with))
    if code != 0:
        raise StopRun(f"結束碼 {code}" + ("（照上面的畫面補完，按按鈕會接著往下）" if code == 3 else ""))
    # 不回傳東西：回傳 0 會被 Jupyter 顯示在每一格下面


def status(set_dir=None):
    """看整條指紋鏈：哪個階段最新、過期、缺少。不給題組就用目前選的。"""
    set_dir = set_dir or nb_state.current_set()
    if not set_dir:
        print("（還沒有選題組：按最上面的「🎲 抽新題」，或從下拉選單選一個）")
        return
    if not (_path(set_dir) / "meta.json").exists():
        print("（還沒有這套題，往下跑 draw 那一格）")
        return
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        _run_cmd(status_cmd, {"args": [str(_path(set_dir))], "flags": {}, "content": load_content()})
    print(buf.getvalue().rstrip())


def show_result(set_dir=None):
    """試做／檢查：把題目卷、錄音播放器、答案、盲答核對、逐字稿放在同一個畫面。只讀檔案，不改任何東西。"""
    from IPython.display import display

    from . import nb_ui
    from .core.answer import matches_answer
    set_dir = set_dir or nb_state.current_set()
    if not set_dir:
        raise StopRun("還沒有選題組：按最上面的「🎲 抽新題」，或從下拉選單選一個")
    display(nb_ui.result_view(_path(set_dir), matches_answer))


def step(name, **flags):
    """notebook 每一格用這個：對「目前題組」跑一步。AI 回覆方式（自動／手動）用最上面選的。"""
    cur = nb_state.current_set()
    if not cur:
        raise StopRun("還沒有選題組：按最上面的「🎲 抽新題」，或從下拉選單選一個")
    flags.setdefault("text", nb_state.text_mode())
    if nb_state.review_mode() == "ai":
        flags.setdefault("ai_review", True)
        flags.setdefault("accept_ai_review", True)
    return run_step(cur, name, **flags)


def picker():
    """最上面的控制區：選題組、🎲 抽新題（可指定主題）、AI 回覆方式。選擇存在檔案裡。"""
    from IPython.display import display

    from . import nb_ui
    display(nb_ui.picker_panel(nb_state, load_content()))
