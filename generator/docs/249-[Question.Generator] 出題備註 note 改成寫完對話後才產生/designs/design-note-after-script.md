# Design: 出題備註改由 script 步驟產生

**來源**：[story-20261104-01](../stories/story-20261104-01.md)、[story-20261104-02](../stories/story-20261104-02.md)

## 內容

### 核心決定

- `note` 從 plan 的產物搬到 script 的產物，存在 `script.json` 的 `evidence[].note`，選填。
- 成品格式不變：`set.json` 的 `answers.answers[].note` 維持原位，打包時才從 evidence 併進去。網站不用改，`BUNDLE_SCHEMA_VERSION` 不用升。
- 「陷阱題」指 `trap != "none"`。姓名題 `trap` 是 `none`，雖然要拼字，也不算陷阱題。

### 讀取規則（唯一一處）

新增一個小函式，打包、AI 審稿、驗證共用：

```python
def note_of(answer, evidence):
    """這題要顯示的備註。新題組：陷阱題取 evidence 的 note；舊題組：沿用 plan 的 note。"""
    new = (evidence or {}).get("note") if answer["trap"] != "none" else None
    return new or answer.get("note")
```

- 沒有陷阱的題目多寫的 note，在這裡被忽略。
- 舊題組的 note 在 plan 裡，走第二段，不用重產，也不會被清掉。

### 各檔案的改動

| 檔案 | 改動 |
|---|---|
| `src/steps/plan/prompt.md` | 拿掉回覆格式的 `note`；規則 4 拿掉提到 `note` 的半句 |
| `src/steps/plan/__init__.py` | `assemble_plan` 不再複製 `note`；更新 `missing_wrong_values` 的註解和錯誤訊息 |
| `src/steps/script/prompt.md` | evidence 範例加 `note`，並說明：只有 trap 不是 none 的題目要寫，一句英文，只能描述逐字稿真的出現的內容，要指出陷阱在哪幾句 |
| `src/steps/validate.py` | 新增 V16（warn，附 `message_en`）：陷阱題 `note_of` 取不到備註 |
| `src/steps/ai_review/__init__.py` | writer's note 改用 `note_of` |
| `src/steps/bundle.py` | 打包時複製一份 plan，把 `note_of` 的結果填進 `answers[].note`，沒有就不放這個鍵；不改動 `plan.json` 本身 |

`assemble_script` 不用改，它已經原樣保留 evidence。`build_transcript` 也不用改，它只取三個欄位，成品的 `transcript.evidence` 不會多出 `note`。

### 漏寫備註的處理

只示警，不重寫。V16 是 warn，不擋流程，不觸發自動重寫。依 AI 審稿的既有規則，每條示警都要裁決，裁決成 ok 就不影響 `verdict`。

### 為什麼不用其他方案

- 把 `note` 傳給 script 當規格：程式無法檢查對話有沒有照著寫，還是可能對不上。
- 另開一個步驟寫 `note`：多一次 AI 呼叫，多一個階段要進指紋鏈，違反簡單設計。
- 成品改放 `transcript.evidence[].note`：要升版，網站也要跟著改，好處不大。

### 開發原則檢查

- 簡單設計：不新增步驟，不改成品格式，讀取規則只有一處。
- 最小改動：既有流程和指紋鏈不動。script 重寫時 `note` 自然跟著重寫。

### 測試

- 單元測試：`note_of` 四種情況（新題組陷阱題、沒有陷阱的題目多寫、舊題組、都沒有）。
- 驗證：V16 在漏寫時示警，舊題組不示警。
- 打包：新題組的 `note` 進到 `answers[].note`，`plan.json` 沒被改動，產物通過 `set.schema.json`。
- AI 審稿：prompt 裡的 writer's note 來自 evidence。
- golden：prompt 改動會影響 hash／render／chain；`good-0001` 的陷阱題沒有 note，`validate.json` 可能多出 V16 示警，要逐條確認後才更新。

## 待釐清

- [ ] 開發分支要接在哪裡：`fix/spell-names` 還沒 commit，而且這次要改的 `src/steps/plan/prompt.md`、`src/steps/plan/__init__.py` 跟它的未 commit 改動重疊
- [ ] 剩下的題組要等這個功能做完再重跑，還是先重跑
