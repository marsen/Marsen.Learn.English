"""步驟的共通定義。每個步驟有：name、kind（program 程式／ai AI／human 人／provider 提供者）、needs、produces、run(ctx)。

run 回傳一個結果 dict（全部欄位都可省略）：
  dir          要寫入的題組資料夾（Path）
  files        { 檔名: 物件或字串 }，物件會存成 JSON
  create_meta  { skeleton, stages }  新建 meta.json 並登記這些階段（只有 draw 用）
  stamps       [{ stage, extra }]    登記到 meta.json 的階段
  patch        (meta, set) -> None   登記之後對 meta 做額外修改
  event        併進事件記錄的額外欄位（例如驗證觸發的規則）
  stdout／stderr  要印出的訊息；exit_code  結束碼（預設 0）
預期內的失敗丟 StepError（訊息印到 stderr，以它的 exit_code 結束）。
"""
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional, TypedDict


class StepResult(TypedDict, total=False):
    """步驟 run 回傳的結果（欄位全部可省略）。runner 依這些欄位統一寫檔、登記、輸出。"""
    dir: Path
    files: dict
    create_meta: dict
    stamps: list
    patch: Callable
    event: dict            # 併進事件記錄（events.jsonl）的額外欄位
    stdout: str
    stderr: list
    exit_code: int


@dataclass
class Step:
    name: str
    kind: str
    needs: list
    produces: Any
    run: Optional[Callable] = None
    # 流程（run／notebook）怎麼稱呼與判斷這一步
    alias: Optional[str] = None            # run 與 notebook 用的短名（預設同 name）
    chain: Optional[str] = None            # 用 meta.json 的哪個階段判斷是不是最新（沒有就是每次都做）
    response: Optional[str] = None         # AI 步驟：回覆檔叫什麼（responses/<response>.json）
    # 以下只有 AI 步驟用
    stage: Optional[str] = None            # 登記到 meta.json 的階段名
    retries: bool = False                  # 驗證沒過時可重寫，有次數上限
    stage_extra: dict = field(default_factory=dict)
    prompt: Optional[Callable] = None      # (load, topic, profile) -> str；with_content 時多收 content、d
    with_content: bool = False             # prompt 需要整份內容（例如要算驗證示警）
    assemble: Optional[Callable] = None    # (load, input, set_id) -> dict
    local: Optional[Callable] = None       # (load) -> 回覆或 None：不用問 AI 就知道答案時（例如沒有要篩的意見）直接當回覆用，不呼叫
