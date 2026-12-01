# Design: 聽錄音作答（確認錄音念得對、聽得清楚）

**來源**：issue #307 的驗收條件（判級 `build`：不寫 spec，要寫 design）

| 編號 | 驗收條件 |
|---|---|
| AC-1 | 新增「聽錄音作答」：AI 只拿題目卷和錄音轉出的文字作答，不給逐字稿 |
| AC-2 | 答錯的題目列出：逐字稿寫什麼、錄音聽起來是什麼、在錄音的第幾秒 |
| AC-3 | 答案所在的句子（號碼、拼字、名字、日期）逐句比對逐字稿和錄音，對不上的列出來 |
| AC-4 | 一套題組、完整考卷都能跑；結果存在題組資料夾，試聽預覽頁看得到 |
| AC-5 | 用 s1-car-0003 驗證：抓得到 Section 1 第 4 題的號碼問題 |
| AC-6 | 不改現有出題結果，原有測試全部通過；花的 token 由 #295 記錄 |

不在這張：對不上時自動重錄或擋下；只給題目卷的盲答（#296）。

## 一句話

錄好的 `full.mp3` 照 `timing.json` 一輪一輪切開，用**已經裝好的 Whisper large-v3** 轉回文字；AI 只看題目卷和這份「聽到的文字」作答（一套題組問 AI 一次）；程式再把答錯的題、答案句裡對不上的字列出來，附上錄音秒數，寫進題組資料夾，預覽頁多一段「聽錄音作答」。做成**獨立指令 `listen`**，不放進 `run` 流程。

## 現有的東西（先看過，能沿用就沿用）

| 現有 | 在哪 | 做什麼 | 這張怎麼用 |
|---|---|---|---|
| 錄音時的 Whisper 檢查 | `speech/mixed/make_audio.py` 的 `whisper()`、`synthesize()` | 每一小段合成完就用 `mlx-community/whisper-large-v3-mlx` 聽一次，不合格換種子重念；結果寫 `audio/speech_check.json` | **沿用 `whisper()` 這個函式**（同一個模型、同一組參數）。不沿用 `speech_check.json` 的結果，理由見下 |
| 漏字率、多種念法比對 | `speech/common/check.py` 的 `words`、`heard_words`、`miss_rate`、`big_numbers_ok`、`spell_ok` | 稿子和聽到的字都換成口語念法再比；聽到的字照 strict／loose（年份）／數量先換幾種讀法各算一次取最小（#313、#315） | **直接沿用**，AC-3 的漏字與拼字比對就是它 |
| 號碼念法 | `speech/common/spoken.py`（`prep`、`group_words`、`LONG_NUMBER`、`PHONE_RE`…） | 電話、金額、年份、數量、`read_as` 分組的念法 | 透過 `check.words` 間接沿用 |
| V26 的「號碼旁邊講到兩位數」判斷 | `src/core/read_as.py` 的 `long_numbers`、`_mentions`、`read_as_problems` | 一輪有 4 位以上號碼、前後兩輪講到它的一段（seventeen 和 8417263），就該寫 `read_as` | **沿用 `long_numbers`、`_mentions` 找出「靠分組說事的號碼」**；新做的只有「看聽到的文字有沒有那一組」 |
| 時間軸 | `audio/timing.json`（`speech/common/timeline.py` 的 `write`） | 每一輪（`type: turn`）的 `id`、`start`、`end`（秒）；完整考卷的 id 加段落前綴 `s1-t12`、多一個 `section` | **直接用**：切音檔和 AC-2 的秒數都從這裡來 |
| 盲答 | `src/steps/blind/`（`build_blind_prompt`、`prompt.md`）、`src/steps/blind_compare.py`（`compare_blind`） | AI 讀逐字稿作答，再用 `matches_answer` 照比對規則對答案 | **沿用題目卷的畫法**（填空的列、選擇題的 `paper_text`）和 `matches_answer`；指示檔另寫一份（要多回報聽不清楚的地方） |
| 不經 runner 的 AI 呼叫並記 token | `src/core/events.py` 的 `logged_generate`（answer_fix、choice_fix 在用） | 呼叫 AI，在 `events.jsonl` 記一行含用量的 `generate` 事件 | **直接沿用**，`stats` 就算得到（AC-6） |
| token 報表 | `src/core/usage.py`（#295） | 題組、完整考卷的用量表 | 小改：`ORDER` 加 `listen`；完整考卷多讀工作資料夾自己的 `events.jsonl` |
| 預覽頁 | `src/core/preview.py` 的 `render_preview`、`render_exam_preview`；`src/commands.py` 的 `_preview`；`src/exam.py` | 題目卷、答案、逐字稿、播放器 | 小改：有聽錄音結果時多畫一段；沒有結果時輸出一個字都不變 |
| 完整考卷找各段題組 | `src/core/usage.py` 的 `exam_sets`（含 worktree 清掉後退回本機同名題組） | 從 `exam.json` 找各段題組資料夾 | **直接沿用** |
| 跑錄音環境的 Python | `src/providers/speech/script_runner.py` 的 `run_script`、`mixed.py` 的 `QG_MIXED_PYTHON` | 在 `speech/mixed/` 用那邊的 `.venv` 跑腳本、進度即時轉出 | **直接沿用**跑新的轉文字腳本 |

### 為什麼不直接用 `speech_check.json` 的「聽到的字」

- 那是**合成當下每一小段**（一輪太長會切成幾段）各自聽的結果，不是最後混好、轉成 mp3 的錄音；中間的排版、音量調整、mp3 壓縮都沒聽到。
- 沒過門檻的段落最多重念 3 次後**留分數最低的一次**，但沒有逐段對回輪次和秒數。
- 舊 Kokoro 錄的題組、用 `--no-asr` 錄的沒有這份。
- issue 要的是「把 `audio.mp3` 轉回文字」，學生聽的就是這個檔。

### s1-car-0003 第 4 題為什麼錄音時的檢查抓不到

qg-accept 那套（#284 驗收產生，還沒有 `read_as`）錄音時 Whisper 聽到：

| 輪 | 逐字稿 | 錄音時 Whisper 聽到 | 漏字率 |
|---|---|---|---|
| t12 | the number on it is 8417263. | The number on it is 8417263. | 0% |
| t13 | So that's 8470263? | So that's 8 4 7 0 2 6 3. | 0% |
| t14 | No, it's 8417263. Seventeen, not seventy, in the middle there. | No, it's 8-4-1-7-2-6-3. 17, not 70, in the middle there. | 0% |

字都念到了，所以漏字率是 0。問題在**念法**：號碼一位一位念，卻接著說「Seventeen, not seventy」，聽的人對不上。Whisper 會把念出來的數字寫回阿拉伯數字，但**寫法保留了分組**：一位一位念的寫成 `8 4 7 0 2 6 3`、`8-4-1-7-2-6-3`；#310 修好之後照分組念，Whisper 寫成 `84 17 263`、`84, 17, 263`（見 #310 驗收紀錄）。這張就是靠這個分組抓問題（下面 C 項）。

## 做法

### 1. 指令

```bash
uv run python -m src listen results/sets/<id> --text claude          # 一套題組
uv run python -m src listen results/exams/<考卷編號> --text claude    # 完整考卷（合成的工作資料夾）
uv run python -m src listen results/sets/<id> --asr-only              # 只轉文字、做程式比對，不問 AI（不花 token）
```

- 一次做三件事：轉文字 → AI 作答 → 比對，最後重畫預覽頁、印出結果。
- **轉文字有快取**：`heard.json` 記著轉文字時 `full.mp3` 的雜湊，錄音沒變就不重轉；AI 回覆同理，`heard.json` 和題目卷沒變就不重問（`--force` 才重做）。
- `--text manual` 照 answer_fix 的手動模式：寫好 prompt 停下來，貼回覆後再跑同一行。
- 結束碼照現有慣例：0 完成（有沒有找到問題都是 0，找到問題只是列出來）、1 失敗、2 用法錯、3 等人。

### 2. 轉文字（模擬「聽」）

- 新腳本 `speech/mixed/listen_asr.py`，用 `speech/mixed/.venv` 的 Python 跑（`run_script`，和錄音同一個環境、同一個 `QG_MIXED_PYTHON`）。
- 讀 `audio/full.mp3`，用 ffmpeg 解成單聲道；照 `timing.json` 每一個 `type: turn` 的 `start`～`end` 切出來（前後各多留 0.1 秒），**一輪一輪**交給 `make_audio.whisper()` 回傳的 `hear()`。
- 為什麼一輪一輪，而不是整檔丟進去：
  1. 秒數和輪次直接對得上（AC-2 要的秒數就是那一輪的 `start`～`end`），不用另外對齊。
  2. 整檔有 20～30 秒的看題靜音，Whisper 在長靜音容易憑空生字。
  3. 和錄音時的檢查同一個聽法，兩邊結果能對照。
- 播報句（`announce`）不轉：題號播報對作答沒有幫助，省時間。
- 輸出 `listen/heard.json`：

```json
{ "audio_sha1": "…", "model": "mlx-community/whisper-large-v3-mlx",
  "turns": [ { "id": "t12", "speaker": "B", "start": 166.54, "end": 175.1, "heard": "Right here. Let's see. The number on it is 8417263." } ] }
```

完整考卷一樣，只是 `id` 是 `s1-t12`、多一個 `section`。

**用哪個語音辨識**：`mlx-community/whisper-large-v3-mlx`。已經裝好、模型已在本機快取（約 2.9 GB），就是錄音檢查在用的那一個。**不用下載任何新模型或套件**。本機另有 `whisper-small-mlx`（約 0.46 GB）的快取，見〈待釐清〉第 3 項。

### 3. AI 作答（AC-1）

- 新的指示檔 `src/steps/listen/prompt.md`（S1～S4 共用一份，和盲答一樣），程式在 `src/steps/listen/__init__.py`。
- 給 AI 的只有兩樣：
  - **題目卷**：沿用盲答的畫法（填空：表格每列；選擇、配對：`paper_text` 加「每題回一個字母」那句）。
  - **聽到的文字**：一輪一行，`t12 B: <Whisper 聽到的>`。說話者代號和輪次編號留著：考生聽得出是誰在講；輪次編號讓 AI 回答「在哪一輪聽到」，AC-2 才對得回秒數。**不給逐字稿、不給答案、不給 evidence。**
- 要 AI 回的格式（只回一個 JSON）：

```json
{ "answers": [ { "question_id": "q04", "answer": "8417263", "alternatives": [], "confidence": "medium",
                 "heard_in": ["t12", "t14"], "note": "<聽起來哪裡怪；沒有就空字串>" } ],
  "unclear": [ { "turn": "t14", "what": "<聽不懂、前後對不上的地方>" } ] }
```

  - `answers` 和盲答一樣，多 `heard_in`（在哪幾輪聽到答案）和 `note`。
  - `unclear` 是「當考生聽的時候覺得怪的地方」，例如號碼一位一位念、卻說 seventeen not seventy。指示檔明寫：轉出來的文字裡數字可能被寫成阿拉伯數字，**分隔方式（`8 4 7`、`84 17`、`8-4-1-7`）代表念法**，要照念法判斷聽不聽得懂。
- 一套題組問一次；完整考卷**一段問一次**（最多 4 次），和盲答的單位一樣，每段的題號照題組自己的 q01～q10，結果再換成全卷題號。
- 呼叫走 `logged_generate`，事件 `kind` 是 `listen`，用量記在 `events.jsonl`（AC-6）。

### 4. 比對（AC-2、AC-3）

全部是程式，不花 token。放在 `src/core/listen.py`（純邏輯，有單元測試），`check.py` 用 `read_as.py` 載入 `spoken.py` 的同樣方式載入。

**A. 答錯的題（AC-2）**：沿用 `matches_answer` 對每一題。不對、沒答、有備選、信心 low，照盲答的 B1～B3 分級，規則代號改成 L1～L3。每一題列出：

| 欄 | 從哪來 |
|---|---|
| 逐字稿寫什麼 | `script.json` 的 `evidence[題].turn` 那一輪原文 |
| 錄音聽起來是什麼 | `heard.json` 同一輪的 `heard`；AI 的 `heard_in` 指到別輪時一起列 |
| 第幾秒 | 那一輪在 `timing.json` 的 `start`～`end`，寫成 `2:46.5–2:55.1`；完整考卷用整份考卷的秒數 |
| AI 怎麼說 | `answer`、`note` |

**B. 答案句（AC-3 的範圍）**：每一題取下面這些輪次，聯集：

1. `evidence[題].turn`
2. 逐字稿裡出現答案原文、`accepted` 的任一寫法、或陷阱的錯誤值（`plan` 的 `wrong_value`，有的話）的輪次
3. 答案是拼字（`A-B-C`）的那一輪

**C. 逐句比對（AC-3）**，每一句做三件事，對不上就列出「輪次、秒數、逐字稿、聽到的、原因」：

| 檢查 | 怎麼比 | 等級 | 沿用／新做 |
|---|---|---|---|
| C1 答案聽得到 | 先用驗證找答案的 `find_in_text`（答案的比對規則）在聽到的字裡找；找不到再把答案（和 `accepted`）用 `check.words` 換成口語字，在聽到的字的任一種讀法（`heard_words`）裡連續出現就算。稿子有拼這個答案（W-I-T-T…）時，聽到的字母（Whisper 寫成 `W-I-T-T`、`W. I. T. T`）要一樣：不一樣 warn，聽不到一個一個的字母 info | warn／info | 沿用 `find_in_text`、`find_spelled`、`words`、`heard_words`；組合是新的 |
| C2 號碼的分組 | 用 `read_as.py` 的 `long_numbers` 和 `_mentions` 找出「前後兩輪講到它的一段」的號碼（就是 V26 的條件，例如 8417263 和 seventeen）。再看聽到的文字裡這個號碼怎麼寫：寫成一位一位（`8 4 1 7…`、`8-4-1-7…`）→ 那一組聽不出來，**warn**；有那一組（`84 17 263`）→ 過；連成一串（`8417263`）分不出怎麼念 → **info**（請人聽那一秒） | warn／info | 條件沿用 V26；「解析聽到的分組」是新的（約 20 行） |
| C3 整句漏字 | `check.miss_rate` 超過 `RETRY_AT`（0.15），或 `big_numbers_ok` 不過 | info | 直接沿用 |

**為什麼這樣分級（不誤報）**：

- 號碼、拼字、名字、日期，**只有和答案直接相關的字（C1、C2）才是 warn**；整句漏字（C3）只是 info，因為 Whisper 常把 `the 14th of May` 寫成 `14th May`、`Mr.` 寫成 `Mister`，整句比會誤報。
- C1 用 `heard_words` 的多種讀法取對得上的那種（strict／年份／數量先換，#313、#315 已經處理過的寫法差異），電話 `07700 900 418`／`077009 00418`、`oh double seven` 也都已經統一成一位一位的數字。
- C2 的「連成一串」不判錯，只請人聽：#310 修好之後 t13 `8470263` 仍被寫成一串，判錯就是誤報。
- 盲答式的 A 項（AI 答錯）本身就是 warn，不另外過濾。

### 5. 結果放哪、預覽頁怎麼看（AC-4）

| 檔案 | 題組 | 完整考卷 |
|---|---|---|
| 轉出的文字 | `results/sets/<id>/listen/heard.json` | `results/exams/<考卷編號>/listen/heard.json` |
| 給 AI 的 prompt、AI 的回覆 | `listen/prompts/listen.md`、`listen/responses/listen.json` | 每段一份：`listen/s1/prompts/listen.md`、`listen/s1/responses/listen.json`… |
| 比對結果 | `listen/result.json`：`audio_sha1`、`wrong`（A 項）、`mismatch`（C 項）、`unclear`（AI 回報的） | 同左，每一筆多 `section` |
| token 事件 | 題組的 `events.jsonl` | 考卷工作資料夾自己的 `events.jsonl`（**不寫進各段題組資料夾**，`exam` 的「題組資料夾只讀不寫」不破） |

- **不登記進 `meta.json`、不進 `set.json`、不改 `plan.json`／`script.json`／錄音**：指紋鏈、打包、上傳的東西一個位元都不變（AC-6）。
- **預覽頁**：`render_preview`、`render_exam_preview` 多收一個 `listen`（`result.json` 的內容），有才畫：
  - 一段「聽錄音作答」：摘要一行（答對幾題、warn 幾項、info 幾項），下面一張表：題號、等級、原因、逐字稿、錄音聽到、秒數。
  - **秒數是可以按的連結**，按了播放器跳到那一秒（頁面加十幾行 JS，播放器加 id）。
  - `result.json` 的 `audio_sha1` 和現在的 `full.mp3` 不同時，標「錄音已經換過，這份結果是舊的，重跑 `listen`」。
  - 沒有 `result.json` 時，預覽頁和現在一個字都不差（現有 golden 測試會守住）。
- 誰會重畫預覽頁：`listen` 跑完自己重畫；之後跑 `preview`、`exam`（同一個考卷編號）也會帶上。

### 6. 放進流程還是獨立指令：**獨立指令**

| | 放進 `run`（錄音之後自動跑） | 獨立指令 `listen`（建議） |
|---|---|---|
| token | 每套題組都多一次 AI 呼叫，約 +3.5～5k（一套 S1 目前總共約 5 萬，約 +7～10%） | 想看才花 |
| 時間 | 每套多轉一次文字 | 同左，但想看才跑 |
| 結果拿來做什麼 | 「對不上就擋下或重錄」不在這張（先有結果再決定） | 先看幾套的結果準不準，再決定要不要放進流程、要不要擋 |
| 指紋鏈 | 要新增一個階段，上游一改就要重跑 | 不動 |

結論：這張先做獨立指令；累積幾套結果、確認誤報不多之後，再開 PBI 決定要不要放進 `run`、要不要擋下。

### 7. 每套預估 token

量測依據：#308 驗收時 s1-car-0003 的盲答一次 **輸入約 2.7k、輸出約 0.4k**（換系統提示後；之前約 5k）。

| | 輸入 | 輸出 | 合計 |
|---|---|---|---|
| 一套題組（一次呼叫） | 約 3.0～3.5k（題目卷＋聽到的文字，比逐字稿多輪次編號；指示檔比盲答多約 300 字） | 約 0.5～0.8k（多了 `heard_in`、`note`、`unclear`） | **約 3.5～4.5k** |
| 完整考卷（4 段各一次） | | | **約 14～18k** |

- 不思考的成分高（盲答幾乎不思考），和盲答同級。
- 轉文字（Whisper）在本機跑，不花 token；`--asr-only` 完全不花 token。
- 這張實作驗收（AC-5）預計呼叫：一套題組 1 次＋完整考卷 4 次，**約 2 萬 token**。

## AC-5 用哪一份題組

- **用 qg-accept 那套 `s1-car-0003`**（#284 驗收產生，t12～t14 是 8417263／8470263／"Seventeen, not seventy"，還沒有 `read_as`、錄音一位一位念）。Marsen 的 `Question.Generator/results/sets/s1-car-0003` 是**另一套**題組（駕照號碼 48215736，沒有這個問題），**不碰**。#310 修好的那份在 qg-310，worktree 已經清掉。
- 做法：把 `.team-worktrees/qg-accept/results/sets/s1-car-0003` 整個資料夾（含 `audio/`）複製到本 worktree 的 `results/sets/`；完整考卷把 `qg-accept/results/exams/s1-car-0003/`（考卷編號就叫 s1-car-0003，那時還沒改成 8 位數字）和另外三段 `s2-volunteer-0003`、`s3-study-0002`、`s4-memory-0001` 一起複製過來，`exam.json` 的 `set_dir` 改指到複本。原本兩個位置都只讀。`results/` 不進 git。
- 通過的標準：
  1. 題組：`result.json` 的 C2 列出 q04（t14 至少 warn），預覽頁看得到、秒數按了會跳到 t12～t14（約 2:46～3:13）。
  2. AI 作答：記下 q04 答對或答錯、`unclear` 有沒有提到 t14。**AI 答對 8417263 也算正常**（號碼每一位都念了），所以 AC-5 主要靠 C2；AI 的 `unclear` 是第二道。
  3. 完整考卷：S1 的 q04 一樣被列出；S2～S4 的 warn 逐條看是不是誤報，數量記進驗收紀錄。

## 開發原則檢查

- **分層**：純邏輯（分組解析、比對、結果組裝）放 `src/core/listen.py` 和 `speech/common/`，不碰檔案也不呼叫模型，單元測試不用載模型；呼叫 Whisper 的只有 `speech/mixed/listen_asr.py`，呼叫 AI 的只有 `src/steps/listen/`。
- **YAGNI**：不做逐字時間戳（輪次秒數夠用）、不轉播報句、不擋下、不重錄、不放進 `run`。
- **最小改動**：預覽頁、`usage.py` 只加「有結果才畫／多讀一個 kind」；盲答、錄音、打包不動。
- **DRY**：題目卷的畫法從 `build_blind_prompt` 抽出一個函式給兩邊用（現在盲答裡填空題目卷那段只有一份，抽出後盲答的 prompt 一個字都不變，`test_prompt_source.py` 守住）。

## 任務

- [x] T1：開分支、design
  - 影響：`docs/307-…/designs/design-listen-answer.md`
  - 驗證：Marsen 看過 design、〈待釐清〉有結論
  - 對應：—（前置）
- [x] T2：轉文字腳本 `speech/mixed/listen_asr.py`
  - 影響：新檔 `speech/mixed/listen_asr.py`（沿用 `make_audio.whisper()`）；`src/providers/speech/mixed.py` 加 `transcribe(audio, timing, out)`（沿用 `run_script`）
  - 驗證：單元測試用假的 `hear()` 驗切段秒數、只轉 `turn`、完整考卷的 `s1-` 前綴；實機在 qg-307 的 s1-car-0003 複本跑一次，看 `heard.json` 30 輪都有字、t12～t14 寫法，記下花幾秒；同一段另試 `initial_prompt` 要求數字寫成英文字，若分組更清楚再改用（不花 token，結果記進驗收紀錄）
  - 對應：AC-1、AC-2、AC-4
- [x] T3：比對的純邏輯 `src/core/listen.py`
  - 影響：新檔 `src/core/listen.py`；`src/core/read_as.py` 加「解析聽到的號碼分組」（沿用 `long_numbers`、`_mentions`）
  - 驗證：`tests/test_listen.py`：s1-car-0003 原版 t12～t14 的聽到文字 → q04 出 C2 warn；#310 修好後的 `84 17 263`／`8470263` → t12、t14 過、t13 只出 info；電話、金額、年份（1914 to 1918）、數量（around 1,450）、拼字、`14th May` 對 `the 14th of May` 不出 warn；A 項答錯時列出逐字稿、聽到的、秒數
  - 對應：AC-2、AC-3
- [x] T4：AI 作答步驟 `src/steps/listen/`
  - 影響：新資料夾 `src/steps/listen/`（`__init__.py`、`prompt.md`）；`src/steps/blind/__init__.py` 抽出題目卷畫法（盲答 prompt 不變）
  - 驗證：測試確認 prompt 裡沒有逐字稿原文、沒有答案、沒有 evidence，有每一輪的聽到文字和輪次；盲答的 prompt 和改之前逐字相同；用 `tests/fake_claude.py` 跑一次，`events.jsonl` 有 `kind: listen` 的用量
  - 對應：AC-1、AC-6
- [x] T5：`listen` 指令（題組、完整考卷）
  - 影響：新檔 `src/listen.py`（或放 `commands.py`）；`src/cli.py` 註冊與用法說明；完整考卷用 `usage.exam_sets` 找各段
  - 驗證：`tests/test_listen.py` 用假的轉文字和假 AI 跑題組、完整考卷：結果寫在 `listen/`、題組其他檔案的雜湊不變（`meta.json`、`plan.json`、`script.json`、`audio/`）、完整考卷不寫進各段題組資料夾；錄音沒變時不重轉、不重問；`--asr-only` 不呼叫 AI
  - 對應：AC-1、AC-2、AC-3、AC-4、AC-6
- [x] T6：token 報表算進 `listen`
  - 影響：`src/core/usage.py`（`ORDER` 加 `listen`；完整考卷多讀工作資料夾的 `events.jsonl`，列成「完整考卷」一段）
  - 驗證：`tests/test_usage.py` 加例子：題組、完整考卷的 `stats` 都看得到 listen 那幾行
  - 對應：AC-6
- [x] T7：預覽頁
  - 影響：`src/core/preview.py`（`render_preview`、`render_exam_preview` 多一段、播放器加 id、秒數連結）；`src/commands.py` 的 `_preview`、`src/exam.py` 讀 `listen/result.json` 帶進去
  - 驗證：沒有結果時 golden 測試全過（輸出不變）；有結果時測試看得到表格、秒數連結、錄音換過的提示；人工打開 s1-car-0003 複本的預覽頁按秒數連結
  - 對應：AC-4
- [x] T8：README
  - 影響：`README.md`（命令列表格加 `listen`、一小節說明結果怎麼看、限制）
  - 驗證：照 README 指令能跑
  - 對應：AC-4
- [x] T9：用 s1-car-0003 驗收（花約 2 萬 token）
  - 影響：`results/`（不進 git）；`docs/307-…/reviews/acceptance-YYYYMMDD.md`
  - 驗證：照〈AC-5 用哪一份題組〉的三條標準；`uv run python -m src stats` 看得到用量；`uv run pytest`、`uv run ruff check .` 全過
  - 對應：AC-5、AC-6

### 產出前對照

- 未被任務負責的 AC：無（AC-1：T2、T4、T5；AC-2：T2、T3、T5；AC-3：T3、T5；AC-4：T2、T5、T7、T8；AC-5：T9；AC-6：T4、T5、T6、T9）
- 對不到 AC 的任務：T1（前置）

## 限制（先寫清楚，不在這張解決）

- Whisper large-v3 聽力比一般考生好，錄音「有點糊」它可能還是聽得出來；這張抓的是**念錯、漏念、念法對不上**，聽感（語調、重音、太快）還是要人試聽。
- AI 讀的是文字，聽不到語氣；`seventeen` 和 `seventy` 的重音差別只能靠 Whisper 有沒有寫對。
- 結果只列出來，不擋、不重錄（issue 明訂）。

## 待釐清

全部由 Marsen 2026-12-01 決定，見下面〈決定紀錄〉。

- [x] 1. **放進流程還是獨立指令**：建議**獨立指令 `listen`**（理由見〈做法 6〉）。幾套結果看下來誤報少，再開 PBI 放進 `run` 或擋下。
- [x] 2. **實作驗收要花約 2 萬 token**（s1-car-0003 一套 1 次＋完整考卷 4 段 4 次）。建議：同意；想省可以只跑題組那 1 次（約 4k），完整考卷用 `--asr-only` 驗程式比對、不問 AI。
- [x] 3. **語音辨識用哪一個**：建議 **large-v3**（已裝好、和錄音檢查同一個，不用下載任何東西）。另一個選項是本機已有快取的 `whisper-small-mlx`：耳朵比較「差」，比較像一般考生，可能多抓到念得糊的地方，但誤報也會多。建議先用 large-v3，之後真的漏抓再試 small（也不用下載）。
- [x] 4. **worktree 裡沒有錄音用的 Python 環境**（`speech/mixed/.venv` 只在 Marsen 的 `Question.Generator/`）。在 worktree 建一份要重新安裝套件（會下載），所以不建。建議：實作驗收時用 `QG_MIXED_PYTHON` 借用 Marsen 那份 `.venv` 的 Python 執行（只執行、不改那個資料夾；模型讀本機快取）。不同意的話，T2、T9 的實機轉文字就要在 Marsen 的資料夾由 Marsen 自己跑。
- [x] 5. **給 AI 的文字要不要保留說話者代號和輪次編號**：建議保留（考生聽得出是誰在講；有輪次 AI 才能說在哪一句聽到，AC-2 的秒數才對得回去）。這兩樣不含答案內容。
- [x] 6. **AI 模型**：沿用 `qgen.toml` 的 `[ai] model`（現在是 opus），和盲答一樣。#308 的每步設定做好之後，可以替 `listen` 單獨設較省的模型。

## 決定紀錄（Marsen 2026-12-01）

1. 獨立指令 `listen`，不放進 `run`、不擋下。
2. 同意驗收花約 2 萬 token（題組＋完整考卷都跑）。
3. 語音辨識用 large-v3，不下載任何東西。
4. 用 `QG_MIXED_PYTHON` 借 Marsen 資料夾 `speech/mixed/.venv` 的 Python，只執行、不改那個資料夾的任何檔案。
5. 給 AI 的文字保留說話者代號和輪次編號。
6. `listen` 的模型用 Sonnet 5.5：#308 的每步設定（PR #32）已合併，`listen` 加進設定認得的步驟名（`settings.AI_STEP_NAMES`），`qgen.toml` 加 `[ai.steps.listen] model = "claude-sonnet-5-5"`。

## 實作時和上面不一樣的地方

- **C1 加了拼字比對**：原本只寫「拼字用 `spell_ok`」，但 `spell_ok` 比的是整句的字母，一句裡還有別的字就一定不過。改成找聽到的字裡「一個一個的字母」那一段來比（`heard_spellings`），`That's W` 的 s 不算。
- **C2 只看答案句**：答案句是 evidence、講到答案或可接受寫法、陷阱錯誤值的輪次。s1-car-0003 的 plan 沒有記錯誤值（8470263），所以 t13 不在答案句裡；t14 一位一位念就足以抓到第 4 題。
- **T2 的 `initial_prompt` 試驗沒做**：不加提示，Whisper 的寫法已經分得出一位一位念（`8-4-1-7-2-6-3`）和照分組念（`84 17 263`），驗收也抓到了，不需要。
- **完整考卷的用量**：記在考卷工作資料夾自己的 `events.jsonl`（`log_event` 多一個 `need_meta=False`），`stats <考卷資料夾>` 多一段「完整考卷本身」。
