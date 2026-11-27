# Design: Section 2、3 補主題，撐得起 28 套完整考卷（#301）

**來源**：#301 驗收條件（判級 `build`：不寫 spec，要寫 design）

| 編號 | 驗收條件 |
|---|---|
| AC-1 | Section 2、3 各補到足夠的主題（數量在 design 決定，要撐得起 #278 的 28 套） |
| AC-2 | 每個主題標好國家／Host（照 #284 的規則） |
| AC-3 | 每個新主題至少實際產生一套、通過 V 規則 |
| AC-4 | 原有測試全部通過 |

相關：#278（28 套完整考卷）、#299（配對題固定套路，AC-1 統計在 #299 留言）、#284（國家／Host 規則，README〈國家、Host、用詞、拼法〉）。

## 現況與問題

1. **各只有一個主題**：`content/topics/` 裡 Section 2 只有 `volunteer-programme`、Section 3 只有 `study-spaces-project`，各 2 個情境。Section 1 有 14 個主題（32 個情境），而且每個主題已經有 2 套題組（`Question.Generator/results/sets/s1-*-0001`、`-0002`），Section 1 撐得起 28 套；Section 2、3 撐不起。
2. **同主題重複用，內容就撞**（實例，`qg-accept/results/sets/`）：
   - `s2-volunteer-0001`（welcome-evening）、`-0002`（open-day）、`-0003`（welcome-evening）三套的配對題**都是「志工工作」**，community garden、homework club、reception／welcome desk 三套都出現，food bank 出現兩次。換了情境也一樣，因為情境只寫了聽眾，沒寫兩半各講什麼。
   - `s3-study-0001`（planning）配對的是「研究方法」、`s3-study-0002`（feedback）是「報告各部分」，兩個情境寫明了焦點，就沒撞。
   - 結論：**情境要寫明前半（單選）講什麼、後半（配對）五樣東西是什麼**，同主題第二次用才不會像同一份。
3. **抽籤不避開用過的主題**：`exam-profile-section{2,3}.json` 的 `topic_cooldown_days` 是 0，`run --new --section 2` 是純隨機。28 套要照分配表用 `--topic <id> --variant <id>` 指定。
4. **測試假設只有一個主題**：`tests/test_choice.py` 第 37–38、81、93 行用 `s["topics"][0]`、`len(s["topics"]) == 1`；`tests/test_locale.py` 第 115 行也是。多了主題，`draw` 抽到的主題和 `topics[0]` 可能不同，這些測試會壞（AC-4 要處理）。
5. **題組名稱用主題 id 的第一個字**（`src/nb_state.py` `next_name`：`s2-<第一個字>-0001`）。同一個 section 兩個主題第一個字一樣（例如再加一個 `study-…`），編號會混在一起。
6. **Section 3 的導師或同學由聲音年齡決定**：`study-spaces-project` 的 A 寫「聲音年輕是同組同學，中年以上是導師」，`assign_cast` 對 A 不限年齡。情境如果寫死「導師給回饋」，抽到年輕聲音就矛盾。另外 B 的年齡依 `voices.json` 的 `customer_ages[情境 id]`，情境 id 剛好叫 `student`、`parent`、`family`、`couple`、`retiree` 會被套年齡限制。
7. **#299 的原因還在**：`src/steps/plan/prompt.s2.md`、`prompt.s3.md` 第 33 行，配對每一題的 `plan` 都要寫「which other option will seem possible for a moment and why it is ruled out」，連陷阱是 `paraphrase` 的題也要點名排除一個選項（`s2-volunteer-0002` 的配對 q07、q09、q10 是 paraphrase，照樣被要求點名排除）。這和程式給的陷阱欄（`CHOICE_PLAN_TRAP["paraphrase"]`：wrong options are excluded by what is said）矛盾。`plan` 指示檔的指紋在指紋鏈裡（`src/core/meta.py` `prompt_hash`），**改它會讓所有 Section 2、3 題組的 plan 以下全部過期**。

## 做法

### 1. 數量：每個 section 14 個主題 × 2 個情境，每個主題在 28 套裡用 2 次（每個情境 1 次）

| 方案 | 主題數 | 同主題出現 | 新寫主題檔 | AC-3 要產生的新題組 |
|---|---|---|---|---|
| A. 28 × 1 | 28 | 1 次 | 27 × 2 | 54（等於全部量產） |
| **B. 14 × 2（採用）** | 14 | 2 次（不同情境、不同焦點） | 13 × 2 | 26（加上現有兩個主題的題組，就是第 1–14 套的 S2、S3） |
| C. 10 × 3 | 10 | 3 次 | 9 × 2 | 18 |

- 採 B：和 Section 1 一樣是 14 個主題、各用 2 次，學生做完 28 套最多遇到同主題兩次，而且兩次的聽眾和焦點不同。C 一個主題要撐三種不撞的焦點，志工的實例顯示很難。A 最像真考試（劍橋題本同一主題不重複），但主題檔要多寫一倍，而且 AC-3 等於把 #278 的量產整個搬進來。
- 產生的總套數三案都一樣是 28（AC-3 產生的那 26 套就是 28 套的一部分，不是額外的），差別只在要寫多少主題檔、同主題重複幾次。
- **每個主題能用幾次**：28 套內 2 次，一個情境一次；同一個情境不重複用。之後要超過 28 套，先替主題加第 3 個情境（焦點和前兩個不同），不重複用舊情境。

### 2. 主題怎麼挑

- 照劍橋雅思題本 Section 2、3 常見的情境類型（不是照抄哪一本的題目）：
  - Section 2：一個人對一群人說明日常的事，常見是設施導覽、活動介紹、新人說明、地方電台、社區會議。
  - Section 3：兩個人討論課業，常見是作業或研究的規劃、資料收集後的發現、報告怎麼改、實習或野外考察回顧、選題。答案多是意見、理由、決定。
- 每個情境的 `setting` 寫三件事：**誰對誰說（或誰和誰討論）**、**前半（單選 5 題）講哪個面向**、**後半（配對）的五樣東西是什麼**。配對的五樣東西同主題兩個情境不同，跨主題也盡量不同（不要每個 S3 都是「報告各部分」）。
- 避開和 Section 1、4 撞題材（例如 S1 `gym-membership` 和 S2 `sports-centre` 不放同一套，見第 4 節的「不同套」清單）；S3 不碰 S4 的珊瑚、睡眠記憶、羅馬混凝土。
- **國家／Host（AC-2）**：全部 `"country": "GB"`、`"host": "A"`（理由見決定紀錄 D3）。S2 的 A 是講者；S3 的 A 是導師或先開口的同學（照 #284 規則 2），B 是學生。S3 每個情境都要寫成「A 是同學或導師都說得通」（現況第 6 點）。
- **id 規則**：同一個 section 裡第一個字不重複（題組名稱用它）；S3 情境 id 不用 `customer_ages` 的鍵（`student`、`parent`、`family`、`couple`、`retiree`）。

### 3. 主題清單草案

情境數全部是 2（v1、v2）。「配對」欄是後半五樣東西是什麼；選項框（7 個）由 plan 出，通常是「評語／特色／決定」。

**Section 2（一人獨白，國家 GB，Host A＝講者）**

| # | id | 主題 | 講者（A） | v1：聽眾／前半／配對 | v2：聽眾／前半／配對 |
|---|---|---|---|---|---|
| 1 | `volunteer-programme`（現有，改情境） | 社區中心志工 | 志工協調員 | `welcome-evening` 新志工歡迎會／規定與訓練／五種志工工作 | `open-day` 開放日對居民／中心近況與怎麼加入／**中心五個空間的改變**（改寫，避開志工工作） |
| 2 | `museum-tour` | 地方博物館 | 導覽員／館方 | `guided-tour` 參觀團開場／門票、規定、動線／五個展廳的特色 | `reopening-radio` 地方電台介紹改裝重開／改了什麼／五項新活動適合誰 |
| 3 | `sports-centre` | 新運動中心 | 中心經理 | `members-induction` 新會員說明／預約與規定／五項設施的注意事項 | `open-day` 開幕日對居民／收費與開放時間／五種課程的特點 |
| 4 | `nature-reserve` | 自然保護區 | 巡守員 | `visitor-briefing` 遊客中心對遊客／安全與規則／五條步道的特色 | `conservation-day` 保育工作日對參加者／當天安排／五個區域要做的工作 |
| 5 | `arts-festival` | 小鎮藝術節 | 主辦人 | `radio-preview` 地方電台／緣起、票務／五個活動的特點 | `residents-meeting` 對附近居民／交通、噪音安排／五個場地的安排 |
| 6 | `staff-induction` | 新進員工第一天 | 人資主管 | `hotel-staff` 飯店新員工／排班、制服、規定／五個部門（或主管）負責什麼 | `supermarket-staff` 超市新員工／安全與休息／五個工作區的規定 |
| 7 | `town-redevelopment` | 市鎮中心改造 | 市府規劃人員 | `residents-meeting` 居民說明會／時程、施工影響／五個地點計畫的改變 | `radio-update` 電台進度報告／延誤與經費／五項設施的進度 |
| 8 | `farm-park` | 體驗農場 | 農場主人 | `family-visitors` 家庭遊客開場／規定、衛生／五個區域可以做什麼 | `school-teachers` 對帶校外教學的老師／預約、分組／五項活動的安排 |
| 9 | `theatre-tour` | 劇院 | 導覽員／劇院經理 | `backstage-tour` 後台導覽／劇院歷史、規定／五個空間的特色 | `new-season` 對會員介紹新一季／票價、會員優惠／五齣演出的特點 |
| 10 | `outdoor-centre` | 戶外活動中心 | 教練 | `adult-weekend` 週末課程參加者／安全、裝備／五項活動的要求 | `parents-evening` 對學生家長說明營隊／住宿、聯絡／五項安排的細節 |
| 11 | `bus-network` | 新公車路網 | 交通局發言人 | `radio-announcement` 電台／票價、時刻改變／五條路線的改變 | `new-residents` 對新搬來的居民／當地交通概況／五種交通方式的優缺點 |
| 12 | `campus-welcome` | 大學新生生活說明 | 學生服務處人員 | `international-students` 國際生／證件、住宿／五個服務單位能幫什麼 | `parents-day` 對新生家長／安全、費用／五項設施的開放安排 |
| 13 | `recycling-centre` | 回收新制 | 市府回收中心主任 | `residents-talk` 社區說明／收集日、垃圾桶／五種物品怎麼處理 | `centre-tour` 參觀團導覽回收中心／流程／五個作業區做什麼 |
| 14 | `charity-run` | 慈善路跑 | 主辦人 | `runners-briefing` 賽前對跑者／報到、路線／五個地點提供什麼 | `radio-appeal` 電台呼籲參加／目的、報名／五種參加方式的特點 |

**Section 3（兩人討論，國家 GB，Host A＝導師或先開口的同學，B＝學生）**

| # | id | 主題（科系） | v1：前半／配對 | v2：前半／配對 |
|---|---|---|---|---|
| 1 | `study-spaces-project`（現有，不改） | 自習空間使用研究 | `planning` 研究問題、資料收集／五種研究方法 | `feedback` 初步發現／報告五個部分要怎麼改 |
| 2 | `food-waste-survey` | 校園餐廳食物浪費（環境科學） | `planning` 為什麼選這題、範圍／五種收集資料的方式的決定 | `findings` 發現和意外／五類食物的發現 |
| 3 | `work-placement` | 實習回顧（商管） | `reflection` 實習的收穫和困難／五項工作任務的評價 | `report-planning` 實習報告怎麼寫／五種技能怎麼舉證 |
| 4 | `field-trip` | 野外考察（地理） | `planning` 交通、安全、分工／五個地點要做的測量 | `debrief` 考察後回顧／五項資料的問題 |
| 5 | `marketing-case-study` | 小型食品公司行銷個案（商科） | `choosing-angle` 選哪家公司、分析角度／五種行銷策略的評價 | `presentation-prep` 簡報準備／簡報五個部分怎麼呈現 |
| 6 | `children-reading` | 兒童閱讀習慣（教育） | `research-design` 研究對象、倫理／五篇文獻的評語 | `findings` 訪談結果／五種讀物的發現 |
| 7 | `packaging-design` | 環保包裝（設計） | `brainstorm` 設計需求／五種材料的評價 | `prototype-feedback` 試用回饋／五項使用者意見怎麼回應 |
| 8 | `tourism-impact` | 觀光對海邊小鎮的影響（觀光管理） | `planning` 研究範圍、資料來源／五個利害關係人的預期觀點 | `findings` 初步結果／五項影響的證據強弱 |
| 9 | `literature-review` | 期末報告找文獻（社會學） | `choosing-sources` 怎麼找、怎麼判斷可信／五個來源的評語 | `draft-feedback` 初稿意見／五個段落要怎麼改 |
| 10 | `app-usability` | App 使用者測試（資訊） | `test-plan` 測試對象、流程／五項功能要測什麼 | `results` 測試結果／五類受測者遇到的問題 |
| 11 | `oral-history` | 口述歷史：訪談老居民（歷史） | `interview-plan` 找受訪者、錄音同意／五個訪談主題怎麼問 | `analysis` 整理訪談／五位受訪者的貢獻 |
| 12 | `plant-growth` | 光照與植物生長實驗（生物） | `method` 實驗設計／五項器材或變項的決定 | `results` 結果與誤差／五組植物的結果 |
| 13 | `language-learning` | 成人學外語的動機（語言學） | `survey-design` 問卷設計／五類問題的評價 | `findings` 結果／五種學習方式的發現 |
| 14 | `dissertation-choice` | 選畢業論文題目（不限科系） | `comparing-ideas` 選題條件／五個候選題目的評語 | `timeline` 提案通過後／五項工作的時程安排 |

### 4. 28 套怎麼分配

- 第 1–14 套用每個主題的 v1，第 15–28 套用 v2。S1 照順序 14 個主題各兩次；S2、S3 用不同步長輪轉，讓兩輪的 S2＋S3 組合都不同（28 個組合不重複）。
- **不同套**清單（題材相近，不放同一套）：S1×S2：gym-membership×sports-centre、job-agency×staff-induction、tour-booking×museum-tour、bike-hire／car-rental×bus-network、bike-hire×outdoor-centre、course-enrolment／library-card×campus-welcome、flat-rental×town-redevelopment。S2×S3：recycling-centre×food-waste-survey／packaging-design、nature-reserve×field-trip、farm-park×field-trip／plant-growth、town-redevelopment×tourism-impact、campus-welcome×study-spaces-project、staff-induction×work-placement、museum-tour×oral-history、charity-run×volunteer-programme。S1×S3：restaurant-booking×food-waste-survey、job-agency×work-placement、library-card×study-spaces-project／literature-review、course-enrolment×language-learning。
- 下表是照上面規則用程式排出、檢查過「不同套」和組合不重複的**草案**；最後的分配是 #278 量產時定（已經合成的 `s1-tour-0002`、`s1-car-0003` 兩份要不要算進 28 套也在那裡決定）。S4 欄空著，見待 Marsen 決定 M4。

| 套 | S1 | S2 | S3 |
|---|---|---|---|
| 1 | airport-customs | volunteer-programme v1 | food-waste-survey v1 |
| 2 | bike-hire | nature-reserve v1 | packaging-design v1 |
| 3 | car-rental | town-redevelopment v1 | plant-growth v1 |
| 4 | clinic-registration | outdoor-centre v1 | work-placement v1 |
| 5 | course-enrolment | recycling-centre v1 | tourism-impact v1 |
| 6 | delivery-service | museum-tour v1 | language-learning v1 |
| 7 | flat-rental | arts-festival v1 | field-trip v1 |
| 8 | gym-membership | farm-park v1 | literature-review v1 |
| 9 | hotel-booking | bus-network v1 | dissertation-choice v1 |
| 10 | job-agency | charity-run v1 | marketing-case-study v1 |
| 11 | library-card | sports-centre v1 | app-usability v1 |
| 12 | lost-property | staff-induction v1 | study-spaces-project v1 |
| 13 | restaurant-booking | theatre-tour v1 | children-reading v1 |
| 14 | tour-booking | campus-welcome v1 | oral-history v1 |
| 15 | airport-customs | museum-tour v2 | field-trip v2 |
| 16 | bike-hire | arts-festival v2 | literature-review v2 |
| 17 | car-rental | farm-park v2 | dissertation-choice v2 |
| 18 | clinic-registration | bus-network v2 | marketing-case-study v2 |
| 19 | course-enrolment | charity-run v2 | app-usability v2 |
| 20 | delivery-service | sports-centre v2 | study-spaces-project v2 |
| 21 | flat-rental | staff-induction v2 | children-reading v2 |
| 22 | gym-membership | theatre-tour v2 | oral-history v2 |
| 23 | hotel-booking | campus-welcome v2 | food-waste-survey v2 |
| 24 | job-agency | volunteer-programme v2 | packaging-design v2 |
| 25 | library-card | nature-reserve v2 | plant-growth v2 |
| 26 | lost-property | town-redevelopment v2 | work-placement v2 |
| 27 | restaurant-booking | outdoor-centre v2 | tourism-impact v2 |
| 28 | tour-booking | recycling-centre v2 | language-learning v2 |

### 5. AC-3 怎麼產生

- 每個新主題用 **v1** 產生一套（S2、S3 各 13 套，共 26 套）：`uv run python -m src run --new --topic <id> --variant <v1> --text claude`，跑到 AI 審稿完成就停（不錄音、不合成）。這 26 套加上現有的 `volunteer`、`study` 題組，就是上表第 1–14 套的 S2、S3。
- 「通過 V 規則」＝驗證沒有擋的問題；同時記下盲答和 AI 審稿結論，給 #278 用。
- 被 AI 審稿擋下：照 README〈被 AI 審稿擋下時怎麼辦〉，自動重寫一次；還是不過，**先看是不是主題或情境寫得不好**（例如配對五樣東西太像、撐不起 7 個不重疊的選項），是就改主題檔、重抽一套；第二套還是不過就停手，列進驗收紀錄交給 Marsen，不手改稿子。
- 每 6 套一批，跑完一批看一次 `stats` 和額度，碰到 5 小時用量上限就停、記下做到哪。
- **錄音留給 #278**：錄音不花 Claude 額度，但每套約 10 分鐘、只能在 Marsen 的 Mac 上跑，和合成一起排。

### 6. #299 要不要一起做：建議一起做，排在 AC-3 出題之前

- **時機**：改 plan 指示會讓 Section 2、3 所有題組過期（現況第 7 點）。如果先照現在的指示產生 26 套，之後再修 #299，這 26 套要整套重出（plan、稿子、盲答、審稿全部重來）。先改再出題，只有現有 5 套（`s2-volunteer-0001～0003`、`s3-study-0001～0002`）會過期。
- **改法很小**：兩個 plan 指示檔第 33 行的配對 `plan` 說明，改成照陷阱欄寫：
  - `paraphrase`：不點名任何其他選項，只寫正確選項怎麼換句話說、其他選項靠內容排除；
  - `distractor`：點名一個其他選項並排除，**位置不固定**：可以在答案之前、之後，或同一個講者先說像 A、再自己修正成答案（S3 也可以兩人一來一往後同意）；在 `plan` 寫明用哪一種。
  - 陷阱配額本來就由抽籤決定（配方 C1～C3：paraphrase 4～6 題、distractor 4～6 題），所以「先排除」的比例會自然下降，不用新規則。
- **檢查**：AC-3 的 26 套跑完後，照 #299 AC-1 的分類方式重新統計（樣本從 8 份變 34 份），對照 #299 留言的表（先排除 60%）。不新增 V 規則（規則寫得太死又會變成另一種套路，#299 也擔心這點），統計結果貼回 #299。
- 這是 #299 剝出的 `build`，不在 #301 的驗收條件裡，所以列在待 Marsen 決定 M2；Marsen 不同意就跳過 T6，T7 照現在的指示出題。

## 任務

- [x] T0：在 `feat/301-next`（worktree `qg-301`，從最新 main 開，已建立）上工作
  - 影響：—
  - 驗證：`git -C qg-301 log --oneline -1` 是 main 最新
  - 對應：—（前置）
- [x] T1：寫 13 個 Section 2 主題檔，並改 `volunteer-programme` 的 `open-day` 情境焦點
  - 影響：`content/topics/{museum-tour,sports-centre,nature-reserve,arts-festival,staff-induction,town-redevelopment,farm-park,theatre-tour,outdoor-centre,bus-network,campus-welcome,recycling-centre,charity-run}.json`、`content/topics/volunteer-programme.json`
  - 內容：每個檔 `section: 2`、`country: "GB"`、`host: "A"`、`about`、`announce`、`paper_title`（英式拼法）、`speakers` 一位、`variants` 兩個；情境 `setting` 寫明聽眾、前半、配對五樣東西；聽眾不同的情境各帶 `announce`
  - 驗證：`uv run pytest -q tests/test_locale.py tests/test_choice.py`（每個主題有國家、Host 在說話者裡、印出來的字過 V23）；`uv run python -m src draw --topic <id> --variant <v> --seed 1 --out /tmp/x` 每個情境抽得出來
  - 對應：AC-1、AC-2
- [x] T2：寫 13 個 Section 3 主題檔
  - 影響：`content/topics/{food-waste-survey,work-placement,field-trip,marketing-case-study,children-reading,packaging-design,tourism-impact,literature-review,app-usability,oral-history,plant-growth,language-learning,dissertation-choice}.json`
  - 內容：`section: 3`、`country: "GB"`、`host: "A"`；A 的角色照 `study-spaces-project` 的寫法（年輕是同學、中年以上是導師），B 是學生；情境寫成 A 是同學或導師都說得通；情境 id 不用 `customer_ages` 的鍵
  - 驗證：同 T1
  - 對應：AC-1、AC-2
- [x] T3：測試改成支援多主題，並加主題檔規則的測試
  - 影響：`tests/test_choice.py`（第 30–38 行改用 `sk["topic"]` 找主題；第 81、93 行改成「每個主題」）、`tests/test_locale.py` 第 115 行、新增或擴充主題檔測試
  - 新測試：S2、S3 每個主題至少 2 個情境；同一個 section 主題 id 第一個字不重複；S2 一位說話者、S3 兩位；S3 情境 id 不是 `customer_ages` 的鍵；每個 S2、S3 主題每個情境都抽得出骨架、選得到角色
  - 驗證：`uv run pytest -q` 全過
  - 對應：AC-4、AC-1、AC-2
- [x] T4：README 更新
  - 影響：`README.md`〈Section 2、3〉的「主題」那一條（列出主題數、情境要寫明前半和配對五樣東西、id 第一個字不重複、每個主題在 28 套內用 2 次）；〈新增或替換〉補一句 S2、S3 主題的寫法
  - 驗證：人工讀過，和主題檔一致
  - 對應：AC-1
- [x] T5：主題檔自己檢查一輪（不花額度）
  - 影響：無（只讀）
  - 內容：對每個情境問三個問題：前半撐得起 5 題單選嗎？配對五樣東西是同一類、能各配到 7 個選項裡不同的一個嗎？和同主題另一個情境、和「不同套」清單有沒有撞？有問題回 T1、T2 改
  - 驗證：檢查結果寫進驗收紀錄
  - 對應：AC-1
- [x] T6：（Marsen 同意 M2 才做）plan 指示的配對說明照陷阱欄寫，排除位置不固定
  - 影響：`src/steps/plan/prompt.s2.md`、`prompt.s3.md` 第 33 行附近；`tests/test_choice.py` 加測試：配對的 `plan` 說明不再要求每題點名排除、指示檔提到 paraphrase 不點名
  - 驗證：`uv run pytest -q`；`uv run python -m src status` 確認現有 5 套 S2、S3 題組顯示 plan 過期（預期內）
  - 對應：—（#299 剝出的 build；放在 T7 前面，避免 26 套出完就過期）
- [ ] T7：（2026-11-27 Marsen 暫停，一套都還沒跑）每個新主題用 v1 產生一套，跑到 AI 審稿
  - 影響：`results/sets/s2-*-0001`、`s3-*-0001`（不進版控）；`docs/301-…/reviews/acceptance-<日期>.md`
  - 內容：照第 5 節；每 6 套一批；記每套的驗證、盲答、AI 審稿結論、重寫次數、`stats` 費用
  - 驗證：每套 `uv run python -m src status results/sets/<id>` 到「AI 審稿完成」，驗證沒有擋；驗收紀錄 26 列都有結果
  - 對應：AC-3
- [ ] T8：（等 T7）（做了 T6 才做）重新統計配對題出現模式
  - 影響：驗收紀錄加一節；結果貼回 #299（由主管貼，工人不動 issue）
  - 驗證：分類表格式和 #299 留言一樣
  - 對應：—（#299 AC-2 的依據）
- [x] T9：收尾驗收
  - 影響：—
  - 驗證：`uv run pytest -q` 全過；`git diff main --stat` 只有 `content/topics/`、`tests/`、`README.md`、`docs/301-…/`（做了 T6 再加兩個 plan 指示檔）；不含 `notebooks/pipeline.ipynb`
  - 對應：AC-4


### 產出前對照

- 未被任務負責的 AC：無（AC-1：T1、T2、T3、T4、T5；AC-2：T1、T2、T3；AC-3：T7；AC-4：T3、T9）
- 對不到 AC 的任務：T6、T8（#299），列在待 Marsen 決定 M2；T0 是前置

## 測試方式

- 單元測試（`uv run pytest -q`）：主題檔格式、國家／Host、V23 拼法、每個情境抽得出骨架和選角、id 第一個字不重複。現有測試改成不假設只有一個主題。
- 實際出題（T7）：每個新主題一套，看驗證、盲答、AI 審稿結論；這一步才驗得出「主題撐不撐得起 10 題」。
- golden 回歸基準用凍結的題庫（`tests/golden/content`），加主題不影響。

## 會不會讓現有題組過期

- **加主題檔**：不會。現有 S2、S3 題組都有 `content.json` 快照，之後改題庫不影響；Section 1、4 沒動。
- **改 `volunteer-programme` 的 `open-day` 情境**：不會讓 `s2-volunteer-0001～0003` 過期（有快照），只影響之後抽的題。
- **T6（#299）**：會。現有 5 套 S2、S3 題組的 plan 以下全部標過期。已經合成的完整考卷（`results/out/exams/` 下的成品）不會變，網站上的也不受影響；只是之後要重組那幾份時要重出那一段。建議這 5 套不重出，量產時用新題組。

## 風險

- **配對五樣東西撐不起**：有些情境的五樣東西可能太像，選項做不出 7 個不重疊的。T5 先人工看一輪，T7 被擋時先懷疑主題。
- **AI 審稿擋下率高、額度不夠**：#284 的 Section 2 修了好幾輪；#302（選擇題被擋就重抽）、#309（審稿不穩）都還沒做。26 套約 150～250 次 `claude -p`（每套 plan、script、盲答、審稿，加重寫）。分批跑，碰到上限就停。
- **同主題第二次仍然像**：情境寫明焦點能減少，但 AI 可能還是寫出相似的細節（同樣的人名、設施）。#278 第二輪出題時抽查同主題兩套。
- **口音變化少**：全部 GB，美國口音只出現在 S3 的學生 B 和 S1 的客人。
- **Section 4 只有 3 個主題**：#278 的 28 套 Section 4 一樣撐不起，不在這張範圍（M4）。

## 決定紀錄

| # | 誰決定的 | 決定了什麼 | 選了哪個 | 依據 |
|---|---|---|---|---|
| D1 | 團隊 | 主題數量 | 每個 section 14 個主題（現有 1 個＋新增 13 個）× 2 個情境；每個主題在 28 套內用 2 次 | 和 Section 1 一樣；同主題 3 次以上已有撞題實例；28 × 1 主題檔多一倍且把量產搬進來 |
| D2 | 團隊 | 怎麼避免同主題兩次像同一份 | 情境 `setting` 寫明聽眾、前半、配對五樣東西，同主題兩個情境配對對象不同；不改程式 | `s2-volunteer` 三套配對都是志工工作；`s3-study` 兩個情境寫了焦點就沒撞。憲章 IV（KISS） |
| D3 | 團隊 | 國家 | 新主題全部 GB，Host 都是 A | 現有主題全是 GB；#284 決定 #17、#20 拼法整份統一英式，混美國主題會讓同一份考卷拼法不一致；聲音名單沒有 AU |
| D4 | 團隊 | Section 3 導師或同學 | 照現有寫法由聲音年齡決定，情境寫成兩種都說得通；不加程式限制 | YAGNI；約七成會抽到中年以上（導師），接近真實雅思導師／同學混合 |
| D5 | 團隊 | 28 套分配 | 第 1–14 套用 v1、第 15–28 套用 v2，輪轉並避開「不同套」清單；表是草案，最後由 #278 定 | 分配屬於量產；這張只負責撐得起 |
| D6 | 團隊 | AC-3 跑到哪 | 跑到 AI 審稿完成，不錄音 | AC-3 只要求通過 V 規則；錄音不花額度但要 Mac 時間，和 #278 的合成一起排 |
| D7 | 團隊 | 被擋時怎麼辦 | 自動重寫一次 → 懷疑主題就改主題重抽一次 → 還不過就停手列給 Marsen，不手改稿子 | 主題的問題要在主題檔解決，量產才不會一直踩 |
| D8 | 團隊 | #299 | 建議一起做，排在出題前（T6），不加 V 規則，用統計檢查 | 改 plan 指示會讓題組過期，先改只過期 5 套，後改要重出 26 套 |
| D9 | 團隊 | 主題 id | 同 section 第一個字不重複，加測試 | 題組名稱用第一個字 |
| D10 | Marsen（2026-11-27） | M1 主題清單 | 照第 3 節草案 | 「301 沒問題可以動工」 |
| D11 | Marsen（2026-11-27） | M2 #299 | 併進這張、排在出題前：S2、S3 plan 指示檔的配對說明照陷阱欄寫，paraphrase 不點名其他選項，distractor 排除位置不固定（T6、T8 照做） | 照建議 |
| D12 | Marsen（2026-11-27） | M3 國家 | 全部 GB | 照建議 |
| D13 | Marsen（2026-11-27） | M4 Section 4 主題 | 另開 #314，這張不做 | 照建議 |
| D14 | Marsen（2026-11-27） | M5 AC-3 範圍 | 只跑到 AI 審稿，不錄音 | 照建議 |
| D15 | 團隊（review 建議 2） | plan 指示第 10 條「至少兩種方式」 | 加條件「distractor 兩題以上時」，只有 0～1 題時不准在 paraphrase 題點名選項來湊 | 抽籤模擬約 13% 的配對只有 0～1 題 distractor。指示檔再改一次指紋，影響範圍和 T6 一樣（#301 之前的 S2、S3 題組 plan 以下過期；這張還沒出新題組） |
| D16 | 團隊（review 建議 4） | S3 個人作業主題的 A | `dissertation-choice`、`work-placement` 年輕的 A 是做過的學長姊；`literature-review` 是同修這門課、各寫各的同學；中年以上是導師 | D4「同學或導師都說得通」；這三個不是小組作業 |

## 待 Marsen 決定

- [x] **M1：主題清單草案**（第 3 節，S2、S3 各 14 個）。**建議**：照草案；想換的主題直接點名，換成同類型的，不影響其他設計。
- [x] **M2：#299 要不要併進這張、排在出題前（T6、T8）**。**建議**：要。不併的話，AC-3 的 26 套之後改 #299 時要整套重出。併了之後，#299 只剩「看統計結果決定要不要再調」，可以在這張驗收時一起關或留著觀察。
- [x] **M3：全部 GB，還是 S2、S3 各放 2～3 個 US 主題**。**建議**：全部 GB。#284 定了整份拼法統一英式；要加美國主題，得先決定一份考卷裡各段國家能不能不同。
- [x] **M4：Section 4 只有 3 個主題，28 套也撐不起**。**建議**：另開一張 PBI（同樣 14 × 2），這張不做。
- [x] **M5：AC-3 只跑到 AI 審稿、不錄音**。**建議**：同意，錄音和合成留給 #278 量產。
