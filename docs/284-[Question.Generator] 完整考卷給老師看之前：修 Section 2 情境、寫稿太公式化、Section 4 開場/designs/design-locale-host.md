# Design 補充：國家、Host、口音、用詞、拼法（#284 2026-11-26 加的 AC-A～AC-I）

**來源**：#284「2026-11-26 加」段落（Marsen 決定併進這張）。起因是獨立驗收 `s1-car-0002`：英國租車場景配兩個美國口音、拼法又混、Section 2 又像在念選項。本文件是 `design-paper-polish.md` 的補充，只寫這一批的做法。

## 規則（Marsen 決定的，照抄）

1. 國家：每個主題、情境標出國家；沒標的以 Host 的國家為準。
2. Host：S1 店員或服務人員；S2、S4 講者；S3 有老師是老師，兩個學生是先開口的那位。
3. 口音：Host 的口音跟著國家選，其他角色可以是任何國家。
4. 用詞：角色用自己國家的慣用詞；對話時一方配合對方的說法，或在對話中改口（"the flat — sorry, the apartment"）。
5. 拼法：題目卷和稿子的拼法跟著這份題目的國家；程式檢查，對不上就擋。
6. 選項排除：plan 只點名排除一個誘答，另一個靠內容自然排除。

## 國家、Host 放在哪

- **主題檔**：最上層加 `country`（`GB`／`US`）和 `host`（說話者 id）。情境（`variants[]`）可以帶自己的 `country` 蓋過主題的。讀的順序：情境 → 主題 → 都沒有就用 Host 聲音的口音反推（規則 1 的「以 Host 為準」）。
- **現有主題全部標 `GB`**：Section 1 的表單本來就是英國的（07700 電話號段、Driving licence、postcode），Section 2～4 的題目卷用英式拼法，Marsen 11-18 也定過整份英式。美國主題之後要加時，表單文字要用美式拼法寫（`tests/test_locale.py` 會用 V23 檢查每個主題印出來的字）。
- **Host 都是 `A`**：現有主題的 A 都是店員／講者／（S3）跟學生討論的人。S3 的 `study-spaces-project` A 中年以上是導師、年輕是同學；同學時「先開口的那位」就由 A 擔任，寫稿說明會寫「Speaker A speaks first」。主題檔不寫 `host` 時當作 `A`。
- **國家只有 GB、US**：`content/voices.json` 只有 `en-GB`、`en-US` 兩種口音，AU 沒有聲音可選。對照表在 `src/core/locale.py` 的 `COUNTRIES`，主題寫了對照表沒有的國家，抽籤直接報錯（不偷偷換國家）。之後有澳洲聲音，在對照表加一行。

## 骨架、plan 多一項 `locale`

`draw` 選角後寫進 `skeleton.json`：`"locale": {"country": "GB", "host": "A"}`；plan 組好時跟 `cast` 一樣複製一份進 `plan.json`，寫稿的 prompt 從 plan 讀。

- 只加在 `draw` 的步驟層（`_run`）和 `cast --recast`，`draw()` 核心不動：golden 回歸基準（`tests/golden/`，凍結的舊題庫沒有 `country`）不受影響。
- **舊題組**沒有 `locale`：寫 prompt 時照規則 1 由 Host（A）的口音反推；**V23 拼法檢查只對有 `locale` 的題組做**，不會把舊題組重新驗證時擋下來。

## 選角：Host 的口音跟國家

`assign_cast(skeleton, voices, speakers, host="A", country=None)`：有國家時，只在 Host 的候選聲音加一個條件 `accent == COUNTRIES[country].accent`，其他條件（性別、年齡、拼字、同性別要聽得出差別）不變，亂數抽取的次數和順序也不變。另一個人（客人、學生）不限口音。

- 現有聲音名單：英國口音每個性別都有中年聲音，S2、S4 的獨白（中年或老年）和 S1、S3 的 A 都抽得到。抽不到就丟錯，不放寬。
- **連帶結果**：Section 1 用目前題庫抽的選角會變（原本 A 是美國口音的種子，現在改抽英國口音）。`tests/fixtures/section1-draw-baseline.json` 照新規則重產，測試註解寫明 #284；主題、情境、配方、欄位、陷阱一個都不變（只有選角那欄變）。已經抽好的題組選角存在 `skeleton.json`，不受影響。

## 寫稿、出題的說明：從程式產生，不寫死在指示檔

國家、Host、用詞、拼法的說明放在 `speakers_text`（`src/core/prompt_kit.py`）產生的說話者區塊後面，四個 section 共用一份文字：

- 這份題目的國家、Host 是誰（S3 加「A 先開口」）
- 拼法：題目卷和整份稿子都用該國拼法，連另一國口音的角色說的話也是（舉 colour／color 這類例子）
- 用詞：每個角色用自己國家的慣用詞；兩人說法不同時，一方改用對方的詞，或講到一半改口（"the flat — sorry, the apartment"），不要兩人各說各的

**為什麼不寫進 `prompt.md`**：Section 1 的 plan、script 指示檔一改，現有約 31 套 Section 1 題組的 plan、script 全部會被標成過期（指紋鏈看指示檔的雜湊）。Marsen 這次只同意 AI 審稿過期（AC-G）。說明由程式產生，指示檔雜湊不變；新抽的題組照樣拿到新規則。
Section 2～4 的寫稿指示檔原本寫死「British spelling」和舊的用詞規則（11-18 版），這次刪掉那兩行改由程式產生（反正 AC-F 也要改 S2、S3 的指示檔；S4 一起改，舊 S4 題組會標過期，S4 只有試做的幾套）。

## 拼法檢查 V23（擋）

`src/core/spelling.py`：一張英式／美式對照表（約 80 組，完整字形逐一列出，不用字尾規則），`spelling_problems(texts, country)` 找出「另一國」的拼法。

- **查什麼**：題目卷看得到的字（標題、說明、表單列、題幹、選項、配對項目）＋逐字稿每一輪。不查 `accepted`（可接受答案本來就會放另一國的寫法，例如 S1 q10 的 neighbors）。
- **擋在哪一步**：
  - `validate` 的 V23：擋，問題清單附到自動重寫逐字稿的 prompt（現有機制）。
  - 單選、配對的題目卷是 plan 寫的，重寫稿子修不到：`choice_plan_problems` 也查題幹、選項，plan 那一步就要求重寫（現有 `_auto_replan` 機制）。
  - 填空題的題目卷來自主題檔：寫錯是題庫的錯，由 `tests/test_locale.py` 對每個主題檢查。
- **怎麼避免誤擋**（決定）：
  - 只收「另一國幾乎不用」的字形：color、center、neighbor、organize、traveled、program、enroll…；兩國都通的不收（license 在英國當動詞、practice 是名詞、meter 是儀表、tire 是動詞、check、judgment、aging、learned）。
  - `-ize`：英國牛津拼法也用 `-ize`，但 IELTS 英國題目卷和 Marsen 的例子都把 organize 當美式，所以英國題組擋 `-ize` 的常用字（organize、realize、recognize、apologize、specialize…，逐字列出，不會誤中 size、prize、seize）。
  - `program`：英國寫電腦程式也用 program。英國題組裡 program 只有同一句沒有電腦相關的字（computer、software、app、code、coding、laptop、install、download、website、online）時才擋。美國題組的 programme 一律擋。
  - 專有名詞也照查（例如英國題組裡虛構的「Lincoln Center」也會擋）：名字都是 AI 編的，換掉不損失什麼，比漏網好。
- 訊息：中文，附建議的寫法，例如「拼法要照 GB（英式）：t5 的 color 改成 colour」。

## 選項排除（AC-F）

- `plan/prompt.s2.md`、`s3.md`：`plan` 欄位改成「說出正確選項的根據（換句話說），點名排除**一個**誘答及排除的理由；另一個錯的選項靠內容自然排除，不點名」；規則 8 同步改。
- `CHOICE_PLAN_TRAP["distractor"]` 的「at least one wrong option」改成「one wrong option」，跟寫稿指示第 6 條（最多點名否定一個）一致。
- 寫稿指示第 6 條最後一句「plan 說要點名否定兩個時，以本規則為準」保留當保險。

## AC-G：Section 1 的 AI 審稿指示

`ai_review/prompt.md` 第 6 條加上和 S2～S4 一樣的句子（不評整份、整段的難易度）。現有 Section 1 題組的 AI 審稿會標過期（Marsen 接受）。`tests/test_section4.py` 釘住的雜湊更新 `ai_review` 那一個，註解寫 #284／#292；plan、script、blind 的雜湊不動，證明這三個沒被改到。

## set.json、完整考卷 3.0：不動

- `locale` 不進成品：`answers_with_notes` 打包時把 `locale` 跟 `blocks`、`design` 一樣拿掉。set.json 2.2、完整考卷 3.0 一個欄位都不多，網站不用改、不用升版號。
- 國家對老師有用的話，之後再以相容的方式加（2.3／3.1，放在 `answers.scenario` 底下，scenario 本來就允許多的欄位），這次不做。

## 指紋鏈的連帶結果

| 改了什麼 | 誰會過期 |
| --- | --- |
| `ai_review/prompt.md`（AC-G） | 所有 Section 1 題組的 AI 審稿（Marsen 接受） |
| `plan/prompt.s2.md`、`s3.md`（AC-F） | Section 2、3 題組的 plan（以下全部） |
| `script/prompt.s2.md`、`s3.md`、`s4.md`（刪寫死的拼法、用詞） | Section 2、3、4 題組的 script |
| 主題檔加 `country`、`host` | 沒有快照的舊題組才跟著題庫走；有 `content.json` 快照的不受影響 |
| `speakers_text` 的說明文字 | 不在指紋鏈（指紋只算指示檔），舊題組不過期 |

## 任務

- [x] L1：`src/core/locale.py`（國家對照、讀主題／情境的國家、Host、`locale_of`）＋主題檔標 `country`、`host`
  - 驗證：`tests/test_locale.py`
- [x] L2：選角照 Host 的國家選口音；`draw`、`cast --recast` 寫 `locale`；plan 帶 `locale`；打包不帶
  - 驗證：`tests/test_cast.py`、`tests/test_locale.py`、Section 1 基準重產
- [x] L3：寫稿、出題的說明加國家、Host、用詞、拼法；S2～S4 寫稿指示刪寫死的兩行
- [x] L4：V23 拼法檢查（validate）＋單選、配對 plan 的拼法檢查
  - 驗證：`tests/test_spelling.py`
- [x] L5：AC-F plan 指示改成只點名一個誘答
- [x] L6：AC-G Section 1 審稿指示＋釘住的雜湊
- [x] L7：AC-H README：換掉完整考卷其中幾段；新 worktree 準備錄音環境；拿掉「#282 合併前不得上傳」（README、`exam` 的輸出）
- [ ] L8：AC-I 在 `qg-accept` 重新產生 S1～S4、合成完整考卷，驗收紀錄寫進 `reviews/acceptance-20261126.md`
