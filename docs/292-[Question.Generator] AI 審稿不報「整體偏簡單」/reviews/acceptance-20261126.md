# 驗收紀錄：[Question.Generator] AI 審稿不報「整體偏簡單」

**日期**：2026-11-26
**對象**：branch `feat/292-next`（從 main `53daee8` 開，含 #292 的 `8bd04a8`、#298、#311）
**依據**：marsen/Marsen.Backlog#292 AC-3（順帶觀察 AC-2）
**判級**：`build`，不寫 spec、不寫 design
**環境**：Claude Code 2.1.332，`--model opus`（`claude-opus-5-5`），`prompt_cache = "5m"`，訂閱方案

## 結論

- **AC-3 達成**：完整考卷 `s1-tour-0002` 的 Section 2～4 三套題組強制重跑 AI 審稿，新意見裡評整份／整段難易度的是 **0 則**（舊的是 2 則 finding ＋ 2 段 summary）
- 單題的 `difficulty` 意見也從 1 則變 0 則；但同一件事（s3 q09 沒有干擾選項）改用 `other` 類報出，見下方〈單題〉
- 花費：3 次呼叫，估計 **$0.21**（輸入 6、快取寫 16,991、快取讀 7,281、輸出 6,138 token），共約 64 秒

## 做法

1. 題組來源：`.team-worktrees/qg-284/results/sets/`（`s1-tour-0002` 考卷的 `exam.json` 指向這三套：`s2-volunteer-0001`、`s3-study-0001`、`s4-roman-0002`，也是 review 01／02 看的那一份）。整個資料夾複製到本 worktree 的 `results/sets/`，原本的不動
2. 三套的 plan／script 因 #284 改了指示檔都標「prompt 已改」過期，稿子有 Marsen 放行過的手改，**不重做**。比的是「同一份稿子、新審稿指示」
3. 只重跑 ai_review，且一定重新呼叫 AI：
   - 先把 `responses/ai_review.json` 改名成 `ai_review.20261126-2255xx.bak.json`（和 `run --force` 做的一樣），否則 `claude` 提供者會直接沿用舊回覆
   - 再跑 `uv run python -m src generate ai_review results/sets/<id> --text claude --force`
   - **沒用 `run --from ai_review --until ai_review --force`**：`run` 審完會進 `_review_gate`，審稿若報出 warn 以上的 ambiguity／consistency，單選、配對題組會自動重寫稿子，違反「不重跑 script」。`generate` 只做審稿那一步，組 prompt 的程式和 `run` 是同一條（`build_prompt`）
4. 確認用的是新指示：`src/steps/ai_review/prompt.s2.md`、`prompt.s3.md`、`prompt.s4.md` 都有 "Do not comment on whether the whole set or section is too easy or too hard"（最後改動 `8bd04a8`）。新事件的 `prompt_hash`：s2 `b37ef7da…`、s3 `734919d1…`、s4 `f73a3028…`（舊事件沒記 `prompt_hash`，無法直接比對）
5. 舊結果：`qg-284` 的 `ai_review.json`（2026-11-17～18 產生）

## 新舊比較

### 評整份／整段難易度

| 題組 | 舊 | 新 |
|---|---|---|
| s2-volunteer-0001 | 1 則 finding（`null`／difficulty／info："…suggests the test is easy for its level"）＋ summary "makes the test easier than intended" | 0 |
| s3-study-0001 | 0 | 0 |
| s4-roman-0002 | 1 則 finding（`null`／difficulty／info："Several items are close to verbatim and fairly easy for Section 4"）＋ summary "the test is on the easy side for Section 4" | 0 |

新的三份 `ai_review.json` 全文搜尋 `easy`、`easier`、`too hard`、`difficult` 都沒有結果。

### 單題的難易度意見

| 題組 | 舊 | 新 |
|---|---|---|
| s2 q04 | trap／info："one of the easier word-mapping items"（措辭帶難易度） | 沒報 |
| s3 q09 | **difficulty**／info："noticeably easier than the others… little discrimination" | 改成 **other**／info："the only matching item with no competing suggestion… nothing tests whether the candidate is listening for the final decision"（不提「容易」，但是同一件事） |
| s4 q01 | trap／info：干擾字 'century' 很弱 | 沒報 |

`difficulty` 類：舊 1 則 → 新 0 則。帶難易度語氣的單題意見：舊 3 則 → 新 1 則（s3 q09 換了類別和說法）。

判斷：s3 q09 新說法是在講「這題沒考到聽最後決定」，屬於題目設計，不算評整份難易度，不違反 AC-3。但如果 Marsen 的目的是減少老師要處理的量，這類「答得出來、只是沒有干擾」的單題意見還是會出現，只是換了類別。要不要收掉，留給 review 01 提過的待決事項，這次不改指示。

### 其他差異

| | 舊 | 新 |
|---|---|---|
| finding 數（s2／s3／s4） | 5／4／4＝13 | 2／3／0＝5 |
| warn 以上 | 1（s2 consistency warn） | 0（全是 info） |
| warning_resolutions | 三套都是空的 | 三套都是空的 |

- **s2**：舊的 consistency warn（t3「after-school club 人數穩定」vs t9「homework club 砍半」可能被聽成同一個服務）新的沒報。稿子沒變，這是 AI 審稿每次結果不同，不是新指示造成的（新指示只改了難易度那條）。舊的已說「兩個答案都還成立」，記下來供參考。q02、q05 的 naturalness 併成一則整段 naturalness（"that's the only…" 句型太像為了排除選項而寫）＋ q05 other
- **s3**：新增 q04 evidence（證據句引的是 Owen 的提議，不是 Linda 的同意）、q10 other（選項 A「縮短」三次都被否決，可能靠規律排除）；舊的 q10 ambiguity、整段 naturalness、整段 other（逐題檢查清單）沒再報
- **s4**：新的 0 則 finding，summary 寫 "No problems found"。舊的 q09（水泥排放全歸給燃料，事實簡化）、q01 trap、整段 naturalness（數字寫成阿拉伯數字）都沒再報。s4 舊 4 則有 1 則是被禁止的整段難易度，其他 3 則消失是 AI 每次結果不同

### AC-2 順帶觀察

單題問題照樣報：s2 q05、s3 q04、q09、q10 都有針對單題的意見，新指示沒有讓 AI 把單題問題一起收掉。三套都沒有「答不出來或不用聽就答得出來」的題目，所以這次沒驗到 difficulty 類的正面案例；AC-2 不以這次結果判定。

## 花費（`qgen stats`，只算這次 3 次呼叫）

| 題組 | 輸入 | 快取寫 | 快取讀 | 輸出 | 估計費用 | 秒數 |
|---|---|---|---|---|---|---|
| s2-volunteer-0001 | 2 | 5,601 | 2,427 | 1,618 | $0.061 | 17.7 |
| s3-study-0001 | 2 | 5,883 | 2,427 | 2,215 | $0.074 | 22.9 |
| s4-roman-0002 | 2 | 5,507 | 2,427 | 2,305 | $0.074 | 23.2 |
| 合計 | 6 | 16,991 | 7,281 | 6,138 | $0.209 | 63.8 |

快取寫都是 5 分鐘（`cache_write_5m`），`claude_env` 為 `CLAUDE_CODE_PROMPT_CACHE_TTL=5m`。舊的審稿沒有用量紀錄，無法比較。

## 沒做的事

- 沒重跑 plan／script／blind／錄音；沒重組 `s1-tour-0002` 考卷、沒上傳。三套題組上游仍標過期，所以結論 `verdict` 不會因這次重跑變 `pass`
- 新結果只在本 worktree 的 `results/sets/`（不進 git）；`qg-284` 的原始題組沒動。要把新審稿帶進正式考卷，由 Marsen 決定要不要在 `qg-284` 照同樣方式重跑再用 `exam` 重組
