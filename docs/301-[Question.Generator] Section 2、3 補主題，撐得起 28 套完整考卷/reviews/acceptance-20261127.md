# 驗收紀錄：#301（2026-11-27，出題暫停）

**分支**：`feat/301-next`（worktree `qg-301`，rebase 到 origin/main `53daee8`）　**設計**：[design.md](../designs/design.md)

**狀態**：出題（AC-3）在開始前就被 Marsen 暫停（2026-11-27）。**一套都還沒出**，沒有呼叫 `claude -p`。不花額度的部分（T0～T6、T9）都做完了。

## 每條 AC

| AC | 結果 | 說明 |
|---|---|---|
| AC-1 主題數量 | 完成 | Section 2、3 各 14 個主題（現有 1 個＋新增 13 個），每個 2 個情境，一個 section 共 28 個情境 |
| AC-2 國家／Host | 完成 | 26 個新主題都是 `country: "GB"`、`host: "A"`；每個情境都抽得出骨架，Host 是英國口音（`tests/test_topics_s23.py`） |
| AC-3 每個新主題產生一套 | **暫停，0 / 26** | 見下面〈出題進度〉 |
| AC-4 原有測試全過 | 完成 | `uv run pytest -q` 639 passed（原本 574，加了 65 個）；`uv run ruff check .` 沒有問題 |

## 改了什麼

- **新主題檔（26 個）** `content/topics/`
  - Section 2：`museum-tour`、`sports-centre`、`nature-reserve`、`arts-festival`、`staff-induction`、`town-redevelopment`、`farm-park`、`theatre-tour`、`outdoor-centre`、`bus-network`、`campus-welcome`、`recycling-centre`、`charity-run`
  - Section 3：`food-waste-survey`、`work-placement`、`field-trip`、`marketing-case-study`、`children-reading`、`packaging-design`、`tourism-impact`、`literature-review`、`app-usability`、`oral-history`、`plant-growth`、`language-learning`、`dissertation-choice`
  - 每個情境的 `setting` 寫明聽眾、前半單選講什麼、後半配對的五樣東西。Section 2 每個情境各帶 `announce`（聽眾不同）
- **`volunteer-programme`**：`welcome-evening` 寫明配對是「五種志工工作」；`open-day` 改成配對「中心的五個空間最近的改變」，避開志工工作（design 現況第 2 點的撞題）
- **#299（T6）**：`src/steps/plan/prompt.s2.md`、`prompt.s3.md`
  - 第 33 行配對的 `plan` 說明：不再要求每題都點名排除一個選項，改成照陷阱欄寫
  - 加第 10 條：paraphrase 不點名其他選項；distractor 點名一個並排除，distractor 兩題以上時至少用兩種方式（review 建議 2 加的條件；只有 0～1 題時不准在 paraphrase 題點名來湊，決定紀錄 D15）（答案先說再排除、先排除再給答案、先說像別的再改口；S3 另有「一人提議另一人糾正」「同一人改變主意」），也不要每次用同一句轉折引出答案
- **測試**：
  - `tests/test_choice.py`：`skeleton_of` 照抽到的主題拿，不再用 `topics[0]`；「只有一個主題」改成「每個主題」；播報檢查不再寫死志工那句；新增 #299 指示檔的測試
  - `tests/test_locale.py`：第 115 行照 id 拿 `volunteer-programme`
  - 新增 `tests/test_topics_s23.py`：每個 section 至少 14 個主題、28 個情境；主題 id 第一個字不重複；說話者人數、國家 GB、Host A；Section 3 情境 id 不用 `customer_ages` 的鍵；56 個情境每個都抽得出骨架和選角
- **README**：〈Section 2、3〉的主題那條改成 14 個、怎麼指定主題與情境、新增主題的規則；配對題照陷阱欄寫（#299）、改了 plan 指示，舊題組會過期；〈新增或替換〉補一句
- **design**：決定紀錄加 D10～D14（Marsen 2026-11-27 核可 M1～M5），任務打勾

## T5 主題檔自檢（不花額度）

每個情境都對照了三件事：前半撐不撐得起 5 題單選、配對五樣東西是不是同一類、和同主題另一個情境或「不同套」清單有沒有撞。

- 同主題兩個情境的配對對象都不同。
- 跨主題有一組配對對象相近：「五份文獻／五個來源」（`children-reading` v1、`literature-review` v1），不同主題、不放同一套，保留。
- `app-usability` 原本兩個情境都配「五項功能」，review 建議 1 已修：`results` 改成「五類受測者遇到的問題」，design 表同步。
- `museum-tour` 的說話者角色原本寫「導覽員」，和 v2 電台公關對不上；review 建議 3 已改成「博物館的人員（導覽員或公關，看情境）」。
- `dissertation-choice`、`work-placement`、`literature-review` 是個人作業，原本照抄「年輕是同組同學」說不通；review 建議 4 已改：年輕的 A 是同系做過的學長姊（論文、實習）或同修這門課、各寫各的同學（期末報告），中年以上是導師。`dissertation-choice` `timeline` 前半改成截止日、字數、怎麼約指導老師，A 是學長姊或導師都說得通（D4）。
- 和 design 的不同：無。`field-trip`、`tourism-impact` 的情境 id 照 design 用 `planning`。

## 出題進度（AC-3、T7）

已出 0 套，`stats`：沒有呼叫，花費 0。

還沒跑的（全部 26 個，各用 v1）：

| Section 2 | 情境 | Section 3 | 情境 |
|---|---|---|---|
| museum-tour | guided-tour | food-waste-survey | planning |
| sports-centre | members-induction | work-placement | reflection |
| nature-reserve | visitor-briefing | field-trip | planning |
| arts-festival | radio-preview | marketing-case-study | choosing-angle |
| staff-induction | hotel-staff | children-reading | research-design |
| town-redevelopment | residents-meeting | packaging-design | brainstorm |
| farm-park | family-visitors | tourism-impact | planning |
| theatre-tour | backstage-tour | literature-review | choosing-sources |
| outdoor-centre | adult-weekend | app-usability | test-plan |
| bus-network | radio-announcement | oral-history | interview-plan |
| campus-welcome | international-students | plant-growth | method |
| recycling-centre | residents-talk | language-learning | survey-design |
| charity-run | runners-briefing | dissertation-choice | comparing-ideas |

恢復時從第一批 6 套開始（例如 S2 前 3 個＋S3 前 3 個）：`uv run python -m src run --new --topic <id> --variant <情境> --text claude`，跑到 AI 審稿完成就停。被擋時照 design 第 5 節的處理順序。

## #299 前後統計（T8）

還沒做：T7 沒有新題組可以統計。改之前的基準是 #299 留言那張表：40 題配對裡，先排除 24、後排除 14、沒排除 2。改了指示之後的統計，等 T7 出完再補。

## 會不會讓現有題組過期

- 加主題、改 `volunteer-programme` 的情境：不會，現有題組有 `content.json` 快照。
- 改 plan 指示（T6）：會。#301 之前出的 Section 2、3 題組（`s2-volunteer-0001～0003`、`s3-study-0001～0002`，在別的 worktree）plan 以下會標過期。這個 worktree 沒有題組，沒有實際跑 `status` 確認；照指紋鏈的設計（`prompt_hash("plan", section)`）是預期內的。已經合成的考卷成品不受影響。

## review 建議修正（2026-11-27，review-20261127-01 建議 1～4）

| 建議 | 修了什麼 | commit |
|---|---|---|
| 1 | `app-usability` `results` 的配對改成「五類受測者遇到的問題」，design 表同步 | `82fff59` |
| 2 | plan 指示第 10 條：distractor 兩題以上時才要求至少兩種方式；只有 0～1 題時不准在 paraphrase 題點名來湊（D15，指紋再變一次，影響範圍同 T6） | `b5473b4` |
| 3 | `museum-tour` 說話者角色改成「導覽員或公關，看情境」 | `0dd91c9` |
| 4 | `dissertation-choice`、`work-placement`、`literature-review` 的角色改成個人作業說得通；`dissertation-choice` `timeline` 前半配合 D4（D16） | 本表所在的 commit |

修完 `uv run pytest -q` 639 passed，`uv run ruff check .` 沒有問題。
