# Design：S4 講稿自然帶入大數、小數，每套不一樣（#414）

**日期**：2026-12-29　**判級**：`build`，不寫 spec
**依據**：marsen/Marsen.Backlog#414

## 問題

- S4 講稿很少出現大數，幾乎沒有小數；有的話同情境常是同一個（太空垃圾清理的 4 套有 2 套都講 30,000 pieces，店內消費有 4 套都講 £4.99）
- `£2.5 million` 的錄音文字是「2 pounds.5 million」，`3.7 metres` 在非 Kokoro 的聲音是「three.seven metres」

## 隨機怎麼做：程式抽「講法」，數值由 AI 挑，用過的列出來避開

| 做法 | 選不選 | 理由 |
| --- | --- | --- |
| 程式抽數值 | 否 | 筆記內容是 AI 每套自己寫的（#405），抽題時還不知道數字要配什麼，會變成硬塞或假數字 |
| 只告訴 AI 用過哪些 | 否 | 數值不重複，但講法會集中在同一種（例如都是 million） |
| **混合** | **是** | 程式抽講法、列出用過的；AI 挑合內容的數字；程式查有沒有重複 |

- **講法**：大數從 millions／thousands 抽一種，小數從 measure（3.7 metres）／percent（4.5 per cent）抽一種。同情境用得最少的優先，一樣少才看種子。一套「用過」的講法＝講稿實際用的加上它抽到的，抽到沒用上的也算，不然會一直抽到同一個。只是優先選項，內容不合可以換，程式不查
- **亂數**另開一串，陷阱、題號、選角的結果不變

## 流程

1. **抽題**：筆記表由 AI 寫的 S4，骨架最上層多 `amounts: {styles, used}`。`used` 是同一個 `sets/` 裡同**主題**（兩個情境都看）講稿用過的大數、小數、價格和整句，抽題當下凍結
2. **寫稿**：程式把說明接在 script 的 prompt 最後面（`core/amounts.py` 的 `amounts_note`，和 #310 的 `READ_AS_NOTE` 同一種做法）：目標 2–3 個、最多 4 個，放在解釋背景的句子，不靠近答案，合常識，沒有自然的位置就換一件事講
3. **驗證**：V28、V29 不過就帶著原因自動重寫（沿用上限 2 次）

## 什麼算（`find_amounts`）

- **大數**：1,000 以上的數量，數字和文字寫法都認（`48,500`、`2.5 million`、`half a million`、`£340 million`）
- **小數**：有小數點的量
- **價格**：1,000 以下的金額（`£4.99`）。要比重複，但不算達成下限
- 不算：年份、時間、沒有數字的 `thousands of`、小整數

比的是值，不看單位和寫法（`2.5 million`＝`2,500,000`）。是不是年份、數量，和錄音念法用同一份規則（`speech/common/spoken.py`）。

## V28（擋，骨架有 `amounts` 才查）

1. 至少 1 個大數或小數
2. 不能和同**情境**的舊講稿是同一個值（同主題另一個情境的只在說明裡請 AI 避開）
3. 不在答案的證據句，也不在講出 `wrong_value` 的句子

## V29（擋，骨架有 `say_rules` 才查）：認得的寫法才放行

Marsen 的要求：出稿時就一次寫對，不靠重錄。所以是允許清單，認不出來的就擋（`src/core/say_check.py`）。

| 做法 | 選不選 | 理由 |
| --- | --- | --- |
| 列出念不對的寫法來擋 | 否 | 列不完；第一輪就漏了 ¥、`£10 Million` |
| 只看錄音文字有沒有殘留符號 | 否 | 沒有殘留但念錯的抓不到（`£10 Million` → ten pounds Million） |
| **認得的寫法才放行，再核對錄音文字** | **是** | 三道都過才放行 |

1. **原文**：每個含數字的片段要屬於一種認得的寫法，並算出該怎麼念。看前後文才知道的（年份還是數量、金額是不是在形容名詞、編號）沒有證據就擋
2. **每個字**：短的字、緊接數字的字要在詞表裡；全大寫、縮寫只准清單內的（見〈認字〉）
3. **核對**：該念的字要和 `prep` → `say_numbers` 的結果完全一樣

### 認字：查詞表，不列縮寫黑名單

第一版只要有母音就當一般的字，`200 ha`、`5 yrs`、`Sept` 都漏掉。改成詞表 `src/core/say_words.txt`（一行一字，大寫開頭的是人名地名和招牌用字）：

| 哪些字 | 怎麼查 |
| --- | --- |
| 4 個字母以下 | 要在詞表。句中大寫的要在大寫那一份（York、May、the Sun 可以；on Sat、Sept 擋） |
| 緊接數字，不管多長 | 要在詞表；3 個字母以下另查更小的清單（day、men、bus、per…），所以 `200 ha`、`5 zorp` 都擋 |
| 5 個字母以上、不在數字後 | 不查詞表，只擋一份小清單（approx、Thurs、assoc…） |
| 這一套的答案、筆記、題目、情境裡的字 | 放行，但縮寫和緊接數字的不算 |

- 詞表來源：CMU 發音字典和一般英文字典（Webster 1934，公有領域）都有的字和變化形、舊稿用過的字、手寫補的現代單位和用字（gigabytes、smartphones）。4 個字母以下的逐字看過，拿掉縮寫；5 個字母以上只掃過、抽看。執行時只讀這個檔。CMU 字典的授權聲明在旁邊的 `say_words.LICENSE.txt`
- 詞表漏字會多一次重寫，訊息會寫出是哪個字。加字直接加一行

### 沒逗號的 4 位以上數字：編號要有緊鄰的證據

- 直接講：編號名詞（number、code、reference、ID、card…）緊接數字，或中間只有「在哪裡、給誰」這類字再接 is（The number on the card is 38165、The number you'll need is 58263）。`The number had fallen to 4550`、`The highest number is 12550`、`The number of homes is` 都擋
- 用代稱講（It's 4550、Sorry, 582937、ends in 7316）：同一輪前文或前 4 輪要出現過編號名詞
- 比主管定的再緊一點：was 不算（The number was 4550 比較像數量）、membership 不能單獨接 is、number 前面只准固定的字

### 金額念 pound 還是 pounds：V29 自己判斷，再和錄音文字比

第二版的 V29 和錄音文字共用同一個判斷（`money_as_adjective`），判斷錯就兩邊一起錯，`the £60 one`、`the £90 million set aside` 念錯還放行。改成 `say_check.py` 的 `_unit` 只看自己的表，回答 pound、pounds 或不確定；不確定、或和錄音文字不一樣就擋。

| 念 | 認得的寫法 |
| --- | --- |
| pound | `a`＋金額＋一般的字；`the／your／a separate…`＋金額＋**名詞表**的字，中間最多夾一個種類字（`the £3 bus fare`） |
| pounds | 後面是標點、句尾；is／was、for／of 這類虛詞；`per person`、`a week`、today、more…；spent、raised 這類分詞（下一個字要是虛詞） |
| 擋 | 其他全部：`the £60 one`、`set aside`、`£10 extra fee`、`£25 tickets`（前面沒有 the）、`the £45 room or the £60` |

- **名詞表只收單數可數名詞**：`the £10` 後面接它，不可能讀成「某某花了那 £10」。cost、money、research、people 不收。building、painting 也不收：`an extra £50 painting the fence` 是「花 £50 去漆」；修飾字裡的 parking、booking、cleaning、swimming 只有後面接 fee、charge 這類收費才算（`the £10 parking fee`）。不用詞性工具，也不從詞表推（詞表不分名詞動詞）
- **名詞後面還要有證據**：`the £500 fund the trip`、`the £10 station staff paid` 的名詞其實是動詞或主詞。所以 `the £N 名詞` 後面只准標點、介詞、連接詞、關係詞、助動詞和清單內的動詞、副詞，其他擋。問句（`Did the £500 fund…`）、不用冠詞的名詞（breakfast、membership）再緊一點。`a £N 名詞` 的 a 一定跟著單數名詞，不用查
- **兩個金額並排**：`the £45 or the £60 room` 的第一個分不清，擋，改寫成 `the room at £45 or the one at £60`。不列連接詞，用一條規則：`the £N` 後面不是名詞，同一子句 6 個字內又有 `the／a £M`＋名詞就擋（`the £45 over the £60 room`、`the £45 is as good as the £60 room`）。`the £N that…` 和追加的金額（`another £50 on top of the £100 deposit`）不算。2,428 句 AI 寫的句子一句都沒多擋
- **追加的金額一律不當形容詞**：`an extra／another／a further／their first £N`＋名詞都擋（`For an extra £3 dessert is included`），改寫成 `an extra fee of £10`
- **錄音念法（`spoken.py`）一個字都沒改**，已錄音的不受影響。它判斷錯的由 V29 擋；沒有 `say_rules` 的舊題組照舊，358 套舊稿沒有一句碰到
- 有測試把 `money_as_adjective` 換成永遠答錯，確認 V29 會擋
- `1000s`、前面沒有 the 的 `1990s of`、年份範圍接 `each day`、清單內名字後面的 I／V／X 也擋

### 沒逗號的 1000–2099：年份要有證據

from、by、between、around 後面也可能是數量（`rose from 1250 to 1870`），所以另外要證據才當年份；in、since、until、月份後面的照舊。

- 前面有數量的字（rise、soar、was up、enrolment、sold、number、there were…）→ 擋
- 放行：句首或逗號後的 `By 1990 …`；`from 1914 to 1918`、`between 1939 and 1945`（差 100 以內）；`dates from 1890`、`in around 1890`；句首的 `Between 1914 and 1918,`
- 其他擋，改法兩條路：加逗號，或寫 `the year 1990`（後者任何位置都過得了）
- 舊稿只多擋 1 句（`as it looked around 1890`），所以選「沒證據就擋」，不只列數量的字

- 看的是錄音時真正切出來的那一片（切句的函式搬到 `spoken.py` 共用），不是整輪
- **範圍**：S1–S4 所有新抽的題組。骨架多 `say_rules: 1`，沒有就不查，所以舊題組結果不變。以後加嚴用 2
- **寫稿說明**（`SAY_NOTE`）由程式接在 prompt 最後面，例子都有測試保證過得了。每條擋下的訊息都附改法，也有測試保證改法過得了。不准為了過關改答案或真實數值
- **誤擋**：拿 358 套舊稿（8,956 輪）量過，只量不改。擋 45 輪、47 處；43 處的錄音文字真的不對；誤擋 4 處：`£4.99 strikes` 2 處（分不出是名詞還是動詞）、`The one under my name is 2918460` 1 處、`as it looked around 1890` 1 處。舊稿的短字 0 誤擋
- **新稿誤擋估計**：每套只准用字典的字和其他套的字，358 套裡 17 套會因為認字多一次重寫（門檻 30 套）

## 念法

- **所有聲音**（`prep`）：`£2.5 million` → 2.5 million pounds。金額形容後面的名詞時念 pound：`£2.5-million bridge`；`a／the／each…`（中間可有一個 full、separate 這類字）＋金額＋名詞
- 直接改 `prep`、不分版本：已錄音的 7,261 段沒有一段會變。以後改念法都守這條，會變的就改成寫稿時擋
- **非 Kokoro**（`say_numbers`）：`3.7 metres` → three point seven metres。有證據才換（後面有單位、0 開頭、千分位…）
- **聽寫檢查**：Whisper 把 3.7 metres 寫成 `3.7m` 是念對的。照稿子有的單位把縮寫展開再比，不碰數字，所以 `37m`、`35 km` 照樣判錯。`£10 deposit` 聽成 10 pounds 不算錯

## 舊題組不受影響

`prompt*.md`、考試設定、主題檔都沒改，不會過期。骨架沒有 `amounts`、`say_rules` 的題組照舊，不查、不補。358 套和 `main`（`30406e2`）逐套比對，驗證結果、過期狀態完全一樣，只有兩處不同，都不影響通過與否：

- `s2-arts-0004` t4（沒錄音）：`a separate £3 ticket` 由 3 pounds 改念 3 pound
- `s4-space-0001` t3-2：聽到的 `7 or 8 km` 不再算漏字，0.07 → 0

## 已知限制

- V29 保證的是**送進引擎的文字對**；引擎自己念錯，仍靠聽寫檢查重錄
- **只保證非 Kokoro 的聲音**。Kokoro 收到的是數字，`7:05` 會念 seven zero five、`9:00` 念 nine zero zero；整套用 `--speech kokoro` 連小數都沒有 point。預設的混用模型小數正常，對話也不再選 Kokoro，所以不擋
- 念得對但認不出來的會多一次重寫：`£4.99 strikes us`、`the £4.99 meals`、名詞表沒有的東西（`the £2 shampoo`、`the £5 million building`）、is／was 後面的 this／that（`Is this £10 fee optional?`）、`HMS`、`the 2015 report`（要寫 a report in 2015）、`the war ended in 1945`、`Room 111`、`the code was 4550`、清單外的縮寫（NASA、GCSE、PIN、VAT）、詞表沒有的短名字（Max、Jan）
- 沒逗號的 4 位數靠前後的字判斷，句中沒有線索的仍可能念錯：
  - 數量念成編號：單獨一句 `The number is 4550.`／`The policy is 4550.`；前 4 輪講過編號，又用 `It's 4550.` 講數量
  - 數量念成年份：差 100 以內的 from…to、between…and，前面又沒有清單裡的數量字（rise、soar、sold、there were…），例如 `They planted between 1450 and 1500.`、`It reached from 1850 to 1870.`；in、since、until、before、after 後面的照年份念
- 5 個字母以上、不在數字後、又不在小清單的縮寫抓不到
- 認字只看拼法：一字兩讀（read、lead）、人名地名的念法查不到
- 名詞其實是動詞、後面剛好又接介詞時仍可能看不出來（`They need the £10 ship to France.`、`Did the £500 pass to her sister?` 念 pound）；少了逗號的 `For the £12 salad is included.` 也是。AI 寫的 2,428 句沒出現過
- 兩個金額並排，中間被破折號、逗號插入語或 that 隔開時仍可能放行，第一個念 pounds：`The £45 – or maybe the £60 room – has a view.`、`the £45 is nice, but the £60 room…`、`the £45 that beats the £60 room`。AI 寫的句子沒出現過
- 反過來，`the £10` 後面隔幾個字又有另一個帶名詞的金額，念得對也會擋、重寫一次：`The £10 covers a £5 ticket.`、`The £90 million was spent on a £30 million bridge.`、`They got their £10 and a £5 voucher.`、`We spent the £10 and £5 was left.`
- 沒有 `say_rules` 的舊題組，金額仍照 `spoken.py` 的判斷念
- 聽寫檢查：稿子同時有 million 和 metres 時，漏念 million 又聽成 `3.7m` 會放過；長句只錯一個數字低於 15% 門檻，抓不到（main 就有）
- 答案本身是擋下的寫法時（例如答案是 GCSE），重寫稿子修不好，會停下來等人。舊題組的答案沒有這種
- 同**主題**要等前一套講稿寫好才能抽下一套，不然看不到對方用過的數字；不同 worktree 的 `results` 互相看不到
- 接在 prompt 後面的說明以後改了，題組不會標過期（指紋只算 `prompt*.md`）
- 文字寫的小數（`three point seven metres`）不算達成下限，也不比重複；整串用文字寫的 `two million five hundred thousand` 算錯值
- 換單位說同一件事（2 公里、2,000 公尺）值不同，程式抓不到；帶數字的句子有沒有過度概括，也靠審稿
- 舊題組有 3 句已錄音的年份念錯，另有 PBI

## 不做

數字當答案；程式查講法；`$`、`€`、縮寫、破折號範圍的念法（擋下，不加念法）；Section 1–3 的大數、小數；正式試產。
