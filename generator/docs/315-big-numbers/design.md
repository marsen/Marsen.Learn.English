# Design: 大數字照數量念（接續 #250、#310、#313）

**來源**：issue marsen/Marsen.Backlog#315（判級 `build`：不寫 spec，要寫 design）

| 編號 | 驗收條件 |
|---|---|
| AC-1 | 千分位數字（`1,450`）、沒有逗號的數量（`12000 visitors`）照英語習慣念 |
| AC-2 | 和證件號碼、電話、年份分得開（#250、#310、#313 的念法不變） |
| AC-3 | 錄音檢查抓得到大數字念錯 |
| AC-4 | 盤點現有題組受影響的句子 |
| AC-5 | 有測試涵蓋 |

## 真正要解決的問題

量產 28 套前，讓 Section 2～4 講稿裡的統計、研究數據這類**數量**念對，而且念錯時錄音檢查抓得到。不擴大範圍：小數、`3.4 million`、`$`、序數、兩位數年代、沒有提示字的年份都不在本張。

## 現況（main，13fbd3a）

| 逐字稿 | Kokoro 收到（`prep`） | 非 Kokoro 收到（`say_numbers(prep())`） |
|---|---|---|
| `around 1,450 degrees` | around 1,450 degrees | around **one,four hundred and fifty** degrees |
| `nearly 2,000 years on` | nearly 2,000 years on | nearly **two,zero** years on |
| `12000 visitors` | **one two zero zero zero** visitors | **one two zero zero zero** visitors |
| `£1,250 in total` | 1,250 pounds in total | **one,two hundred and fifty** pounds in total |

- `say_numbers` 用 `\b\d+\b`，千分位被逗號切成兩個數。
- `prep` 的 #250 規則把 4 位以上純數字一律一位一位念（給證件號碼用），數量也被套到。
- 錄音檢查抓不到：`check.words` 先去掉千分位逗號、再走同一個 `prep`，稿子和 Whisper 寫回的 `1,450` 都變成 one four five zero，比對 0。
- `number_words` 只寫到 9999（再大會念成 one thousand thousand）。

## 做法

### 什麼算數量（AC-2）

照 #313 的原則：**要有證據才算數量，看不出來照現在念法**（一位一位）。證件號碼是 Section 1 的答案，念錯就是題目錯；數量沒判到只是不自然，而且不比現在差。

年份（`say_years`）先跑，所以 #313 的念法一個字都不變；剩下的數字符合下面任一條才算數量：

| 條件 | 例子 | 不算的例子 |
|---|---|---|
| ① 有千分位逗號（3 位一組） | `1,450`、`2,000`、`3,400,000` | `£1,250`、`$1,450`（金額，照 #250）、`1,450.5`（小數） |
| ② 4～7 位、開頭不是 0，後面緊接單位或可數名詞（空白或連字號） | `12000 visitors`、`1450 degrees`、`4500 hectares`、`a 2000-word essay` | `It's 5218.`、`Room 1205, please.`、`at 1430 hours`（hours 不在清單） |
| ③ 4～7 位、開頭不是 0，前面緊接數量提示字 | `about`、`around`、`approximately`、`roughly`、`nearly`、`almost`、`over`、`more than`、`less than`、`fewer than`、`up to`、`at least`、`as many as`、`a total of`、`an estimated`、`population of`、`reached`、`totalled` | `What about 1205?`、`How about 1205`、`number 46182`、`zip code 90210` |
| ④ 範圍：後面的數有證據，前面用 to／and／or／連字號接上，而且前面比後面小；兩個都是數量、中間是 `-`／`–` 的念 to | `12000 to 15000 visitors`、`between 12000 and 15000 people`、`3000-4000 species` → three thousand to four thousand species | `Rooms 1205 to 1210`（後面的數沒證據）、`Code 1234-5678` |

一律不算：開頭是 0（`0123`、電話 `07700`）、8 位以上（`58214637`）、前面接字母或 `#`（`BA1205`）、後面黏字母（`1,450kg`、`1,001st`、`1,000s`，review-20261201-01）、前後接小數點。

為什麼這樣切：

- **千分位**：英語只有數量會寫千分位，證件號碼、電話、房號、郵遞區號、年份都不寫。這是最強的證據，也是逃生口（見風險）。
- **單位名詞**：用白名單，不是「後面接任何名詞」。清單是講稿會出現的人、物、單位；刻意不放 `hours`（`1430 hours` 是 24 小時制）、`minutes`、`BC`。
- **提示字**：只放「後面一定接數量」的字。不放 `under`（`filed under 1205`）、`exactly`（`It's exactly 1205`）、`some`、`number of`；`about` 排除 `what about`／`how about`（問房號的常見問法）。
- **範圍只往前接、而且要後面有證據**：#313 第 1、2 輪退回都是「沒證據也往下接」。這裡只在後面的數已經判成數量（單位名詞套到整個範圍）才把前面的也算進來，還要前小後大。`about 12000 to 15000`（沒有單位）的後面那個不算，維持一位一位念。
- **4～7 位**：沒有逗號、8 位以上的數字在稿子裡幾乎都是號碼；更大的數量會寫逗號或 million。

### 怎麼念（AC-1）

`number_words` 加上 million、billion，英式念法（百位後、或餘數小於 100 時加 and）：

| 數字 | 念法 |
|---|---|
| `1,450`／`1450 degrees` | one thousand four hundred and fifty |
| `12000` | twelve thousand |
| `12050` | twelve thousand and fifty |
| `450000` | four hundred and fifty thousand |
| `3,400,000` | three million four hundred thousand |
| `1,000,050` | one million and fifty |

不用 `fourteen hundred and fifty` 這種念法：英式講數量時 1100～1999 兩種都有，`one thousand four hundred and fifty` 不會聽錯，也和 issue 的期望一致。1000～2099 碰到 #313 時間提示字時照年份念（`around 1500 people` → fifteen hundred people），是 #313 既有行為、英語也這樣說，不動。但同一條規則下 `around 1847 members` → eighteen forty-seven members、`around 1450 degrees` → fourteen fifty degrees、`between 1200 and 1500 people` → twelve hundred and fifteen hundred people、`by 1850 people had left` → eighteen fifty people 也照年份念，當數量是錯的（review-20261201-01）。`around`、`by` 本身有歧義（`around 1850 people began to…` 是年份），不處理；逃生口是稿子寫千分位（`around 1,847 members`），千分位一律照數量念。

### 接進 `prep`／`say_numbers`

```
read_as（#310）→ 拼字 → 電話 → 年份（#313）→ 數量（#315，新）→ 4 位以上逐位念 → 金額
```

- 新函式 `say_quantities(text, loose=False)`，在 `prep` 裡年份之後、逐位念之前，把數量直接換成英文字。**兩種引擎都收到英文字**：Kokoro 原本收到 `1,450` 也許念得對，但沒有證據；換成字之後兩邊念法一致，錄音檢查也只要照一種念法比。代價是 Kokoro 的這幾句語音快取失效（盤點只有 4 句）。
- `say_numbers`（只給非 Kokoro）把千分位當一個數：`prep` 留下的只剩金額的 `1,250 pounds`（Kokoro 收到的文字照 #250 不變；非 Kokoro 原本念 one,two hundred and fifty，一起修）。
- `read_as` 仍最先套，萬一號碼被誤判成數量，稿子寫 `read_as` 蓋得過去。
- V26（`src/core/read_as.py`）的「該寫沒寫」先換年份、數量再找長號碼：數量不再一位一位念，不需要分組。README 原本舉的「`12000 visitors` 旁邊講 `twenty years` 被警示」不會再發生。格式檢查不動（數量也能寫 `read_as` 蓋過）。

### 錄音檢查（AC-3）

照 #313 最後的做法：**稿子那邊照實際念法（strict）；聽到的字可以多算幾種寫法，取漏字率低的。**

1. `check.words` 先換年份、再換數量，**然後**才把 `數字, 數字`、`數字-數字` 接起來（給電話、#310 分組用）。接起來的數字送進 `prep(…, quantities=False)`，不再當數量：Whisper 把念錯的 one, four hundred and fifty 寫成 `1, 450`，接成 `1450` 後照一位一位比，和稿子的 one thousand four hundred and fifty 對不上。
2. 聽到的字三種讀法（`heard_words`）：strict、loose（#313 的年份放寬 + 4～7 位開頭不是 0 的都當數量）、loose 且數量先換。理由：Whisper 常把 `1,450` 寫成 `1450`（沒逗號、也可能沒單位），loose 讓它對得上；`around` 是年份提示字，`around 1450` 先換年份會變成 fourteen fifty，所以再多一種「數量先換」。另外年份規則先換掉的數（稿子 `around 1500 people` 念 fifteen hundred people），Whisper 常寫 `around 1,500 people`，三種讀法都把千分位換成 one thousand five hundred，對不上（review-20261201-01：分支 0.40、main 0）；所以只對 **1,000～2,099、前面緊接年份提示字**的千分位，再多一種「去掉逗號、照 strict 走」的讀法。不全面去逗號：那樣 `It's 5218` 聽到 `5,218`（號碼念成數量）會回到 main 的漏抓。稿子是一位一位念的號碼時，放寬的讀法只會更差，取低的等於 strict，和 main 一樣。
3. **大數字的字不能少**（`big_numbers_ok`）：稿子念到幾個 thousand／million／billion，聽到的字（三種讀法任一）就要有幾個，少了分數直接到 1.0、說明「大數字沒念對」。原因：改前的錯是 one, four hundred and fifty，只少一個 thousand；那句 25 個字，漏字率 4%，過得了 0.15 的門檻。thousand 這類字只在大數字出現，Whisper 不會無故漏寫，誤判機會低。

| 稿子 | 聽到 | 結果 |
|---|---|---|
| `…around 1,450 degrees Celsius…`（整句） | `1,450`、`1450`、one thousand four hundred and fifty | 通過 |
| 同上 | `1, 450`、one, four hundred and fifty、`1-4-5-0`、one four five zero | 抓到（大數字沒念對） |
| `12000 visitors` | `12,000`、twelve thousand | 通過 |
| `12000 visitors` | one two zero zero zero、`1-2-0-0-0` | 抓到 |
| `It's 5218.` | five thousand two hundred and eighteen（號碼念成數量） | 抓到（漏字） |
| `Rooms 1205 to 1210`（#313 的例子） | `1-2-0-5 to 1-2-1-0` | 通過，和 main 一樣 |
| `around 1500 people`（#313 念年份） | `around 1,500 people`、around fifteen hundred people | 通過（多一種去逗號的讀法） |
| `It's 5218.` | `It's 5,218.` | 抓到（沒有年份提示字，不去逗號） |
| `from 1500 to 1600 people`、`between 1200 and 1500 people`（#313 念年份） | `from 1,500 to 1,600 people`、`between 1,200 and 1,500 people` | 通過：前一個數去過逗號、中間是 to／and／until／till 的也去（review-20261201-02） |
| `Rooms 1205 to 1210` | `Rooms 1,205 to 1,210` | 抓到（前一個沒有提示字、沒去逗號，後面也不接） |
| `2,000-3,000 people` | `2,000 to 3,000 people` | 通過（念法換成 to） |

抓不到的：引擎念錯、但 Whisper 又寫回 `1,450`（qg-284 s4-roman-0002 t10 現在的 `speech_check` 就是這樣，`ok`）。語音辨識會把聽到的數量正規化，這種只有人聽得出來；本張讓引擎不再收到錯的文字，從源頭解決。

## 盤點（AC-4）

掃 `~/Repo/Marsen/.team-worktrees/*/results/sets` 與 `Question.Generator/results/sets`（唯讀）共 58 套、1388 輪，每一輪比對 main 與本分支的 `prep`（Kokoro 收到的）、`say_numbers(prep())`（非 Kokoro 收到的）、`check.words`：

| 題組（位置） | 輪次 | 原文 | main 非 Kokoro 收到 | 本分支 | 已錄音 |
|---|---|---|---|---|---|
| s4-roman-0002（qg-284） | t10 | at around **1,450** degrees Celsius | one,four hundred and fifty | one thousand four hundred and fifty | 是（breeze，`speech_check` ok） |
| s4-memory-0001（qg-314） | t7 | followed around **2,000** adults | two,zero | two thousand | 否 |
| s4-roman-0001（qg-314） | t9 | nearly **2,000** years on | two,zero | two thousand | 否 |
| s4-roman-0001（qg-314） | t12 | have lasted **2,000** years | two,zero | two thousand | 否 |

**4 句**，全是千分位；Kokoro 收到的文字也是這 4 句變（`1,450` → 英文字）。`check.words` 變 3 句（s4-memory-0001 t7 在 main 就因 `around` 被當年份念成 two thousand，比對字不變）。沒有逗號的數量、Section 1～3 的句子都沒有變；Section 1 的 24 個證件、會員、報案號碼和電話一個都沒動。

要重錄的只有 qg-284 的 s4-roman-0002（重錄 → 打包 → 重組 `exams/s1-tour-0002`、`exams/exam-284-s134`）；qg-314 的兩套還沒錄音，合併後錄就是新念法。本張不重錄、不花 token。

## 會不會讓現有題組過期

| 改的地方 | 現有題組 |
|---|---|
| prompt | 不改，指紋不變 |
| `prep`、`say_numbers`、`check` | 錄音指紋看錄音檔內容，不會自動過期；重錄時只有上面 4 句的語音快取失效 |
| V26 | 只會少報警示／擋下 |

## 任務

- [x] T1：`spoken.py`：`number_words` 加 million／billion；新 `say_quantities`；`prep` 在年份後呼叫（`quantities` 參數給錄音檢查關掉）；`say_numbers` 千分位當一個數
  - 驗證：新檔 `tests/test_spoken_quantities.py`（念法、四種證據、範圍、誤判測試：房號、電話、證件／會員／報案號碼、郵遞區號、年份、金額、時間、範圍、小數、開頭 0、8 位以上、`what about`）
  - 對應：AC-1、AC-2、AC-5
- [x] T2：`check.py`：先換年份、數量再接數字；`heard_words` 三種讀法（年份提示字後的千分位再多一種）；`big_numbers_ok`
  - 驗證：盤點那句整句的念對／念錯、`12000 visitors` 一位一位念、號碼念成數量；#313 的檢查測試全過
  - 對應：AC-3、AC-5
- [x] T3：V26 的「該寫沒寫」不把數量當長號碼
  - 驗證：`12000 visitors` 旁邊講 twenty 不報；`site code is 12000` 照報；原本兩個 V26 等級測試改用 `site code is 12000`
  - 對應：AC-2
- [x] T4：盤點（scratchpad 比對腳本，不進 git）
  - 對應：AC-4
- [x] T5：README 念法段落補數量規則
- [ ] T6：合併後重錄 qg-284 s4-roman-0002、重組兩份完整考卷，Marsen 試聽 t10

## 風險

- **號碼被誤判成數量**（碰到就寫 `read_as`，最先套，蓋得過去）：提示字後面的號碼（`over 1205`、`up to 1205`）、號碼後面剛好接清單裡的名詞（`Room 1205 students`）、沒有空格的列舉（`101,102` 念成 one hundred and one thousand one hundred and two）。現有 58 套沒有這些寫法。
- **數量沒判到**（照舊一位一位念，不比現在差）：沒有逗號、沒有單位也沒有提示字（`The figure was 12000.`、`about 12000 to 15000` 的後面那個）、單位不在清單（`12000 soldiers`）、8 位以上沒逗號。要念成數量就把稿子寫成千分位 `12,000`；常出現的名詞再加進清單。
- **#313 測試的期待值改了 5 個**：`a total of 1500`、`about 1,970 visitors`、`in 12000 years`、`In 2005, 1847 members joined` 的 1847、`the 1970s, 1205 visitors` 的 1205，原本是「不是年份 → 一位一位念」，現在是數量。年份那部分一個字都沒變，這幾個測試的用意（不是年份）仍成立。
- **數量被誤判成年份**（#313 規則先套）：見〈怎麼念〉最後一段，逃生口是寫千分位。
- **大數字檢查誤判**：稿子念到 thousand、Whisper 寫成 `3.4 million` 這類不同單位的寫法會被判念錯、白白重念一次（最多 3 次，留分數最低的）。現有 58 套沒有 million。
- **抓不到 Whisper 正規化掉的念錯**：見〈錄音檢查〉最後一段。

## 決定紀錄

| 決定 | 理由 |
|---|---|
| 要有證據（千分位、單位名詞、數量提示字、後面有證據的範圍）才算數量，其他照舊 | #313 退回 3 次都是規則太寬把號碼念成別的；號碼念錯是題目錯 |
| 年份先換、數量後換 | #313 的念法一字不變；`in 1990 people` 是年份 |
| 數量在 `prep` 就換成英文字，兩種引擎都收英文字 | 念法只有一份、錄音檢查只要照一種比；Kokoro 收到數字念不念得對沒有證據 |
| 金額的 `£1,250` 在 `prep` 不動，`say_numbers` 修千分位 | #250 的 Kokoro 念法不變；非 Kokoro 原本念 one,two hundred and fifty，同一個錯 |
| 範圍只往前接、後面要有證據、前小後大 | 單位名詞套整個範圍，比 #313 被退回的「沒證據往下接」窄 |
| 不放 `under`、`exactly`、`some`、`hours`、`BC`；`about` 排除 what／how about | 這些字後面常是號碼或年份 |
| 錄音檢查：稿子 strict，聽到的字三種讀法取低的，另加大數字的字不能少 | 照 #313 最後的做法；只少一個 thousand 漏字率過不了門檻 |
| 兩個數量中間的 `-`／`–` 念 to（review-20261201-01 必修 1） | 引擎不會把字中間的連字號念成 to；Whisper 寫 `2,000 to 3,000` 也才對得上。接單位的連字號（`2000-word`）不換 |
| 聽到的字只對 1,000～2,099、前面緊接年份提示字的千分位多一種去逗號的讀法（review-20261201-01 必修 2） | 修 `around 1500 people` 聽到 `1,500` 的誤判；比全面去逗號窄，`It's 5218` 聽到 `5,218` 仍抓得到 |
| 後面黏字母的數字不當數量 | `1,450kg`、`1,001st`、`1,000s` 換了會黏成怪字，維持改前原樣 |
| 千分位寫法當「要念成數量」的逃生口，不擴充 `read_as` | 不改 script 格式、不改 prompt；`read_as` 仍是「要念成號碼」的逃生口 |
| 新測試放新檔 `test_spoken_quantities.py` | 不動 #250、#310 的測試檔 |

## 待 Marsen 決定

（無。T6 重錄、試聽照 #313 的慣例，合併後做。）
