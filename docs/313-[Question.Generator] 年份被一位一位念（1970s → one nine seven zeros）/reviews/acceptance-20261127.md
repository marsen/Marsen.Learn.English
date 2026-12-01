# 驗收紀錄：#313 年份照英語習慣念（2026-11-27）

分支 `feat/313-next`（rebase 到 origin/main 4d419a9，含 #310、#301、#292）。不呼叫 AI；錄音在複本上重錄。

## 每條 AC

| AC | 結果 | 依據 |
|---|---|---|
| AC-1 念法 | 通過（試聽待 Marsen） | `tests/test_spoken_years.py`：1970 nineteen seventy、1970s nineteen seventies、2005 two thousand and five、2010 twenty ten（design 決定）、1905 nineteen oh five、1900 nineteen hundred、1066 ten sixty-six；複本重錄見下方 |
| AC-2 判斷條件、不誤傷 | 通過 | 條件寫在 design〈什麼算年份〉、README〈號碼的念法〉；測試涵蓋 5218、1205（It's／Was that／Room／number）、3417、a total of 1500、£1970、1,970、1970.5、12000、19700、電話、1234-5678；#250、#310 原有測試不動、全過；V26 對年份不再要求 `read_as` |
| AC-3 盤點 | 通過 | 44 套 1211 句，改前改後 `prep`／`say_numbers(prep())` 只差 2 句（下表），其他 1209 句一字不差 |
| AC-4 測試 | 通過 | 新檔 `tests/test_spoken_years.py`（年份、年代、提示字、月份季節、範圍、不受影響的數字、`read_as` 優先）；`tests/test_speech_check.py` 加 2 個；`tests/test_read_as.py` 加 2 個 |

## 全量比對（T4）

掃 `Question.Generator/results/sets`（31）、`qg-accept/results/sets`（9）、`qg-284/results/sets`（4），每一句用 origin/main 和本分支的 `prep`（帶各輪 `read_as`）比：

| 題組 | 輪次 | 改前送進引擎 | 改後送進引擎 |
|---|---|---|---|
| s2-volunteer-0003（qg-accept） | t2 | …Until the early **one nine seven zeros**, local children aged 5 to 11… | …Until the early **nineteen seventies**, local children aged 5 to 11… |
| s3-study-0001（qg-284） | t22 | …studies we rely on are from the **one nine nine zeros**, before laptops… | …studies we rely on are from the **nineteen nineties**, before laptops… |

錄音檢查比對用的字（`check.words()`）另外多差 1 句：qg-284 `s4-roman-0002` t10 `around 1,450 degrees`，從 one four five zero 變 fourteen fifty。`words()` 先去掉千分位逗號，再進 `prep` 時 `around` 被當成年份提示字。稿子和 Whisper 寫的字走同一個 `words()`，兩邊一起變，檢查結果不變；送進引擎的文字沒變。

## 複本重錄（T5）

兩套複製到 scratchpad（`results/` 原檔不動），`speak --asr`（混用模型，語音快取從 qg-accept、qg-284 複製過來）：

| 題組 | 段數 | 重念 | 聲音 | Whisper 檢查 |
|---|---|---|---|---|
| s2-volunteer-0003 | 31 | 1（t2 第二句） | bf_isabella（Kokoro） | ok，漏字 0 |
| s3-study-0001 | 39 | 1（t22） | breeze-us-f-middle-1 | ok，漏字 0 |

其他段落全部命中快取，念法不變。Whisper 兩句都寫成 `1970s`、`1990s`；改前也是這樣寫，所以檢查分不出改前改後，要靠人聽。

### 試聽

| 題組 | 試聽頁 | 時間點 |
|---|---|---|
| s2-volunteer-0003 | `/private/tmp/claude-501/-Users-marsen-Repo-Marsen-Marsen-Learn-English/a3f8b5a4-2ff5-427b-9d25-9dfeb5c398f1/scratchpad/s313/sets/s2-volunteer-0003/preview.html` | t2 1:04～1:25；年份在第二句開頭「Until the early…」，約 1:15 |
| s3-study-0001 | `/private/tmp/claude-501/-Users-marsen-Repo-Marsen-Marsen-Learn-English/a3f8b5a4-2ff5-427b-9d25-9dfeb5c398f1/scratchpad/s313/sets/s3-study-0001/preview.html` | t22 4:44～4:58；年份約 4:49 |

改前對照（原錄音，時間點相同）：`qg-accept/results/sets/s2-volunteer-0003/preview.html`（t2 1:04～1:25）、`qg-284/results/sets/s3-study-0001/preview.html`（t22 4:44～4:59）。

## 還沒做

- 正式題組重錄（qg-accept 的 s2-volunteer-0003、qg-284 的 s3-study-0001：`run <set> --from speak --force`）和重組 3 份完整考卷（s1-car-0003、s1-tour-0002、exam-284-s134）：等本分支合併、Marsen 試聽通過後做。複本的 `audio/` 可以直接用，但正式題組在各自的 worktree 重錄比較乾淨。

## review-20261127-01 後的修正（2026-11-27）

| 項目 | commit | 改了什麼 |
|---|---|---|
| 必須修正：沒有提示字的範圍 | 9edae85 | `1914 to 1918`、`1914 and 1918`（差不到 100）也算範圍；`miss_rate("the war (1914–1918) ended", "the war 1914 to 1918 ended")` 從 0.5 變 0 |
| 建議：連字號單獨不算 | 8b00449 | 沒有其他證據時只認 en dash、括號；`Reference 1990-1995`、`Order 2010-15`、`the war of 1914-18` 照舊一位一位念 |
| 建議：列舉接下去 | 2cc5981 | `YEAR_LINK` 加逗號、`or`：`In 1914, 1915 and 1916` 三個都念年份；`Rooms 1205, 1206 or 1207` 不受影響 |
| 驗收紀錄補 `check.words` 多差的句子 | 本 commit | 見〈全量比對〉 |

改完重跑全量比對：送進引擎的文字（`prep`、`say_numbers`）仍只差盤點的 2 句，而且和複本重錄時送進引擎的文字一字不差，**不用重錄**，試聽頁和時間點不變。`check.words` 仍只多差 s4-roman-0002 t10。

## 測試

- `uv run pytest -q`：736 passed（本分支新加 66 個：test_spoken_years 62、test_speech_check 2、test_read_as 2）
- `uv run ruff check .`：All checks passed

## 2026-12-01 Marsen 選 B（保守規則）後的修正

review-20261127-02 退回兩條放寬規則後，Marsen 選 B：退回第一版保守規則 + review-20261127-01 必須修正那項。

| 項目 | 處理 |
|---|---|
| 沒有提示字的「X to／and Y」範圍（9edae85） | `prep` 不用；只留給 `check.words`（`say_years(text, loose=True)`），review-20261127-01 必須修正的 `the war (1914–1918)` 對 `1914 to 1918` 漏字仍是 0 |
| 逗號、or 接下去的列舉（2cc5981） | 移除，`YEAR_LINK` 回到 to／and／until |
| 連字號單獨不算範圍（8b00449） | 保留（收緊，不放寬） |

`Rooms 1205 to 1210`、`In 2005, 1847 members joined` 的 1847、`in 1914 or 1205` 的 1205 都照舊一位一位念；電話、證件號碼、金額不變（測試見 `tests/test_spoken_years.py`）。

重跑全量比對（同一支盤點腳本，origin/main 對本分支，不呼叫 AI、不重錄）：44 套 1211 輪，`prep`／`say_numbers(prep())` 仍只差 s2-volunteer-0003 t2、s3-study-0001 t22 兩句，和複本重錄送進引擎的文字一樣，試聽頁不變；`check.words` 差 3 句（多的仍是 s4-roman-0002 t10）。

## review-20261201-03 後的修正（2026-12-01，Marsen 選 A 照審查修法）

| 項目 | 處理 |
|---|---|
| 必須修正：`check.words` 稿子那邊也用 loose | `miss_rate` 的稿子那邊改 strict（跟 `prep` 念法一致）；聽到的字 strict、loose 各算一次取低的。`Rooms 1205 to 1210` 對 `1-2-0-5 to 1-2-1-0`、one two zero five…：0；`The numbers are 1205 and 1207`、`Tickets 1001 to 1050` 對一位一位的英文字：0；對 twelve oh five to twelve ten：0.5（抓得到）；`(1914–1918)` 對 `1914 to 1918`、對 nineteen fourteen…：0；第 1 輪整句重現：0 |
| 第 1 輪重現 `the war of 1914-18` 對 `the war of 1914 to 1918` | 現在漏字 0.333，**是預期**：連字號單獨不算範圍後 `prep` 一位一位念，Whisper 寫成 `1914 to 1918` 表示引擎沒照稿念。第 1 輪那句重現已不適用，不是回歸 |

只動比對端，`prep`、`read_as`（V26）不變。重跑全量比對：44 套 1211 輪，`prep` 仍只差那 2 句，`check.words`（稿子那邊）差 3 句，同前。

測試：`uv run pytest -q` 923 passed（rebase 到 origin/main 後；上面 736 是 rebase 前的數字），相關三檔 test_spoken_years、test_speech_check、test_read_as 共 113 個；`uv run ruff check .` All checks passed。
