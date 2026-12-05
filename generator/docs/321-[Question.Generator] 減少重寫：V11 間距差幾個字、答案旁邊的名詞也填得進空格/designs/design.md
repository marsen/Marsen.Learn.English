# Design: 減少重寫（V11 留餘裕、S1 別講另一個也填得進空格的名詞）

**來源**：marsen/Marsen.Backlog#321 驗收條件（判級 `build`：不寫 spec，要寫 design）

| 編號 | 驗收條件 |
|---|---|
| AC-1 | V11 擋下次數下降（量測前後比較） |
| AC-2 | S1 的 AI 審稿因「旁邊名詞也填得進」擋下的次數下降 |
| AC-3 | 品質不降：V 規則其他項、盲答全對、AI 審稿結論不變差 |
| AC-4 | 用 #295 記每套總 token 前後比較 |

**範圍**：Marsen 12/01 決定做 A＋C，不做 B（B 改了 V11 規則的意思）。

## 內容

### 背景（#308 design §2，只讀分析）

- V11（答案之間至少隔 25 個字）是 V 規則擋最多的一條。10 份被擋的稿子有 7 份只差 1～4 個字：間距從整句證據句的結尾量起，AI 自己估字數容易差一點。每次 V 重寫約 12～13k token
- S1 的 AI 審稿常擋「答案旁邊講到的另一個名詞也填得進空格」（travel show、top level、automatic）。S4 指示檔有規則 10 專門講這件事，S1 只有規則 8 一句帶過。審稿擋下後的重寫鏈約 35k token

### A：寫稿指示要求 35 個字，程式照樣檢查 25

- 做法：`src/steps/script/__init__.py` 代入指示檔 `{{MIN_GAP}}` 時，用 `min_gap_words`（25）＋`GAP_MARGIN`（10）＝ 35。四個 Section 的指示檔都用同一個 `{{MIN_GAP}}`，所以 S1～S4 一起生效
- V11（`src/steps/validate.py`）不動，照樣讀 `min_gap_words` 檢查 25
- `GAP_MARGIN` 寫成 `script/__init__.py` 的常數，不放考試設定（`content/exam-profile*.json`）：考試設定會快照進每套題組的 `content.json`，舊題組的快照沒有新欄位，放進去就得在程式寫預設值；而且它不是考試規則，是「怎麼叫 AI 寫才不容易差一點」的寫法
- 留 10 個字：被擋的 7 份差 1～4 個字，留 10 個字蓋得住；再多會讓稿子變長（S1 目標 650～800 字，10 題有 9 個間距，35 字 × 9 已占 300 多字）
- V 重寫的問題清單照舊寫「至少要 25」（程式量的就是 25），和指示寫 35 不衝突

### C：S1 規則 8 補上 S4 規則 10 的寫法

- S1 `src/steps/script/prompt.md` 規則 8 現在只有一句「Do not mention a second candidate answer for the same question」。照 S4 規則 10 補上：別在答案前後講另一個也能填進那一列的名詞或短語（除非是這題的 wrong_value 而且明確被否定）；要舉例說明時用動詞片語或描述；交稿前把前後兩輪的每個其他名詞放進那一列讀一遍，讀得通就改寫
- 例子**不用量測用的主題**（s1-car-0003 的 travel show、automatic、top level）：用了等於把答案告訴 AI，量出來的改善會偏高；改用別的主題的例子
- **S2、S3 不搬**：是選擇題、配對題，沒有「名詞填進空格」這回事；「別的選項也說得通」已經有規則 6、7（EXACTLY ONE correct answer、每個 item 對照七個選項），審稿擋下走 choice_fix。#308 M 組 S2 唯一一次審稿擋下（q07 選項 E 沒排除乾淨）屬於規則 6、7 的範圍，不是這條
- S4 規則 10 不動

### 指紋與舊題組

- `prompt_hash` 只算步驟指示檔（`meta.prompt_hash`）
- C 改了 S1 `script/prompt.md` → **所有 S1 題組的 script 顯示「script prompt 已改」（過期）**。已打包的成品不受影響，只是 `status` 顯示過期；進行中的 S1 題組下次 `run` 會停在 script，要 `--force` 重寫或 `accept` 認可。#310 為了不讓 S1 過期改在程式接文字；這次的改動是指示本身的規則，放程式裡會讓指示檔和實際送出的 prompt 對不起來，所以改檔
- A 不改指示檔（只改代入的數字）→ S2～S4 舊題組**不會**顯示過期，和 #310 一樣；指紋看不出這次改動，要追溯看每套存下的 `prompts/script.md`（裡面是 35 還是 25）。理由：舊稿子都已經過 V11（程式規則沒變），標過期只是假警報，還會讓進行中的 S2～S4 題組全部停下
- 指令列 `--model`、系統提示一樣不在指紋裡，屬同一類「怎麼叫 AI」

### 量測（AC-1～AC-4）

- **改之前**：#308 M 組 6 套（`docs/308-*/reviews/measure-effort.csv`、`acceptance-effort-20261201.md`），不重跑
- **改之後**：同樣 3 套（S1 `s1-car-0003`、S2 `s2-volunteer-0003`、S3 `s3-study-0002`）× 2 次，從 qg-accept 複製到 `results/measure-321/<id>-<第幾次>/`（不含錄音），`run <題組> --from plan --until ai_review --force --text claude`。現行設定：script medium、盲答 Sonnet 5.5
- 一次只跑一套，跑前 `ps` 確認沒有其他 `src run`、`claude -p`；總量上限 0.35M token，超過就停
- 不錄音、不跑 #307 listen
- 比較：
  - AC-1：V11 擋下次數（`measure.py` 的 `v_blocks`）、V 一次過
  - AC-2：S1 審稿擋下項目逐條判斷是不是「旁邊名詞也填得進」（`reviews/measure_review.py` 列出每次審稿會擋打包的項目）。改之前：S1 兩套各 1 次（travel show、automatic），都停下等人
  - AC-3：其他 V 規則、B1、AI 審稿最後結論（過／重做後過／停下）
  - AC-4：每套總 token（`measure.py`，含重寫）
- 已知差異：改之前的盲答是 Opus，現在是 Sonnet。#308 量過 token 數幾乎一樣（+1%），所以比 token 數；牌價不直接比（盲答那段減半）
- 每組只有 2 套，次數少，結論寫「看到／沒看到」，不當統計證據
- **建議採用的門檻**：V11 擋下次數 ≤ 改之前且 AC-2 次數 ≤ 改之前，其中至少一項下降；沒有新的 B1、沒有新的驗證停下；每套平均總 token 不高於改之前。不過就照實寫，交 Marsen 決定

## 任務

- [x] T1：A：`GAP_MARGIN`，代入 `{{MIN_GAP}}` 時加上
  - 影響：`src/steps/script/__init__.py`（填空、選擇題兩處）、測試
  - 驗證：測試確認 S1～S4 的 script prompt 寫 35、V11 仍以 25 擋；`uv run pytest -q`
  - 對應：AC-1
- [x] T2：C：S1 `script/prompt.md` 規則 8 補「別講另一個也填得進的名詞」
  - 影響：`src/steps/script/prompt.md`
  - 驗證：讀 render 出來的 prompt；`uv run pytest -q`（指紋相關測試）
  - 對應：AC-2
- [x] T3：README 寫指示間距 35／程式檢查 25、S1 舊題組過期
  - 影響：`README.md`
  - 驗證：目視
  - 對應：—（說明文件）
- [x] T4：量測改之後 6 套，比 AC-1～AC-4，寫驗收紀錄
  - 影響：`results/measure-321/`（不 commit）、`docs/321-*/reviews/`（CSV、驗收紀錄）
  - 驗證：`measure.py`、`measure_review.py` 產生的 CSV；前後比較表
  - 對應：AC-1、AC-2、AC-3、AC-4
- [x] T5：`uv run pytest -q`、`uv run ruff check .` 全過；commit、push、開 PR（不合併）
  - 影響：—
  - 驗證：指令輸出
  - 對應：—（交付）

### 產出前對照
- 未被任務負責的 AC：無
- 對不到 AC 的任務：T3（文件）、T5（交付），不超出範圍

## 決定紀錄（團隊）

1. 留 10 個字（35）：蓋住 #308 量到的 7 份差 1～4 字；不留更多，免得稿子變長
2. `GAP_MARGIN` 放程式常數不放考試設定：快照沒有新欄位會要寫預設值；它是寫稿技巧不是考試規則
3. A 不改指示檔（S2～S4 不過期）、C 改指示檔（S1 過期）：理由見〈指紋與舊題組〉
4. C 只做 S1；S2、S3 是選擇題，已有規則 6、7；S4 本來就有
5. C 的例子不用量測主題，避免量測偏高

6. 量測後看到 S1 住宿名稱不拼字母（舊指示 8 份有 7 份 AI 自發拼、新指示 3 份 0 份，獨立 review 判斷很可能是新規則 8 引起）。Marsen 12/01 決定同一張修：主題裡要聽拼字才寫得出的專有名詞欄位從 `word` 改成 `name_spelled`／`place`（car-rental `hotel_name`、`company_name`，clinic-registration `employer`，gym-membership `employer`、`campus`，job-agency `current_employer`，library-card `branch`）。選改類型不選改指示：類型改了 V8 查得到，不靠 AI 自己判斷什麼算專有名詞；不放寬 V 規則。影響：這些欄位算進專有名詞題數上限（V15），抽題基準 50 筆有 6 筆換了欄位／陷阱、1 筆（種子 20）只換了選角；有快照的舊題組不受影響（`topic-usage` 會列出用舊主題的題組），沒快照的會標過期。重跑 S1 2 套：住宿名稱 2／2 有拼，V11、旁邊名詞都還是 0，見驗收紀錄

## 實作差異

- golden 測試（`tests/golden/render.json` 兩組 S1 script prompt、`hash.json` 的 script 指紋）照新指示檔更新；`tests/test_section4.py` 原本鎖住 S1 指示檔不能動，改成記下這次 Marsen 決定接受 S1 script 過期（舊指紋 `3d812eac072c1e0b`）
- 新增 `tests/test_gap_margin.py`：S1～S4 的 script prompt 寫 35（S4 是 review 後補的）；V11 隔 30 個字照樣過、隔 21 個字擋（訊息「至少要 25」）
- review 後（決定紀錄 6）：改 5 個主題檔的 7 個欄位；`tests/fixtures/section1-draw-baseline.json` 重產 7 筆（6 筆換了欄位／陷阱，種子 20 只換了選角）並在 `test_section1_unchanged.py` 記原因；`test_topic_usage.py` 的 library-card fixture 骨架是舊類型，`branch.type` 列入「改了也不影響」並寫明原因；`measure_review.py` 改照審稿次數取檔

## 待釐清
- 無（A＋C、不做 B 已由 Marsen 12/01 決定）
