# 驗收紀錄：#284 2026-11-26 加的 AC-A～AC-I

- 日期：2026-11-26（台北時間 06:41–07:31）
- 程式：`feat/278-full-paper`，驗收時在 `48a1370`（之後只加這份紀錄）
- 驗收環境：`~/Repo/Marsen/.team-worktrees/qg-accept`（detached），`QG_MIXED_PYTHON` 指主目錄的混用模型環境；文字用 `claude -p`（`--text claude`）
- 執行紀錄：`qg-accept/accept-logs2/`（`timeline.txt` 是每一步的起訖時間；`*-quota-fail.*` 是 05:39 第一次開跑時額度用完的紀錄，四段都停在 plan，沒產出東西）
- 設計：`designs/design-locale-host.md`

## 成品（給 Marsen 聽）

- 完整考卷預覽頁：`qg-accept/results/exams/s1-car-0003/preview.html`
- 成品：`qg-accept/results/out/exams/s1-car-0003/set.json`、`audio.mp3`（40 題、27.5 分鐘、3.0、過 `exam.schema.json`；錄音快取 144／144 命中，ASR 沒有標出問題）
- 四段題組：`s1-car-0003`、`s2-volunteer-0003`、`s3-study-0002`、`s4-memory-0001`（`qg-accept/results/sets/`，各有 `preview.html`）

## 逐條結果

| AC | 結果 | 證據 |
| --- | --- | --- |
| A 國家 | ✅ | 19 個主題都標 `country: GB`；情境可蓋過；沒寫國家用 Host 口音反推（`tests/test_locale.py`）。四段骨架都是 `locale: {"country": "GB", "host": "A"}` |
| B Host | ✅ | 主題 `host: A`：S1 櫃台、S2 協調員、S3 導師（中年 Dr Fairley，t1 由 A 開口）、S4 講師 |
| C 口音 | ✅ | Host 全是 en-GB；S1 客人是 en-US（`breeze-us-m-young-3`，同一個種子 20261126 上次是兩個美國口音）。`tests/test_section1_unchanged.py` 50 個種子的 A 都是 en-GB |
| D 用詞 | ✅ | S1 美國客人：t10「my cell phone... sorry, my mobile, as you'd say」、t16「it's a vacation... a holiday, I mean」；英國店員一路用 mobile、driving licence、holiday |
| E 拼法 | ✅ | V23 擋另一國拼法（題目卷＋逐字稿），單選配對的 plan 也查。四段新稿 0 個。拿同一張表檢查上一輪的題組：`s1-car-0002` t28 traveling、`s2-volunteer-0001` 題目卷三題的 center，都會被擋 |
| F 選項排除 | ✅（改了兩次） | 第一次只改「plan 只點名一個」：`s2-volunteer-0002` 的 plan 有照做，但稿子用別的說法把第二個也否定掉（"The building itself hasn't changed"），AI 審稿說 "distractors are set up and knocked down in the same way every time"。第二次（`48a1370`）規定不點名的也不能用別的說法否定。`s2-volunteer-0003`：5 題都只點名一個，另一個完全沒提（AI 審稿：「either explicitly rejected … or ruled out by statements like 'the one remaining job'」）；`s3-study-0002` 也是 |
| G S1 審稿指示 | ✅ | `ai_review/prompt.md` 加了 #292 那句；`s1-car-0003` 的 AI 審稿沒有評整份難易度的意見；釘住的雜湊改成 `237cc354e2679cf0` |
| H README | ✅ | 〈換掉完整考卷其中幾段〉、〈在新的 git worktree 錄音〉、〈國家、Host、用詞、拼法〉；README、`exam` 輸出、預覽頁、`cli` 說明拿掉「#282 合併前不得上傳／草案」 |
| I 重新產生並合成 | ⚠️ | 四段都產生、錄音、合成完成。**盲答還是四段都 10／10**，見下面〈盲答〉 |

## 每一段的數字

AI 步驟秒數是 `claude -p` 回覆時間；「重寫」是驗證沒過的自動重寫（`retries.script`）。

| 段 | 題組 | plan | script（含重寫） | blind | ai_review | 重寫 | 被擋 | 盲答 | AI 審稿 | 錄音 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| S1 | s1-car-0003 | 24s | 80+24s | 7s | 35s | 1（V9 缺 70） | 0 | 10/10（q10 多列 hotel leaflets、a leaflet） | 有疑慮 | 7.9 分，882s |
| S2 | s2-volunteer-0003 | 60s | 61s | 6s | 26s | 0 | 0 | 10/10 | 通過 | 5.8 分，85s |
| S3 | s3-study-0002（第二次） | 45s | 69+28+26s | 6s | 24s | 2（V1 證據少題號、V11 間距） | 0 | 10/10 | 通過 | 7.4 分，621s |
| S4 | s4-memory-0001 | 12s | 75+26s | 6s | 20s | 1（V11 間距） | 0 | 10/10 | 通過 | 6.2 分，606s |

全卷結論 `needs_human`，只來自 S1：AI 審稿 warn q04，駕照號碼寫成 8417263，錄音逐位念時「Seventeen, not seventy」聽起來對不上（念法問題，跟 #250 同類，不是這張的範圍）；info q10 "I picked one up" 可能讓人寫單數 leaflet。

### 中途重來的（照「每步最多重試約 2 次」）

- **S2**：第一套 `s2-volunteer-0002` 驗證重寫 2 次後過了，AI 審稿擋一次自動重寫，再驗證 V11 沒過就停（額度用完）。`--from script --force` 重跑一次通過，但盲答 10/10、AI 審稿指出「像在念選項」→ 改了 AC-F 的指示。`--from plan --force` 再跑，稿子 V11 差 1 個字就停：`retries.script` 已經是 4，`--force` 不會歸零，所以沒有自動重寫。改用 `run --new` 另開 `s2-volunteer-0003`，一次通過。
- **S3**：第一次 `s3-study-0002` 通過，但之後改了 `plan/prompt.s3.md`，錄音時被標成「plan 過期」，照新指示 `--from plan --force` 重做。

## 盲答（AC-I「盲答不再 10 題全對」）

沒做到，而且照現在的盲答做法做不到：盲答是讀**逐字稿**作答（`blind/prompt.md`：「Fill in each numbered blank using ONLY what is said in the transcript」），答案唯一時本來就該 10／10。上一輪和這一輪的八套題全都 10／10、幾乎都 high confidence。「像在念選項」要看的是稿子怎麼排除錯選項，這一輪改看 plan 的 `design` 和 AI 審稿（見 AC-F）。

要量「不用聽也猜得到」，需要另一種盲答：只給題目卷、不給逐字稿，猜對的比例應該接近亂猜（三選一約 33%）。這是新功能，沒在這張做，建議另開。

## 發現的問題（沒修）

1. `run --from plan --force` 不會把 `retries.script` 歸零：同一套題重做過幾次之後，新稿子驗證沒過也不會自動重寫，直接停。要嘛 `--force` 從 plan 重來時歸零，要嘛 README 寫明改用 `run --new`。
   - **已修**：#297（`f76696d`）讓 `--force` 重做時那一步和之後的重寫次數歸零；手動模式重做後貼稿套用也是 0（#297 review 後補）。
2. 盲答 10／10 量不出「猜得到」（上一節）。
3. S1 的號碼念法（q04）：稿子寫成連續數字，靠「Seventeen, not seventy」的陷阱要分組念。
4. 錄音快取每個 worktree 各一份（README 已寫明）。
