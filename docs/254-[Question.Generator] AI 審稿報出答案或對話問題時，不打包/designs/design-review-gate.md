# Design: AI 審稿擋下打包

**來源**：[story-20261105-01](../stories/story-20261105-01.md)

## 內容

### 判定（唯一一處）

`src/core/report.py` 新增 `gate_findings(ai)`：類別是 `ambiguity`、`consistency`，等級是 `warn`、`block` 的發現。

`build_report` 的結果多一個 `gate`。AI 審稿無效（`not_run`）或已放行時是空的。`verdict` 的規則不變，網站不用改。

### 兩個擋下的地方

- `src/orchestrator.py`：`ai_review` 跑完後檢查 `gate`，在錄音之前就停下來，不浪費錄音。
- `src/steps/bundle.py`：`prepare_bundle` 也檢查，所以單獨執行 `bundle` 或 `--from speak` 也擋得住。

### 自動重寫

自動模式下 `gate` 不是空的：

1. 把問題和舊對話寫進 `script.feedback.md`，要求答案不變。
2. 重寫 script，再用 `run_stages` 跑 validate 到 ai_review。內部旗標 `review-rewritten` 避免再重寫。
3. 還是有問題就回傳 1，停下來說明原因。

驗證規則的重寫維持原本的 2 次上限，互不影響。

### 放行

`accept <set> ai_review --note "理由"`：沿用既有的 `accept`，記錄在 `edits`，並在階段上標 `released`。重新審稿時 `stamp` 會換掉整筆記錄，`released` 自然消失，不用另外寫失效邏輯。

### 順便修的 bug：舊回饋檔污染重跑

`claude_cli` 只要看到 `<kind>.feedback.md` 就附在 prompt 後面，但 `_auto_rewrite` 沒有清掉它，舊對話會混進之後的重跑。第 2 層依賴這個機制，所以一起修：

- 重寫成功後刪除回饋檔。
- `--force` 重做某個 AI 階段時，先刪除該階段的回饋檔。

### 為什麼不用其他方案

- 改 `verdict`：會動到成品格式和網站。
- 新增一個流程階段：多一段指紋鏈，違反簡單設計。
- 只在打包時擋：錄音已經做了，浪費時間。

### 影響範圍

- 已上線題組不受影響，重新打包時才會被檢查。
- 成品格式不變。

### 測試

- `gate_findings`：類別和等級的組合。
- 打包：擋下、其他類別照常、放行後可打包、重新審稿後放行失效。
- 自動重寫：重寫一次後通過、重寫後還是不過就停、回饋檔清掉。
- 實測：三套乾淨重跑，記錄擋下幾套、重寫後通過幾套。

## 待釐清

- [ ]
