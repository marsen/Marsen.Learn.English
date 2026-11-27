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

## 測試

- `uv run pytest -q`：725 passed（本分支新加 55 個：test_spoken_years 51、test_speech_check 2、test_read_as 2）
- `uv run ruff check .`：All checks passed
