// 共用錯誤型別。
// 步驟丟 StepError 表示「預期內的失敗」：訊息印到 stderr，程式以 exitCode 結束。
export class StepError extends Error {
  constructor(message, exitCode = 1) { super(message); this.exitCode = exitCode; }
}
// AI 回覆組不回題組檔案時丟的錯誤（欄位缺漏、題號不合等）
export class AssembleError extends Error {}
// plan／script 重寫超過上限
export class RetryLimitError extends Error {}
