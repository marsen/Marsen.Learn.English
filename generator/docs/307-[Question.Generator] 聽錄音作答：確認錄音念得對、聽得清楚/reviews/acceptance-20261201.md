# 驗收紀錄：#307 聽錄音作答

- 日期：2026-12-01
- 分支：`feat/307-listen-answer`（worktree `qg-307`，rebase 到 origin/main `35b9f4d`，含 #308 的每步設定）
- design：`../designs/design-listen-answer.md`（決定紀錄：Marsen 2026-12-01）

## 用的是哪一套 s1-car-0003

| 位置 | 內容 | 用法 |
|---|---|---|
| `.team-worktrees/qg-accept/results/sets/s1-car-0003` | #284 驗收產生；t12～t14 是 8417263／8470263／"Seventeen, not seventy"，沒有 `read_as`，錄音一位一位念 | **複製**到 `qg-307/results/sets/`（`full.mp3` 用 `cmp` 確認一模一樣） |
| `.team-worktrees/qg-accept/results/exams/s1-car-0003`（＋另外三段 `s2-volunteer-0003`、`s3-study-0002`、`s4-memory-0001`、成品 `out/exams/s1-car-0003`） | 用上面那套 S1 合成的完整考卷，27.5 分鐘 | **複製**到 `qg-307/results/`，`exam.json` 的 `set_dir` 改指到複本 |
| `~/Repo/Marsen/Question.Generator/results/sets/s1-car-0003` | 另一套題組（駕照號碼 48215736） | **沒碰** |

Whisper 用 `QG_MIXED_PYTHON=/Users/marsen/Repo/Marsen/Question.Generator/speech/mixed/.venv/bin/python` 執行（只執行；跑完 `git -C ~/Repo/Marsen/Question.Generator status` 是乾淨的）。模型從本機快取讀（`Fetching 4 files` 是讀快取，1～2 千 it/s），沒有下載任何東西。

## 跑了什麼

```bash
export QG_MIXED_PYTHON=/Users/marsen/Repo/Marsen/Question.Generator/speech/mixed/.venv/bin/python
uv run python -m src listen results/sets/s1-car-0003 --asr-only          # 37 秒，30 輪
uv run python -m src listen results/exams/s1-car-0003 --asr-only         # 111 秒，83 輪
uv run python -m src listen results/sets/s1-car-0003 --text claude       # 沿用轉好的文字，問 AI 1 次
uv run python -m src listen results/exams/s1-car-0003 --text claude      # 沿用轉好的文字，問 AI 4 次（每段 1 次）
uv run python -m src stats results/exams/s1-car-0003
```

## AC-5 抓到的輸出

題組（`--asr-only` 就抓到，沒花 token）：

```
只轉文字、比對答案句（沒有問 AI）；warn 1 項、info 0 項；AI 覺得聽不懂的地方 0 處
warn C2 第 4 題  對話講到 17（號碼 8417263 的一段），錄音沒有照這一組念，聽不出來
       t14 3:00.7–3:13.3  稿：No, it's 8417263. Seventeen, not seventy, in the middle there. The pri
                          聽：No, it's 8-4-1-7-2-6-3. 17, not 70, in the middle there. The print's p
```

完整考卷（S2～S4 沒有 C 類誤報）：

```
聽錄音作答：40 題答錯 0 題；warn 2 項、info 0 項；AI 覺得聽不懂的地方 3 處
warn L2 第 10 題  聽錄音作答認為還有可能的答案：hotel leaflets
       s1-t28 6:49.1–7:00.7  …
warn C2 第 4 題  對話講到 17（號碼 8417263 的一段），錄音沒有照這一組念，聽不出來
       s1-t14 3:00.7–3:13.3  稿：No, it's 8417263. Seventeen, not seventy, in the middle there. The pri
                             聽：No, it's 8-4-1-7-2-6-3. 17, not 70, in the middle there. The print's p
聽不懂 s2-t2 8:58.5–9:19.1  The decade was heard as "early one nine seven zeros", which sounds as if it was read digit by digit instead of as "the early nineteen-seventies".
聽不懂 s3-t15 17:29.4–17:44.3  "I know, it's far too interesting to hide away" sounds like agreement … so "I know" does not fit (possibly "Oh no").
聽不懂 s3-t21 19:01.0–19:13.4  "As a length isn't the issue" is garbled; it was probably meant to be "Its length isn't the issue".
```

- 和 design 預料的一樣：AI 聽錄音作答第 4 題**答對** 8417263（每一位都念了，`heard_in: t12, t14`，信心 high），所以抓到靠的是 C2。
- 順帶抓到的：S2 t2 的 `1970s` 念成 one nine seven zeros，就是 #313 修的年份問題（這份考卷是 #313 之前錄的）。S3 兩句是 Whisper 或錄音的含糊，要人聽。
- S1 的 L2（q10 leaflets）是 #284、#310 驗收時 AI 審稿就提過的同一個問題，不是錄音問題。

## 結果

| AC | 結果 | 依據 |
|---|---|---|
| AC-1 AI 只拿題目卷和轉出的文字作答 | ✅ | `src/steps/listen/`：prompt 只有 `{{FORM}}`（沿用盲答的題目卷畫法）和 `{{HEARD}}`（`t12 B: <Whisper 聽到的>`）。`tests/test_listen.py::test_prompt只有題目卷和聽到的字` 確認沒有逐字稿每一輪原文、evidence、答案說明、答案字。實際的 prompt 在 `results/sets/s1-car-0003/listen/prompts/listen.md` |
| AC-2 答錯的題列出逐字稿、聽起來、第幾秒 | ✅ | `result.json` 每一筆的 `lines`：`turn`、`transcript`、`heard`、`start`、`end`、`at`（`3:00.7–3:13.3`）。秒數取自 `timing.json`；完整考卷是整份考卷的秒數。測試 `test_題組_結果寫在listen_其他檔案不動`（q02 答 62）、`test_完整考卷_…`（第 5 題 `s1-t20`） |
| AC-3 答案句逐句比對 | ✅ | C1（答案、拼字聽不到）、C2（號碼分組）、C3（整句漏字，info）。測試：日期 `17th of November`、電話 `07700 900614`、拼字 `W-I-T-T-E-R-S-H-A-M` 不誤報；52 聽成 62、拼字少一個 T 會報；s1-car-0003 原版報 C2 warn、#310 修好後的寫法（`84 17 263`）不報。實機完整考卷 40 題，C 類只有第 4 題 |
| AC-4 題組、完整考卷都能跑；結果存在資料夾，預覽頁看得到 | ✅ | 題組：`results/sets/s1-car-0003/listen/{heard,result}.json`；完整考卷：`results/exams/s1-car-0003/listen/`。兩個 `preview.html` 都多了「聽錄音作答」一段（表格、秒數連結 `qgSeek(…)`）。秒數連結按下去會跳到哪裡，由測試確認連結寫法；**實際用瀏覽器按沒有試過**，請 Marsen 打開 `results/sets/s1-car-0003/preview.html` 按 t14 的 3:00.7 |
| AC-5 s1-car-0003 抓得到第 4 題 | ✅ | 上面的輸出：題組和完整考卷都報 `warn C2 第 4 題`，t14 3:00.7–3:13.3 |
| AC-6 不改出題結果、原有測試全過、token 由 #295 記錄 | ✅ | 不登記 `meta.json`、不進 `set.json`，`plan`／`script`／錄音不動（測試比對資料夾所有檔案的雜湊：只多了 `listen/`、`events.jsonl`）；完整考卷不寫進各段題組資料夾（測試確認雜湊不變）。盲答 prompt 不變（抽出 `form_text` 共用，golden 測試全過）。預覽頁沒有結果時輸出不變（golden 測試＋新測試）。`uv run pytest`：1088 passed；`uv run ruff check .`：通過。用量記在 `events.jsonl`（`kind: listen`），`stats` 看得到，見下表 |

## 實際花的 token

模型 `claude-sonnet-5-5`（`[ai.steps.listen]`）。

| 呼叫 | 輸入 | 快取寫 | 快取讀 | 輸出 | 合計 | 估計費用 |
|---|---|---|---|---|---|---|
| 題組 s1-car-0003 | 2 | 3,167 | 0 | 996 | 4,165 | $0.018 |
| 完整考卷 S1 | 2 | 0 | 3,167 | 527 | 3,696 | $0.006 |
| 完整考卷 S2 | 2 | 3,110 | 0 | 798 | 3,910 | $0.016 |
| 完整考卷 S3 | 2 | 3,397 | 0 | 793 | 4,192 | $0.016 |
| 完整考卷 S4 | 2 | 2,935 | 0 | 524 | 3,461 | $0.013 |
| **合計** | | | | | **19,424** | **$0.068** |

和 design 的預估（一套 3.5～4.5k、完整考卷 14～18k）相符。S1 第二次問的 prompt 和題組那次一樣，吃到快取。

`stats results/exams/s1-car-0003` 的「整份考卷合計」listen 是 5 次、標「含 4 次重做」：因為題組那一次記在 S1 題組的 `events.jsonl`，完整考卷那 4 次記在考卷資料夾，`stats` 把每一步的次數大於 1 都叫「重做」。數字是對的，只是這個字眼不貼切，沒有改。

## 時間

Whisper 轉文字：一套 S1（30 輪）37 秒、完整考卷（83 輪）111 秒。AI 每次約 8 秒。

## review 後的修正（review-20261201-01 建議 1）

C1 拼字的兩個誤報已修（`src/core/listen.py`，不呼叫 claude、不跑 Whisper）：拼字的 Z 被 Whisper 寫成 `zed`／`Zed` 時當成 Z；拼字用點寫（`H. A. L. D. E. N.`）、名字又聽成同音別字時，聽到的字母和答案一樣就算聽到。測試 `test_拼字的Z念成zed_不誤報`、`test_拼字用點寫_名字聽成同音別字_不算聽不到`（拼錯照樣報 warn）。
