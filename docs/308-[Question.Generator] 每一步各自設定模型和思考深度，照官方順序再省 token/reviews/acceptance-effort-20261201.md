# 驗收紀錄（進行中）：#308 script effort、盲答／補答案換模型

**對象**：branch `feat/308-effort`
**環境**：Claude Code 2.1.333，`claude-opus-5-5`，`prompt_cache = "5m"`，1a 系統提示，訂閱方案
**計畫**：design §4。M 組＝script medium（預設，不帶 `--effort`）；L 組＝`[ai.steps.script] effort = "low"`

## 進度

| 額度 | 跑了什麼 | token |
|---|---|---|
| 1（12/01 04:05～04:37Z） | M S1#1（1a 驗證那套）、M S2#1、M S3#1、L S1#1、L S2#1、L S3#1、M S1#2 | 約 0.29M |

每個額度最多約 0.35M（Marsen：最多用一半），所以停在這裡，等下一個額度。剩下：M S2#2、M S3#2、L S1#2、L S2#2、L S3#2，盲答換模型 22 次，補答案重播。

每次跑前用 `ps` 確認沒有其他 `src run`、`claude -p` 在跑，一次只跑一套。L 組跑的時候 `qgen.toml` 暫時加上 `[ai.steps.script] effort = "low"`，跑完還原（沒有 commit）。

## 目前數字（只是中途，不下結論）

明細：[measure-effort.csv](measure-effort.csv)（`measure.py` 產生，只算 04:00Z 之後的事件）

| 組 | 題組 | 呼叫 | 總 token | script 輸出 | V 一次過 | B1 | 格式錯 | AI 審稿（只記錄） |
|---|---|---|---|---|---|---|---|---|
| M | S1#1 | 8 | 51,202 | 9,030 | 否（V11） | 0 | 0 | 停下 |
| M | S1#2 | 8 | 51,123 | 9,834 | 否（V9） | 0 | 0 | 停下 |
| M | S2#1 | 5 | 42,690 | 10,481 | 否（V11） | 0 | 0 | 過 |
| M | S3#1 | 4 | 34,298 | 8,944 | 是 | 0 | 0 | 過 |
| L | S1#1 | 5 | 34,499 | 7,624 | 否（V9） | 0 | 0 | 過 |
| L | S2#1 | 5 | 39,470 | 7,421 | 否（V11） | 0 | 0 | 過 |
| L | S3#1 | 5 | 38,937 | 5,680 | 否（V11） | 0 | 0 | 過 |

- effort 有生效：L 組每次 script 呼叫都帶 `--effort low`，第一份稿子的輸出比 M 組少（S1 4,726 對 5,900）；script 輸出合計 M 平均 9.6k、L 平均 6.9k（約 −28%）
- 總 token 還看不出來：S1 的差距主要是 M 組兩次都被 AI 審稿擋下（多 3 次呼叫），L S3 多一次 V11 重寫
- 1a review 建議 6：S2、S3 共 4 套（plan、script、blind、ai_review 的 s2／s3 指示檔）格式錯誤 0；choice_fix 這 4 套都沒有觸發，還沒看到
