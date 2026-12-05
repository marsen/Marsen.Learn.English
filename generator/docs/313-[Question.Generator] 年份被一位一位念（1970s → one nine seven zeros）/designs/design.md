# Design: 年份照英語習慣念（接續 #250、#310）

**來源**：issue #313 的驗收條件（判級 `build`：不寫 spec，要寫 design）

| 編號 | 驗收條件 |
|---|---|
| AC-1 | 年份照英語習慣念：`1970` → nineteen seventy、`1970s` → nineteen seventies、`2005` → two thousand and five、`2010` → twenty ten（或 two thousand and ten，design 決定） |
| AC-2 | 怎麼判斷是年份（前後文、`in`／`since`／`s` 結尾、範圍）寫清楚，不誤傷電話、證件號碼、金額（#250、#310 的念法不變） |
| AC-3 | 盤點現有題組有多少句受影響 |
| AC-4 | 有測試涵蓋年份、年代、和不該受影響的數字 |

## 現況與問題

### 文字處理在哪

`speech/common/spoken.py` 的 `prep(text)`（#250）：送進語音引擎前把逐字稿改成口語，逐字稿不動。順序是拼字 → 電話 → **4 位以上純數字一位一位念**（`(?<![\d£$.,])\d{4,}(?![\d,.]\d)`）→ 金額。非 Kokoro 的聲音之後再經 `say_numbers` 把剩下的阿拉伯數字改成英文字。

年份是 4 位數，被第三條規則吃掉：

| 逐字稿 | 現在送進引擎 |
|---|---|
| `Until the early 1970s` | Until the early one nine seven zeros |
| `in 2005` | in two zero zero five |
| `from 1914 to 1918` | from one nine one four to one nine one eight |
| `1990-1995` | one nine nine zero-one nine nine five |

（用 main 的 `prep`／`say_numbers` 實跑的結果。）

**錄音檢查抓不到**：`speech_check.json` 裡 s2-volunteer-0003 那一段送進引擎的是 `one nine seven zeros`，Whisper 寫成 `1970s`，比對時兩邊都走 `prep`，又都變回 one nine seven zero，所以 `ok: true`。這類念錯只有人聽得出來。

### #310 的 `read_as`（分支 `feat/310-next`，還沒合併）

#310 在 `prep` 加了第二個參數 `read_as`，讓稿子逐輪寫「號碼 → 數字分組」（`{"8417263": "84-17-263"}`），`prep` 最先套用；新增 `LONG_NUMBER` 常數（就是上面那條 4 位以上的 regex），`src/core/read_as.py` 的 V26 用它找「4 位以上的獨立號碼」，前後兩輪講到的兩位數是號碼的一段時要求寫 `read_as`（Section 1 擋、Section 2～4 警示）。#310 design 的決定紀錄已經提到 `1970 旁邊講 seventy` 會誤觸 V26。

### 盤點（AC-3）

掃了 44 套、1211 句（`Question.Generator/results/sets` 31 套、`qg-accept/results/sets` 9 套、`qg-284/results/sets` 4 套），找所有 4 位以上的獨立數字（電話、金額不算）：

| 題組（位置） | 輪次 | 原文 | 現在念成 | 改後 |
|---|---|---|---|---|
| s2-volunteer-0003（qg-accept） | t2 | Until the early **1970s**, local children… | one nine seven zeros | nineteen seventies |
| s3-study-0001（qg-284 版） | t22 | …the studies we rely on are from the **1990s**, before laptops… | one nine nine zeros | nineteen nineties |

**2 套、2 句**，都是年代（`s` 結尾）。錄音檢查比對用的字（`check.words`）另有 1 句會變：qg-284 `s4-roman-0002` t10 `around 1,450`（先去千分位逗號，`around` 被當提示字），稿子和 Whisper 兩邊一起變，不影響檢查結果，送進引擎的文字不變。兩句的 `speech_check` 都是 `ok`（見上一節）。qg-accept 的 s3-study-0001 是另一版稿子，沒有年份。

用到這兩套的完整考卷：qg-accept `exams/s1-car-0003`（含 s2-volunteer-0003）、qg-284 `exams/s1-tour-0002` 和 `exams/exam-284-s134`（含 qg-284 的 s3-study-0001）。

其他 4 位以上的數字共 24 處，全是 Section 1 的證件、會員、報案號碼（5218、7416、7216、38165、8417263…），**沒有一個落在 1000～2099**，前面也沒有年份的提示字（都是 `it's`、`is`、`Was that`、`number is`）。所以下面的規則對它們一個都不會動。

測試樣本 `tests/fixtures/*` 沒有年份。主題庫 `content/` 也沒有。之後 Section 2～4 講稿（歷史、演講）會常出現。

## 做法

### 年份交給程式判斷，不用 `read_as`

| 做法 | 結論 |
|---|---|
| A. `prep` 自動判斷年份，照年份念 | **採用** |
| B. 稿子用 #310 的 `read_as` 寫年份（`{"1970": "19-70"}`） | 不用。`read_as` 的分組會念成 `nineteen, seventy`（組間有逗號停頓），`1970s` 的 `s` 也接不上；要擴充成 `"year"` 之類的新寫法才行 |
| C. 稿子直接把年份寫成英文字 | 不用。逐字稿和題目卷（網站給老師看、答案可能是年份）要寫數字 |

不用 B 的主要理由：

- **年份不是陷阱**，沒有訊號能讓程式檢查「該寫沒寫」。#310 的 V26 靠「旁邊講到 seventeen」才知道要分組；年份沒有這種線索，寫不寫全靠 AI 記得，漏了也擋不下來。
- 要 AI 寫就得改 Section 2～4 的寫稿指示，`prompt.s4.md` 等指紋一改，現有題組的 script 全部過期。
- 年份念法是固定規則（英語本來就這樣念），交給程式最穩，AI 不用知道。

`read_as` 仍然排在最前面套用（#310 的順序不變），所以萬一程式把某個號碼誤判成年份，稿子還是可以用 `read_as` 蓋過去（見下方 V26 一節）。

### 什麼算年份（AC-2）

只看 **4 位數、1000～2099**、前後不接數字、`£`、`$`、小數點、千分位逗號（跟 `LONG_NUMBER` 同一組前後條件）。電話在年份之前就已經換成英文字，碰不到。符合下面任一條才當年份，其他照舊一位一位念：

| 條件 | 例子 | 不算的例子 |
|---|---|---|
| ① 年代：個位是 0，後面接 `s` 或 `'s` | `1970s`、`the 1800s`、`1990's` | `1975s`（個位不是 0） |
| ② 前面緊接時間的字（不分大小寫） | `in`、`since`、`until`、`till`、`by`、`from`、`before`、`after`、`during`、`between`、`around`、`circa`、`c.`、`year`、`early`、`mid`、`mid-`、`late` | `It's 1205`、`Was that 1205?`、`number 1205`、`Room 1205` |
| ③ 前面是月份或季節（中間可以有日期、`of`、逗號） | `May 2010`、`3 May 2010`、`May 3rd, 2010`、`the summer of 1969`、`autumn 2004` | `a total of 1500`（`of` 前面不是月份季節） |
| ④ 範圍：已經判成年份的後面接 `-`、`–`、`to`、`and`、`until` 再接數字；或兩個 4 位數用 `–`（en dash）連起來，或括號裡用 `-` 連起來，後面比前面大、差不到 100（2026-12-01 定案，見決定紀錄） | `from 1914 to 1918`、`between 1914 and 1918`、`in 1914 to 1918`、`1914–1918`、`(1914-18)`、`from 1990-1995` | `1234-5678`（差超過 100）、`Reference 1990-1995`、`Order 2010-15`（沒有提示字時，連字號單獨不算）；`Rooms 1205 to 1210`、`1914 to 1918`（沒有提示字、用 to／and 連）；`In 2005, 1847 members`、`in 1914 or 1205`、`In 1914, 1915 and 1916` 的第二個以後（逗號、or 不接） |

刻意不做的：

- **沒有提示字的年份**（`2010 was a hard year`、`a 2010 report`）不判，維持現在的一位一位念。不比現在差；要判就得猜，容易誤傷號碼。之後真的常出現再補提示字。
- 兩位數年代（`the '70s`、`the 70s`）不在本張：`prep` 本來就不動 2 位數，引擎自己念。

為什麼是「要有證據才算年份」，不是「1000～2099 都算，除非像號碼」：證件號碼是 Section 1 的答案，念錯就是題目錯；年份念錯只是不自然。所以寧可漏判年份，也不要誤判號碼。

### 怎麼念（AC-1）

新函式 `year_words(n)`，沿用 `spoken.py` 現有的 `number_words`：

| 年份 | 規則 | 念法 |
|---|---|---|
| `x00y`（1000～1009、2000～2009） | 當一般數字（英式加 and） | `2000` two thousand、`2005` two thousand and five、`1000` one thousand |
| 後兩位是 00 | 前兩位 + hundred | `1900` nineteen hundred、`1800` eighteen hundred |
| 後兩位是 01～09 | 前兩位 + oh + 個位 | `1905` nineteen oh five |
| 其他 | 前兩位 + 後兩位 | `1970` nineteen seventy、`1066` ten sixty-six、`2010` **twenty ten**、`2024` twenty twenty-four |

年代（`decade=True`）：念法最後一個字變複數，`-y` → `-ies`，其他加 `s`：`1970s` nineteen seventies、`1900s` nineteen hundreds、`2000s` two thousands、`2010s` twenty tens、`1800s` eighteen hundreds。

範圍：兩邊都照年份念，連接一律念 `to`（`between … and …` 保留原本的 `and`）；後面只寫兩位時補成完整年份：`1914–18` → nineteen fourteen to nineteen eighteen。

`2010` 念 twenty ten：2010 年以後的英式說法以 twenty ten、twenty twenty-four 為主，也比較短；2000～2009 沒有這種說法，用 two thousand and five。

### 接進 `prep`

`prep` 多一步 `say_years(text)`，放在**電話之後、4 位以上逐位念之前**：

```
read_as（#310）→ 拼字 → 電話 → 年份（#313）→ 4 位以上逐位念 → 金額
```

- 換成英文字之後，後面的逐位念和 `say_numbers` 都碰不到年份。
- `read_as` 在最前面，寫了 `read_as` 的號碼已經是英文字，年份規則碰不到，所以 `read_as` 可以蓋過年份判斷。
- 金額（`£1970`）、千分位（`1,970`）、小數（`1970.5`）被前後條件排除。
- 沒有年份的句子結果一字不差：#250、#310 的測試不動，要全過。

錄音端（`mixed/make_audio.py` 的 `Segment`、`kokoro/make_audio.py` 的 `say_turn`、`timeline`）都只呼叫 `prep`，不用改。mixed 依句號切段，提示字和年份在同一句，不會被切開。

### 錄音檢查（`check.words`）

`words()` 在呼叫 `prep` 之前會先把 `數字-數字`、`數字 數字` 接成一串（給電話用），`1914-1918` 會被接成 `19141918`，再被當成 8 位號碼一位一位念。而 Whisper 聽到 nineteen fourteen to nineteen eighteen 多半寫 `1914 to 1918`，兩邊對不上、會白白重念。

改法：`words()` 最前面先跑一次 `say_years`，再做原本的接數字。稿子和聽到的字走同一個 `words()`，兩邊一致（2026-12-01 後，聽到的字另外用放寬規則再算一次取低的，見決定紀錄 review-20261201-03 那列）：

| 稿子 | Whisper 寫 | 比對 |
|---|---|---|
| `the early 1970s` | `the early 1970s` 或 `the early nineteen seventies` | 都變 nineteen seventies，漏字 0 |
| `1914-1918` | `1914 to 1918` | 都變 nineteen fourteen to nineteen eighteen，漏字 0 |

改完後錄音檢查也比較能抓到年份念錯：引擎如果還是念 one nine seven，Whisper 寫出來會變成字或號碼，跟 nineteen seventies 對不上。

### 跟 #310 V26 接起來

年份不會再一位一位念，V26 不該再為年份要求 `read_as`。`src/core/read_as.py`（#310 新增）裡：

- **「該寫沒寫」檢查**：找號碼前先跑 `say_years`，年份不算長號碼。`since 1970 … seventy years` 不再觸發 V26。
- **格式檢查**（`read_as` 的號碼要出現在這一輪）：照原樣，年份也算。這樣萬一號碼被誤判成年份，稿子仍能寫 `read_as` 蓋過去，不會被格式檢查擋。

需要改 `read_as.py`，所以這張要在 #310 合併後才開始實作（見任務 T0、待 Marsen 決定第 1 項）。

### 開發原則檢查

- 最小改動：`prep` 多一行、`check.words` 多一行、V26 多一行；不改 script 格式、不改 prompt、不加步驟。
- 簡單設計：年份規則只用標準函式庫，沿用 `number_words`；只認有證據的年份，不做 2 位數年代、不做沒有提示字的年份。
- 測試：新規則放新的測試檔，不改 #250、#310 的測試。

## 會不會讓現有題組過期

| 改的地方 | 現有題組 |
|---|---|
| prompt（寫稿、審稿、盲答） | 不改，指紋不變 |
| `prep`、`check.words` | 錄音的指紋用錄音檔內容算（`meta.audio_fingerprint`），不看程式，**不會自動過期**。要重錄才會變；mixed 的語音快取用送進引擎的文字當鍵，只有含年份的段落會重念 |
| V26 | 驗證指紋只看 plan／script／paper，不過期；只會少報警示 |

要重做的只有盤點的 2 套：重錄 → 重新打包 → 重組 3 份完整考卷（任務 T5）。不花 AI 額度。

## 任務

- [x] T0：等 #310 合併進 main，把 `feat/313-next` rebase 到最新 main（分支上目前只有這份 design）
  - 影響：—
  - 驗證：`git log --oneline main..HEAD` 只剩 #313 的 commit；`src/core/read_as.py` 存在
  - 對應：—（前置工作；避開和 #310 在 `prep`、`check.words` 的衝突，V26 也要 #310 的檔案）
- [x] T1：`spoken.py` 加 `year_words(n, decade=False)`、`say_years(text)`，`prep` 在電話之後呼叫
  - 影響：`speech/common/spoken.py`、新檔 `tests/test_spoken_years.py`
  - 驗證：`uv run pytest tests/test_spoken_years.py tests/test_spoken.py`。新測試：
    - 念法：1970、1905、1900、1066、1000、2000、2005、2010、2024
    - 年代：1970s、1990's、1800s、1900s、2000s、2010s
    - 判斷：`in`／`since`／`until`／`early`／`the year`／`May 2010`／`3 May 2010`／`May 3rd, 2010`／`the summer of 1969`
    - 範圍：`from 1914 to 1918`、`between 1914 and 1918`、`in 1914 to 1918`、`1914–1918`、`(1914-18)`、`from 1990-1995`；`Reference 1990-1995`、`Order 2010-15`、`1914 to 1918`（沒有提示字）不算
    - 保守規則的誤判測試（2026-12-01）：`Rooms 1205 to 1210`、`The numbers are 1205 and 1207`、`Tickets 1001 to 1050`、`In 2005, 1847 members joined`、`In 2019, 1205 was booked`、`in 1914 or 1205`、`In 1914, 1915 and 1916`（只有第一個）、電話 `1800 555 123`、證件號碼 `2019 4410`、`1984 2005`、金額 `$2005`、`£1205.50`
    - 不受影響：`It's 5218`、`Was that 1205?`、`Room 1205`、`number 1205`、`Member number 3417`、`a total of 1500`、`2010 was`（沒提示字）、`1975s`、`£1970`、`1,970`、`1970.5`、`12000`、`19700`、電話 `07700 900 386`、`1234-5678`
    - 先寫 `read_as` 的號碼不被年份規則改（`prep("in 1205", {"1205": "12-05"})`）
  - 對應：AC-1、AC-2、AC-4
- [x] T2：`check.words()` 最前面先跑 `say_years`
  - 影響：`speech/common/check.py`、`tests/test_speech_check.py`（只加測試）
  - 驗證：`1970s` 對 `1970s`／`nineteen seventies`、`1914-1918` 對 `1914 to 1918`、`in 2005` 對 `in two thousand and five` 漏字率都是 0；現有檢查測試全過
  - 對應：AC-1（錄音檢查不誤判，也抓得到念錯）
- [x] T3：V26 的「該寫沒寫」不把年份當長號碼
  - 影響：`src/core/read_as.py`（#310 的檔案）、`tests/test_read_as.py`（只加測試）
  - 驗證：`since 1970` 前後兩輪講 `seventy` 不報 V26；s1-car-0003 原稿照樣被擋；年份寫 `read_as` 不被格式檢查擋
  - 對應：AC-2（#310 的號碼念法不變、年份不誤觸）
- [x] T4：回歸與全量比對
  - 影響：無（scratchpad 的比對腳本，不進 git）
  - 驗證：`uv run pytest` 全過；golden 不變。對 44 套每一句比對改前、改後的 `prep`、`say_numbers(prep())` 輸出，**只有盤點的 2 句不同**，結果寫進 review 紀錄
  - 對應：AC-2、AC-3
- [ ] T5：重錄受影響的 2 套、重組 3 份完整考卷（已在複本上重錄、試聽待 Marsen；正式題組重錄和重組考卷等合併後做，見驗收紀錄）
  - 影響：`qg-accept/results/sets/s2-volunteer-0003`、`qg-284/results/sets/s3-study-0001`、對應的 `results/exams/*`（`results/` 不進 git）
  - 做法：各自在自己的 worktree 跑 `run <set> --from speak --force`（錄音、打包），再用 `exam` 重組 s1-car-0003（qg-accept）、s1-tour-0002、exam-284-s134（qg-284）
  - 驗證：`speech_check.json` 那一段的 `text` 是 nineteen seventies／nineteen nineties、`ok`；其他段 `cached: true`；Marsen 試聽那兩句
  - 對應：AC-1
- [x] T6：README 念法段落補年份規則（判斷條件、念法、順序、和 `read_as` 的關係）
  - 影響：`README.md`
  - 驗證：讀過，和本 design 一致
  - 對應：AC-2

### 產出前對照

- 未被任務負責的 AC：無（AC-1：T1、T2、T5；AC-2：T1、T3、T4、T6；AC-3：本 design〈盤點〉、T4 複驗；AC-4：T1、T2、T3）
- 對不到 AC 的任務：T0（前置）。T2、T3 不是 AC 字面要求，但沒有 T2 錄音檢查會對年份範圍誤判；沒有 T3，`since 1970 … seventy` 會被 V26 擋（Section 1）或警示，算在 AC-2「#310 念法不變」範圍內

## 測試方式

- 單元：`tests/test_spoken_years.py`（新檔，年份、年代、範圍、不受影響的數字）、`tests/test_speech_check.py`（年份比對）、`tests/test_read_as.py`（V26 不為年份觸發）
- 回歸：`uv run pytest` 全過；#250、#310 的測試和 golden 不動
- 全量比對：T4，44 套 1211 句改前改後只差 2 句（2026-12-01 改保守規則後重跑，仍只差這 2 句；`check.words` 差 3 句）
- 實錄：T5 重錄 2 套，看 `speech_check`，Marsen 試聽

## 風險

- **號碼被誤判成年份**：要同時符合「1000～2099」和「前面是時間提示字」，例如 `It's in 1205`（房號）會念成 twelve oh five。現有 24 個長號碼都不中；真的發生時稿子寫 `read_as` 蓋過（T3 確保格式檢查不擋）。
- **數量被判成年份**：`around 1500 people` 念成 fifteen hundred people。這是正確的英語念法，比現在的 one five zero zero 好，可以接受。
- **年份沒判到**：沒有提示字的年份（含 `1914 to 1918`、列舉的第二個以後）維持一位一位念，跟現在一樣，不會更差。
- **提示字或年份後面的號碼**：`It's in 1205`、`in 1914 and 1205`、`(1205-1210)` 仍會念成年份（第一版就有，機率低）；碰到就寫 `read_as`。
- **Whisper 自動把念法寫成數字**：改前就是這樣，所以盤點的兩句 `speech_check` 都 `ok`。T2 讓比對比較嚴格一點，但最後仍要人試聽（T5）。
- **和 #310 衝突**：兩張都改 `prep`、`check.words` 同一段，等 #310 合併再實作（T0），衝突就不會發生。

## 決定紀錄

| 決定 | 理由 |
|---|---|
| 年份由程式自動判斷，不用 `read_as`、不改寫稿指示 | 年份不是陷阱，沒有訊號能檢查 AI 有沒有寫；改指示會讓 S2～S4 的 script 過期；念法是固定規則 |
| 要有證據（`s` 結尾、時間提示字、月份季節、範圍）才算年份 | 證件號碼念錯是題目錯，年份念錯只是不自然；寧可漏判年份 |
| 範圍限 1000～2099 | 涵蓋講稿會出現的歷史和現代年份；2100 以後不會出現 |
| `2010` 念 twenty ten；2000～2009 念 two thousand (and) X | 2010 年後英式以 twenty ten 為主、較短；2000～2009 沒有 twenty oh five 的習慣 |
| 範圍補全後兩位（`1914–18` → nineteen eighteen） | 給考生聽比較清楚 |
| 年份步驟放在電話之後、逐位念之前；`read_as` 照樣最先 | 電話先換掉才不會被年份規則碰到；`read_as` 能蓋過誤判 |
| `check.words` 先換年份再接數字 | 不然 `1914-1918` 會被接成 8 位號碼 |
| V26 的「該寫沒寫」排除年份，格式檢查不排除 | 年份不再逐位念，不需要分組；保留 `read_as` 蓋過誤判的路 |
| 等 #310 合併再實作 | 兩張改同一段程式；V26 的檔案只在 #310 |
| 新測試放新檔 `test_spoken_years.py` | 不跟 #310 改的 `test_spoken.py` 衝突 |
| 兩位數年代（`'70s`）、沒有提示字的年份不在本張 | 現有題組沒有；YAGNI |
| 2026-11-27 Marsen 核可本 design；#310 已合併，照建議直接動工（待決定 1） | — |
| 千分位、大數量的念法另開 #315，本張不做（待決定 2） | 2026-11-27 Marsen 照建議 |
| 沒有提示字時，連字號單獨不算年份範圍，只認 en dash、括號，或用 to／and 連（review-20261127-01） | 編號常用連字號（`Reference 1990-1995`、`Order 2010-15`），照「寧可漏判」原則；用 to／and 連的範圍要算，Whisper 常把 `1914–1918` 寫成 `1914 to 1918` |
| ~~列舉也接下去：年份後面接逗號、or 的也算（review-20261127-01）~~ | 2026-12-01 撤回，見下一列 |
| 2026-12-01 Marsen 選 B：退回第一版保守規則，加上 review-20261127-01 必須修正那項；第 1 輪之後為放寬加的兩條（沒有提示字的「X to／and Y」範圍、逗號／or 接下去的列舉）移除。必須修正那項改成只在錄音檢查放寬：`say_years(text, loose=True)` 只有 `check.words` 用，`prep`、V26 照保守規則（放寬只用在語音辨識那邊，見下一列） | 兩條放寬規則都讓 `prep` 把號碼念成年份（review-20261127-02：`Rooms 1205 to 1210`、`In 2005, 1847 members joined`、`in 1914 or 1205`），違反「寧可漏判年份」；同一塊修兩次還沒過，再加條件只會更複雜。必須修正要的是比對對得上，不是念法放寬，放在錄音檢查就夠。代價：沒有提示字的 `1914 to 1918`、`In 1914, 1915 and 1916` 的第二個以後照舊一位一位念，跟改前一樣、不會更差；現有 44 套沒有這類寫法（盤點仍只差 2 句）。連字號單獨不算範圍（8b00449）是收緊、留著 |
| 2026-12-01 review-20261201-03 後（Marsen 選 A 照審查修法）：`miss_rate` 的稿子那邊用 strict（跟 `prep` 念法一致），語音辨識那邊 strict、loose 各算一次取漏字率低的 | 兩邊都 loose 時，稿子的 `Rooms 1205 to 1210` 被換成年份字，跟實際一位一位念的不一致：Whisper 寫 `1-2-0-5 to 1-2-1-0` 會白白重念（0.333），引擎真念成 twelve oh five 反而抓不到（0）。稿子照實際念法當基準；聽到那邊取兩種裡好的，`(1914–1918)` 對 `1914 to 1918` 仍是 0 |
| 驗收先在複本上重錄（scratchpad），不動 qg-accept、qg-284 的 results | 協調者指示；正式題組重錄等合併後再做 |

## 待 Marsen 決定

1. **#313 等 #310 合併再實作，可以嗎？**
   建議：可以。#310 已做完、review 過，只差合併；先合 #310，#313 rebase 後實作，兩張不會衝突。若要兩張同時進行，另一條路是 #313 先做 T1、T2（不碰 V26），合併時手動解 `prep`、`check.words` 各一行的衝突，T3 等 #310 合併後補。

2. **順帶發現：千分位數字在非 Kokoro 聲音念錯，要不要另開 PBI？**
   qg-284 的 `s4-roman-0002` t10 `around 1,450 degrees`，`say_numbers` 把 `1,450` 拆成 `1` 和 `450`，送進引擎的是 `one,four hundred and fifty`（`speech_check` 一樣因為 Whisper 寫回 `1,450` 而 `ok`）。另外沒有逗號的大數量（`12000 visitors`）會被 #250 規則一位一位念，現有題組還沒出現。
   建議：另開一張「大數字（千分位、數量）的念法」，跟年份分開。Section 4 講稿常有統計數字，影響會比年份大；本張不做，避免範圍擴大。
