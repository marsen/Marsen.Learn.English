# Design: Section 4 補主題，撐得起 28 套完整考卷（#314）

**來源**：#314 驗收條件（判級 `build`：不寫 spec，要寫 design）

| 編號 | 驗收條件 |
|---|---|
| AC-1 | Section 4 補到足夠的主題（數量在 design 決定，要撐得起 28 套，建議 14 個主題 × 2 個情境） |
| AC-2 | 每個主題標好國家／Host（照 #284 的規則），題材貼近真實雅思 Section 4 學術演講 |
| AC-3 | 每個新主題至少實際產生一套、通過 V 規則，跑到 AI 審稿（不錄音，比照 #301） |
| AC-4 | 原有測試全部通過 |
| AC-5 | （2026-11-27 Marsen 加）README 寫清楚新增主題的 SOP：新增主題檔、擴充分配表、檢查不撞題材、跑哪些測試；修改／刪除主題的連動在 #316、#317 |

相關：#278（28 套完整考卷）、#279（Section 4 的做法，`docs/279-…/designs/design-section4.md`）、#284（國家／Host 規則、Section 4 開場要像大學講課）、#301（Section 2、3 補主題，design 在 `qg-301`，Marsen 已照建議核可、實作中；本張的分配表疊在它的分配表草案上）。

## 現況與問題

1. **只有 3 個主題**：`content/topics/` 裡 Section 4 只有 `coral-reefs`、`memory-sleep`、`roman-concrete`，28 套平均一個主題要用 9–10 次。
2. **Section 4 的筆記寫死在主題檔，情境不換筆記**（和 Section 2、3 最大的不同）：S2、S3 的主題檔沒有表格，題目由 plan 依情境寫，所以 #301 在情境 `setting` 寫明焦點就夠。S4 的筆記列（`form.rows`，每列一句帶空格的句子）和欄位池都在主題檔，抽籤只從 13 列抽 10 列，`variants` 只影響 plan、script 看到的一句 `setting`。
   - 結果：同一個主題的兩套至少有 7 列筆記一樣，而句子一樣、答案通常也一樣（例如 `coral-reefs` 的「Bleaching usually follows a rise in the sea's ____」，答案幾乎一定是 temperature，見 `qg-accept/results/sets/s4-coral-0001` 的 q03）。同主題第二次用等於重考一份。
   - 程式已經有解法：欄位可以帶 `only_variants`（Section 1 的 `hotel-booking`、`delivery-service` 在用），`draw`（`src/steps/draw.py` 第 103 行）只從那個情境的欄位抽，`validate`（第 55、67 行）會擋錯情境的欄位，`build_paper` 只印抽到的列。**S4 的情境焦點要寫成「每個情境有自己的一組筆記列」**，不是只改 `setting`。
3. **`public` 情境和寫稿指示衝突**：三個主題的第二個情境都是 `public`（「大學對外開放的公開講座，聽眾是一般民眾」），但 #284 在 `src/steps/script/prompt.s4.md` 規則 2 加了「開場要像大學講課……not a speaker at a public evening talk for local residents」。`s4-memory-0001` 抽到的就是 `public`，情境和指示互相打架。新情境全部要是大學課堂。
4. **現有兩個情境只寫聽眾，沒寫焦點**：`undergraduate`、`public` 的筆記一樣，差別只在聽眾，等於沒有第二個情境。
5. **測試假設 3 個主題**：`tests/test_section4.py` 第 36 行 `assert len(topics) == 3`、第 38 行只檢查不和 Section 1 的簡稱重複。
6. **題組名稱用主題 id 的第一個字**（`src/nb_state.py` 第 75 行），同 section 第一個字不能重複。
7. **AI 審稿對現有兩套的意見**（`qg-accept/results/sets/s4-*/review-report.md`）：答案通過，主要是「筆記的提示字和逐字稿太像、偏簡單」。這是寫稿的問題，不在這張；但寫新筆記時要避開「空格旁邊放一個會被原樣念出來的形容詞」（例如 coral 的 `a rough {}` → 逐字稿 `texture was rough`）。

## 做法

### 1. 數量：14 個主題 × 2 個情境，每個情境一組自己的筆記

| 方案 | 主題數 | 同主題出現 | 要寫的筆記組 | AC-3 要產生的新題組 |
|---|---|---|---|---|
| A. 28 × 1 | 28 | 1 次 | 25 組新主題（＋3 個現有主題不動） | 25 |
| **B. 14 × 2（採用）** | 14 | 2 次（不同情境、不同筆記） | 11 個新主題 × 2 ＋ 3 個現有主題各補 1 組 ＝ 25 組 | 14（11 個新主題的 v1 ＋ 3 個現有主題新寫的 v2） |
| C. 10 × 3 | 10 | 3 次 | 7 × 3 ＋ 3 × 2 ＝ 27 組 | 10–16 |

- 採 B：S4 每個情境都要寫自己的一組筆記，所以 A、B 要寫的量差不多（都是約 25 組、每組 12–13 列）；差別在 B 和 Section 1、2、3 一樣是 14 個主題、各用 2 次，分配表可以照同一套規則排，AC-3 也不會把 #278 的量產整個搬進來。A 最像真考試（劍橋題本 Section 4 不重複），列為之後擴充的方向（M2）。
- **每個主題能用幾次**：28 套內 2 次，一個情境一次；之後要超過 28 套，先替主題加第 3 個情境（第 3 組筆記），不重複用舊情境。

### 2. 主題怎麼挑（AC-2）

- **照真實雅思 Section 4**：一位講者（大學講師）對修課學生講一堂學術課，聽眾不插話；內容是一般受過教育的人聽得懂的學科知識（動物行為、生態、科技史、心理、經濟、地球科學、健康），常見結構是「背景 → 研究或例子 → 影響 → 應用或未來」。答案是一般名詞，不是專有名詞、地名、專業術語（`prompt.s4.md` 規則 2 已規定）。
- **學科分散**：14 個主題橫跨 13 個學科，生物類不超過 4 個。
- **每個情境寫三件事**：
  - `setting`：**哪一門課、第幾年、這堂講什麼**（例如「二年級『海洋保育』選修課，這堂講珊瑚怎麼繁殖和漁業的影響」），一律是大學課堂（現況第 3 點）。
  - `announce`：播報念的整句（`You will hear a lecture about …`），寫這個情境的焦點，不寫主題的大標。`speak` 依「情境 → 主題 → 預設」讀（`src/steps/speak.py` 第 19、30 行），不用改程式。
  - **自己的一組筆記**：12–13 列、分 3–4 段（段標題就是講課的結構），每個欄位帶 `only_variants: [<這個情境>]`。兩個情境的筆記列不共用，段標題也不同。這樣抽到 10 列時，同主題兩套沒有一列一樣。
- **筆記列的寫法**（照現有三個主題）：`type: word`、`answer_policy: exact_word`、`max_words: 1`、`allowed_traps: [paraphrase, distractor, none]`、`instruction: Write ONE WORD ONLY for each answer.`、`section_styles` 全部 `list`。句子裡寫明的事實講者一定要念到（規則 12），所以句子要寫得能讓講者自然說出、又不把答案前後的字原樣寫在句子裡（現況第 7 點）。
- **國家／Host**：全部 `"country": "GB"`、`"host": "A"`；`speakers` 一位 A，`role` 寫「XX 學講師，獨自講課」（#284 規則 2：S4 的 Host 是講者）。理由見 D3。
- **id 規則**：第一個字在 Section 4 內不重複，也不和 Section 1、2、3 的第一個字重複（題組名稱、完整考卷裡比較好認）；情境 id 不用 `customer_ages` 的鍵（`student`、`retiree`、`parent`、`family`、`couple`），也不再用 `public`。
- **主題的大標要包得住兩個情境**：`form.title`（題目卷大標）、`title`（中文名，會進 plan 的 `Topic:`）、`about` 是兩個情境共用的，寫成主題層級（例如「Coral Reefs」，不是「Coral Reefs: Bleaching and Recovery」）。

### 3. 主題清單草案

題組名稱是 `s4-<第一個字>-NNNN`。「段落」是那組筆記的段標題，也是講課的順序。所有情境都是大學課堂。

| # | id（題組名） | 學科／講者（A） | v1：id、課、段落 | v2：id、課、段落 |
|---|---|---|---|---|
| 1 | `coral-reefs`（現有，改） | 海洋生物學講師 | `undergraduate`（現有筆記不動，改 `setting`）一年級海洋生物導論／Background、Causes of bleaching、Research findings、Restoration work | `reef-life`（新寫）二年級海洋保育選修／Reproduction、Partnerships on the reef、Fishing pressure、Protected areas |
| 2 | `memory-sleep`（現有，改） | 心理學講師 | `undergraduate`（現有筆記不動）一年級心理學導論／Early ideas、Stages of sleep、A key study、Practical advice | `ageing`（新寫，取代 `public`）二年級發展心理學／Sleep across the lifespan、Memory in later life、A long-term study、Helping older adults |
| 3 | `roman-concrete`（現有，改） | 考古學講師 | `undergraduate`（現有筆記不動）一年級考古導論／Background、Ingredients、Why it lasts、Modern research and uses | `building-site`（新寫）二年級古代建築技術／Materials and transport、On the building site、Domes and vaults、Conservation today |
| 4 | `octopus-intelligence`（octopus） | 動物行為學講師 | `problem-solving` 一年級動物行為導論／The octopus brain、Laboratory experiments、Tool use in the wild、Why intelligence evolved | `camouflage` 二年級感官生態學／How the skin changes、Hunting、Defence、Studying octopuses in captivity |
| 5 | `bee-pollination`（bee） | 生態學講師 | `colony-decline` 一年級生態學／Why bees matter、Causes of decline、A field study、What farmers can do | `bee-communication` 二年級動物溝通／Life in the colony、The dance、Navigation experiments、Applications |
| 6 | `urban-heat`（urban） | 都市地理學講師 | `causes` 一年級都市地理／What a heat island is、Causes、Measuring the effect、Effects on health | `cooling-cities` 二年級都市規劃與氣候／Green roofs、Street trees、Reflective surfaces、Evaluating a city project |
| 7 | `ocean-energy`（ocean） | 能源工程講師 | `tidal-power` 一年級再生能源導論／How tides work、Types of tidal scheme、A pilot project、Environmental concerns | `wave-power` 二年級海洋工程／How wave devices work、Testing at sea、Costs、Future prospects |
| 8 | `clock-history`（clock） | 科技史講師 | `early-clocks` 一年級科技史／Sun and water clocks、Mechanical clocks、The pendulum、Effects on daily life | `time-at-sea` 二年級航海與科學史／The problem at sea、Early attempts、The marine clock、Standard time on land |
| 9 | `infant-language`（infant） | 語言學講師 | `first-words` 一年級語言學導論／Before birth、Babbling、First words、How adults speak to babies | `bilingual-children` 二年級兒童語言發展／Growing up with two languages、Earlier beliefs、Research findings、Advice for families |
| 10 | `consumer-choice`（consumer） | 經濟學講師 | `in-store` 一年級行為經濟學／Traditional theory、Shop layout、Prices and offers、A supermarket experiment | `online-shopping` 二年級消費者行為／Reviews and ratings、Default options、Delivery charges、Protecting shoppers |
| 11 | `gut-bacteria`（gut） | 營養學講師 | `diet` 一年級營養學導論／What lives in the gut、Effects of diet、A twin study、Practical advice | `early-life` 二年級公共衛生／How babies gain bacteria、Antibiotics、Pets and the countryside、Future treatments |
| 12 | `volcano-hazards`（volcano） | 地質學講師 | `prediction` 一年級地球科學／Why eruptions happen、Warning signs、Monitoring tools、A false alarm | `living-nearby` 二年級災害管理／Why people stay、Main hazards、Planning for an eruption、Recovery |
| 13 | `lighthouse-history`（lighthouse） | 海事史講師 | `engineering` 一年級工程史／Early lights、Building on rock、Lenses and lamps、Automation | `keepers` 二年級社會史／A keeper's duties、Living conditions、Families and supplies、Lighthouses today |
| 14 | `space-debris`（space） | 太空科學講師 | `the-problem` 一年級太空科學導論／What debris is、Tracking it、The risk of collisions、International rules | `clean-up` 二年級太空工程／Ideas for removal、A test mission、Designing satellites to burn up、Who should pay |

- 現有三個主題的 v1 筆記一個字都不改，只在每個欄位加 `only_variants: ["undergraduate"]`、`setting` 補焦點、加 `announce`；`public` 拿掉，換成新寫的 v2。
- 現有三個主題的大標改成主題層級：`coral-reefs` 的 `title`「珊瑚礁的白化與復育」→「珊瑚礁」、`form.title`「Coral Reefs: Bleaching and Recovery」→「Coral Reefs」、`about` → 「coral reefs」；`roman-concrete` 的 `title`「古羅馬混凝土為什麼耐久」→「古羅馬混凝土」；`memory-sleep` 的大標本來就包得住，不改。
- 避開的題材：不碰 S2、S3 的主題本身（志工、博物館導覽、食物浪費、植物生長實驗、成人學外語……）；題材相近的放「不同套」清單（第 4 節）。

### 4. 28 套怎麼分配（和 #301 一起看）

- S1、S2、S3 欄照抄 #301 design 第 4 節的分配表（草案）；本張只排 S4 欄。
- 規則和 #301 相同：第 1–14 套用 v1、第 15–28 套用 v2；兩輪各用每個主題一次；避開下面的「不同套」清單。
- **S4 的「不同套」清單**（題材相近，不放同一套）：coral-reefs × nature-reserve；memory-sleep × study-spaces-project；roman-concrete × museum-tour／town-redevelopment；bee-pollination × farm-park／plant-growth／nature-reserve；urban-heat × town-redevelopment；clock-history × museum-tour／bus-network；infant-language × language-learning／children-reading；consumer-choice × marketing-case-study／packaging-design／delivery-service；gut-bacteria × clinic-registration／food-waste-survey；volcano-hazards × field-trip；lighthouse-history × museum-tour／oral-history。
- 下表用程式排出（步長 1 輪轉，兩輪起點都從 `memory-sleep` 開始），已檢查 28 列都沒踩到上面的清單，S3＋S4、S2＋S4 的組合都不重複。和 #301 一樣是**草案**，最後分配由 #278 量產時定（#301 的表改了，這欄要跟著重排）。

| 套 | S1 | S2 | S3 | S4 |
|---|---|---|---|---|
| 1 | airport-customs | volunteer-programme v1 | food-waste-survey v1 | memory-sleep v1 |
| 2 | bike-hire | nature-reserve v1 | packaging-design v1 | roman-concrete v1 |
| 3 | car-rental | town-redevelopment v1 | plant-growth v1 | octopus-intelligence v1 |
| 4 | clinic-registration | outdoor-centre v1 | work-placement v1 | bee-pollination v1 |
| 5 | course-enrolment | recycling-centre v1 | tourism-impact v1 | urban-heat v1 |
| 6 | delivery-service | museum-tour v1 | language-learning v1 | ocean-energy v1 |
| 7 | flat-rental | arts-festival v1 | field-trip v1 | clock-history v1 |
| 8 | gym-membership | farm-park v1 | literature-review v1 | infant-language v1 |
| 9 | hotel-booking | bus-network v1 | dissertation-choice v1 | consumer-choice v1 |
| 10 | job-agency | charity-run v1 | marketing-case-study v1 | gut-bacteria v1 |
| 11 | library-card | sports-centre v1 | app-usability v1 | volcano-hazards v1 |
| 12 | lost-property | staff-induction v1 | study-spaces-project v1 | lighthouse-history v1 |
| 13 | restaurant-booking | theatre-tour v1 | children-reading v1 | space-debris v1 |
| 14 | tour-booking | campus-welcome v1 | oral-history v1 | coral-reefs v1 |
| 15 | airport-customs | museum-tour v2 | field-trip v2 | memory-sleep v2 |
| 16 | bike-hire | arts-festival v2 | literature-review v2 | roman-concrete v2 |
| 17 | car-rental | farm-park v2 | dissertation-choice v2 | octopus-intelligence v2 |
| 18 | clinic-registration | bus-network v2 | marketing-case-study v2 | bee-pollination v2 |
| 19 | course-enrolment | charity-run v2 | app-usability v2 | urban-heat v2 |
| 20 | delivery-service | sports-centre v2 | study-spaces-project v2 | ocean-energy v2 |
| 21 | flat-rental | staff-induction v2 | children-reading v2 | clock-history v2 |
| 22 | gym-membership | theatre-tour v2 | oral-history v2 | infant-language v2 |
| 23 | hotel-booking | campus-welcome v2 | food-waste-survey v2 | consumer-choice v2 |
| 24 | job-agency | volunteer-programme v2 | packaging-design v2 | gut-bacteria v2 |
| 25 | library-card | nature-reserve v2 | plant-growth v2 | volcano-hazards v2 |
| 26 | lost-property | town-redevelopment v2 | work-placement v2 | lighthouse-history v2 |
| 27 | restaurant-booking | outdoor-centre v2 | tourism-impact v2 | space-debris v2 |
| 28 | tour-booking | recycling-centre v2 | language-learning v2 | coral-reefs v2 |

- 已有的 `qg-accept/s4-coral-0001`（`undergraduate`）可以當第 14 套的 S4；`qg-accept/s4-memory-0001` 和 `qg-284/s4-roman-0002` 是 `public`，情境拿掉後不對應任何一列，要不要用由 #278 決定（本身沒壞，有快照）。

### 5. AC-3 怎麼產生

- 產生 14 套：11 個新主題各用 **v1** 一套，3 個現有主題各用**新寫的 v2** 一套（現有 v1 的筆記已經有 `s4-coral-0001`、`s4-memory-0001` 跑過）。指令：`uv run python -m src run --new --topic <id> --variant <情境> --text claude`，跑到 AI 審稿完成就停（不錄音、不打包、不合成）。
- 「通過 V 規則」＝驗證沒有擋的問題；同時記下盲答和 AI 審稿結論，給 #278 用。
- 被 AI 審稿擋下：照 README〈被 AI 審稿擋下時怎麼辦〉自動重寫一次；還是不過，**先看是不是筆記寫得不好**（例如空格旁的字會被原樣念出、兩列答案太像、句子裡的事實講不自然），是就改主題檔、重抽一套；第二套還是不過就停手，列進驗收紀錄交給 Marsen，不手改稿子（比照 #301 D7）。
- 每 5 套一批，跑完一批看一次 `stats` 和額度；碰到 5 小時用量上限就停、記下做到哪。`s4-memory-0001` 約 6 分鐘一套。
- 新主題的 v2 筆記這張不實際跑，只用測試（抽得出、印得出題目卷）和 T5 的人工檢查把關，#278 第二輪出題時才跑（R2）。

## 任務

- [x] T0：在 `feat/314-next`（worktree `qg-314`，從最新 main 開，已建立）上工作
  - 影響：—
  - 驗證：`git -C qg-314 log --oneline -1` 是 main 最新
  - 對應：—（前置）
- [x] T1：改現有 3 個主題：v1 欄位加 `only_variants`、補 `setting` 焦點和 `announce`；`public` 換成新寫的 v2（各 12–13 列、3–4 段）；大標改成主題層級
  - 影響：`content/topics/{coral-reefs,memory-sleep,roman-concrete}.json`
  - 驗證：`uv run pytest -q tests/test_section4.py`；`uv run python -m src draw --topic <id> --variant <v> --seed 1 --out /tmp/x` 兩個情境都抽得出，題目卷只有那個情境的列
  - 對應：AC-1、AC-2
- [x] T2：寫 11 個新主題檔
  - 影響：`content/topics/{octopus-intelligence,bee-pollination,urban-heat,ocean-energy,clock-history,infant-language,consumer-choice,gut-bacteria,volcano-hazards,lighthouse-history,space-debris}.json`
  - 內容：`section: 4`、`country: "GB"`、`host: "A"`、`speakers` 一位 A（講師）、`about`、`form`（`title`、`instruction`、兩個情境各 12–13 列、`section_styles`）、`variants` 兩個（各帶 `setting`、`announce`）、`fields_pool`（每個欄位一個 `only_variants`）；拼法英式
  - 驗證：同 T1
  - 對應：AC-1、AC-2
- [x] T3：測試改成支援 14 個主題，並加 Section 4 主題檔規則的測試
  - 影響：`tests/test_section4.py`（第 33–44 行）
  - 改：`len(topics) == 3` 改成每個主題的規則；第一個字不和 Section 1、2、3 重複
  - 新測試：每個主題至少 2 個情境；每個欄位都有 `only_variants` 且只屬於一個情境、兩個情境不共用欄位；每個情境至少 10 個欄位；每個情境有 `announce`（以 `You will hear` 開頭）；沒有 `public` 情境、情境 id 不是 `customer_ages` 的鍵；`country`、`host` 有寫且 Host 在說話者裡；每個情境抽 20 個種子都抽得出 10 題、`build_paper` 的列都屬於那個情境、每列的段標題都在 `section_styles` 裡
  - 驗證：`uv run pytest -q` 全過
  - 對應：AC-4、AC-1、AC-2
- [x] T4：README 更新
  - 影響：`README.md`〈Section 4（學術演講）〉的「主題」那一條（每個情境一組自己的筆記用 `only_variants`；情境都是大學課堂、帶 `announce`；id 第一個字不重複；每個主題在 28 套內用 2 次）
  - 驗證：人工讀過，和主題檔一致
  - 對應：AC-1
- [x] T4a：分配表變成檔案、加測試（AC-5 的「擴充分配表、檢查不撞題材」要有地方改、有東西檢查）
  - 影響：新增 `content/allocation.json`（#301 的 S1–S3 ＋ 本張的 S4，加 `apart` 不同套清單）、`tests/test_allocation.py`
  - 測試：每一項是那個 section 真的主題和情境；S2–S4 的情境最多用一次；題庫每個主題都在表裡（新增主題沒擴充表就失敗）；`apart` 的兩個主題不同套
  - 驗證：`uv run pytest -q tests/test_allocation.py`
  - 對應：AC-5
- [x] T4b：README〈新增或替換〉加〈新增主題的步驟〉：寫主題檔（各 section 的規則）、擴充 `allocation.json`、檢查不撞題材（`apart`）、跑哪些測試、實際出一套；改／刪主題指向 #316、#317
  - 影響：`README.md`
  - 驗證：人工讀過，照步驟走得通（本張新增 11 個主題就是照這幾步做的）
  - 對應：AC-5
- [x] T5：主題檔自己檢查一輪（不花額度）（v1 以 T6 實跑結果代替；11 組新 v2 筆記 2026-11-30 補人工檢查、改了 49 列，見驗收紀錄）
  - 影響：無（只讀）
  - 內容：對每組筆記問四個問題：段落順序像不像一堂課？每列句子裡寫的事實講者講得自然嗎？空格旁有沒有會被原樣念出、讓題目變成只聽一個字的提示字（現況第 7 點）？和同主題另一組、和「不同套」清單有沒有撞？有問題回 T1、T2 改
  - 驗證：檢查結果寫進驗收紀錄
  - 對應：AC-2
- [x] T6：產生 14 套，跑到 AI 審稿
  - 影響：`results/sets/s4-*-0001`、`s4-{coral,memory,roman}-000N`（不進版控）；`docs/314-…/reviews/acceptance-<日期>.md`
  - 內容：照第 5 節；每 5 套一批；記每套的驗證、盲答、AI 審稿結論、重寫次數、`stats` 費用
  - 驗證：每套 `uv run python -m src status results/sets/<id>` 到「AI 審稿完成」、驗證沒有擋；驗收紀錄 14 列都有結果
  - 對應：AC-3
- [x] T7：收尾驗收
  - 影響：—
  - 驗證：`uv run pytest -q`、`uv run ruff check .` 全過；`git diff main --stat` 只有 `content/topics/`、`content/allocation.json`、`tests/`、`README.md`、`docs/314-…/`；不含 `notebooks/pipeline.ipynb`、`results/`；`src/` 沒有改動
  - 對應：AC-4

### 產出前對照

- 未被任務負責的 AC：無（AC-1：T1、T2、T3、T4；AC-2：T1、T2、T3、T5；AC-3：T6；AC-4：T3、T7；AC-5：T4a、T4b）
- 對不到 AC 的任務：無（T0 是前置）

## 測試方式

- 單元測試（`uv run pytest -q`）：主題檔格式、國家／Host、每個情境自己的筆記、抽籤和題目卷只用到那個情境的列、id 第一個字不重複。現有測試改成不假設只有 3 個主題。
- 實際出題（T6）：14 套，看驗證、盲答、AI 審稿結論；這一步才驗得出「筆記撐不撐得起 10 題、講者念得自不自然」。
- golden 回歸基準用凍結的題庫（`tests/golden/content`），加主題不影響。
- 不改程式、不改指示檔，`test_section4.py` 釘住的指示檔雜湊不用動。

## 會不會讓現有題組過期

- **不會**。不改 `src/`、不改任何 `prompt*.md`，指紋鏈不變。
- 改現有三個主題檔（加 `only_variants`、改大標、換掉 `public`）：現有的 `s4-coral-0001`、`s4-memory-0001` 有 `content.json` 快照，下游步驟只讀快照，不受影響；`s4-memory-0001` 的情境 `public` 只在它的快照裡還在。T1 做完用 `status` 看這兩套（複製到暫存資料夾再看，不動 `qg-accept`）確認沒有標過期。
- 已經合成的完整考卷不受影響。

## 風險

- **R1 筆記寫得像講義，講者念出來不自然**：S4 的筆記要由人（這裡是 AI 團隊）寫，品質全看主題檔。`s4-coral-0001` 的審稿意見已經顯示「提示字和逐字稿太像」。T5 先檢查一輪，T6 被擋時先懷疑筆記。
- **R2 新主題的 v2 這張沒有實跑**：只有測試和人工檢查。#278 第二輪（第 15–28 套）才會第一次跑到，可能那時才發現某組筆記撐不起。可接受：比照 #301 只跑 v1；也可以在 M3 選擇這張全部 28 組都跑一次。
- **R3 額度**：14 套約 60–90 次 `claude -p`（plan、script、盲答、審稿，加重寫）。分批跑，碰到上限就停。
- **R4 題目卷 `section_styles` 會帶另一個情境的段標題**：`build_paper` 原樣複製整份 `section_styles`，題目卷會多幾個沒用到的鍵。schema（`set.schema.json` 第 44 行）只限定值是 `list`／`paragraph`，notebook 預覽（`src/nb_ui.py` 第 178 行）也只照列的 `section` 查；網站端是否同樣只照列查，T6 抽一套用網站的檢查程式驗 `set.json` 時順便確認，有問題再開票，這張不改程式。
- **R5 同主題兩堂課大標一樣**：題目卷大標是主題層級（例如兩套都是「Coral Reefs」），段標題和內容不同。真實雅思不會同主題出兩次，學生做到第 15 套以後會看到熟悉的大標；可接受（同 Section 1）。
- **R6 口音變化少**：全部 GB（同 #301 的風險）。

## 決定紀錄

| # | 誰決定的 | 決定了什麼 | 選了哪個 | 依據 |
|---|---|---|---|---|
| D1 | 團隊 | 主題數量 | 14 個主題（現有 3 個＋新增 11 個）× 2 個情境；每個主題在 28 套內用 2 次 | 和 Section 1、#301 的 S2、S3 一樣，分配表規則一致；S4 每個情境都要寫筆記，A、B 寫的量差不多，B 的 AC-3 少一半 |
| D2 | 團隊 | 同主題兩次怎麼不像同一份 | 每個情境一組自己的筆記（欄位帶 `only_variants`，兩組不共用），加情境自己的 `announce`；不改程式 | S4 的筆記寫死在主題檔，只改 `setting` 兩套至少 7 列一樣（現況第 2 點）；`only_variants` 是現有機制。憲章 IV（KISS） |
| D3 | 團隊 | 國家 | 全部 GB，Host 都是 A（講者） | 現有主題全是 GB；#284 定了整份考卷拼法統一英式，S4 混美國主題會讓同一份考卷拼法不一致；和 #301 D3 一致 |
| D4 | 團隊 | 情境的聽眾 | 一律大學課堂（v1 一年級導論、v2 二年級進階課），拿掉 `public` | #284 在 `prompt.s4.md` 規則 2 要求開場像大學講課，`public` 和它衝突；真實雅思 Section 4 也是大學講課 |
| D5 | 團隊 | 現有三個主題的 v1 筆記 | 一個字不改，只加 `only_variants` | 已經跑過、審稿通過；改了沒有收益 |
| D6 | 團隊 | 大標 | `form.title`、`title`、`about` 改成主題層級，兩個情境共用 | 程式只支援主題層級的大標；加情境層級大標要改程式，YAGNI |
| D7 | 團隊 | 28 套分配 | 疊在 #301 的分配表上，S4 用步長 1 輪轉並避開「不同套」清單；表是草案，最後由 #278 定 | 分配屬於量產；這張只負責撐得起，且要和 S2、S3 一起看不撞題材（issue 判級要求） |
| D8 | 團隊 | AC-3 跑哪幾組 | 11 個新主題的 v1 ＋ 3 個現有主題新寫的 v2，共 14 套，跑到 AI 審稿，不錄音 | 「每個新主題至少一套」；現有主題的新筆記也是新的，要實跑；錄音和合成留給 #278（比照 #301 D6） |
| D9 | 團隊 | 被擋時怎麼辦 | 自動重寫一次 → 懷疑筆記就改主題檔重抽一次 → 還不過就停手列給 Marsen，不手改稿子 | 比照 #301 D7；筆記的問題要在主題檔解決 |
| D10 | 團隊 | 主題 id | 第一個字在四個 section 之間都不重複，加測試 | 題組名稱用第一個字；完整考卷裡四段的題組名好認 |
| D12 | 團隊 | 分配表放哪 | `content/allocation.json`（機器讀得懂）＋ `tests/test_allocation.py`；design 裡的表只是當時的草案 | AC-5 要「擴充分配表、檢查不撞題材」有固定的地方改、有測試擋；放在 design 裡改了也沒人檢查。程式不讀它，不影響抽籤和快照 |
| D13 | Marsen（2026-11-27） | M1～M5 | 全部照建議：主題清單照草案、14 × 2、AC-3 只跑 14 套、`s4-memory-0001` 不算進 28 套、只跑到 AI 審稿不錄音 | coordinator 轉達 |
| D14 | Marsen（2026-11-27） | 新增 AC-5 | README 寫新增主題的 SOP；改／刪主題的連動在 #316、#317 | issue 更新 |
| D11 | 團隊 | 多出來的 `section_styles` 鍵 | 不改程式，接受 | schema 允許、預覽只照列查（R4）；改 `build_paper` 會動到 Section 1 的題目卷輸出 |

## 待 Marsen 決定

2026-11-27 Marsen 核可：M1～M5 全部照建議（D13）。

- [x] **M1：主題清單草案**（第 3 節，14 個主題、28 組筆記的段落）。**建議**：照草案；想換的主題直接點名，換成同樣是一般人聽得懂的學科課，不影響其他設計。
- [x] **M2：14 × 2，還是 28 × 1（每套 S4 都是不同主題，最像真考試）**。**建議**：先 14 × 2。S4 兩案要寫的筆記量差不多，但 14 × 2 讓 AC-3 只跑 14 套、和其他 section 同一套分配規則；之後要擴充到 28 套以上時，再把各主題的 v2 拆成獨立主題或加新主題。
- [x] **M3：AC-3 只跑 14 套（v1 為主），還是 28 組筆記都跑一次**。**建議**：只跑 14 套；新主題的 v2 留到 #278 第二輪。全跑要多 14 套的額度，等於把 #278 一半的 S4 量產搬進來。
- [x] **M4：`s4-memory-0001`（`public` 情境）要不要算進 28 套**。**建議**：不算，第 1 套用新產生的 `memory-sleep` v1；它本身沒壞，留著當參考，由 #278 最後決定。
- [x] **M5：AC-3 只跑到 AI 審稿、不錄音**。**建議**：同意，錄音和合成留給 #278 量產（同 #301 M5）。
