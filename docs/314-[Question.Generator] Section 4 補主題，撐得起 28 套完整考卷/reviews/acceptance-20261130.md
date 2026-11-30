# 驗收紀錄：#314 Section 4 補主題（2026-11-30）

分支 `feat/314-next`（worktree `qg-314`）。T6 在 2026-11-27 跑到第 7 套撞到 5 小時用量上限中斷，2026-11-30 接著依序跑完。全部 `--text claude`、跑到 AI 審稿為止（不錄音、不打包，M5）。

## AC-3：14 套產生結果

| # | 題組 | 主題 / 情境 | 驗證 | 盲答警示 | 驗證擋下重寫 | 審稿擋下重寫 | AI 審稿 | 費用（換算 USD） |
|---|---|---|---|---|---|---|---|---|
| 1 | s4-octopus-0001 | octopus-intelligence / problem-solving | 過 | 1 | 1 | 0 | info ×4 | 0.43 |
| 2 | s4-bee-0002 | bee-pollination / colony-decline | 過 | 0 | 1 | 0 | info ×3 | 0.42 |
| 3 | s4-urban-0001 | urban-heat / causes | 過 | 0 | 0 | 0 | **warn ×1**、info ×3 | 0.39 |
| 4 | s4-ocean-0001 | ocean-energy / tidal-power | 過 | 0 | 1 | 1 | info ×3 | 0.64 |
| 5 | s4-clock-0001 | clock-history / early-clocks | 過 | 0 | 0 | 0 | info ×1 | 0.39 |
| 6 | s4-infant-0001 | infant-language / first-words | 過 | 0 | 1 | 0 | info ×3 | 0.41 |
| 7 | s4-consumer-0001 | consumer-choice / in-store | 過 | 0 | 0 | 0 | info ×5 | 0.36 |
| 8 | s4-gut-0001 | gut-bacteria / diet | 過 | 0 | 0 | 0 | info ×1 | 0.34 |
| 9 | s4-volcano-0001 | volcano-hazards / prediction | 過 | 0 | 1 | 0 | **warn ×1**、info ×2 | 0.39 |
| 10 | s4-lighthouse-0001 | lighthouse-history / engineering | 過 | 0 | 1 | 0 | info ×3 | 0.42 |
| 11 | s4-space-0001 | space-debris / the-problem | 過 | 0 | 0 | 1 | info ×4 | 0.58 |
| 12 | s4-coral-0001 | coral-reefs / reef-life（v2） | 過 | 0 | 1 | 0 | info ×4 | 0.45 |
| 13 | s4-memory-0001 | memory-sleep / ageing（v2） | 過 | 2 | 0 | 0 | info ×2 | 0.33 |
| 14 | s4-roman-0001 | roman-concrete / building-site（v2） | 過 | 2 | 0 | 0 | info ×3 | 0.46 |

- 重寫次數取自各套 `meta.json` 的 `retries.script`：「驗證擋下重寫」是第一份稿子被驗證擋、自動重寫；「審稿擋下重寫」是 AI 審稿報出對話問題後的重寫（ocean 兩種各 1，合計 2）。14 套共 9 次重寫。
- 14 套都到「AI 審稿完成」，最後一份稿子驗證都過；沒有一套停在「不打包」。
- 14 套合計 6.01 USD，加作廢的 s4-bee-0001 0.63，合計 6.64 USD；走訂閱 `claude -p`，這次沒撞到上限。
- **s4-bee-0001 作廢**：AI 審稿擋下 q02（ambiguity：「smaller ______」單複數都通），自動重寫一次還是擋。照 design 第 5 節判定是筆記問題，改主題檔那一列（commit 75e390b）、重抽 s4-bee-0002 通過。

## 兩個 warn（不擋，隨成品帶走；給 #278 量產時處理）

- **s4-urban-0001 q04（trap）**：「Heat is also given off by ______ and air conditioners.」稿子裡講者也說工廠會放熱，填 factories 字面上也說得通，只靠和 air conditioners 並列才排除。建議 #278 前改 urban-heat `causes` 那一列，加「mainly / in city centres」這類限定字。
- **s4-volcano-0001 q01（difficulty）**：「plates of the earth's ______」不用聽也填得出 crust。建議改 volcano-hazards `prediction` 那一列，換掉固定搭配。

這兩列這張不改：改了要重抽重跑才驗得到，留給 #278（design R1、D7 精神：不手改稿子）。

## 要注意：題組名稱和 qg-accept 撞名

`--new` 自動取號時只看本 worktree 的 `results/sets/`。`s4-coral-0001`、`s4-memory-0001` 在 `qg-accept` 也有，是**不同的兩套**（qg-accept 那兩套是 undergraduate / public 情境）。和 `s1-car-0003` 同一類問題。之後把題組搬到同一個地方（或組卷）前要先改名，或讓 `--new` 取號看所有已產出的地方。

## T5（主題檔人工檢查）

前一輪團隊沒留下 T5 的紀錄。這次以 T6 實跑結果代替：14 組 v1 筆記都撐得起 10 題且通過審稿；發現的筆記問題就是上面 bee（已修）和兩個 warn。新主題的 v2 筆記沒有實跑（design R2，M3 決定）。

## T7

- `uv run pytest -q`：780 passed
- `uv run ruff check .`：All checks passed
- `git diff main --stat`：只有 `content/topics/`、`content/allocation.json`、`tests/`、`README.md`、`docs/314-…/`；`src/` 沒有改動；不含 `results/`、`notebooks/`
