"""共用錯誤型別。

步驟丟 StepError 表示「預期內的失敗」：訊息印到 stderr，程式以 exit_code 結束。
"""


class StepError(Exception):
    def __init__(self, message, exit_code=1, event=None):
        super().__init__(message)
        self.exit_code = exit_code
        self.event = event          # 要一起記進 events.jsonl 的欄位（例如失敗那次呼叫 AI 的用量）


class AssembleError(Exception):
    """AI 回覆組不回題組檔案（欄位缺漏、題號不合等）。"""


class RetryLimitError(Exception):
    """plan／script 重寫超過上限。"""


class ProviderError(Exception):
    """文字提供者取不到可用的回覆（找不到指令、執行失敗、回覆不是合法 JSON）。event：這次呼叫的用量（有呼叫到 AI 才有）。"""
    event = None
