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
- **s4-bee-0001 作廢**：AI 審稿擋下 q02（ambiguity：「smaller ______」單複數都通），自動重寫一次還是擋。照 design 第 5 節判定是筆記問題，改主題檔那一列（commit 75e390b）、重抽 s4-bee-0002 通過。2026-11-30 把作廢的 `results/sets/s4-bee-0001` 移到 `results/void/s4-bee-0001`（`results/` 不進 git），避免 #278 或之後的用量統計把它當成可用的題組。

## 兩個 warn（不擋，隨成品帶走；給 #278 量產時處理）

- **s4-urban-0001 q04（trap）**：「Heat is also given off by ______ and air conditioners.」稿子裡講者也說工廠會放熱，填 factories 字面上也說得通，只靠和 air conditioners 並列才排除。建議 #278 前改 urban-heat `causes` 那一列，加「mainly / in city centres」這類限定字。
- **s4-volcano-0001 q01（difficulty）**：「plates of the earth's ______」不用聽也填得出 crust。建議改 volcano-hazards `prediction` 那一列，換掉固定搭配。

這兩列這張不改：改了要重抽重跑才驗得到，留給 #278（design R1、D7 精神：不手改稿子）。

## 要注意：題組名稱和 qg-accept 撞名

`--new` 自動取號時只看本 worktree 的 `results/sets/`。`s4-coral-0001`、`s4-memory-0001` 在 `qg-accept` 也有，是**不同的兩套**（qg-accept 那兩套是 undergraduate / public 情境）。和 `s1-car-0003` 同一類問題。之後把題組搬到同一個地方（或組卷）前要先改名，或讓 `--new` 取號看所有已產出的地方。

## 舊題組沒有過期（main 與分支比對）

把 `qg-accept` 的 `s4-coral-0001`、`s4-memory-0001` 和 `qg-284` 的 `s4-roman-0002` 複製到暫存資料夾，用 `origin/main`（暫時開的 worktree）和 `feat/314-next` 的程式＋題庫各跑一次 `status`（check_chain，用題組的快照）：

| 題組 | 情境 | main | 分支 |
|---|---|---|---|
| qg-accept s4-coral-0001 | undergraduate | planned：script、ai_review「prompt 已改」過期（#284 起就是這樣） | 同 main |
| qg-accept s4-memory-0001 | public | voiced，全部最新 | 同 main |
| qg-284 s4-roman-0002 | **public** | planned：script、ai_review「prompt 已改」過期（#284 起就是這樣） | 同 main |

- main 和分支結果一模一樣：這張沒有讓任何舊題組過期（design「會不會讓現有題組過期：不會」成立）。
- **`qg-284/s4-roman-0002` 也是 `public` 情境**（之前只記到 `s4-memory-0001`）。這兩套的 `public` 只剩在各自的快照裡；之後有人照 README 同步 `content.json` 再 `accept skeleton`（或 #317 的重新整理快照）時，會在題庫裡找不到這個情境。design 第 4 節同步補上。
- R4（題目卷多出另一個情境的段標題）：網站 `src/application/exam/paperView.ts:56` 只照每列的段標題查 `section_styles`，多出的鍵不會顯示（review-20261130-01 確認）。

## T5（主題檔人工檢查）

- **v1（14 組）**：以 T6 實跑結果代替：都撐得起 10 題、通過審稿；發現的筆記問題就是上面 bee（已修）和兩個 warn（留給 #278）。
- **新主題的 v2（11 組）**：2026-11-30 補人工檢查（review-20261130-01 第 5 節退回）。每列看三件事：冠詞或文法洩漏答案、一個字的答案不唯一（同義詞、副詞、形容詞都通）、不聽也填得出（固定搭配、常識）。132 列裡改了 49 列，只動那一列的 `label`、`template`，`field_id`、欄位池、段標題不變。

| 主題 / v2 | 改了幾列 | 看到的問題（改之前的句子 → 原因） |
|---|---|---|
| octopus-intelligence / camouflage | 6 | `lose an ____`（an 洩漏 arm）；`less than a ____`（second）、`a jet of ____`（water）、`animal ____ laws`（welfare）、`alter the ____ of its skin`（texture）不聽也填得出；`approaches from ____`（behind／above／below 都通） |
| bee-pollination / bee-communication | 2 | `in relation to the ____`（sun）、`the earth's magnetic ____`（field）不聽也填得出 |
| urban-heat / cooling-cities | 5 | `loss of ____ from their leaves`（water）、`painting roofs ____`（white）、`small weather ____`（stations）、`risk of ____ after storms`（flooding）不聽也填得出；`summer ____ use`（energy／electricity 都通） |
| ocean-energy / wave-power | 4 | `____ blowing across the sea`（wind）、`fresh ____`（water）、`damaged by a ____`（storm）不聽也填得出；`calm ____`（weather／conditions／seas 都通） |
| clock-history / time-at-sea | 4 | `by using the ____`（sun／stars 都通）、`clocks by the ____ at midday`（sun）、`lost only a few ____`（seconds）、`changes in ____ made the metal expand`（temperature）不聽也填得出 |
| infant-language / bilingual-children | 6 | `the language they speak ____`（best／well／fluently 都通）、`smaller at ____`（first／initially）；`at ____`（home）、`in old ____`（age）不聽也填得出；`learned at ____`（school／nursery）、`a good part of the ____`（day／week）都通 |
| consumer-choice / online-shopping | 4 | `the full ____`（price／cost）、`countdown ____`（clocks／timers）都通；`make a ____`（list）、`later ____`（returned）不聽也填得出 |
| gut-bacteria / early-life | 5 | `feed ____ bacteria`（good／helpful／healthy）、`less ____`（often／frequently）、`grow ____`（faster／bigger）、`born too ____`（early／soon）、`bacteria are ____`（unique／different）都通 |
| volcano-hazards / living-nearby | 4 | `Volcanic ____ … farming`（soil）、`clean ____`（water）不聽也填得出；`for ____`（generations／centuries）、`clouds of hot ____`（gas／ash）都通 |
| lighthouse-history / keepers | 5 | `wives and ____`（children）、`every two ____`（weeks）、`reach a ____`（school）、`recorded the ____`（weather）不聽也填得出；`sounded a ____`（horn／bell）都通 |
| space-debris / clean-up | 4 | `catch debris in a large ____`（net）、`the space ____`（station）、`reach the ____`（ground）不聽也填得出；`debris is often ____`（spinning／tumbling）都通 |

- 沒改、但 #278 第二輪要留意的：`ink_sense`（sense of smell／sight）、`weather_condition`（cloudy 等多個天氣形容詞）、`signal_method`（telegraph／radio）、`exit_device`（sail／engine）這類答案要靠講稿說死，由盲答和 AI 審稿把關。
- **不影響已跑的 14 套**：這 11 組 v2 沒有被任何一套用到（14 套用的是新主題的 v1 和現有三主題的 v2），而且每套都有 `content.json` 快照。複製 14 套到暫存資料夾用改後的題庫跑 `status`，14 套全部最新（盲答警示照舊）。

## T7

- `uv run pytest -q`：780 passed
- `uv run ruff check .`：All checks passed
- `git diff main --stat`：只有 `content/topics/`、`content/allocation.json`、`tests/`、`README.md`、`docs/314-…/`；`src/` 沒有改動；不含 `results/`、`notebooks/`
