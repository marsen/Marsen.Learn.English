# Design: 證件號碼這類數字照稿子寫的分組念（接續 #250）

**來源**：issue #310 的驗收條件（判級 `build`：不寫 spec，要寫 design）

| 編號 | 驗收條件 |
|---|---|
| AC-1 | 稿子裡要讓人聽的號碼（證件號碼、訂單號碼、和陷阱有關的數字）能寫明念法，錄音照著念 |
| AC-2 | 寫稿指示要求：對話用「念法」做陷阱（例如 seventeen／seventy）時，稿子必須寫明念法；程式檢查沒寫就擋下 |
| AC-3 | #250 已處理的電話、金額念法不變 |
| AC-4 | s1-car-0003 第 4 題重錄後，t12～t14 聽得到 seventeen／seventy 的對比（Marsen 試聽確認） |
| AC-5 | 有測試涵蓋分組念法、沒寫念法時擋下、電話金額不受影響 |

## 現況與問題

### #250 的文字處理在哪

`speech/common/spoken.py` 的 `prep(text)`：送進語音引擎前把逐字稿的寫法改成口語，逐字稿本身不動。順序是拼字 → 電話（`07700 900 386`）→ **4 位以上純數字一位一位念** → 金額（單位搬到後面）。之後非 Kokoro 的聲音再經 `say_numbers` 把剩下的阿拉伯數字改成英文字。

呼叫的地方：

| 檔案 | 用途 |
|---|---|
| `speech/mixed/make_audio.py` `Segment` | 目前預設的錄音（`DEFAULT_SPEECH = "mixed"`）。`text = prep(raw)`，`want = raw` 給 Whisper 比對；語音快取的鍵用 `text` |
| `speech/kokoro/make_audio.py` `say_turn` | 舊的 Kokoro 錄音，同一個 `prep` |
| `speech/common/check.py` `words()` | Whisper 檢查時，稿子和聽到的字都走 `say_numbers(prep(...))` 再比 |
| `speech/common/timeline.py` `build`／`build_monologue` | 逐輪呼叫 `turn(t["text"], t["speaker"])`；完整考卷（`make_exam.py`）也走這裡 |

### 實例：s1-car-0003 q04（駕照號碼，陷阱 `similar_numbers`）

| 句子 | 逐字稿 | 現在送進引擎的念法 |
|---|---|---|
| t12 | the number on it is 8417263. | eight four one seven two six three |
| t13 | So that's 8470263? | eight four seven zero two six three |
| t14 | No, it's 8417263. Seventeen, not seventy, in the middle there. | eight four one seven two six three. Seventeen, not seventy… |

錄音從頭到尾沒有念出 seventeen／seventy 的分組，t14 的更正聽起來莫名其妙。AI 審稿標 warn，整份完整考卷因此 `needs_human`（`docs/284-*/reviews/acceptance-20261126.md`）。

起因也查到了：寫稿指示（`script/prompt.md` 陷阱說明）的範例本身就是 `"Was that 3470?" / "No, it's 3417."` 這種 4 位數；V9 又要求視窗內出現 70 這類對應數字（s1-car-0003 第一次寫稿就是因為 V9 缺 70 被退回，第二次 AI 補了 "Seventeen, not seventy"）。所以 AI 會自然寫出「長號碼＋teen/ty 更正」，而錄音一定一位一位念。

### 盤點：現有題組受影響的有幾題

掃了 38 套（`Question.Generator/results/sets` 31 套＋`qg-accept/results/sets` 的 S2～S4 與 car-0002／0003；同名以 qg-accept 為準）。條件就是下面 V26 的觸發條件：一個 4 位以上的號碼，前後兩輪內有人講了一個兩位數（teen/ty 的字或兩位數字），而且那個兩位數是號碼的一段。

| 題組 | 題目 | 號碼 | 前後兩輪講到 | 輪次 | 狀況 |
|---|---|---|---|---|---|
| s1-car-0003 | q04 駕照 | 8417263／8470263 | Seventeen, not seventy | t12～t14 | 錄音對不上（本張實例） |
| s1-clinic-0001 | q10 保險號碼 | 5218 | It ends in eighteen | t34、t36 | 錄音對不上 |
| s1-clinic-0002 | q10 保險號碼 | 82716／82760 | The last part is 16, not 60 | t26～t28 | 勉強聽得懂，但說「最後一段」時錄音沒分段 |
| s1-hotel-0002 | q10 訂房代號 | 7416／7460 | it ends in 16, not 60 | t31、t32 | 同上 |
| s1-library-0001 | q04 學號 | 7216 | It ends in 16 | t14、t16 | 同上 |
| s1-car-0002 | q04 駕照 | 471639 | 4-7, then 60, then 39 / one-six, not sixty | t12、t14 | 稿子本身前後不一（店員聽成 4-7、60、39，客人卻說 one-six）；錄音念 four seven one six three nine |

**6 套、6 題、14 句**，全部是 Section 1 `similar_numbers` 陷阱。S2～S4 沒有。
另外 6 套有長號碼但沒有靠念法做陷阱（car-0001、customs-0002、gym-0002、lost-0001、bike-0002、library-0003 的 21509／21590 是一位一位念的 09／90 對調，本來就成立），不受影響。

測試用的兩個樣本也中：`tests/fixtures/set-sample`（24163085／2460 3085／"Sixteen, not sixty"）、`tests/fixtures/good-0001`（3417，"Thirty-four, seventeen"）。

**順帶發現（不在本張範圍）**：年份也被「4 位以上一位一位念」吃掉，`s2-volunteer-0003` t2 的 `1970s` 現在念成 one nine seven zeros。見〈待 Marsen 決定〉第 2 項。

## 做法

### 念法寫在哪：逐輪加 `read_as`

`script.json` 的每一輪可以多一個 `read_as`，對照「逐字稿裡的號碼 → 分組」：

```json
{ "id": "t12", "speaker": "B", "text": "Right here. Let's see... the number on it is 8417263.",
  "read_as": { "8417263": "84-17-263" } }
```

- `text` 照常寫數字：逐字稿、答案比對（V3a／V3b）、題組 `set.json` 全都不變。`bundle` 本來就只取 `id／speaker／text`，`read_as` 不會進成品，網站不用改，schema 不升版。
- 分組只能寫數字加連字號（每組 1～3 位），不能直接寫英文字。這樣程式能檢查「分組接起來就是原本的號碼」，AI 寫錯數字會被擋。
- 每一組怎麼念（`spoken.py` 新函式 `group_words`）：

  | 組 | 念法 | 例 |
  |---|---|---|
  | 1 位 | 一個數字，0 念 oh | `8` → eight |
  | 2 位、開頭不是 0 | 當一個數念 | `17` → seventeen、`84` → eighty-four、`70` → seventy |
  | 2 位、開頭是 0 | 一位一位，0 念 oh | `09` → oh nine |
  | 3 位 | 照 #250 電話段的念法（一位一位、0 念 oh、連續相同念 double／triple） | `263` → two six three、`900` → nine double oh |

  組和組之間用逗號，讓引擎停一下：`84-17-263` → `eighty-four, seventeen, two six three`。

### 接上 #250 的 `prep`

`prep(text, read_as=None)`：**第一步**先把 `read_as` 的號碼換成上面的英文字，之後的拼字、電話、4 位以上、金額規則照舊。換成英文字之後，後面的「4 位以上一位一位念」和 `say_numbers` 都碰不到它。沒有 `read_as` 的句子結果和現在一字不差（AC-3）。

只換「獨立的號碼」：前後不能接著數字、`£`、小數點（和 `prep` 4 位以上規則同一個 regex），所以不會改到電話段或金額。

錄音那邊把每一輪的 `read_as` 帶下去：

- `timeline.build`／`build_monologue`：`turn(t["text"], t["speaker"], t.get("read_as"))`。
- `mixed/make_audio.py`：`lay_out` 的 `turn()` 多收 `read_as`，切段後每個 `Segment` 帶著它；`text = prep(raw, read_as)`，`want` 仍是原文 `raw`（Whisper 比對用）。快取鍵用 `text`，所以只有加了 `read_as` 的那幾段會重念，其他段命中快取。
- `kokoro/make_audio.py`：`say_turn` 同樣收 `read_as` 傳給 `prep`（舊路徑也一致，不然兩個提供者念法不同）。
- 完整考卷 `make_exam.py` 用的是同一個 `lay_out`，不用另外改。

### Whisper 檢查不要誤判

`want` 是原文 `8417263`，`words()` 會把它變成 eight four one seven two six three。Whisper 聽到「eighty-four, seventeen, two six three」通常寫成 `84-17-263`、`84 17 263` 或 `84, 17, 263`。前兩種 `words()` 已經會接回 `8417263`；第三種（逗號＋空白）現在接不起來，會被算成漏字、白白重念三次。`check.words()` 多接一種：數字、逗號、空白、數字也接起來。稿子和聽到的字走同一個 `words()`，兩邊一致。

Whisper 若把整串寫成英文字（eighty-four seventeen…），還是會比對失敗；這只記在 `speech_check.json`，不擋流程。AC-4 重錄時看 t12～t14 的檢查結果確認。

### 程式檢查：V26（暫定，視 #309 而定）

#309 的 AC-1 也要加程式檢查，可能用掉 V25，所以這條先寫 V26，合併時看 #309 實際用了哪個號碼再定。等級：**Section 1 是 block；Section 2～4 是 warn**（review-20261127-01 建議改的，見決定紀錄）。

1. **格式**：`read_as` 的每個號碼都要以獨立號碼的形式出現在那一輪的 `text`；分組只能是 `\d{1,3}(-\d{1,3})+`，連字號拿掉後要等於號碼本身。
2. **該寫沒寫**：某一輪有 4 位以上的號碼 L（電話、金額不算），前後各兩輪內有人講了兩位數 N（`ten`～`nineteen`、`twenty`～`ninety` 這些字，或獨立的兩位數字），而 N 是 L 的一段 → 這一輪要有 `read_as[L]`，而且分組裡要有 N 這一組。
   訊息例：`t14 的 8417263 要寫念法：前後兩輪講到 seventeen（17），錄音會一位一位念，聽不出 17。在這一輪加 "read_as": {"8417263": "…-17-…"}`。寫稿重寫時，這段訊息會原樣交給 AI。

只看「對話裡真的拿念法說事」的情況，不是看陷阱種類：一位一位念也成立的長號碼陷阱（例如 library-0003 的 21509／21590）不會被逼著分組。用盤點的條件跑過，6 套都會被擋、其他 32 套不受影響。

**為什麼不連「被聽錯的號碼」一起強制**：car-0002 的 471639 含 16，但客人刻意說 one-six；若規則把 16 的對應數 60 也算進去，會逼它念成 forty-seven, sixteen…，跟稿子矛盾。被聽錯的號碼（8470263）只要對話裡有講到它那組（seventy），條件 2 自然會要求；沒講到的就不強制，寫稿指示建議一起寫。

### 寫稿指示：程式接在後面，不改 `prompt.md`

`script/prompt.md` 的指紋在指紋鏈裡，改了檔案，**所有 Section 1 題組的 script 會標過期**，下游全部要重做。所以照 #284 locale 的做法：`build_script_prompt` 在答案表後面由程式接一段英文說明，**只在這套題有 4 位以上號碼答案（不含電話）時接**：

> Long numbers (4 or more digits, not phone numbers) are read digit by digit in the recording ("8417263" = eight four one seven two six three). If the conversation depends on how such a number is grouped when spoken — for example a correction like "Seventeen, not seventy" — add `"read_as": {"8417263": "84-17-263"}` to every turn that says it, giving the digit groups as spoken (1 to 3 digits per group; a two-digit group is said as one number, so 17 = seventeen). Do the same for the misheard number ("8470263": "84-70-263"). Keep the digits in `text` unchanged. A program checks this.

沒有長號碼答案的題組，prompt 一字不變。偶爾不是答案的長號碼觸發 V26 時，重寫的訊息會告訴 AI 怎麼補。

### AI 審稿看得到念法

`ai_review` 的逐字稿目前只有 `text`，AI 會一直以為錄音一位一位念、繼續報 warn。有 `read_as` 的那一輪，後面加 `[spoken as: eighty-four, seventeen, two six three]`。沒有 `read_as` 的題組，送給 AI 審稿的內容一字不變。

盲答（`blind`）不加：盲答只看答案寫不寫得出來，念法不影響答案，也免得動到盲答的輸入。

### 為什麼不用別的做法

| 做法 | 不用的原因 |
|---|---|
| 逐字稿直接寫 `84-17-263` | 逐字稿和答案 `8417263` 對不上，V3b 和網站顯示都要改；AI 寫法也不一致 |
| 每輪多一個完整的 `say` 句子 | 整句重寫一份，和 `text` 容易兩邊改不一致，程式很難檢查 |
| 程式自己從「seventeen」推分組，不讓 AI 寫 | AC-1、AC-2 要求稿子寫明；而且只知道 17 那一段，其他位數怎麼分（84-17-263 或 8-4-17-2-6-3）推不出來 |
| 分組直接寫英文字（`eight-four, seventeen…`） | 程式沒辦法檢查數字有沒有寫錯；issue 寫的是「例如」，只收數字分組一種寫法比較好查 |

### 開發原則檢查

- 最小改動：沿用 #250 的 `prep`，只多一個參數和一個欄位；不新增步驟，不改成品格式。
- 簡單設計：分組只收一種寫法；V26 只看對話實際提到的兩位數。
- 測試：`spoken`、`check`、`validate` 都是有邏輯的模組，各加單元測試；現有 #250 測試不動、要全過。

## 會不會讓現有題組過期

| 改的地方 | 現有題組 |
|---|---|
| `script/prompt.md`、`ai_review/prompt.md`、`blind/prompt.md` | 不改檔，指紋不變，不過期 |
| 寫稿 prompt 程式接的說明 | 只影響之後重寫稿子的題組 |
| AI 審稿逐字稿加念法 | 沒有 `read_as` 的題組內容不變 |
| `prep`、`check.words` | 沒有 `read_as` 的句子念法不變，語音快取全部命中；已錄好的錄音不會變 |
| V26 | 驗證的指紋只看 plan／script／paper，不看程式版本，現有題組不會標過期；**但 6 套受影響題組重新驗證時會被擋**（本來就念錯，擋下是對的） |

要重做的只有補了 `read_as` 的題組：script 指紋變 → 驗證、盲答、AI 審稿、錄音（只重念補了的那幾段）、打包過期；s1-car-0003 在完整考卷裡，要再用 `exam` 重組。

## 任務

- [x] T0：分支 `feat/310-next`（worktree `qg-310`，已從最新 main 開）
  - 影響：—
  - 驗證：`git log --oneline -1` 是 main 最新
  - 對應：—（前置工作）
- [x] T1：`spoken.py` 加 `group_words(groups)`、`prep(text, read_as=None)` 先套 `read_as`
  - 影響：`speech/common/spoken.py`、`tests/test_spoken.py`
  - 驗證：`uv run pytest tests/test_spoken.py`；新測試：`84-17-263` → eighty-four, seventeen, two six three；`84-70-263`；`52-18`；`09` → oh nine；`900` → nine double oh；同一句兩個號碼；`read_as` 碰不到電話段和金額；沒有 `read_as` 時 #250 所有測試結果不變
  - 對應：AC-1、AC-3、AC-5
- [x] T2：錄音帶 `read_as` 下去
  - 影響：`speech/common/timeline.py`（`build`、`build_monologue` 傳第三個參數）、`speech/mixed/make_audio.py`（`lay_out`、`Segment`）、`speech/kokoro/make_audio.py`（`say_turn`）
  - 驗證：單元測試用假引擎（不載模型）跑 `lay_out`，確認 t12 送進引擎的文字是 eighty-four, seventeen…、`want` 仍是原文；沒有 `read_as` 的段落快取鍵不變（用現有一套題組比對前後的鍵）
  - 對應：AC-1
- [x] T3：`check.words()` 接受「數字, 數字」的寫法
  - 影響：`speech/common/check.py`、`tests/test_speech_check.py`
  - 驗證：`84, 17, 263`、`84-17-263`、`84 17 263` 對 `8417263` 漏字率 0；現有檢查測試全過
  - 對應：AC-1
- [x] T4：寫稿 prompt 在有長號碼答案時接上念法說明
  - 影響：`src/steps/script/__init__.py`、`tests/golden/render.json`（set-sample 有 24163085，會變）
  - 驗證：有長號碼答案時 prompt 含說明、沒有時一字不變（測試）；`prompt_hash("script", 1)` 不變
  - 對應：AC-2
- [x] T5：V26（暫定，視 #309 而定）
  - 影響：`src/steps/validate.py`（含開頭的規則範圍說明）、新檔 `tests/test_read_as.py`（V26 和 prompt 組裝的測試放一起）
  - 驗證：s1-car-0003 原稿被擋（t12、t13、t14 各一條）；補上 `read_as` 後通過；分組數字寫錯、號碼不在那一輪被擋；library-0003（一位一位的長號碼陷阱）、car-0001（沒講兩位數）不擋；電話、金額不觸發
  - 對應：AC-2、AC-5
- [x] T6：AI 審稿逐字稿顯示念法
  - 影響：`src/steps/ai_review/__init__.py`、對應測試
  - 驗證：有 `read_as` 的輪次後面出現 `[spoken as: …]`；沒有 `read_as` 的題組，組出來的 prompt 和改前一字不差
  - 對應：AC-1（讓審稿看到的稿子和錄音一致；也是 s1-car-0003 `needs_human` 的來源）
- [x] T7：測試樣本補 `read_as`、更新 golden，全部測試通過
  - 影響：`tests/fixtures/set-sample/script.json`（t20、t21、t22）、`tests/fixtures/good-0001/script.json`（t18、t20）、`tests/golden/*.json`（雜湊、指紋鏈、驗證結果）
  - 驗證：`uv run pytest` 全過；golden 的差異只來自這兩個 script 的雜湊與 V26
  - 對應：AC-3、AC-5
- [x] T8：s1-car-0003 補念法、重錄、重組完整考卷，交 Marsen 試聽（重錄、重組完成；試聽待 Marsen）
  - 影響：`qg-accept/results/sets/s1-car-0003/script.json`（t12 `8417263: 84-17-263`、t13 `8470263: 84-70-263`、t14 `8417263: 84-17-263`），`results/` 不進 git
  - 做法：手動補 `read_as` → `accept s1-car-0003 script --note "#310 補念法"` → `run --from validate`（驗證、盲答、AI 審稿、錄音、打包）→ `exam` 重組四段。不重寫稿子，不花寫稿額度
  - 驗證：V26 通過；錄音只重念 t12～t14；`speech_check.json` 看 t12～t14；AI 審稿不再報 q04 念法；Marsen 試聽 t12～t14 聽得到 seventeen／seventy
  - 對應：AC-4
- [x] T9：README 補念法說明（`read_as` 寫法、V26、和 #250 規則的順序）
  - 影響：`README.md`
  - 驗證：讀過
  - 對應：AC-1、AC-2

### 產出前對照

- 未被任務負責的 AC：無（AC-1：T1、T2、T3、T6、T9；AC-2：T4、T5、T9；AC-3：T1、T7；AC-4：T8；AC-5：T1、T5、T7）
- 對不到 AC 的任務：T0（前置）。T3、T6 不是 AC 字面要求，但沒有它們 AC-1 做完後錄音檢查會誤判、AI 審稿仍會報 warn，算在 AC-1 範圍內
- 其他 5 套受影響題組的修正不在任務裡，見〈待 Marsen 決定〉第 1 項

## 測試方式

- 單元：`tests/test_spoken.py`（分組念法、`prep` 先套 `read_as`、#250 原測試不動）、`tests/test_speech_check.py`（逗號分組比對）、validate 測試（V26 擋與不擋）、script prompt 與 ai_review prompt 的組裝測試（有／沒有長號碼、有／沒有 `read_as`）
- 回歸：`uv run pytest` 全過；golden 差異只來自兩個測試樣本
- 實錄：T8 重錄 s1-car-0003，看 `speech_check.json`，Marsen 試聽（AC-4）

## 風險

- **AI 不照寫**：prompt 只是說明，靠 V26 擋下重寫；重寫有次數上限，連續寫錯就停下等人（現有機制）。
- **V26 誤擋**：「前後兩輪講到的兩位數剛好是號碼的一段」但其實無關（例如「16 nights」旁邊有個 4160 的號碼），AI 要多寫一個 `read_as` 才過。代價只是多一個欄位；盤點 38 套沒有這種情況。
- **Whisper 寫成英文字**：比對失敗會重念三次、`speech_check` 標沒過，不擋流程；T8 實測確認。
- **引擎念 eighty-four 不一定照逗號停頓**：分組靠逗號，各引擎停頓長短不同；AC-4 試聽確認，不夠再調（例如改用句點），不先做。
- **#309 同時改 validate.py**：規則編號和程式位置可能衝突，合併時處理；編號先寫 V26。

## 決定紀錄

| 決定 | 理由 |
|---|---|
| 念法放在每一輪的 `read_as`（號碼 → 數字分組），逐字稿照寫數字 | 逐字稿、答案、成品格式都不動；程式能檢查分組和號碼一致 |
| 分組只收數字加連字號，不收英文字 | 程式可檢查；寫法單一，AI 比較不會亂 |
| 2 位一組當一個數念、3 位一組照電話段念法 | 證件號碼常見的英式念法；3 位組沿用 #250 的 oh／double，和電話一致 |
| `read_as` 在 `prep` 最前面套用 | 換成英文字後，#250 的規則碰不到它，電話金額念法不變 |
| V26 看「對話提到的兩位數是否為號碼的一段」，不看陷阱種類 | 符合 AC-2「用念法做陷阱」；一位一位念也成立的陷阱不被逼著分組 |
| V26 在 Section 1 擋下，Section 2～4 只警示（2026-11-27 review 後改） | S2～S4 講稿常有大數字、年份（12000 visitors 旁邊講 twenty years；1970 旁邊講 seventy），會誤擋、白白觸發重寫；#301 要出 26 套 S2／S3。號碼陷阱只出現在 Section 1，S2～S4 留警示讓人看一眼就夠 |
| 被聽錯的號碼不強制 | 避免 car-0002 那種刻意說 one-six 的稿子被逼成矛盾 |
| 寫稿說明由程式接、不改 `prompt.md` | 改檔會讓全部 Section 1 題組的 script 過期 |
| AI 審稿顯示念法，盲答不顯示 | 審稿要判斷聽不聽得懂；盲答的答案不受念法影響 |
| s1-car-0003 手動補 `read_as`，不重寫稿子 | 稿子內容沒問題，只缺念法；省寫稿額度，錄音只重念 3 段 |
| 新規則先寫 V26（暫定） | #309 也要加程式檢查，可能用掉 V25 |
| `prep` 其他 4 位以上數字仍念 zero，不改 oh | 不在本張範圍，改了會讓所有長號碼的錄音快取失效、要重錄 |

## 待 Marsen 決定

1. **其他 5 套受影響題組（clinic-0001、clinic-0002、hotel-0002、library-0001、car-0002）要不要這次一起修？**
   建議：一起修，排在 T8 試聽通過之後。做法同 T8（手動補 `read_as`，重跑驗證、AI 審稿、錄音），不花寫稿額度；car-0002 的稿子本身前後不一（店員聽成 4-7、60、39，客人說 one-six），補念法修不好，建議這套重寫稿子。若這些題組之後量產會整批重出，也可以不修，等重出時由 V26 擋。
2. **年份被念成一位一位（`1970s` → one nine seven zeros）要不要另開 PBI？**
   建議：另開。不是陷阱也不是證件號碼，是 #250「4 位以上一位一位念」的副作用；現有只有 s2-volunteer-0003 一處，但 Section 2～4 的講稿之後會常出現年份。
