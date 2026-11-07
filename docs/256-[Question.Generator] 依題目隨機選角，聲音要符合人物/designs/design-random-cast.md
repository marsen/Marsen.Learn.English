# Design: 抽籤時選角，對話和錄音都跟著角色

**來源**：[story-20261106-01](../stories/story-20261106-01.md)、[story-20261106-02](../stories/story-20261106-02.md)

## 內容

### 核心決定

- 選角在抽籤時決定，存在 `skeleton.json` 的 `cast`。plan 複製一份，script 和錄音都讀得到。
- 聲音名單放 `content/voices.json`，不進主題庫指紋，所以改名單不會讓舊題組過期。
- 用種子衍生的獨立亂數選角，不影響原本抽題的結果。
- 沒有 `cast` 的舊題組，prompt 和錄音都維持原樣。

### 選角規則（`src/core/cast.py`）

1. 有姓名、地名題就要拼字，指定客人 B 拼字。
2. 先從男男、男女、女男、女女平均抽一種。
3. 客人依情境限制年齡；要拼字時只選 `can_spell` 的聲音。
4. 店員從其餘聲音選，不選播報 `bm_george`，也不選客人的聲音。
5. 同性別時，年齡或口音至少一項不同，兩人才聽得出差別。

情境年齡用變體 id 對應，放在 `voices.json` 的 `customer_ages`，不用改主題檔。

### 對話

`speakers_text` 有 `cast` 時，每個人多列性別、年齡和口音，並說明只有 B 能拼字。寫在 `{{SPEAKERS}}` 裡，prompt 範本不用改。

新增 V18（block）：拼字出現在不是指定的人的台詞，就擋下並自動重寫。

### 錄音

`make_audio.py` 讀 `skeleton.json` 的 `cast`，換掉固定的聲音對應。`af_nicole` 語速明顯偏慢，在名單設較快的語速。

### 舊題組

新增 `cast <set>` 指令，用題組的種子補選角。之後 `accept skeleton`，再從 plan 重跑。

### 同時修的問題

`make_audio.py` 的開場白預設是 `You will hear a university student joining a fitness club.`，每套都念這句，包含旅遊和海關。改成中性的 `You will hear a conversation.`。

### 為什麼不用其他方案

- 另開 cast 步驟：多一個階段要進指紋鏈，沒有必要。
- 讓 AI 選角：不可重現，也無法保證規則。

### 開發原則檢查

- 簡單設計：不新增流程階段，不改 prompt 範本，不改成品格式。
- 測試：選角規則寫單元測試。

### 測試

`tests/test_cast.py`：可重現、四種性別組合都會出現、聲音不重複、拼字名單、情境年齡、同性別分得出來、V18、prompt 內容。

## 待釐清

- [ ] 成品要不要帶選角資料給老師看，第一版不帶
