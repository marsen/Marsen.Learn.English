# Question.Generator

雅思聽力的出題工具：Section 1（兩人對話、表格填空）和 Section 4（一人學術演講、筆記填空，見〈Section 4〉）。輸出一套題的**兩個檔案**：

- `set.json` — 題目卷、標準答案、時間軸（不含逐字稿）、來源紀錄
- `audio.mp3` — 錄音

流程：抽籤 → plan（AI）→ 題目卷 → script（AI）→ 驗證 → 盲答（AI）→ 比對 → AI 審稿 → 篩選審稿意見（AI）→ 錄音 → 打包。

**這個 repo 只負責生成，沒有人工審稿。** AI 審稿（獨立的新對話）的結論 `provenance.ai_review.verdict`（`pass`／`needs_human`，由程式依規則判定）隨成品帶走；給老師看的 AI 意見和程式示警只帶值得看的（篩選過的意見、AI 認為是真問題的示警，見〈篩選 AI 審稿的意見〉）；答案不唯一、對話前後矛盾的題組不打包（見 AI 審稿一節），其他疑慮（`needs_human`）照樣打包，由下游決定要不要採用。

## 快速開始

需要 [uv](https://docs.astral.sh/uv/)（`brew install uv`）。錄音另需系統有 `ffmpeg`、Kokoro 模型，以及混用模型的環境（見〈錄音〉）。

```bash
uv sync                                       # 第一次：建立 .venv 並照 uv.lock 安裝
uv run jupyter lab notebooks/pipeline.ipynb   # 用 notebook 出題（建議）
uv run python -m src doctor                  # 檢查這台機器能做什麼（ffmpeg、Kokoro、混用模型、聲音名單、claude 指令…）
uv run pytest                                 # 測試
uv run ruff check .                           # 靜態檢查
```

### 開啟 notebook

兩種方式，擇一：

- **瀏覽器（JupyterLab）**：在終端機執行 `uv run jupyter lab notebooks/pipeline.ipynb`。
- **VS Code**：安裝 Jupyter 外掛，開啟 `notebooks/pipeline.ipynb`，右上角選 Kernel → Python 環境 → 專案裡的 `.venv`（`uv sync` 之後就會出現），再按 Run All。

第一次用要先 `uv sync`。程式改過之後，要重啟 kernel（Restart Kernel）才會用到新的。

notebook 的執行輸出裡會有本機路徑，所以 commit 前要去掉。每台機器在 repo 根目錄跑一次下面三行，之後 commit 會自動去掉（設定檔是 `.gitattributes`）：

```bash
git config filter.nbstripout.clean "uv run --directory generator nbstripout"
git config filter.nbstripout.smudge cat
git config filter.nbstripout.required true
```

### 用 notebook 出題

`notebooks/pipeline.py` 是正本（jupytext 格式），`pipeline.ipynb` 由它產生：`uv run jupytext --to ipynb notebooks/pipeline.py`。

1. 最上面的控制區按「🎲 抽新題」（可先選主題；notebook 只抽 Section 1），題組自動命名為 `s1-<主題簡稱>-0001`（例如 `s1-airport-0001`） 並設為目前題組；也可以從下拉選單選舊的題組。選擇存在 `results/sets/.ui.json`，重開也記得。
2. 控制區選 AI 回覆方式：**自動**（呼叫 `claude -p`）或**手動**（停下來，在格子裡貼回覆）。
3. 按工具列的 ▶▶ 全部執行，或一格一格跑。每格對應流程的一步，標頭顯示輸入檔、輸出檔、執行前狀態與執行秒數。
4. 最後一格「試做／檢查」：題目卷（雅思答題卷樣式）、錄音播放器、答案、盲答核對、逐字稿放在同一個畫面。

某一步要重做，在那一格加 `force=True`（舊的 AI 回覆會改名成 `*.bak.json` 保留）。

## 命令列

```bash
uv run python -m src run results/sets/<id> --seed 42 --text claude   # 抽籤並一路跑到打包；--text claude 自動呼叫 claude -p
uv run python -m src run results/sets/<id> --from script --until validate      # 只跑一段
uv run python -m src run results/sets/<id> --dry-run                           # 只列出每一步會怎麼處理
```

不想自己取名、或要抽別的 section，用 `run --new`（自動取名 `s<section>-<主題簡稱>-NNNN`，放在 `results/sets/`）：

```bash
uv run python -m src run --new --section 4 --text claude   # 抽一套 Section 4，一路跑到打包；不加 --section 就是 Section 1
uv run python -m src preview results/sets/<id> --open      # 產生預覽頁並用瀏覽器打開：題目卷、答案、逐字稿，有錄音就有播放器
```

`run` 只靠檔案與指紋鏈判斷：已是最新的步驟略過；要 AI 回覆（手動）時停下來，結束碼 3，補完再跑同一行會接著往下；上游改過、被手動改過或驗證沒過時停下來說明，不會自己重做（`--force` 才重做）。結束碼：0 完成、1 失敗或卡住、2 用法錯誤、3 等人。

單步指令（`python -m src` 不加參數會顯示完整用法）：

| 指令 | 做什麼 |
| --- | --- |
| `draw --seed N [--topic …] [--variant …] [--section 4] --out results/sets/<id>` | 抽籤，產生骨架與題目卷；同一個 seed 抽出同樣的題（Section 1 的數字類答案另外會避開同一層題組用過的，見〈答案的值〉）。先決定 section（`--section`，或由 `--topic` 的主題推出，都沒有就是 1），只在那個 section 的主題裡抽 |
| `generate plan／script／blind <資料夾> [--text manual／claude]` | 透過文字提供者跑一步 |
| `prompt`、`assemble` | 手動版：印出給 AI 的 prompt；把 AI 的回覆組回題組檔案 |
| `paper`、`preview [--open]`、`validate`、`blind` | 題目卷、預覽頁（`--open` 直接打開）、驗證、盲答與標準答案比對 |
| `report <資料夾>` | 產出審稿報告 `review-report.md`（程式示警＋AI 審稿結果） |
| `speak <資料夾> [--speech mixed／kokoro]`、`bundle <資料夾> [--out <資料夾>]` | 錄音與時間軸（預設混用模型）；輸出 `set.json` ＋ `audio.mp3` |
| `status`、`accept`、`stamp` | 看進度與指紋鏈、手改後重新認可、替舊題組補登記 |
| `snapshot <資料夾> [--refresh-topic]` | 替舊題組補內容快照；`--refresh-topic` 把快照的主題換成目前主題檔（配方、設定不動），接著 `accept <set> skeleton`（見下方〈主題檔改了：找影響範圍、重產〉） |
| `topic-usage [<主題 id>] [<results 資料夾>…] [--json]` | 只讀：主題被哪些題組、完整考卷用到，主題檔改過後哪些題組不一致、要從哪一步重產（印出指令）；不給 id 是每個主題一行的總表（見下方〈主題檔改了：找影響範圍、重產〉） |
| `stats [sets 資料夾]` | 統計：逐字稿重寫次數、盲答警示率、各步驟次數與平均耗時、驗證最常觸發的規則、AI 審稿擋下後自動重抽／重寫／到上限停下各幾次 |
| `stats <題組或完整考卷資料夾> [--csv]` | 出題花了多少 token（見下方〈看出題花了多少〉） |
| `revoice <資料夾>` | 只換錄音聲音：角色的口音、性別、年齡和拼字角色不變，題目和對話不用重寫。聲音寫在 `voice.json`，接著 `run <set> --from speak --force` 重錄 |
| `revoice <題組或完整考卷>… --no-kokoro [--as-exam] [--dry-run]` | #373：只把用 Kokoro 的角色換成同口音、同性別、同年齡的 Breeze／higgs，只重錄那些角色的片段，其他角色的錄音、選定版本不動；`--dry-run` 只列出對應和片數（見〈選角〉的〈對話換掉 Kokoro〉） |
| `revoice <題組> --role <A\|B> [--to <聲音>] [--dry-run]` | #327：只換一個角色、人挑聲音（工作室的「角色聲音」也是它）。不給 `--to` 列出能換的聲音（同口音、同性別、同年齡，拼字的角色只列能拼字的）和換上要錄幾片；換上只重錄這個角色的片段，舊聲音的錄音留著，換回錄過的聲音一片都不念（見〈選角〉的〈換一個角色的聲音〉） |
| `audition <題組> <A\|B> <聲音>` | #327：試聽：用那個聲音念這個角色在這套的一句（拼字的角色再加一段拼字），存 `audio/auditions/<聲音>.npy`，不檢查、不進片段紀錄 |
| `cast <資料夾> [--recast]` | 給還沒選角的舊題組補選角（依題組的種子）；`--recast` 照目前的聲音名單重抽角色。**會換掉角色，對話要重寫**：補完要 `accept <set> skeleton --note "理由"`，再用 `run <set> --from plan --force` 重新出題和錄音。只想換聲音用 `revoice` |
| `slices <資料夾> [<片段編號>] [--play N]`、`retake <資料夾> <片段編號>`、`pick <資料夾> <片段編號> <N>` | 逐句換：列出錄音的每一片、只重錄一片、選版本，重錄和選版後自動重新組合（見〈錄音〉的〈逐句換〉） |
| `recheck [<題組或完整考卷>…] [--dry-run]` | 照現在的錄音檢查規則重新判（#329 語速上限、#331 英美拼法、#340 引號、#356 OK／Okay、#348 語速上限 310、alright、百分比、年代、號碼、email、同音字、語氣詞）：規則改過後重判已錄好的片段，清掉舊規則判的「檢查沒過」。錄音不動、不呼叫 AI；只有語速、漏字扣分的才會看（見〈錄音〉的〈錄音檢查的規則改了：重新判〉）。舊名 `recheck-pace` 照樣能用 |
| `move-slices [--dry-run] [--clean]` | #330：把錄音片段從舊共用池 `speech/mixed/slice_cache` 搬進各題組資料夾（旁白搬進 `announce_cache`），驗證重組出來的錄音和原本一樣；`--clean` 驗證全過才刪舊池子（見〈錄音〉的〈錄音放哪〉） |
| `studio <題組或考卷編號>` | 只讀：給網站的修改頁（`/admin/sets/<編號>/edit`，#291）讀的 JSON——一套的草稿（和打包的 set.json 同格式，還沒打包也有）、片段、錄音檢查、聽錄音作答、打包狀態。語速門檻在 `qgen.toml` 的 `[studio]` |
| `listen <題組或完整考卷資料夾> [--text claude] [--asr-only] [--force]` | 聽錄音作答：用 Whisper 把錄音轉回文字，AI 只聽這個作答，列出念錯、聽不清楚的地方（見〈聽錄音作答〉） |
| `over-limit [<資料夾>…] [--json]` | 只讀：列出已做好的題組、完整考卷裡超過說明字數上限的可接受答案（打包同一套判斷），每筆標出重新打包時自動剔除或要重做 plan（#309）。成品 `set.json`（任何一層）直接掃，工作資料夾照打包的方式組出完整答案清單再看；不給資料夾就掃 `results/`。打包本身也會再算一次：能剔除的剔除、剔不掉的擋下（#312、#309） |
| `doctor` | 檢查環境：Python、題庫、ffmpeg、Kokoro 模型與套件、混用模型環境、聲音名單每類的數量、`claude` 指令、AI 設定（`qgen.toml`）、notebook 套件 |

## Section 4（學術演講）

一個人講的學術演講，題目卷是筆記填空 10 題（每格一個字）。流程和 Section 1 完全一樣，下面是不一樣的地方：

```bash
uv run python -m src run --new --section 4 --text claude        # 再抽一套：主題隨機、自動取名（例如 s4-coral-0001）、跑到打包
uv run python -m src run --new --topic coral-reefs --text claude # 指定主題（section 由主題推出來）
uv run python -m src preview results/sets/s4-coral-0001 --open   # 看題目卷、答案，聽錄音
```

- **主題**：主題檔的 `"section": 4` 是唯一依據。14 個主題、各 2 個情境（#314），28 套完整考卷剛好每個情境用一輪；要出更多套可以再用，但每個情境出現的次數要接近（最多和最少差不超過 1），出題挑用得最少的情境。S4 的**筆記表由 AI 每套自己寫**（見下一條）；現有主題檔的 `form.rows` 是「這個情境已經問過的句子」和句型示範，新主題可以不寫（要寫的話每個欄位帶 `only_variants: [<情境 id>]`，兩個情境不共用、段標題也不同）。情境一律是大學課堂（`setting` 寫哪門課、第幾年、這堂講什麼；#284 要求開場像大學講課，不能是對民眾的公開講座），各帶自己的 `announce`（播報念的「You will hear a lecture about …」整句）。`form.title`、`title`、`about` 兩個情境共用，寫成主題層級。`speakers` 只放一位講者 A。`tests/test_topics_s4.py` 檢查這些。配方和考試設定在 `content/recipes/section4.json`、`content/exam-profile-section4.json`，Section 1 的檔案不受影響。新增主題照〈新增或替換〉的步驟。
- **筆記表（#405）**：plan 那一步同時寫 10 句筆記、段標題和答案，存在 `plan.json` 的 `form`，題目卷從它組出來。抽題時把這個情境問過的句子和答案（主題檔的句子，加上同一個 `sets/` 裡同情境的各套）凍結在 `skeleton.json` 的 `notes.asked`，重複的（答案相同，或實詞重疊 6 成以上）擋下、自動重寫 plan。所以**同一個情境不要同時出兩套，等前一套 plan 寫好再抽下一套**；不同 worktree 的 `results` 互相看不到。考試設定的 `notes_source` 是開關；骨架沒有 `notes` 的舊題組照舊用主題檔的筆記，不會過期。
- **講稿的大數、小數（#414）**：講稿自然帶 2–3 個大數或小數（`2.5 million visitors`、`3.7 metres`），只給人聽，不當答案。抽題時程式挑講法（millions／thousands、measure／percent，同情境用得最少的優先，抽到沒用上的也算用過），並把同一個 `sets/` 裡同**主題**各套講稿用過的大數、小數、價格凍結在 `skeleton.json` 的 `amounts`；寫稿時接在 prompt 最後面請 AI 避開，同情境重複的由 V28 擋下、自動重寫。所以**同一個主題要等前一套講稿寫好再抽下一套**；不同 worktree 的 `results` 互相看不到；這段說明在 `src/core/amounts.py`，改了題組不會標過期。骨架沒有 `amounts` 的舊題組不查、不補。
- **看和舊的套重不重複**：`uv run python -m src notes-compare results/sets/s4-infant-0003`（只讀），逐題列出和同情境各套的句子、答案。換句話說問同一件事程式判不出來，要人看。
- **選角**：只選一個聲音（講者 A），中年或老年，不拼字；`revoice`、`cast --recast` 也只換講者 A。
- **AI 寫稿和審稿**：plan 用 `prompt.s4-notes.md`（筆記表由 AI 寫的題組），舊題組的 plan 和所有題組的 script、ai_review 用各自資料夾裡的 `prompt.s4.md`；盲答和補答案沿用 `prompt.md`。#284 改了 Section 1 的 `ai_review/prompt.md`（審稿指示第 6 條），現有 Section 1 題組的 AI 審稿會標過期，要重跑 AI 審稿（`run --from ai_review --force`）；Section 1 的 plan、script、盲答指示沒有動。
- **驗證**：規則和 Section 1 同一套，設定不同：第一題之前至少一段開場、全文約 600–750 字。
- **錄音**：「Section 4. You will hear a lecture about …」→ 看題 30 秒（設定檔的 `preview_seconds`）→「Now listen carefully and answer questions 1 to 10.」→ 整場演講不中斷 → 結尾 → 30 秒檢查。題號從設定檔的 `first_question` 開始算。
- **成品**：`set.json` 的 `ielts_section` 是 4。
- **還不支援**：notebook 的「抽新題」只抽 Section 1；`--speech kokoro` 不能錄 Section 4。

## Section 2、3（單選、配對）

Section 2 是一個人講的日常說明，Section 3 是兩個人的學術討論。各 10 題：第 1–5 題單選（A、B、C 三選一），第 6–10 題配對（5 題、7 個選項，一個選項最多用一次）。步驟和 Section 1 一樣，下面是不一樣的地方：

```bash
uv run python -m src run --new --section 2 --text claude         # 抽一套 Section 2：自動取名（例如 s2-volunteer-0001），跑到錄音
uv run python -m src run --new --section 3 --text claude         # 抽一套 Section 3（例如 s3-study-0001）
uv run python -m src preview results/sets/s2-volunteer-0001 --open   # 看題目卷、答案，聽錄音
```

- **主題**：各 14 個，每個 2 個情境（#301），28 套完整考卷剛好每個情境用一輪；要出更多套可以再用，但每個情境出現的次數要接近（最多和最少差不超過 1），出題挑用得最少的情境。情境清單在 `docs/301-…/designs/design.md`，28 套的分配草案在 `content/allocation.json`。量產時用 `--topic <id> --variant <id>` 指定，`--section` 是純隨機、不避開用過的主題。國家、Host 見〈國家、Host、用詞、拼法〉。新增主題的規則：情境的 `setting` 寫明聽眾（Section 3 是誰和誰討論）、前半單選講什麼、後半配對的五樣東西是什麼，同主題兩個情境的配對對象要不同（只寫聽眾的話，同主題幾套的配對會撞在一起）；同一個 section 的主題 id 第一個字不能重複（題組名稱用它）；Section 3 的 A 年輕是同學、中年以上是導師（看抽到的聲音），情境要寫成兩種都說得通，情境 id 不用 `voices.json` 的 `customer_ages` 的鍵（`student`、`parent`…）。`tests/test_topics_s23.py` 檢查這些。主題檔只寫情境和講者，沒有欄位池和表格：`about`、`announce`（播報念的那句「You will hear …」）、`paper_title`、`speakers`（Section 2 一位、Section 3 兩位）、`variants`。情境（`variants` 裡的一項）也可以帶自己的 `announce`：錄音的播報依「情境 → 主題 → 預設」讀，聽眾不同的情境（例如開放日對居民、歡迎會對新志工）要各寫一句。改了主題檔，用 `topic-usage <主題 id>` 看哪些題組受影響，照它印的指令同步快照、重產（見〈主題檔改了：找影響範圍、重產〉）。配方和設定在 `content/recipes/section{2,3}.json`、`content/exam-profile-section{2,3}.json`（題型與題數在設定的 `question_types`）。
- **題目是 AI 出的**：抽籤只排題號、題型、陷阱配額；plan 那一步由 AI 出題幹、選項、正確字母，以及每題稿子怎麼安排：正確選項怎麼換句話說、點名排除哪**一個**誘答；另一個錯的選項不點名，靠內容排除。配對題照陷阱欄寫（#299）：paraphrase 不點名其他選項；distractor 點名一個其他選項排除，排除的位置不固定（答案之前、之後、先說像別的再改口），避免學生只要等「排除那句」的下一句。這次改了 plan 指示，#301 之前出的 Section 2、3 題組 plan 以下會標過期（已合成的考卷成品不受影響）。題目卷 `paper.json` 是 `blocks`（格式見 `schema/exam.schema.json`），從 plan 組出來。答案是選項的字母，比對規則 `letter`。
- **指示檔**：plan、script、ai_review 各有 `prompt.s2.md`、`prompt.s3.md`；盲答沿用 `prompt.md`（選項由程式畫進題目）。
- **答案唯一靠誰把關**：程式只檢查得到格式（字母、選項數、配對不重複用），選擇題「只有一個答案說得通」**主要靠盲答和 AI 審稿**把關。寫稿指示要求每題最多點名否定一個錯的選項，另一個靠內容自然排除，避免聽起來像在念選項。
- **驗證**：填空專用的規則跳過，多了 V19（答案是選項的字母、選項數對、配對一個選項最多用一次）、V20（選項文字不重複）、V21（正確選項的文字原封不動出現在證據句，只警示）、V22（第 5、6 題的證據要在不同輪次，中間要停下來看題）。V23（拼法）四個 section 都有，見〈國家、Host、用詞、拼法〉。Section 3 另有 V24（逐字稿第一輪要是 Host 說的，見同一段）。
- **錄音**：分兩組。看第 1–5 題 30 秒 → 聽前半 →「Before you hear the rest of the talk／discussion, …」→ 看第 6–10 題 30 秒 → 聽後半 → 結尾。秒數是設定檔的 `preview_seconds`。
- **不單獨打包**：2.2 格式沒有這兩種題型，現在的網站不能收，`run` 走到打包會略過。用下面的 `exam` 合成完整考卷。
- **被 AI 審稿擋下**：見〈被 AI 審稿擋下時怎麼辦〉。選擇題沒有「補答案」這條路。自動模式先另外問一次 AI（`choice_fix`，指示檔 `src/steps/choice_fix/prompt.md`）每條意見是**選項的問題**（題幹、選項、配對選項框、字母或題目卷的字要改：兩個選項意思重疊、靠常識就能選、沒用到的選項跟內容太接近、題目卷拼法錯）還是**稿子的問題**（干擾選項沒排除乾淨、證據不清楚、對話矛盾），拿不準的一律當稿子的問題。有任何一條在選項：把審稿意見附在 plan 的 prompt 後面**退回 plan 重抽**，接著重做題目卷、稿子、驗證、盲答、審稿；全部在稿子：重寫稿子。一次 `run` 裡重抽、重寫各最多 1 次（`REVIEW_REDO_LIMIT`，#302），到上限就停下來等人；選項的問題重抽額度用完就停，不改去重寫稿子（修不到）。還是不過就照那一節手動處理，或 `run --new --section 2 --text claude` 重抽一套。

## 完整考卷（幾個 section 合成一份）

```bash
uv run python -m src exam results/sets/s1-tour-0002 results/sets/s4-roman-0002 --open   # 合成，並打開預覽頁
```

- **給什麼**：每個 section 一個已經錄音、能打包的題組資料夾，順序隨便；section 由題組自己決定，不能重複。不滿四段也能合，之後有了 Section 2、3 把資料夾加進同一行重跑就好。換另一個 Section 1 題組：把第一個資料夾換掉。
- **產出**：`results/out/exams/<考卷編號>/set.json` ＋ `audio.mp3`（一段連續的錄音）。考卷編號預設是 8 位數字，由各段題組的編號（照段序）算出來：同樣幾段永遠同一個編號，換掉任何一段就是新編號；`--id` 可以另外指定，改版沿用原本的編號就用它。算出來的編號已經被另一個組合用掉（雜湊碰撞，機會極小）時不會覆蓋，會請你用 `--id` 另給。上傳時網站回 `setIdTaken`（編號被已刪除的題組用過）：加 `--new-id` 換一個本機沒用過的編號。標題預設是流水號 `Test NNN`（#322）：NNN ＝ `results/out/exams/` 裡現有最大 Test 編號 +1，三位數補零（已有 Test 001–003 時下一套是 `Test 004`，刪掉一套也不重號），原地重產沿用原標題（原標題不是 Test NNN 就給下一號）；`--title` 指定的照用。考卷編號只當內部編號（`set_id`）。工作檔和預覽頁在 `results/exams/<考卷編號>/`。原本的題組資料夾只讀不寫。
- **看結果**：加 `--open` 會打開預覽頁：整段錄音的播放器，各段的題目卷、答案、逐字稿。
- **題號**：全卷唯一，每段照它在完整考卷的位置編號（Section 4 一定是 31–40，就算前面缺段）。時間軸和逐字稿的 id 加段落前綴（`s1-intro`、`s4-t5`）。AI 審稿意見和自動警告裡的句子編號也補段號：`t10` → `s1-t10`，範圍 `t19-20`、`t19–t20`、`t19 – t20` → `s1-t19–s1-t20`（破折號前後有空白時後面要接 `t` 才算範圍，`t5 - 10 seconds` 只補 `s1-t5`），已經有段號的不動。
- **播報**：每段開頭播報、「First you have some time to look at questions X to Y.」、看題（Section 1 是 20 秒，其他照那個 section 的設定）；全卷最後一句「That is the end of the listening test.」。
- **錄音**：講話的片段用各題組資料夾裡選定的版本（`audio/takes/`，#330），不重念；只有題號變了的播報句會重念（旁白共用 `speech/mixed/announce_cache/`）；跑完會印 `cached segments: N / M`。題組缺講話的錄音（改稿後沒重錄、沒有片段紀錄的舊題組）會停下，先在題組重錄（`run <題組> --from speak --force`）再組。
- **格式是 3.1**（3.1 起：出題流程大改後升版——#307 聽錄音作答、#308 每步模型設定、#312／#320 可接受答案字數、#321 專有名詞要拼字；欄位和 3.0 相同，網站收任何 3.x）：規格在 `schema/exam.schema.json`，寫檔前會照它檢查，不合就停下、列出出錯的欄位，不寫任何檔（#300）；設計在 `docs/281-…/designs/design-full-paper.md`。網站從 #282 起收 3.0，可以上傳；上傳前先打開預覽頁聽一遍。單一 section 的題組維持 2.2，照樣能上傳。
- **四段都有時**：把四個題組資料夾都給它，就是 40 題的完整考卷：`uv run python -m src exam results/sets/s1-tour-0002 results/sets/<Section 2 題組> results/sets/<Section 3 題組> results/sets/s4-roman-0002 --open`。

### 換掉完整考卷其中幾段

完整考卷只是把幾個題組合在一起，本身沒有要改的東西：要換哪一段，就重新產生那一段的題組，再用 `exam` 重組一次。原本的題組資料夾不會被改。

1. **重新產生要換的那幾段**（每段一套新題組，舊的留著）：
   ```bash
   uv run python -m src run --new --section 2 --text claude   # 新的 Section 2，例如 s2-volunteer-0002，跑到錄音
   uv run python -m src preview results/sets/s2-volunteer-0002 --open   # 先單獨聽、看
   ```
   只想改一兩句（不換整段）：照〈被 AI 審稿擋下時怎麼辦〉第 3 步手改再重跑，錄音只重念改到的片段。
2. **重組**：同一行列出四段，換掉的那段給新資料夾，其他照舊；帶 `--id <原本的編號>` 沿用原本的考卷編號，覆蓋原本的輸出：
   ```bash
   uv run python -m src exam results/sets/s1-car-0002 results/sets/s2-volunteer-0002 results/sets/s3-study-0001 results/sets/s4-coral-0001 --id <原本的編號> --open
   ```
3. 沒換的段落錄音全部命中快取，只有題號變了的播報句會重念；跑完看 `cached segments: N / M`。全卷結論 `ai_review_verdict` 會照新的組合重算。
4. 網站上同編號覆蓋：先下架，滿 1 小時再上傳 `results/out/exams/<考卷編號>/set.json`、`audio.mp3`（`docs/set-overwrite.md`）。

**注意**：講話的片段跟著題組資料夾走（#330）：在另一個 git worktree 重組時，用 `QG_RESULTS` 指到同一個 results 就好，不用再搬錄音快取。

### 沿用舊題組的錄音

**#330 之後這一節只剩歷史紀錄**：沒有片段紀錄（`audio/takes.json`）的舊題組不再能組完整考卷，`move-slices --clean` 也會刪掉它們用的舊池子，要用就整套重錄。下面的做法只在舊池子 `speech/mixed/slice_cache/` 還在時有用。

**在 #271 改快取鍵值（`0c4d099`）之前錄的題組要先補快取。** 那次改版之後，快取的鍵值多算了語速、模型參數和參考錄音，舊題組（例如 `s1-tour-0002`）的片段還在 `speech/mixed/slice_cache/`，但檔名是舊鍵值，對不上。直接跑 `exam`，這一段會整段重念（Section 1 約 20 分鐘），念出來的聲音也可能和現有的單獨錄音不同。#271 之後錄的題組（例如 `s4-roman-0002`）不受影響，不用做下面的事。

要沿用現有錄音，合成前對每個舊題組做一次（在錄那個題組的工作目錄做，舊片段才在它的 `slice_cache/` 裡）：

1. 讀題組資料夾的逐字稿和聲音，照錄音時的排法列出要念的每一段（播報、對話、拼字）。
2. 每一段算出舊鍵值：`sha1(json.dumps([engine, 聲音 id, ref, kind, 念的文字]))` 的前 16 個字；新鍵值是程式現在算的 `Segment.key`。
3. `slice_cache/` 裡有舊鍵值的 `.npy`、`.json`，而新鍵值的還沒有，就複製一份成新鍵值的檔名。舊檔不刪。

```bash
cd speech/mixed && .venv/bin/python - ../../results/sets/s1-tour-0002 <<'PY'
import hashlib, json, shutil, sys
from types import SimpleNamespace
import make_audio as mk
from engines import ENGINES
mk.ENGINE_CLASSES.update(ENGINES)
script, voices, groups = mk.load_set(sys.argv[1], 1, 1)
segs = {}
def collect(s):
    segs.setdefault(s.key, s)
    return mk.silence(0.01)
mk.lay_out(script, groups, SimpleNamespace(section=1, scenario=mk.DEFAULT_SCENARIO, pause=20, check=30), voices, collect)
copied = 0
for s in segs.values():
    v = s.voice
    old = hashlib.sha1(json.dumps([v["engine"], v["id"], v.get("ref"), s.kind, s.text]).encode()).hexdigest()[:16]   # 0c4d099 之前的鍵值
    for ext in (".npy", ".json"):
        src, dst = mk.CACHE / (old + ext), mk.CACHE / (s.key + ext)
        if src.exists() and not dst.exists():
            shutil.copy2(src, dst)
            copied += ext == ".npy"
print(f"{len(segs)} 段，補了 {copied} 段，還缺 {sum(not (mk.CACHE / (s.key + '.npy')).exists() for s in segs.values())} 段")
PY
```

`s1-tour-0002` 該印出「38 段，補了 38 段，還缺 0 段」；補完再跑 `exam`，`cached segments` 應該只差題號變了的播報句（這次是 66 / 69）。這段指令只適用 Section 1 的題組（兩人對話、看題 20 秒）。舊快取在別的資料夾時（例如在另一個 git worktree 合成），把第 3 步的來源換成那個資料夾的 `slice_cache/`。這只對那次改版沒動到合成參數、參考錄音也沒換過的題組成立；參考錄音換過就該重念。要不要做成正式指令記在 #283 評估。

## 聽錄音作答（確認錄音念得對、聽得清楚）

盲答讀的是逐字稿，只證明得了「稿子」沒問題；考生聽的是錄音。`listen` 模擬聽錄音（#307，設計在 `docs/307-…/designs/design-listen-answer.md`）：

```bash
uv run python -m src listen results/sets/s1-car-0003 --text claude        # 一套題組（問 AI 一次，約 4k token）
uv run python -m src listen results/exams/<考卷編號> --text claude        # 完整考卷（每段問 AI 一次，約 15k token）
uv run python -m src listen results/sets/s1-car-0003 --asr-only           # 只轉文字、比對答案句，不問 AI（不花 token）
```

- **轉文字**：`audio/full.mp3` 照 `audio/timing.json` 一輪一輪交給 Whisper large-v3（和錄音檢查同一個模型，用 `speech/mixed/.venv`，或 `QG_MIXED_PYTHON` 指定的 Python）。一套 S1 約 40 秒，完整考卷約 2 分鐘。錄音沒變就不重轉。
- **AI 作答**：只給題目卷和聽到的文字（保留輪次編號、說話者代號），不給逐字稿、答案。模型是 `qgen.toml` 的 `[ai.steps.listen]`。prompt 沒變就沿用上次的回覆，不再花 token；`--force` 全部重做。
- **列出來的東西**（`listen/result.json`，預覽頁多一段「聽錄音作答」，秒數按了播放器會跳過去）：
  - L1～L3：AI 聽錄音作答答錯、認為還有別的答案、信心低（同盲答的 B1～B3）
  - C1：答案（或拼出來的字母）在錄音裡聽不到、聽起來不一樣
  - C2：對話拿號碼的一段說事（Seventeen, not seventy），錄音卻一位一位念。Whisper 把數字寫回阿拉伯數字時會留著念法：`8-4-1-7` 是一位一位念、`84 17` 是照分組念、`8417` 分不出來（只列 info）
  - C3：答案句整句漏字（只列 info）
  - AI 覺得聽不懂的地方
  - warn 是和答案直接有關的；info 請人聽那一秒
- **不改出題結果**：不登記 `meta.json`、不進 `set.json`。完整考卷的結果和用量寫在考卷工作資料夾（`results/exams/<考卷編號>/listen/`、`events.jsonl`），各段題組資料夾只讀；`stats <考卷資料夾>` 有一段「完整考卷本身」。
- **只列出來，不擋、不重錄**。Whisper 的耳朵比一般考生好，語調、重音、太快這類聽感還是要人試聽。

## 國家、Host、用詞、拼法

（#284，2026-11-26 Marsen 定的規則；設計在 `docs/284-…/designs/design-locale-host.md`）

- **國家**：主題檔的 `country`（`GB`／`US`），情境（`variants[]`）可以帶自己的 `country` 蓋過主題的。都沒寫就以 Host 聲音的口音為準。目前所有主題都是 `GB`；聲音名單只有英國、美國口音，寫 `AU` 這類沒有聲音的國家，抽籤會直接報錯。
- **Host**：主題檔的 `host`（說話者 id，沒寫當 `A`）。Section 1 是店員或服務人員，Section 2、4 是講者，Section 3 有導師是導師、兩個學生是先開口的那位（寫稿說明會要求 Host 先開口）。新增主題時照這個規則把 Host 放在 `host` 指的那個說話者。
- **V24 Section 3 由 Host 先開口（擋）**：逐字稿第一輪（播報不在逐字稿裡，錄音時才加）的說話者要是 Host。Host 照 `skeleton.json` 的 `locale.host`；舊題組沒有 `locale` 時從選角反推（舊題組都是 `A`），再沒有才用主題的 `host`。
- **口音**：抽籤選角時，Host 只從跟國家同口音的聲音選；其他角色（客人、學生）哪一國都可以。
- **用詞**：每個角色用自己國家的慣用詞；兩人說法不同時，一方改用對方的詞，或講到一半改口（"the flat, sorry, the apartment"）。
- **拼法**：題目卷和整份稿子都照這份題目的國家拼，連另一國口音的角色說的話也是。
- **記在哪**：抽籤時寫進 `skeleton.json` 的 `locale`（`{"country": "GB", "host": "A"}`），plan 複製一份。不進 `set.json`（格式不變）。舊題組沒有 `locale`：寫 prompt 時用 A 的口音反推，V23 不查。
- **說明怎麼給 AI**：國家、Host、拼法、用詞的說明由程式接在 prompt 的說話者區塊後面（`src/core/locale.py`），不寫進指示檔，所以 Section 1 的 plan、script 指示檔不用改，舊題組不會因此過期。
- **V23 拼法檢查（擋）**：`src/core/spelling.py` 的英式／美式對照表（逐字列出），查題目卷看得到的字和逐字稿。只收另一國幾乎不用的字形；兩國都通的不收（license、practice、meter、tire、check、judgment、aging、learned、analyses）。`-ize`（organize、realize…）在英國題組會擋。`program` 在英國題組只有同一句沒有電腦相關的字（computer、software、app、download、website…）時才擋。單選、配對的題目卷和 Section 4 的筆記表是 plan 寫的，plan 那一步就查；其他填空題的題目卷來自主題檔，`tests/test_locale.py` 檢查每個主題。

## AI 回覆：自動或手動

- **手動**（預設）：停下來，把 `results/sets/<id>/prompts/<步驟>.md` 交給任何 AI，回覆的 JSON 存成 `responses/<步驟>.json`，再跑一次。盲答要用**全新的對話**，且不能附上答案。
- **自動**（`--text claude`）：呼叫 Claude Code 的 `claude -p`，不需要 API key，走你的訂閱。每次都是全新的對話、在空的資料夾執行（看不到專案檔案），所以盲答看不到答案。每次都用同一個空資料夾（系統暫存區的 `qgen-claude-empty`）：Claude Code 的系統提示裡有工作目錄的路徑，每次換資料夾，系統提示約 2,400 token 就讀不到快取（#311）；那個資料夾不是空的、是 symlink、擁有者不是自己、或群組／其他人可以寫，就不用它，改用一次性的暫存資料夾。出題只要 AI 回一段 JSON，所以呼叫時關掉用不到的東西：`--tools ""`（內建工具）、`--strict-mcp-config`（MCP 伺服器）、`--disable-slash-commands`（skill、slash 指令）、`--setting-sources ""`（不讀任何 Claude Code 設定檔，包括全域 CLAUDE.md 和 settings.json）、`--no-session-persistence`（不把每次對話存到 `~/.claude/projects/`：回覆已存在題組的 `responses/`、用量在 `events.jsonl`，出題也從不接續對話，#311）。所以用哪個模型由出題工具自己的 `qgen.toml` 決定，每次呼叫都帶 `--model`，見〈AI 設定（qgen.toml）〉。每次呼叫的固定輸入從約 3 萬 token 降到約 3 千（#298）。Claude Code 自己的系統提示（約 2,400 token，寫程式、用工具的說明）也用 `--system-prompt` 換成一小段「照 user 訊息做、只回一個 JSON」，出題規則本來就全在指示檔裡；一套 S1 總 token 約少三成（#308，Claude Code 自己還會加約 600 token，拿不掉）。`--bare` 更省但要 API key，訂閱方案不能用。驗證沒過時，把問題清單附在 prompt 後面自動重寫逐字稿，最多 2 次，還不過就停下來。AI 審稿擋下後自動重寫的那一次也記進 `meta.json` 的 `retries.script`（`status`、`stats` 的重寫次數會算到），另記在 `review_rewrites`，不佔驗證沒過時的 2 次重寫額度。沒有 `claude` 指令就只能手動。

**寫稿指示的間距多留 10 個字（#321）**：V11 檢查答案之間至少隔 25 個字（考試設定 `min_gap_words`），但寫稿指示（`{{MIN_GAP}}`）寫的是 35（`src/steps/script/__init__.py` 的 `GAP_MARGIN`）。AI 自己估字數常差 1～4 個字，只差一點就被擋下重寫（每次約 12k token）。只改代入的數字、沒改指示檔，所以 Section 2～4 的舊題組不會顯示過期；要知道某套是照哪個數字寫的，看它的 `prompts/script.md`。同一張也在 Section 1 的寫稿指示（規則 8）補上「答案前後兩輪別講另一個也填得進那一列的名詞」（Section 4 規則 10 的寫法），改了指示檔，現有 Section 1 題組的 script 會顯示「script prompt 已改」（過期），成品不受影響。主題裡要聽拼字才寫得出的專有名詞欄位（car-rental 的住宿、公司，幾個主題的雇主、分館、校區）也從 `word` 改成 `name_spelled`／`place`，寫稿會被要求拼字、V8 會檢查；有快照的舊題組不受影響。量測見 `docs/321-*/reviews/`。

指紋鏈會誠實記錄每一步的 `mode`（manual／claude）與 `model`。

## AI 設定（qgen.toml）

自動模式呼叫 `claude -p` 時不讀任何 Claude Code 設定檔（`--setting-sources ""`），AI 設定由出題工具自己保管：repo 根目錄的 `qgen.toml`（進版控）。

```toml
[ai]
model = "opus"          # 必填：每次呼叫 claude -p 帶的 --model
prompt_cache = "5m"     # 選填：提示快取時效 "5m"／"1h"／"off"（#311）
```

**提示快取（`prompt_cache`）**：Claude Code 會把每次送出的輸入寫進提示快取，下次開頭一樣的部分就用便宜的「快取讀」。`claude` 沒有設時效的指令列參數（`--settings` 的 `promptCacheTtl` 也可以，但關掉快取只能用環境變數），出題工具用環境變數帶給 `claude -p`（Claude Code 2.1.332 實測，見 `docs/311-*/reviews/acceptance-20261126.md`）：

| 值 | 帶給 claude 的環境變數 | 行為 | 快取寫入價（相對一般輸入） |
| --- | --- | --- | --- |
| 不寫 | 不動（照你自己的環境） | Claude Code 自己決定：訂閱方案在額度內是 1 小時，API key 是 5 分鐘 | 1 小時：2 倍 |
| `"1h"` | `CLAUDE_CODE_PROMPT_CACHE_TTL=1h` | 1 小時快取 | 2 倍 |
| `"5m"` | `CLAUDE_CODE_PROMPT_CACHE_TTL=5m` | 5 分鐘快取（每讀一次會重新計時） | 1.25 倍 |
| `"off"` | `DISABLE_PROMPT_CACHING=1` | 完全不快取，全部算一般輸入；連每次都一樣的 Claude Code 系統提示（約 2,500 token）也讀不到 | — |

- 有設定時，先拿掉從外面繼承來的其他快取環境變數（`FORCE_PROMPT_CACHING_5M`、`ENABLE_PROMPT_CACHING_1H`、`DISABLE_PROMPT_CACHING*`…），只留上表那一個，才是 `qgen.toml` 說了算；只改給 claude 的那份環境，不改你自己的
- 寫錯值（例如 `"10m"`）：自動模式一開始就報錯，不呼叫 claude
- 用量紀錄：事件的 `claude_env` 記這次帶了哪個環境變數（`stats --csv` 的 `claude_env` 欄，`-` 是沒帶）；`usage` 另記 claude 回報的實際寫入時效 `cache_write_5m`、`cache_write_1h`
- 為什麼選 `"5m"`：讀得回來的只有每次都一樣的 Claude Code 系統提示（約 2,400 token，固定工作目錄之後才讀得到）；題組內容每次不同，user 訊息是一整塊，前面一樣也讀不到（連同一步重寫都讀不到）。所以寫進去的幾乎都是浪費，寫入價越低越好；系統提示每一兩分鐘就被下一次呼叫讀一次，5 分鐘不會過期。實測一套 S1 文字步驟（plan→ai_review）輸入那部分的估計費用：沒設定（1 小時）約 $0.44 → `"5m"` 約 $0.20；`"off"` 約 $0.24（系統提示也變全價）。數字見 `docs/311-*/reviews/acceptance-20261126.md`
- 一小時內斷斷續續出題才需要考慮 `"1h"`

- 程式要用自動模式時讀一次（`src/settings.py`），每次呼叫都帶 `--model <model>`；用量紀錄的 `claude_args`、指紋鏈的 `model` 都看得到
- 指令列的 `--model` 優先於 `qgen.toml`（臨時換模型用）
- 檔案不在、格式錯、沒寫 `model`：自動模式一開始就報錯，說明要在 `qgen.toml` 填什麼，不猜預設值；手動模式不需要。`doctor` 也會檢查
- 指令列的 `--model` 也蓋過每一步的 `model`

**每一步分開設定（#308）**：

```toml
[ai]
model = "opus"
effort = "medium"       # 選填：全域思考深度；不寫就不帶 --effort（用模型預設，Opus 5.5 是 medium）

[ai.steps.script]       # 選填：這一步覆寫，沒寫的欄位用 [ai]
effort = "low"

[ai.steps.blind]
model = "claude-sonnet-5-5"
```

- 步驟：`plan`、`script`、`blind`、`ai_review`、`review_filter`、`answer_fix`、`choice_fix`、`listen`
- `effort` 只收 `low`、`medium`、`high`、`xhigh`、`max`。`claude` 收到不認得的值只印警告、照預設跑（照樣花錢），所以步驟名、欄位、值寫錯，自動模式一開始就報錯
- 每次呼叫帶這一步的 `--model`，有設 effort 才帶 `--effort`；`stats --csv` 的 `claude_args` 看得到每一步帶了什麼。`doctor` 會列出每一步的設定
- 目前 `qgen.toml` 只有盲答改用 Sonnet 5.5（11 套全對、和 Opus 一樣，價錢約一半），其他步驟都是 Opus 5.5、模型預設 effort；寫稿試過 `low`，V 規則一次過變少，沒採用。數字和理由見 `docs/308-*/reviews/acceptance-effort-20261201.md`

## 看出題花了多少

自動模式每次呼叫 `claude -p` 都加 `--output-format json`（和上一節那幾個關掉工具、設定的參數），把 claude 回報的用量記在題組的 `events.jsonl`（`generate` 那一行的 `usage`）。重試、驗證沒過或被 AI 審稿擋下的重寫、失敗的那次都各記一行。

```bash
uv run python -m src stats results/sets/s2-volunteer-0003          # 一套題組：每一步、合計
uv run python -m src stats results/exams/<考卷編號>                 # 完整考卷：各段分開列，再加總整份
uv run python -m src stats results/sets/s2-volunteer-0003 --csv > usage.csv   # 一行一次呼叫，給試算表比較
```

完整考卷從考卷記的各段來源找題組：合成的工作資料夾（`results/exams/<id>/exam.json` 的 `set_dir`；那個路徑不在了，例如在別的 worktree 合成，就找 `results/sets/` 的同名題組），或成品 `results/out/exams/<id>/set.json`（`source_set_id`，到 `results/sets/` 找）。組卷本身不呼叫 AI。`stats` 不給資料夾、或給 sets 資料夾，是原本的整體統計；加 `--csv` 列出全部題組的每次呼叫。

| 欄位 | 意思 |
| --- | --- |
| 次數 | 這一步真的呼叫 AI 幾次（含重試、重寫、失敗；手動模式貼回覆算一次，等人貼的那一行不算）；「含 N 次重做」看得出哪一步最耗。沿用舊回覆不算，另寫「N 次沿用舊回覆，沒呼叫 AI」 |
| 輸入 | 沒吃到提示快取的輸入 token |
| 快取寫／快取讀 | 寫進快取、從快取讀的輸入 token（快取讀的價格約是一般輸入的一成） |
| 輸出 | AI 回的 token |
| 估計費用 | claude 回報的 `total_cost_usd` |
| 秒數 | 這一步花的時間（含等待） |

CSV 另有：時間、題組、section、第幾次（`attempt`，沿用的留空）、結束碼、是否沿用（`reused`）、`api_seconds`（API 本身的秒數）、模型、`prompt_hash`（這一步指示檔的指紋）、`claude_version`、`claude_args`（這次呼叫加的參數），最後是 `cache_write_5m`、`cache_write_1h`（快取寫分 5 分鐘／1 小時各多少）、`claude_env`（這次帶給 claude 的快取環境變數，見〈AI 設定（qgen.toml）〉）。`prompt_hash`、`claude_version`、`claude_args` 是比較條件：改了指示、升級 Claude Code 或改參數前後的數字才分得出來。

- **估計費用是估計值**：claude 照牌價算的；訂閱方案實際扣的是用量額度，不是這個金額
- 手動模式（貼 AI 回覆）、開始記錄之前的舊題組：沒有用量，寫「沒有記錄」，不當成 0
- 自動模式沿用已經有的 `responses/<步驟>.json`：沒呼叫 AI、沒花 token，事件記 `usage: null, reused: true`，報告寫「沿用」，不算次數
- 用量是每次呼叫回覆裡附的，同時跑別的題組不會算進來；但提示快取會互相影響（別的呼叫先寫了快取，這次就變快取讀），前後比較時單獨跑
- 整台電腦、Claude Code 子代理的用量不在這裡，用 ccusage（讀 `~/.claude/projects/`）看

## AI 審稿與審稿報告

這個 repo 沒有人工審稿，AI 審稿是唯一的把關。

`run` 跑到打包前，一定會產出 `results/sets/<id>/review-report.md`，把**程式所有示警**（驗證的 warn 級規則、盲答比對 B1–B3，每條有編號 w01、w02…）列在一起。也可以單獨跑 `python -m src report <資料夾>`。

`ai_review` 這一步：用 `--text claude`（自動模式）時**預設會做**（`--no-ai-review` 關掉）；手動模式不做，要做加 `--ai-review`。它用全新的 AI 對話扮演沒看過這題的審稿人，**逐條裁決每個示警是誤報（ok）還是真問題（problem）**，並找其他問題（歧義、證據句、陷阱、自然度、前後矛盾）。結果寫進 `ai_review.json`，也進報告。

**語言**：打包進 set.json 的東西是給網站上的老師（看英文）看的，所以 AI 審稿的 `reason`、`message`、`suggestion`、`summary` 一律寫英文（prompt 有要求），程式示警也有英文版 `message_en`，打包時用英文。命令列、notebook、`review-report.md` 給出題的人看，程式示警維持中文。舊題組要變英文：重跑 AI 審稿（`run --from ai_review --force`，或在 notebook 那一格加 `force=True`）再重新打包，題目和錄音不用重做。

結論 `verdict` **由程式依規則判定，不採信 AI 自己說的**。要全部符合才是 `pass`：驗證是最新且通過、AI 審稿是最新的（上游改過就過期）、每條示警都被裁決為 ok 且附理由、沒有 warn／block 級的 AI 發現；否則是 `needs_human`（有疑慮）。AI 審稿報出答案不唯一（`ambiguity`）或對話前後矛盾（`consistency`），等級 warn 以上時，自動處理 1 輪再審：先判斷問題在哪邊，答案清單太窄就補可接受答案（存在 `answer_fix.json`，不改 `plan.json`，對話和錄音不用重做；自動處理過一輪、又有對話問題要停下時不再補，免得剛做完的審稿過期，能補的寫法會印在訊息裡，要補就重審 `run <set> --from ai_review --force --text claude`），對話的問題就重寫對話，拿不準能不能收就停下等人（#421）；還是有問題就不打包，停下來等人處理；**修完重審沒再報也會停下來等人確認**（見下面〈曾被擋的意見要人確認〉）（選擇題的做法見〈Section 2、3〉的「被 AI 審稿擋下」：判斷在選項還是稿子，重抽 plan、重寫稿子各最多 1 次）。每次自動重抽、重寫和到上限停下都在 `events.jsonl` 記一行 `review_redo`（每條意見判在哪一邊、原因），`stats` 和 `review-report.md`〈AI 審稿擋下後的處理〉看得到；次數也記進 `meta.json` 的 `retries`／`review_rewrites`（重抽算 plan）。錄音沒說過、或超過字數上限的寫法照規則不收：不停、不重寫對話、不重審，只列在 `review-report.md`〈照規則不收（不用處理）〉；錄音有說但拿不準的停下等人（見〈答案跟聽到的一樣〉）。字數由程式管（plan 剔除、打包再剔一次），審稿提示也寫明超字數的寫法不要回報。一般文字答案打包時會自動補上加冠詞的寫法（例如 `the ceramics`），加上去超過字數就不補，這是本專案的判斷，不是官方規定。人工確認沒問題可用 `accept <set> ai_review --note "理由"` 放行，重新審稿後放行失效。其他疑慮照樣打包，結論與示警隨成品帶走，由下游決定。

**曾被擋的意見要人確認（#309）**：AI 每次審的結果不一樣，所以被擋過的意見不會因為重審沒報、降級或改類別就放行，一律要人 `accept <set> ai_review --note "理由"` 才關。自動補答案、重寫照跑；處理完沒有新的問題，`run` 停在「這次審稿沒有再擋，但曾被擋的 N 條等你確認」，不錄音、不打包，沒確認就再跑也停在同一步、不花 AI 額度。

- **記在哪**：`meta.json` 最上層的 `review_blocked`，套用審稿回覆時記；放行後加 `released`（時間、理由），不刪。會擋打包的 gate＝這次擋的＋還沒放行的舊意見；審稿過期時舊意見照樣擋
- **看哪裡**：`review-report.md`〈曾被擋的意見〉，每條寫當初的等級、內容、什麼時候擋的、擋下後稿子／plan／答案改過沒有，和這次審稿的狀態：這次擋下、這次還是擋、降級、改類別、沒再報、審稿已過期。狀態只用題號對照，只給人看，不影響放行
- **放行**：`accept` 一次放行這次的和全部舊的。放行後同一條又被報出來，算新的一筆，會再擋
- **舊題組**：`meta.json` 沒有 `review_blocked` 的跟以前一樣，不回頭補建；下次重新審稿被擋才開始記

**已錄音的題組不自動處理（#375）**：有錄音檔、而且錄音還對得上稿子（`status` 的 speak 不是過期；有錄音但 speak 沒登記的舊題組也算）時，AI 審稿被擋就停下，只出報告、印 accept 指令，不補答案、不重寫對話、不重抽，免得錄音過期、和已上線的考卷對不上。真的要改稿就自己 `run <set> --from script --force --text claude`（錄音要重錄）；稿子已經改過、錄音本來就過期的，照上面自動處理。

**可接受答案的字數（#320、#309 AC-1）**：plan 列的可接受答案不能超過題目說明的字數上限，**每種題型都看，日期、數字也是**（只有單選、配對不看）。字數照雅思慣例（`core/answer.py` 的 `count_words`／`answer_words`）：用空白分開，冠詞、介系詞、月份都算字（`the Hartwell Hotel` 在 TWO WORDS 的題目是 3 字）；**數字不算字**——`17`、`17th`、`£50`、`7:30`、`1,200`、`20%` 都是「數字」，數字題整個寫成英文的數字（`eighty-four`）也算數字；有連字號的算 1 字（`part-time`）。所以日期 `17 November`、`17th November`、`November 17th` 都是 1 字＋數字，`the 17th of November` 是 3 字＋數字（TWO WORDS 放不下，THREE WORDS 可以）。

plan 回覆有超字數的可接受答案時：標準答案本身在上限內（剔除後還有合格答案）→ **直接剔除**，記在 `plan.json` 的 `dropped_accepted`（`question_id`、`form`、`words`、`limit`；出題紀錄，不進 set.json），`generate`／`assemble` 寫入後也會印出「q04 剔除可接受答案…」；標準答案本身就超過上限 → 擋下，自動模式附回饋重寫 plan。

**對話說了「some／my…＋答案」（#415）**：對話說 `some cheese`、`your leaflets`，學生照寫也要算對。組 `script.json` 時程式直接找出來，記在最上層的 `lead_forms`（`[{question_id, accepted}]`，沒有就沒這個欄位），打包、工作室、AI 審稿都會收，不用等審稿擋下。

- 只收 `some`、`my`、`your`、`our`、`his`、`her`，只看一般文字答案；要在這題證據指的那一輪緊接著答案說出來，加上去不超過字數上限（前導字算 1 字）。英美拼法算同一個字
- 不補、留給 AI 審稿：等於陷阱答案；同一輪說了兩種（`my cousins`、`your cousins`）；對話說的是「不是」（`not my car`、`isn't my car`）；題目卷空格前已經印了冠詞、所有格或 any／no／this／that／these／those（`Left a ____`）；答案後面話還沒說完（`our harbour shop`，可接的字列在 `core/answer.py` 的 `AFTER_ANSWER`）；答案大寫開頭、含數字、本身就有冠詞或前導字
- 手改稿子後，對話不再這樣說的就不收；新說的要重新組稿才會找。沒有 `lead_forms` 的舊題組完全照舊

**答案跟聽到的一樣（#421）**：錄音有說、意思一樣的寫法都收；錄音沒說過的一律不收。

- **次數由程式補**：標準答案是「數字＋times」，而且題目句空格後面緊接 `a`／`per`／`each`／`every`＋`day`／`week`／`month`／`year`（`Visits about ____ a month`，週期後面要是句尾或標點），就收 `three times`、`3 times`、`three`、`3` 四種（`core/answer.py` 的 `times_variants`）。空格後面沒印週期、超過字數、或陷阱答案只差 `times` 的不收；`twice`、`once` 不補。算答案清單時才加，不存檔，舊題組重新打包就會有，題目、錄音、審稿都不會過期
- **錄音有沒有說過由程式判**（`steps/answer_fix` 的 `_heard`）：符合一種就算有說。英美拼法（licence／license、socialising／socializing；寬鬆的換字規則在 `core/spelling.py` 的 `LOOSE_RULES`，只用在這裡，認錯只是多問一次 AI）、數字的英文和阿拉伯數字、合寫分寫都算同一個。換了拼法會變成另一個意思的（story／storey）由 AI 判成拿不準，停下等人
  - 字都在同一輪話裡，而且是已收的寫法多寫或少寫幾個字（`I'm a tutor, … online` 的 `online tutor`）
  - 整個寫法在同一句裡連著說（`the last two times` 的 `two times`）；只有數字的不算
- **審稿和盲答寫出沒收的寫法**：自動模式、填空題、還沒錄音時，每次 AI 審稿後處理審稿 info 級的 `ambiguity` 意見和盲答寫的。盲答的程式先判，沒說過的不問 AI；其他跟被擋的意見一起問一次 AI（`answer_fix`），AI 只判意思

| 情況 | 處理 |
| --- | --- |
| 錄音沒說過（once→one time、cookery→cooking、post→mail）、或超過字數上限 | 不收、不停、不重寫，列在 `review-report.md`〈照規則不收（不用處理）〉 |
| 有說、意思一樣，過得了程式把關 | 補進 `answer_fix.json` 再重審。info 和盲答的一次 `run` 只自動補一次，之後還有就停下等人 |
| 有說，但 AI 拿不準或過不了把關 | 停下等人，列出是哪個寫法、為什麼 |
| 學生可能選到另一個事實，或對話有問題（`transcript`） | 被擋的重寫對話 1 次，再有就停（只有被擋的才會重寫）；info 和盲答的不收、不停，列在同一節，標「AI 判成另一個答案，沒收」和理由。沒說過的也一樣 |
| AI 沒回、格式錯 | 被擋的當對話問題；info 和盲答的停下等人 |
| AI 說能收或拿不準，但沒列寫法 | 停下等人 |
| 嫌已收的寫法太寬、陷阱答案 | 被擋的停下等人（AI 判意思一樣、又列了沒說過的，已收的那幾個略過，不停）；info 和盲答的維持原樣 |

- 一條意見混著有說和沒說過的：有說的照表處理，沒說過的另外列在報告
- **人名、地名**（`type` 是 `name_spelled`、`place`）的另一種拼法，看錄音有沒有逐字母拼出來。只是少寫或多寫（Marden Road 的 Marden）照上面的表
  - 沒寫對的每個字都拼過：不收、不停，列在同一節，原因寫「錄音有拼出來，拼法不同」。盲答的不問 AI
  - 沒拼、只拼了一部分（只拼姓、改的是名或 Road）、或寫的是對話裡的另一個名字：停下等人
- **程式把關**：自動補還要全部符合：不是陷阱答案、字不是也全在陷阱答案裡、沒多出 not／no 這類字、不是只剩數字（ten kilos 的 ten；次數規則自動收的不受影響）、和某個已收的寫法一方包含另一方、數字和標準答案一樣
- **停下時**（訊息會列出是哪個寫法）：
  - 不收：`uv run python -m src accept <set> ai_review --note "理由"`，再跑 `uv run python -m src run <set> --text claude` 往下
  - 要收（錄音有說的才收），先不要 `accept`：
    1. 在題組資料夾的 `answer_fix.json` 的 `added` 加一筆，已有的別刪。沒有這個檔就自己建，內容只要 `{"added": [{"question_id": "q08", "accepted": ["books"]}]}`
    2. 重審：`uv run python -m src run <set> --from ai_review --force --text claude`。會再停一次，因為原本那條意見還要人確認
    3. `uv run python -m src accept <set> ai_review --note "理由"`，再跑 `uv run python -m src run <set> --text claude` 往下。這套以前篩選過意見的，會先停在 `review_filter` 過期：照抄印出的那行指令，再跑一次 `run`。之後自動補答案不會蓋掉手加的
- **照規則不收的紀錄**：`meta.json` 的 `stages.ai_review.declined`，每筆有題號、類別、意見、寫法、原因（`why`）；重新審稿就換掉。AI 判過的另記在 `events.jsonl` 的 `review_redo`（`redo: declined`）
- AI 呼叫失敗或中途中斷：info 和盲答的記成待確認，直接再跑仍會停，重審判斷完就自動拿掉
- 只有 `run` 自己做的審稿才會問：手動跑 `generate ai_review` 之後再 `run`，審稿已是最新會略過；要問就 `run <set> --from ai_review --force --text claude`
- 一次 `run` 最多審 4 次、判斷 4 次、因審稿重寫對話 1 次
- 設計和已知限制在 `docs/421-*/designs/design.md`

**已經做好的題組**（V25 改版前出的 plan）：**打包時自動剔除**，不用改任何檔。`bundle`、工作室的打包、`exam` 合成都走同一個打包檢查（`prepare_bundle`）：照要寫進 set.json 的完整答案清單（plan＋answer_fix＋冠詞寫法）再算一次字數，標準答案在上限內就把超字數的寫法從成品剔除，並在輸出印「注意：q01 剔除可接受答案…」；工作資料夾一個檔都不改，所以稿子、審稿、錄音都不會被判過期。標準答案本身也超過上限才不打包（要重做 plan）。選這個做法而不是改 plan.json：改 plan.json 會讓指紋鏈後面的稿子、錄音全部過期；剔掉的寫法在考試裡本來就不算對，標準答案還在，不會少掉合格答案。驗證 **V25** 也照這個分法：會被剔除的寫法不擋，只擋標準答案本身也超過的（重驗舊題組不會卡住）。`over-limit` 掃描每一筆標出「重新打包時自動剔除」或「標準答案也超過，要重做 plan」。

### 被 AI 審稿擋下時怎麼辦

`run` 停在「這次審稿沒有再擋，但曾被擋的 N 條等你確認」時：看訊息列的每一條（或 `review-report.md`〈曾被擋的意見〉），去題組裡確認真的修好了。沒問題就做第 5 步；還有問題就照第 2～4 步改。

`run` 停在「AI 審稿有問題，不能打包」時：

1. 看 `results/sets/<id>/review-report.md` 的「疑慮的原因」，知道是哪一題、什麼問題。
2. 要重寫對話：`uv run python -m src run results/sets/<id> --from script --force --text claude`（重寫、驗證、盲答、重新審稿，再錄音打包）。
3. 只想改一兩句：手改 `script.json`（題目卷的句子改主題檔和題組的 `content.json`；筆記表由 AI 寫的 Section 4 改 `plan.json` 的 `form`，`accept <set> plan` 再 `run <set> --from paper`，稿子會跟著過期），`accept <set> script --note "改了什麼"`（改了骨架的輸入用 `accept <set> skeleton`），再 `run <set> --from validate --force --text claude`；錄音只會重念改到的片段。
4. Section 2、3（單選、配對）：停下來的訊息和 `review-report.md`〈AI 審稿擋下後的處理〉寫了每條意見判在選項還是稿子、哪個額度用完。稿子的問題照第 2 步重寫稿子；選項本身有問題（兩個選項意思重疊）就重出題 `run <set> --from plan --force --text claude`，或重抽一套。人工重跑時額度重新算。
5. 人工確認其實沒問題才用 `accept <set> ai_review --note "理由"` 放行（這次的和曾被擋的一次放行），再跑同一行 `run` 會接著往下。當初是 `run --new` 或帶了 `--force` 的，改跑 `run <set> --text claude`，不然會再抽一套或整段重做。

### 篩選 AI 審稿的意見（#278）

AI 審稿很嚴格，一套四段常常十幾則意見，老師會被淹沒。老師審的是考卷合不合理、聽起來怪不怪（用詞、邏輯、前後文、英美用語）。所以審稿之後多一步 `review_filter`：另一個全新的 AI 對話逐則判斷「值不值得老師看」，**只能留或刪，不能新增或改寫**。審稿的指示（`ai_review/prompt*.md`）不改，現有題組的 AI 審稿不會因此過期。

- **只篩 info 級**：warn、block 由程式一律保留，不送 AI；整段沒有 info 級意見就不呼叫 AI，直接登記「全部保留」
- **看得到計分規則**：提示詞（`src/steps/review_filter/prompt.md`，四個 section 共用）放進該段的題目卷、逐字稿、要打包出去的答案清單，和 AI 審稿指示檔裡〈How answers are marked〉那一節（程式讀同一個檔，不另外複製）。規則已經接受、或照規則本來就算錯的寫法，意見會被刪
- **結果**：`review_filter.json` 一則一筆（`keep`、`by` 是 ai 或 program、中文摘要 `zh`、理由 `why`），`review-report.md` 列出老師看得到的和〈篩掉的意見（不給老師看）〉
- **打包**：篩選是最新的就只帶留下的意見；沒篩選過的舊題組照舊全部帶，印「注意：AI 意見沒有篩選過」；篩選過期（AI 審稿重做過、篩選指示改過）就不打包，照訊息重跑 `run <set> --from review_filter --until review_filter --force --text claude`。程式示警只帶 AI 裁決不是誤報（`ai_ruling` 不是 `ok`）的，誤報留在 `review-report.md`
- **結論不變**：`verdict` 和會擋下打包的 gate 照篩選前的全部意見算。它們只看 warn 以上，而 warn 以上一律保留，所以篩選前後一定相同。曾被擋的意見（#309）記的、對照的也是篩選前的全部意見
- **什麼時候跑**：跟著 AI 審稿。自動模式預設做（`--no-ai-review` 一起關掉），手動模式加 `--ai-review` 才做。失敗或回覆格式不對（則數、編號、keep 不是 true／false）當成這一步失敗，不默默刪意見
- **指紋鏈**：`meta.json` 多一個 `review_filter` 階段（來自 ai_review 的雜湊、自己指示檔的雜湊）。不在進度裡，舊題組沒有這一步，進度和 AI 審稿都不受影響
- **已經打包好的完整考卷**（不重審、不重錄）：`uv run python -m src.backfill_filter <考卷資料夾>… --out <repo 外的資料夾> --text claude`。每份考卷一次呼叫，意見取自成品本身；輸出 `<out>/<考卷編號>/` 的 `set.json`、`audio.mp3`（原檔複製）、`review_filter.json`。寫檔前自檢：除了 AI 意見和示警，其他內容逐位元相同、留下的是原本的子序列、錄音 sha256 相同；`--out` 在 git repo 底下就拒絕；失敗的那份意見全部保留並記錄。已經有回覆而且提示詞沒變就沿用，不再呼叫

## 資料夾

```
src/                程式（Python 套件，指令是 python -m src）
  cli.py            入口：指令名稱 → 步驟或指令
  paths.py          所有路徑只在這裡定義（content/、results/，可用 QG_RESULTS 換位置）
  orchestrator.py   run：照順序跑一段、略過最新的、遇到要人做的就停
  steps/            流程步驟，順序在 steps/__init__.py；AI 步驟是資料夾（prompt.md ＋ __init__.py）
  commands.py       prompt、assemble、generate、preview、status、accept、stamp、snapshot、report、stats、doctor、cast、revoice
  topic_usage.py    topic-usage：反查主題被哪些題組、完整考卷用到，主題改過後標出不一致（只讀）
  core/             共用零件：指紋鏈（meta）、事件記錄（events）、出題用量（usage）、答案比對、題目卷、預覽、亂數
  doctor.py         環境檢查
  providers/text/   文字提供者：manual、claude（claude -p）
  providers/speech/ 語音提供者：mixed（預設）、kokoro
  nb.py nb_ui.py nb_state.py   notebook 的介面
content/            原料與規則（你維護，進版控）
  topics/           主題庫（每個主題一個 JSON；`section` 欄位決定它屬於哪個 section，沒寫當 1）
  recipes/          陷阱配方（自我更正、干擾項、換句話說）：section1.json、section4.json
  exam-profile.json 考試設定（題數、字數、停頓秒數等）；Section 4 的在 exam-profile-section4.json
results/            產物（整個不進版控）
  sets/             製作中的題組
  out/              打包輸出
schema/             set.json 的 JSON Schema（和網站那端的契約）
speech/common/      兩個語音提供者共用：念法（spoken）、分段與時間軸（timeline）、錄音檢查（check）
speech/mixed/       混用模型：Kokoro、Breeze TTS 2、Higgs Audio v3（預設，見 speech/mixed/README.md）
speech/voices/      新模型仿聲用的參考錄音（{ref}.wav ＋ {ref}.txt）
speech/kokoro/      Kokoro 語音合成（Python 腳本與模型）
notebooks/          pipeline.py／.ipynb
tests/              測試（fixtures 測試資料、golden 回歸基準；golden/content 是產生基準時的題庫凍結版，改 content/ 不影響回歸測試）
```

每套題一個資料夾 `results/sets/<id>/`：`skeleton.json`、`plan.json`、`paper.json`、`script.json`、`check.json`（盲答比對結果）、`ai_review.json`（AI 審稿）、`review_filter.json`（篩選審稿意見，#278）、`review-report.md`（審稿報告）、`content.json`（抽題當時的主題、配方、設定快照，較舊的題組沒有）、`voice.json`（`revoice` 換過的錄音聲音，沒換過就沒有；`--role` 只換一個角色，格式一樣）、`meta.json`、`events.jsonl`（每次執行的記錄）、`preview.html`、`prompts/`、`responses/`、`audio/`（`full.mp3`、`timing.json`、`speech_check.json`，一句一片之後錄的另有片段紀錄 `takes.json` 與每一片的每一版 `takes/<片段編號>/<n>.npy`，見〈錄音放哪〉；試聽聲音的 `auditions/<聲音>.npy`，#327）。

### 進度

每套題只有一個進度，說的是「走到第幾步」：已抽籤 → plan 完成 → 逐字稿完成 → 題目卷完成 → 驗證通過 → 盲答完成 → AI 審稿完成 → 已錄音 → 已打包。依序往下，停在第一個還沒完成的階段之前（盲答有警示仍算完成）。`status` 與 notebook 的題組下拉選單都顯示這一個值；審稿結論（通過／有疑慮）和示警不在進度裡，看 `review-report.md`。

### 號碼的念法（錄音前的文字處理）

逐字稿照寫數字，錄音前由 `speech/common/spoken.py` 的 `prep` 改成口語念法，逐字稿、答案、`set.json` 都不動。順序：稿子寫明的念法（`read_as`）→ 拼字 → 電話（一位一位、0 念 oh、double／triple，#250）→ 年份（#313）→ 數量（#315）→ 4 位以上的號碼一位一位念 → 金額（單位念在後面，#250；`£2.5 million` 念 2.5 million pounds，#414）。非 Kokoro 的聲音再經 `say_numbers` 把小數（#414）和剩下的阿拉伯數字改成英文字（Kokoro 自己會念）。

**稿子寫明念法（#310）**：對話拿號碼的分組說事時（"Seventeen, not seventy"、"It ends in sixteen"），那一輪在 `script.json` 加 `read_as`，錄音照分組念：

```json
{ "id": "t12", "speaker": "B", "text": "... the number on it is 8417263.", "read_as": { "8417263": "84-17-263" } }
```

- 分組只能寫數字加連字號，每組 1～3 位：1 位念數字（0 念 oh），2 位當一個數念（17 = seventeen；開頭是 0 就一位一位），3 位照電話段念。組之間停一下：`84-17-263` → eighty-four, seventeen, two six three。
- 只能用在 4 位以上的獨立號碼，電話、金額不能寫。`read_as` 不會進 `set.json`。
- **V26**：一輪有 4 位以上的號碼，前後各兩輪講到的兩位數（teen／ty 的字，或兩位數字）剛好是號碼的一段，這一輪就要寫 `read_as`，分組裡也要有那一段；分組接起來要等於號碼。**Section 1 擋下；Section 2～4 只警示**（不擋、不觸發重寫）：講稿常有大數字（`12000 visitors` 旁邊講 `twenty years`），很容易剛好對上。年份（#313）、看得出是數量的（#315，`12000 visitors`）不算。沒有 `ielts_section` 的舊題組當 Section 1。
- **V27 筆記表（#405，擋）**：只查筆記表由 AI 寫的 Section 4。每句剛好一個空格、不在句首、6–16 字；3–4 段、每段至少 2 句；答案是一個小寫英文字、10 個不同、不出現在題目卷其他地方；拼法照國家。plan 收回覆時就查過（另外查和問過的重不重複），驗證再查是抓手改的 `plan.json`；它是 plan 的問題，不會自動重寫稿子。規則在 `src/core/notes.py`。
- **V28 講稿的大數、小數（#414，擋）**：只查骨架有 `amounts` 的 Section 4。至少一個大數（1,000 以上的數量）或小數，價格（`£4.99`）不算達成；值不能和同情境的舊講稿一樣（`2.5 million` 和 `2,500,000` 算一樣）；不能在答案的證據句或講出 `wrong_value` 的句子；沒過會自動重寫稿子。規則在 `src/core/amounts.py`。
- **V29 念法（#414，擋）**：認得的寫法才放行，認不出來的就擋、帶著改法自動重寫。只查骨架有 `say_rules` 的題組（這版以後抽的，四個 section 都查）；舊題組結果不變。規則在 `src/core/say_check.py`：
  1. 每個含數字的片段要是認得的寫法：電話、email、拼字、`read_as`、看得出來的年份和年代、`1,450`、`3.7 metres`、`7:30`、序數、`£2.50`／`£1450`／`£2.5 million`、句尾、緊接在編號名詞後面的編號（`The number is 38165.`；`It's 38165.` 要前 4 輪提過編號）
  2. 4 個字母以下的字、緊接數字的字要在詞表 `src/core/say_words.txt`（一行一字；大寫開頭的是人名地名）；縮寫只准清單內的（OK、UK、ID、a.m.、Mr…）。`5 km`、`200 ha`、`Sept`、`NASA`、`&`、`the 60s` 都要寫成字。常見字被擋就在詞表加一行；這一套的答案、筆記、題目裡的字不用加
  3. 照第 1 點該念的字，要和送進語音引擎的文字完全一樣
  - 會擋的例子：`¥500`、`£10 Million`、`£10 up to £20 million`、`3200 bridges`、`the 1987 flood`、`7.30`、`£4.99 strikes us`、`the £60 one`、`the £90 million set aside`（分不出該念 pound 還是 pounds）、`1000s of`、`The number had fallen to 4550`、`rose from 1250 to 1870`、`Call 111`、`extension 214`、`It ends in 1845`（要寫 `read_as`）
  - 金額後面接東西：`a`／`the`＋金額＋名詞表（`say_check.py` 的 `_PRICED`，只收單數可數名詞）的字才放行，念 pound；`the` 的那種，名詞後面還要是標點、介詞、助動詞這類清單內的字。`an extra £10 fee` 一律擋，寫 `an extra fee of £10`。常見的東西被擋就加進名詞表
  - 日期（#417）：講稿只准 `the 18th of June`（可接年份；範圍 `the 18th to the 20th of June`）。`18 June`、`June 18`、`18th June`、`June the 18th`、`the 18 June flight` 都擋；`In June 18 people came` 聽起來像日期也擋，加逗號就過。答案、筆記表、題目照舊寫 `18 June`，批改不變。全用英文字寫的 `eighteen June` 查不到
  - 冠詞（#417）：緊接數字的 `a`／`an` 照念法查，eight、eleven 開頭的用 `an`（`an £8 fee`、`an £11 bottle`、`an 18-year-old`），其他用 `a`（`a £100 fee`、`a 1,100-year history`）。冠詞和數字中間隔著字的不查。`a`／`an` 後面緊接沒逗號的 1000–2099（`an 1870 building`）分不出年份還是數量，一律擋：數量寫 `a 1,870`，年份寫 `built in 1870`、`a building from the year 1870`；`a 2000-word essay` 照舊放行
  - 只保證非 Kokoro 的聲音念得對
  - 寫稿說明（`SAY_NOTE`）由程式接在 prompt 最後面，`prompt*.md` 沒改。已有題組用到時，要加嚴就把 `SAY_RULES` 加 1、舊的照 1 跑，已抽的題組結果才不會變
- 寫稿 prompt：答案裡有 4 位以上號碼的題組，程式在答案表後面接一段說明（`src/core/read_as.py` 的 `READ_AS_NOTE`），`prompt.md` 沒改，舊題組不會過期。AI 審稿的逐字稿在有 `read_as` 的輪次後面加 `[spoken as: …]`。
- 舊題組補念法：手改 `script.json` 加 `read_as`（文字不動）→ `accept <set> script --note "…"` → `run <set> --from validate --force --text claude`，錄音只重念補了的那幾句；在完整考卷裡的再用 `exam` 重組。

**年份（#313）**：程式自動判斷，稿子不用寫。只看 1000～2099 的 4 位數，要有證據才算年份，沒證據照舊一位一位念（寧可漏判，不要把證件號碼念成年份）：

- 年代：個位是 0、後面接 `s`／`'s`：`1970s` → nineteen seventies、`1800s` → eighteen hundreds
- 前面緊接時間的字：in、since、until、till、by、from、before、after、during、between、around、circa、c.、year、early、mid、late（`in 2005`、`the year 2000`）
- 前面是月份或季節：`May 2010`、`3 May 2010`、`May 3rd, 2010`、`the summer of 1969`
- 範圍：`1914–1918`、`(1914-18)`（後面比前面大、差不到 100）念 nineteen fourteen to nineteen eighteen；已經判成年份的後面接 to／and／until 的也算（`from 1914 to 1918`、`between 1914 and 1918`、`in 1914 to 1918`）。沒有其他證據時，連字號單獨不算（`Reference 1990-1995`、`Order 2010-15` 是編號）
- 不算的（2026-12-01 Marsen 選保守規則）：沒有提示字、用 to／and 連的（`Rooms 1205 to 1210`、`1914 to 1918`）；逗號、or 後面的數（`In 2005, 1847 members joined` 的 1847、`in 1914 or 1205` 的 1205、`In 1914, 1915 and 1916` 只有第一個）

念法：`1970` nineteen seventy、`1905` nineteen oh five、`1900` nineteen hundred、`2005` two thousand and five、`2010` twenty ten、`1066` ten sixty-six。沒有提示字的（`2010 was…`）、兩位數年代（`the '70s`）不處理。
`read_as` 最先套，號碼被誤判成年份時可以寫 `read_as` 蓋過去；V26 不把年份當長號碼。錄音檢查（`check.words`）也先換年份，Whisper 寫成 `1970s` 或 nineteen seventies 都算對；稿子那邊照實際念法（跟 `prep` 一樣的規則）；聽到的字另外用放寬的規則（`say_years(…, loose=True)`，沒有提示字的 `1914 to 1918`、差不到 100 也當年份）再算一次，兩次取漏字率低的。這樣 Whisper 把念成年份的 `(1914–1918)` 寫成 `1914 to 1918` 對得上，一位一位念的 `Rooms 1205 to 1210` 寫成 `1-2-0-5 to 1-2-1-0` 也對得上，引擎把它念成 twelve oh five 時抓得到。
已知會誤判成年份的（機率低，碰到就寫 `read_as`）：時間提示字後面的號碼（`It's in 1205`）、年份後面用 and／to 接的號碼（`in 1914 and 1205`）、括號裡的連字號號碼（`(1205-1210)`）、提示字後面的 24 小時制（`open from 1000 to 1800` 念成 one thousand to eighteen hundred，稿子一般寫 `10:00`）。

**數量（#315）**：程式自動判斷，稿子不用寫。年份先換，剩下的大數字要看得出是數量才照數量念，看不出來照舊一位一位念（寧可漏判，不要把房號、證件號碼念成數量）：

- 有千分位逗號：`1,450` → one thousand four hundred and fifty、`2,000` → two thousand、`3,400,000` → three million four hundred thousand。前面是 `£`、`$` 的是金額，照 #250 處理
- 4～7 位、開頭不是 0，後面緊接單位或可數名詞（people、visitors、students、members、species、years、degrees、kilometres、hectares、words…，也可以用連字號：`a 2000-word essay`）：`12000 visitors` → twelve thousand visitors
- 4～7 位、開頭不是 0，前面緊接 about、around、approximately、roughly、nearly、almost、over、more than、less than、fewer than、up to、at least、as many as、a total of、an estimated、population of、reached、totalled：`about 12000` → about twelve thousand（`What about 1205?`、`How about 1205` 不算）
- 範圍：後面的數有證據、用 to／and／or／連字號接、前面比後面小：`12000 to 15000 visitors`、`between 12000 and 15000 people`。兩個都是數量、中間是 `-`／`–` 的念 to：`3000-4000 species`、`2,000-3,000 people` → two thousand to three thousand people（`a 2000-word essay` 接單位的連字號不換）
- 不算的：`It's 5218`、`Was that 12000?`、`Room 1205`、`Rooms 1205 to 1210`、`number 46182`、`zip code 90210`、`at 1430 hours`、開頭是 0 或 8 位以上的號碼、小數（`1,450.5` 照小數念，#414）、後面黏字母的（`1,450kg`、`the 1,001st`、`1,000s` 不動）

1000～2099 有時間提示字的照年份念（`around 1500 people` → fifteen hundred people，`in 1990 people…` 是年份），沒有的照數量念（`1990 people` → one thousand nine hundred and ninety people）。已知會誤判成年份的數量（#313 規則先套）：`around 1847 members` → eighteen forty-seven members、`around 1450 degrees` → fourteen fifty degrees、`between 1200 and 1500 people` → twelve hundred and fifteen hundred people、`by 1850 people had left` → eighteen fifty people；`around`、`by` 本身有歧義（`around 1850 people began to…` 是年份），程式不處理，逃生口是把稿子寫成千分位（`around 1,847 members`），千分位一律照數量念。英式念法加 and：`12050` → twelve thousand and fifty。
非 Kokoro 的聲音以前會把 `1,450` 念成 one,four hundred and fifty、`2,000` 念成 two,zero，`say_numbers` 現在把千分位當一個數（金額留下的 `1,250 pounds` 也一樣）。
**錄音檢查**：`check.words` 先換年份、數量，再把數字接起來（Whisper 寫的 `1, 450` 接成 `1450` 後不再當數量，會照一位一位比，抓得到）。聽到的字多算一種讀法：4～7 位、開頭不是 0 的都當數量、而且先換數量再換年份（Whisper 常把 `1,450` 寫成 `1450`，`around 1450` 不能被當成年份），三種取漏字率低的。年份規則先換掉的數（稿子 `around 1500 people` 念 fifteen hundred people），Whisper 常寫 `around 1,500 people`：只有 1,000～2,099、前面緊接年份提示字的千分位，聽到的字再多一種「去掉逗號照原規則換」的讀法；`It's 5218` 聽到 `5,218`（號碼念成數量）不去逗號，照樣抓得到。英美拼法（#331）不算漏字：稿子是英式（licence、colour、centre、organise、travelled、programme…），Whisper 常寫美式，比對前兩邊都換成同一個寫法（`check.us_spelling`：幾條限制過的規則加一張字表，four／for、here／her、filled／filed 這種不是拼法變體的不會被當成同一個字）。另外稿子念到的 thousand／million／billion 聽到的字一個都不能少，少了就判「大數字沒念對」：一句 25 個字只漏一個 thousand，漏字率過不了門檻。Whisper 把念錯的數量寫回 `1,450` 時仍抓不到，要靠人聽。
**帶量級的金額、小數（#414）**：`£2.5 million` → 2.5 million pounds、（thousand、million、billion、trillion；所有聲音）。金額形容後面的名詞時念 pound：`a £2.5 million project`、`the £10 deposit`、`£2.5-million bridge`；`the £12 applies` 這種後面是動詞、介系詞的照舊念 pounds。非 Kokoro 的聲音，小數逐位念：`3.7 metres` → three point seven metres、`2.05 per cent` → two point zero five per cent、`4.5%` → four point five per cent。要有證據才算小數：後面有單位、per cent、times、out of、量級；0 開頭、有千分位、小數 3 位以上；前面有 about、over… 而且不像時間；`from 1.4 to 3.7 metres`、`1.5 to 2 metres` 的前一個數跟著算（後一個是整數時只認 1～3 位）。沒證據的不動（`at 7.30`、`a 4.3 drawn from 2,000`、`Version 2.5.1`）。不處理 `$`、`€`、`2.5m`、`3bn`。改這裡的念法前先比對已錄音的片段：錄音文字會變就會過期，要改成寫稿時擋（V29）。錄音檢查：Whisper 把 3.7 metres 寫成 `3.7m`、`km`、`kg`、`km/h`、`2.5m`（million）時，照稿子有的單位展開再比，不算錯；聽到的字每個小數都當小數，`.5` 當 `0.5`；稿子念到的 point 少一個就判「小數沒念對」，trillion 也和 million 一樣不能少。
已知會誤判成數量的（碰到就寫 `read_as`，最先套，蓋得過去）：提示字後面的號碼（`over 1205`、`up to 1205`）、號碼後面剛好接名詞（`Room 1205 students`）、沒有空格的列舉（`101,102`）。看不出是數量、又想念成數量的（`The figure was 12000.`），把稿子寫成千分位 `12,000`。

### 指紋鏈與過期

`meta.json` 記錄每個階段產物的指紋（雜湊）與它依據的上游指紋。上游改了，下游自動標為過期；用 `status` 看，手動改檔後用 `accept --note "改了什麼"` 重新認可並留下記錄。錄音也在鏈裡：記的是 `full.mp3` 與 `timing.json` 的內容指紋（不看修改時間），逐字稿或題目卷改了、錄音檔被換掉，都會標過期。

抽題時主題、配方、考試設定會複製進題組的 `content.json`，之後改題庫**不會**影響進行中的題組，只影響之後抽的題。沒有快照的舊題組仍跟著題庫走（改了會標過期）；用 `snapshot <資料夾>` 補快照，前提是題庫還和抽題當時一樣。

#### 主題檔改了：找影響範圍、重產

快照讓題組不受主題檔影響，所以主題改了，`status` 照樣顯示「最新」。要知道哪些已產出的題組、完整考卷用的是舊版主題，用 `topic-usage`（#317，只讀，不寫任何檔）：

```bash
uv run python -m src topic-usage volunteer-programme                                   # 這個主題：results_dir() 裡的題組、完整考卷、比對結果、重產指令
uv run python -m src topic-usage volunteer-programme ~/Repo/Marsen/.team-worktrees/*/results   # 也看幾個 worktree 的 results（可以給 checkout 根目錄）
uv run python -m src topic-usage                                                       # 每個主題一行：題組幾套、不一致幾套、沒快照幾套、考卷幾份；最後列出主題檔已經沒有的
uv run python -m src topic-usage volunteer-programme --json                            # 同樣的內容給程式用（狀態是英文代碼）
```

- **比的是跑指令那個 checkout 的 `content/topics/`**（輸出第一行印出路徑）。在功能分支跑，就能在合併前預覽「這次改主題會影響哪些已產出的題組」。
- **位置**：不給就是 `results_dir()`（有設 `QG_RESULTS` 就看那裡）；給了就只看給的（results 資料夾或底下有 `results/` 的 checkout，同一個給兩次只算一次）。不自動掃 worktree。不同位置的同名題組各列各的。
- **找什麼**：`sets/*/skeleton.json` 的主題是這個 id 的題組（不看 `sets-backup-*`）；`exams/*/exam.json`（每段的 `set_dir`，路徑不在了就到同一個位置的 `sets/<資料夾名>` 找）和只有成品的 `out/exams/*/set.json`。每套題組列情境、抽題日期、進度（`meta.json` 的 `status`）、打包狀態（Section 1、4 看 `out/<id>/set.json`，比題組最後一步舊就標「要重新打包」；單選、配對不單獨打包）；每份考卷列每一段的狀態、合成時間，沒有成品標「沒合成完」，有段落比成品新標「要重組」。
- **怎麼判斷有沒有影響**：不是逐欄位比，而是把快照裡的主題換成目前主題檔、其他（骨架、plan、配方、設定）照這套題自己的，重算每一步會看到的輸入，和用快照算的比：骨架還合不合（和 `validate` V13 同一套規則；新加的 `max_value` 看 plan 的答案有沒有超過）、選角的國家／Host／說話者、plan 的 prompt、題目卷、稿子的 prompt、錄音播報句。以後有人在 prompt 多讀一個主題欄位，這裡自動算進去。目前主題讓某一步算不出來（例如拿掉了那一步要的欄位）也算有影響。只比主題，配方、設定改了看不出來。
- **欄位差異**另外逐欄位比一次，只是告訴人改了哪裡，分「相關」（主題層、這套抽到的情境、欄位、表格列、printed 列）和「不影響這套」（別的情境、沒抽到的欄位和列）。陣列照 `id`／`field_id`／`label` 對齊。

每套題組的狀態：

| 狀態（JSON） | 意思 |
| --- | --- |
| 一致（`same`） | 快照和主題檔一樣 |
| 有差異，這套沒影響（`unaffected`） | 只差在別的情境、沒抽到的欄位，或相關欄位改了但每一步看到的都一樣（例如 `country` 補上的值和這套 Host 的口音一樣） |
| 不一致（`inconsistent`） | 某一步看到的內容變了，寫最早從哪一步重產 |
| 情境已刪（`variant_deleted`） | 主題還在，這套抽到的情境沒了：要重抽一套新的 |
| 來源已刪（`topic_deleted`） | 主題檔沒有這個 id；不印指令，換主題重組是 #316 之後的事 |
| 沒有快照（`no_snapshot`） | 舊題組跟著題庫走，只比指紋；不一樣時 `status` 本來就會標過期 |

**重產指令**照「最早影響到哪一步」印，指令在跑 `topic-usage` 的那個 checkout 執行（快照才會同步成剛剛比對的那份主題檔）；位置不是 `results_dir()` 的，每行前面加 `QG_RESULTS=<那個位置>`，打包、合成的成品才會寫回同一個 results。**`topic-usage` 只印，不會自己跑**，要不要重產由人決定：

| 最早 | 指令 | 花不花 AI 額度 |
| --- | --- | --- |
| 錄音播報 | `snapshot <set> --refresh-topic` → `accept <set> skeleton --note …` → `run <set> --from speak --force` | 不花 |
| 稿子／題目卷／plan | 同上前兩行 → `run <set> --from script｜paper｜plan --force --text claude` | 稿子以下／盲答、審稿／整套 |
| 選角（國家、Host） | `snapshot --refresh-topic` → `cast <set> --recast` → `accept skeleton` → `run --from plan --force --text claude` | 整套（`--recast` 連聲音一起換） |
| 骨架不合、情境已刪 | 重抽一套新的：`run --new --section <n> --topic <id> --variant <情境> --seed <原本的種子> --text claude`（情境刪了就從目前的情境挑一個） | 整套，新編號 |

- 為什麼要 `--force`：`accept skeleton` 只換 `meta.json` 的輸入指紋，骨架檔案沒變，下游不會自己過期。
- 骨架不合不在原資料夾重抽：`run --from draw --force` 不會重抽；在原資料夾重抽會留著舊的 AI 回覆，下次 `run` 可能套錯。用到它的完整考卷重組時帶 `--id <原本的考卷編號>`（印出來的 `exam` 指令會帶）。
- 完整考卷：任一段要重產，最後印一行 `exam <各段，照段序>`。原地重做的段落編號不變，考卷編號也不變，覆蓋原本的成品；原本的編號不是算出來的（例如當時用 `--id` 給的）就帶 `--id <原編號>`；標題當初是另外給的會提醒自己補 `--title`。網站上同編號覆蓋（#364）：先在網站下架，滿 1 小時（「已下架」）再上傳就會覆蓋，覆蓋後要老師重審；上架中、下架未滿 1 小時、已刪除的編號會被擋下（見 `docs/set-overwrite.md`）。

主題檔每個欄位目前是誰在讀（給改主題的人看；判斷不靠這張表）：

| 欄位 | 誰讀 | 改了最早影響 |
| --- | --- | --- |
| `id` | 全部 | 改 id 等於刪舊的、加新的：用舊 id 的題組標「來源已刪」 |
| `section`、`speakers` 的增減、`host`、`country`（主題或情境） | 抽題、選角（`section` 也決定 prompt 用哪個指示檔） | 骨架或選角 |
| `title`、`speakers[].role` | plan、script 的 prompt | plan |
| `about` | plan、script 的 prompt（Section 2、3）；沒有 `announce` 時的播報 | plan 或錄音 |
| `paper_title`、`form.title`、`form.instruction` | plan（`paper_title` 是 Section 2、3）、題目卷、script | plan |
| `form.section_styles` | 題目卷（照段標題，這套的列在那一段才相關） | 題目卷 |
| `variants[抽到的].setting` | plan、script | plan |
| `variants[抽到的].announce`、主題的 `announce` | 錄音播報、完整考卷的 scenario（Section 2～4；情境有自己的就輪不到主題的） | 錄音 |
| `form.rows[抽到的或 printed]` | plan（標籤）、題目卷、script（句型、`says`）；筆記表由 AI 寫的 Section 4 只在抽題時讀 | plan |
| `fields_pool[抽到的]` | 抽題、驗證 V13（`group`、`values` 只有抽題用，改了不影響已抽好的題組） | 骨架 |
| 別的情境、沒抽到的欄位和列 | 只有之後新抽的題會用 | 不影響這套 |

`tests/test_topic_usage.py` 把主題檔每個欄位都改一次，判成「不影響」的一定要在預期清單裡；新增主題欄位或某一步不再讀某個欄位時，那張清單要跟著看一次。

## 打包格式

```
results/out/<set_id>/set.json    schema_version, schema_minor, set_id, ielts_section, title, topic, question_count,
                         paper, answers, timing, transcript, audio{file,bytes,sha256,seconds}, provenance
results/out/<set_id>/audio.mp3
```

格式的正式規格是 `schema/set.schema.json`（JSON Schema，`tests/test_schema.py` 用真實打包結果驗證）。

版本＝大版號 `schema_version` ＋ 小版號 `schema_minor`，合起來寫成 2.2。改格式一定要升版：

- **相容的改動**（加欄位）：升 `schema_minor`。讀的一方不認得的欄位會略過，新欄位一律當作可有可無
- **不相容的改動**（改名、刪除、改變意思）：升 `schema_version`，而且**下游（網站）要先能收新的大版號，才開始產出**；要停收舊的大版號前，舊題組要先重新打包
- **出題流程大改**（格式沒變，但出題、審稿、錄音的做法改了不少）：也升 `schema_minor`，讓網站上看得出新舊考卷是哪一版流程做的（Marsen 2026-12-01；完整考卷 3.0→3.1）

成品的 `provenance.ai_review` 記錄 AI 審稿的模型、時間與結論 `verdict`。

除了 AI 審稿擋下的題組，有疑慮（`ai_review.verdict` 是 `needs_human`）的題組照樣打包；示警與 AI 審稿結果在 `provenance.warnings`、`provenance.ai_review`，AI 的裁決（`ai_ruling`）附在每條示警上。下游讀取用 `src/steps/bundle.py` 的 `read_bundle()`，會檢查兩個檔案都在、錄音的雜湊與大小對得上。

### set.json 怎麼讀

| 欄位 | 內容 |
| --- | --- |
| `set_id`、`title`、`topic`、`question_count` | 題組編號、標題、主題、題數 |
| `ielts_section` | 這套題是雅思聽力的第幾個 section（1–4，2.2 起）。沒有這個欄位的舊檔當成 1 |
| `paper` | 給考生看的題目卷。`rows` 一列一列；`parts` 是那一列的文字，`{"blank": "q01"}` 是要填的空格（編號對應 `answers`）；`section` 是分區標題（`section_styles` 說明分區樣式）；`says` 是錄音裡會提到的講法，不是給考生看的 |
| `answers` | 標準答案。`answers.answers[]` 一題一筆：`question_id`（q01…）、`answer`（標準答案）、`accepted`（也算對的寫法）、`type`（number／word…）、`answer_policy`（怎麼比對：`digits_only` 只看數字、`exact_word` 要同一個字、`number_word` 數字或英文數字都可）、`trap`（這題的陷阱：自我更正、相近數字、干擾項、換句話說、拼字、無）、`wrong_value`（陷阱裡會被說出口的錯誤值）、`note`（出題備註，不給考生看；新題組只有陷阱題才有，說明陷阱實際落在對話哪幾句，由 script 步驟寫在 `script.json` 的 `evidence` 裡，打包時放回這裡）。`scenario` 是情境與口音 |
| `timing` | 時間軸（秒）。`events[]` 依序是錄音的每一段：`announce` 旁白、`turn` 一句對話、`pause` 作答停頓（`questions` 是這段停頓涵蓋的題號範圍，`seconds` 是停頓長度）。**不含逐字稿**，只有開始與結束時間 |
| `transcript` | 逐字稿與每題答案的出處（2.1 起），**只給老師審稿用，不能給考生**。`turns[]` 一句一筆：`id`（t1…，跟 `timing` 裡 `turn` 事件一一對應）、`speaker`、`text`；`evidence[]` 一題一筆：`question_id`、`turn`（答案在哪一句）、`quote`（那句裡的原文） |
| `audio` | 錄音檔資訊：`file`、`bytes`、`sha256`、`seconds`。讀取時用雜湊核對檔案有沒有被換掉 |
| `provenance` | 來源紀錄，不影響作答，用來判斷「能不能採用」（見下） |

`provenance` 怎麼看：

- `ai_review.verdict`：`pass` 表示驗證、盲答、AI 審稿都沒有疑慮；`needs_human` 表示有疑慮，要不要採用由下游決定。`null` 表示沒有審稿。
- `warnings[]`：程式示警（AI 裁決為誤報的不帶，#278），每條有 `id`（w01…）、`source`（`validate` 驗證或 `blind` 盲答）、`rule`（規則編號）、`question_id`、`message`，以及 AI 的裁決 `ai_ruling`：`ok` 是誤報、`problem` 是真問題。
- `plan`、`script`、`blind`、`validate`、`ai_review` 各記錄是誰做的（`model`、`mode`：手動或自動）與時間；`validate` 另有 `ok`、`block`、`warn` 計數。
- `ai_review.findings[]`：AI 審稿發現的其他問題（例如答案卡缺少可接受寫法；篩選過的只帶留下的，#278），每條有 `question_id`（整套的問題是 `null`）、`category`（ambiguity 模糊、evidence 證據、trap 陷阱、naturalness 自然度、consistency 一致性、difficulty 難度、other）、`severity`（info／warn／block）、`message`、`suggestion`。
- 版本目前是 **2.2**（`schema_version` 2、`schema_minor` 2）：2.0 起才有 `findings`，2.1 起才有 `transcript`，2.2 起才有 `ielts_section`。舊的打包檔重新跑一次 `bundle` 就會升級，不用重新出題。

## 錄音

預設用混用模型（`speech/mixed/`）：每個角色照 `content/voices.json` 的 `engine` 交給 Kokoro、Breeze TTS 2 或 Higgs Audio v3 念，每段念完用 Whisper 聽一次，沒念對就換種子重念。只能在 Apple Silicon 的 Mac 上跑，環境準備見 `speech/mixed/README.md`。

### 在新的 git worktree 錄音

模型檔和混用模型的環境都不進版控，新開的 worktree 裡沒有。不用重新下載，指回主要工作目錄的就好（`<主目錄>` 是 Marsen.Learn.English 主要工作目錄的 `generator/`）：

```bash
mkdir -p speech/kokoro/models
ln -s <主目錄>/speech/kokoro/models/kokoro-v1.0.onnx speech/kokoro/models/
ln -s <主目錄>/speech/kokoro/models/voices-v1.0.bin  speech/kokoro/models/
export QG_MIXED_PYTHON=<主目錄>/speech/mixed/.venv/bin/python   # 混用模型的 Python；每個終端機都要設，或寫進 shell 設定
uv sync && uv run python -m src doctor                           # 確認 Kokoro、混用模型都找得到
```

Breeze、Higgs 的模型在 Hugging Face 的快取（家目錄），各 worktree 共用，不用另外處理。錄好的片段在題組資料夾（#330），用 `QG_RESULTS` 指到同一個 results 就拿得到；旁白共用池 `speech/mixed/announce_cache/` 是每個工作目錄各一份，沒有的話 Kokoro 幾秒就念完。加 `--speech kokoro` 改用只有 Kokoro 的舊做法，需要：

- `speech/kokoro/models/` 放 `kokoro-v1.0.onnx` 與 `voices-v1.0.bin`（不進版控）。
- 需要 `ffmpeg`；`faster-whisper` 只有加 `--asr` 時才需要。
- 呼叫 Kokoro 的 Python 預設是目前這個環境的 Python，可用環境變數 `QG_PYTHON` 指定。

### 逐句換（只重錄一句）

新錄的題組一句一片（#291，設計在 `docs/291-…/designs/design.md`）：對話或演講的每一句、拼字（拼字前、拼字、拼字後各一片）、旁白都是一片，編號是輪的 id 加序號（`t4-1`、`t10-2`；旁白 `intro-1`、`now1-1`），作答停頓不屬於任何一片。錄音時寫出片段紀錄 `audio/takes.json`。

```bash
uv run python -m src slices results/sets/s1-car-0004                 # 全部片段：編號、誰念、起訖秒數、選第幾版、檢查沒過的標 ⚠
uv run python -m src retake results/sets/s1-car-0004 t3-1            # 只重錄這一句：換一組種子、多一版並選它，自動重新組合
uv run python -m src slices results/sets/s1-car-0004 t3-1 --play 1   # 列出這一片的每一版（路徑、種子、檢查結果），播第 1 版來比
uv run python -m src pick results/sets/s1-car-0004 t3-1 1            # 改回第 1 版（第 2 版不刪），自動重新組合
```

- 重錄照一般錄音的檢查（Whisper，Breeze／Higgs 最多 3 次）；都沒過用分數最好的那次、標「檢查沒過」。第 n 版用新的一組種子，念法才會不一樣。
- **不能重錄**：旁白（Kokoro 播報，第一版不支援）、Kokoro 的對話聲音（每次念的都一樣；#373 起對話不再選 Kokoro，舊題組用 `revoice --no-kokoro` 換掉）、沒有 `takes.json` 的舊題組（要改就整套重出）。
- 其他片要在題組資料夾有錄音（`audio/takes/<片段編號>/<n>.npy`；旁白在 `speech/mixed/announce_cache/`）才組得起來；缺了會停下列出是哪幾片，不自動重念，確定要念加 `--allow-resynth`。
- 組完會重新登記錄音的指紋：聽錄音作答（`listen`）要重跑、打包要重跑；在完整考卷裡的再用 `exam` 重組，會用題組選定的版本。
- 逐字稿改過或 `revoice` 換過聲音：那一片選定的重錄版本不再使用（印警告），照一般錄音重念；舊版本留著。重跑 `run --from speak --force` 會保留沒變的片選定的版本。
- 一句超過 230 字照樣整句念，錄音時印警告。
- 也可以在網站 Sets 頁按「修改」（只在本機）用按鈕做：逐片試聽、並排比較版本、重錄、選版、打包、重跑聽錄音作答。設定見根目錄 `CLAUDE.md`〈工作室〉。

### 錄音放哪（#330）

```
results/sets/<題組>/audio/takes/<片段編號>/<n>.npy   對話、演講、拼字的第 n 版（#330 之前手動重錄的是 <n>.wav）
speech/mixed/announce_cache/<key>.npy               旁白共用：播報員念的固定句子
speech/mixed/slice_cache/                           #330 之前的共用池：只讀，搬完刪掉
```

`s1-gym-0003/audio/takes/t12-2/1.npy` 就是 s1-gym-0003 第 12 輪第 2 句的第 1 版。對話不跨題組共用，兩套題組念同一句也各存一份；只有旁白共用。設計見 `docs/330-…/designs/design-slice-per-set.md`。

#330 之前錄的片段都在共用池 `speech/mixed/slice_cache/`（用雜湊當檔名）。程式照樣讀得到（只讀），重組一次也會把選定的版本複製進題組資料夾；要一次搬完、清掉：

```bash
uv run python -m src move-slices --dry-run --clean   # 只列出：要搬幾片、多大、沒人用的有多少、--clean 會刪多少；不改任何檔
uv run python -m src move-slices                     # 複製進題組資料夾、旁白進 announce_cache，改 takes.json，再驗證；舊池子不動
uv run python -m src move-slices --clean             # 驗證全過（沒有 ✗）才刪掉 speech/mixed/slice_cache
```

- **只複製不刪**，複製完比 sha256；`takes.json` 保留原本的修改時間。再跑一次只補沒搬的。
- **驗證**：每套題組、每份完整考卷照舊找法（只看舊池子）和新找法（只看題組資料夾＋`announce_cache`）各排一次整段錄音，PCM 雜湊要一樣；新的再轉 mp3 和現在的 `full.mp3` 比雜湊。`✓` 一模一樣；`△` 兩種找法一樣但成品本來就比片段舊（題組重錄後考卷沒重組），重組一次就好；`✗` 搬壞了，`--clean` 不刪。
- 沒有片段紀錄的舊題組（一句一片之前錄的）不搬，`--clean` 會刪掉它們的片段、列出名字；要用就整套重錄。
- `speech/kokoro/slice_cache/` 只有 `--speech kokoro`（舊做法）用，現在的流程用不到，這個指令不碰；要刪自己 `rm -rf speech/kokoro/slice_cache`（見設計文件的結論）。

### 錄音檢查的規則改了：重新判

錄音檢查的規則在 `speech/common/check.py`：語速範圍 `PACE`（字／分；#291 把上限從 215 放寬到 260，#348 把上限再放寬到 285、2026-12-14 再放寬到 310，下限從 100 放寬到 85）、英美拼法（#331，licence／license 不算漏字）、引號（#340，稿子 'more light' 和聽到的 more light 對得上；driver's、students' 這種縮寫、所有格照舊）、OK／Okay／O.K.（#356，當成同一個字），以及 #348 這幾種 Whisper 的另一種寫法（只換寫法，字一個都不能少）：all right／alright；ten per cent／10%／ten percent（各種數字）；over-sixties／over 60s（各種年代：50s、70s、20s、90s；1960s 照舊走年份規則）；一串數字被寫成號碼（稿子 eighteen, one eight，Whisper 寫 1818：聽到的字有 4 位以上數字時，兩邊的數字接起來再比一次，數字要一位不差）；email 的 @／at 和點（carol.whitby@example.com 和 carol.whitby at example.com、carol dot whitby at example dot com 對得上，沒念 at、dot 照算漏字）；#348 同音字比發音（用 CMU Pronouncing Dictionary，套件 `cmudict`：拼法對不上的字，音標含重音完全一樣就算對上，right／write、mind／mined；writer／right、time／times、court／caught、Holt／Ho 音標不同照舊算漏字，字典查不到的字只比拼法）；#348 語氣詞兩邊都不算字（ah、oh、ha、huh、ugh、uh、um、hmm、hm、er、eh、mm、ooh 和拉長的 ahh、umm…，稿子和聽到的都先拿掉；整句只有語氣詞就沒字可比、判通過；oh 前後是數字時是號碼的 0，不拿掉）；#348 人名比子音骨架（有一邊字典查不到、兩邊都 5 個字母以上時，wh→w、ph→f、ck→k，去掉第一個字母之後的母音和 y 再比：Corbin／Corbyn、whitby／witby 算對上；兩邊都在字典裡的一般字照舊比音標）。數字寫成阿拉伯數字（12／twelve）本來就對得上。改了之後新錄的照新規則判，已經錄好的片段還留著舊規則判的「檢查沒過」（網站工作室的 ⚠、`slices` 的 ⚠檢查沒過）。用 `recheck` 照現在的規則重判一次，**錄音不動、不重錄、不呼叫任何 AI**（舊名 `recheck-pace` 照樣能用，做的事一樣）：

```bash
uv run python -m src recheck --dry-run                     # results/sets 底下全部：先看會改哪些（不改任何檔）
uv run python -m src recheck                               # 照上面列的改
uv run python -m src recheck s1-car-0004 s2-bus-0001       # 只處理這幾套（編號或資料夾）
uv run python -m src recheck 10987537 --dry-run            # 一份完整考卷用到的各段題組
```

- **只改這種版本**：檢查沒過，原因**只有語速、漏字**（這兩項只靠存下來的資料就能重算），而且照現在的規則重算後過了門檻、**一個漏字都沒有**。重算用片段紀錄 `audio/takes.json` 存的聽到的字、秒數和那一片的稿子，呼叫錄音時同一個判定函式（`check.score`）。
- **不動**：重算後還有漏字的，就算只是「漏字 10%」這種、漏字單獨不到門檻的也不動（列成「還有漏字」，要不要重錄由人決定）；重算還是沒過的（語速太快太慢、真的漏字）；大數字沒念對、字母不對；文字或聲音改過之前錄的舊版本；通過的版本；沒有 `takes.json` 的舊題組（略過並列出）。
- **改了哪些檔**：題組的 `audio/takes.json`（那一版的 `score`、`why`、`ok`，另記 `rechecked`：什麼時候改的、原本的分數和說明）、題組的 `audio/speech_check.json`、完整考卷的 `audio/speech_check.json`（同一段錄音的紀錄）、共用池的檢查紀錄 `speech/mixed/announce_cache/<key>.json`、`slice_cache/<key>.json`（#330 搬移前的舊池子；之後重組、組完整考卷才不會把舊標記帶回來）。這些檔的修改時間保持原樣：錄音沒變，完整考卷不會因此被當成「題組比成品新、要重組」；指紋鏈、打包、聽錄音作答都不受影響，不用重跑。
- 印出每套改了哪幾片、還沒過的是什麼原因，以及「選定版本沒過的片段 N → M」（網站上 ⚠ 從幾個變幾個）。再跑一次不會再改。

### 答案的值（Section 1）

電話、日期、星期、數字、金額和文字答案由程式在抽籤時抽好，寫進 `skeleton.json` 的 `slots[].value`（`self_correction`、`distractor` 另有 `wrong_value`），AI 照用（#406、#409，`core/values.py`）。姓名、地名仍由 AI 想，文字欄位只有一個例外（`tests/test_values.py` 的 `WRITTEN_BY_AI`，附理由）。

- **值域**寫在主題檔 `fields_pool[].values`，沒寫的欄位不抽。寫法：

  | 寫法 | 抽出什麼 |
  | --- | --- |
  | `{"range": [2, 10], "step": 1}` | 數字，13–19、30–90 照樣抽得到 |
  | `{"digits": [5, 8]}` | 5–8 碼的編號，不以 0 開頭 |
  | `{"days": [13, 28], "months": [9, 10], "same_month_as": "lost_date"}` | 日期，寫成 `23 May`；`same_month_as` 可省略 |
  | `{"weekdays": ["Monday", …]}` | 星期 |
  | `{"words": ["train", "ferry", …]}` | 文字答案，從候選裡抽 |
  | `{"phone": true}` | 虛構號段的電話，前綴在 `exam-profile.json` |

- **依情境換值域**：值域可以另帶 `"variants": {"student": {"range": [190, 230]}}`，抽到那個情境時整組換用裡面那份，不和預設合併。
- **依同套抽到的欄位換值域**：值域（或某個情境的值域）可以另帶 `"with": {"flatmates": {"range": [1800, 2400], "step": 10}}`，同一套也抽到那個欄位時整組換用裡面那份；符合好幾個就用寫在最前面的，順序有意義。例如租屋學生的預算，提到合租才是整間的金額。
- **數字值域怎麼定**（要人看）：數字欄位也要看同套其他數字和情境，合起來要說得通（例如合租人數和臥室數）。會相乘、相除的也要算一次：天數改長，日租就要跟著降，不然總價會離譜。每個數字也要單獨看一次：同套不一定會抽到能說明它的另一題。有關聯就加進 `tests/test_values.py` 的 `NUMBERS_THAT_MUST_FIT`（主題、情境、欄位、算式、下限、上限）。
- **文字候選怎麼挑**（`words`）：
  - 測試會擋：至少 6 個（真實選項就少、或多放就會和同套別的欄位矛盾的欄位至少 3 個，列在 `FEW_CHOICES`）；不超過字數上限；英式拼法；同一份沒有同一個字；整張表印的字不能用；題句是 `a {}` 就不能母音開頭；兩個字的候選，最後一個字不能是表上或別欄候選的字（V17 會一直擋）。
  - 要人看：
    - 不放同義詞、上下位詞、同音字、難拼的字；單複數要合句子
    - 避開會自然接名詞的形容詞：`Breakfast option: continental`，客人會說 continental breakfast，照寫就被算錯，改放 porridge 這類名詞。欄位本來就問形容詞的（顏色、房型）照放
    - 和那一列印的事實、情境、同套其他欄位都不矛盾；情境不同就用 `variants`
    - 任兩個都要能「一個說了被否定、另一個是答案」（`distractor` 的錯誤值從同一份抽），而且沒有一個明顯比其他合理
- **數字相近**（`similar_numbers`，13／30 這種）：Section 1 不再出（#407），配方都是 0。陷阱名稱、驗證規則、主題檔的 `allowed_traps`、`similar_range` 留給舊題組，新主題不用寫。
- **避開重複**：在候選值裡挑用過次數最少的，同次數才用亂數。次數從 `--out` 的上一層資料夾數（跳過自己）：電話看全部 Section 1，星期看全部 Section 1 但只算程式抽的，其他看同主題的同一個欄位。舊題組裡 AI 自己想的文字答案，每個不同的答案只算 1 次，不然以前最常見的答案會變成一定不會出現。所以同一個 seed 配上不同的既有題組，值會不同；沒給 `--out` 就只看 seed。
- **AI 沒照用**：plan 自動重寫，仍不對就報錯；事後手改 `plan.json` 由 V13 擋下。要換值就重抽一套。
- **舊題組**骨架沒有 `value`，照原本的方式走，不受影響。

### 選角

抽籤時依種子替店員 A、客人 B 選聲音，存在 `skeleton.json` 的 `cast`，同一個種子選到的角色不變。聲音名單和規則在 `content/voices.json`，每個聲音有 `engine`、`accent`、`gender`、`age`、`can_spell`、`spell_checked`，新模型另有 `ref`（參考錄音）。年齡和性別是人工試聽分類的；`spell_checked: false` 是拼字還沒經人聽過、暫時當可以拼字。`doctor` 會列出每一類（口音 × 性別 × 年齡）有幾個聲音（不算播報員和 Kokoro）。

- **對話、演講不用 Kokoro**（#373）：Kokoro 不能單句重錄、錄音檢查沒過的比例最高（#325），店員、客人、一人獨白只從 Breeze、higgs 選（`core/cast.py` 的 `NO_DIALOGUE_ENGINES`）；`cast --recast`、`revoice` 也一樣。Kokoro 只留給旁白（播報員 `bm_george`）。Kokoro 的聲音還留在名單裡，舊題組照樣錄得出來。

- 男男、男女、女男、女女平均抽。店員（Host）的口音跟著題目的國家（英國場景就只從英國口音選），客人哪一國口音都可以，見〈國家、Host、用詞、拼法〉。
- 同一套裡一個聲音只配一個角色，播報固定用 `bm_george`，店員和客人不會選到它。
- 同性別時，年齡或口音至少一項不同。
- 有姓名、地名題時，由客人拼字，客人只從 `can_spell` 的聲音選。店員拼字會被 V18 擋下。
- 客人的年齡依情境限制（`customer_ages`，用主題的變體 id 對應），例如學生只選少或中年。

plan 和 script 的 prompt 會列出每個人的性別、年齡和口音，對話才會符合角色。沒有 `cast` 的舊題組維持原本的聲音。

要換錄音的聲音但不動題目，用 `revoice`：照原本角色的類別和拼字角色，從目前的聲音名單重抽，寫進 `voice.json`，錄音優先讀它。換過聲音，錄音會標為過期。

#### 對話換掉 Kokoro（#373）

#373 之前出的題組有的角色是 Kokoro。只換那個角色、只重錄它的句子：

```bash
uv run python -m src revoice 10987537 85085672 --no-kokoro --dry-run   # 先看：每套哪個角色換成哪個聲音、重錄幾片、在哪份考卷（不改任何檔）
uv run python -m src revoice 10987537 85085672 --no-kokoro             # 換聲音並重錄
```

- **給什麼**：題組（編號或資料夾）、完整考卷編號（它用到的各段題組），或一個資料夾（底下全部題組），可以混著給；沒有 Kokoro 的題組列「略過」。
- **換成誰**（`core/cast.py` 的 `swap_out`）：同口音、同性別、同年齡的 Breeze／higgs；原本拼字的角色只選能拼字的（優先拼字經人聽過的）。不能和同一套其他角色同一個聲音或同一段參考錄音（`breeze-gb-m-middle-1` 和 `higgs-gb-m-middle-1` 是同一段參考錄音仿的，聽起來很像）；有得選時，再避開同一份完整考卷其他段用到的聲音。依題組的種子抽，同樣的輸入結果固定。所以要換的幾套最好同一行一起給（或給考卷編號），dry-run 和真的跑才會一樣。
- **改什麼**：寫 `voice.json`（不是 Kokoro 的角色原封不動抄過去，`skeleton.json` 不動），再照片段紀錄重新組合（和 `retake` 同一套：沒換聲音的片段用原本選定的版本、不重念；換了聲音的片段多一版並選它）。Kokoro 念的舊版本留在 `audio/takes.json` 和 `audio/takes/`，並補記 `voice`（當時是誰念的）。旁白不換。
- **還沒錄音的新題組**（#373 之前的程式選角、稿子已經寫好，還沒跑到錄音）：沒有 `audio/full.mp3`、進度也沒登記過錄音，就只寫 `voice.json`、不錄音，列「還沒錄音：只換聲音，之後照常 run 錄音」。之後照常 `run results/sets/<題組> --text claude`（或 `--from speak`），錄音會讀 `voice.json`。`voice.json` 只算進錄音的指紋，前面的步驟不會被判過期，不用 accept 也不用 `--force`。`cast --recast` 會整組重抽、可能換掉性別年齡，跟寫好的稿子對不上，不要用它來換 Kokoro。已經有整段錄音、但沒有片段紀錄（`audio/takes.json`）的舊題組不能只重錄一個角色，照舊略過。
- **還沒組成完整考卷、但預定放同一份的幾套**：加 `--as-exam`，例如 `revoice s1-restaurant-0003 s2-theatre-0001 s3-children-0001 s4-space-0001 --no-kokoro --as-exam`。這幾套會當成同一份考卷，換上的聲音彼此避開，也避開沒換的角色。沒加的話，只有 `results/exams/*/exam.json` 裡已經組好的考卷才會避開。同一類能選的聲音不夠時還是可能撞到，dry-run 會看得出來。
- 先替每一套寫好 `voice.json` 再一套一套錄。錄到一半停了，再跑同一行：聲音已經換好的接著錄（列「聲音已經換好，接著重錄 N 片」），不會再重選。

### 換一個角色的聲音（#327）

人挑聲音、只換一個角色（工作室 Sets 頁「修改」上面的「角色聲音」就是呼叫這兩個指令）：

```bash
uv run python -m src revoice s1-airport-0001 --role B                              # 列出 B 能換的聲音、換上要錄幾片（不改檔）
uv run python -m src audition s1-airport-0001 B breeze-us-m-old-1                  # 先試聽（約 20 秒）
uv run python -m src revoice s1-airport-0001 --role B --to breeze-us-m-old-1       # 換上：只重錄 B 的片段
```

- **能換成誰**（`core/cast.py` 的 `role_candidates`）：和這個角色現在的聲音同口音、同性別、同年齡的 Breeze／higgs；這個角色拼字的話只列能拼字的；不能和另一個角色同一個聲音或同一段參考錄音。
- **改什麼**：`voice.json` 格式不變，只換這個角色（另一個角色原封不動抄過去，`skeleton.json` 不動），接著照片段紀錄重新組合（同 `--no-kokoro`）。每一版記 `voice`（哪個聲音念的），舊版本留在 `audio/takes.json`。
- **換回來不重念**：一片的聲音變回以前用過的，直接選回離開那個聲音時選定的那一版（記在片段的 `picked`），不多一版。逐字稿改了又改回來也一樣。
- **試聽**：這個角色第一句 8～30 個字的對話（沒有就最長的一句），拼字的角色再接它的第一段拼字。存在 `audio/auditions/<聲音>.npy`，不進片段紀錄、不進打包。
- 換完聽錄音作答、打包變過期；在完整考卷裡的要重組（指令印在最後；工作室顯示「有句子換過，要重新打包」）。
- 錄完重新登記錄音的指紋；聽錄音作答、打包要重跑。最後印出接著要跑的 `recheck`、`listen` 和每份要重組的完整考卷 `exam … --id <原編號>`（dry-run 也會印要重組的考卷）。
- 要在混用模型的環境跑（見〈錄音〉），一片約 10 秒（Breeze／higgs 每片用 Whisper 檢查，沒過最多念 3 次）。

## 新增或替換

- **新主題**：照下面〈新增主題的步驟〉。刪主題照下面〈刪除主題〉。改主題的連動（進行中的題組）見 #317 的 `topic-usage`。
- **新的文字提供者**：在 `src/providers/text/` 新增一個檔案，介面是 `generate(kind, prompt, dir)` → `{"status": "done", "data": …}` 或 `{"status": "pending", "instructions": …}`，登記在該資料夾的 `__init__.py`，用 `--text <名>` 選用。
- **新的語音提供者**：`src/providers/speech/`，輸出 `audio/full.mp3` 與 `audio/timing.json`。時間必須取自實際合成的音檔，不能用文字長度估算。

### 新增主題的步驟

1. **寫主題檔**：複製 `content/topics/` 裡同一個 section 的既有檔案改寫，抽籤會自動納入。
   - 共同：`section`、`country`（目前都是 `GB`）、`host`（見〈國家、Host、用詞、拼法〉）、`about`；主題 id 的**第一個字**在四個 section 之間都不能和既有主題重複（題組名稱 `s<section>-<第一個字>-NNNN` 用它）；至少 2 個情境，情境 id 不用 `voices.json` 的 `customer_ages` 的鍵；拼法英式。
   - Section 1：說話者、表單、欄位池、情境（見既有檔案）；姓名、地名以外的欄位都要寫值域 `values`，文字欄位列候選（見〈答案的值〉，`tests/test_values.py` 會擋）。
   - Section 2、3：情境的 `setting` 寫明聽眾、前半單選講什麼、後半配對五樣東西是什麼（見〈Section 2、3〉）。
   - Section 4：情境是大學課堂、各帶 `announce`，`setting` 寫清楚這堂講什麼（AI 照它寫筆記表，見〈Section 4〉）。`form` 只要 `title` 和 `instruction`，不用寫 `rows`、`fields_pool`。
2. **擴充分配表** `content/allocation.json`：28 套完整考卷每套用哪些主題、情境（S1 只寫主題；S2–S4 寫 `[主題, 情境]`）。S2–S4 的 28 個情境（14 個主題 × 2）在 28 套裡各用了一次。同一個情境可以再用，但**每個情境出現的次數要接近**：同一個 section 裡最多和最少差不超過 1（S2–S4 測試會擋；S1 表裡沒寫情境，看實際考卷）。所有情境都出現 2 次以上，再設計新主題。新主題要放進表裡有兩種做法：
   - 換掉某一套同 section 的主題：被換下的主題另一個情境仍在別套用著，測試照樣過。
   - 往後加第 29 套起：每加一套，S2、S3、S4 各挑用得最少的情境（新主題的情境是 0 次，會先輪到），不必先替主題加新情境。
3. **檢查不撞題材**：新主題和其他 section 題材相近的（例如 S2 博物館導覽和 S4 燈塔的歷史），把這一對加進 `allocation.json` 的 `apart`，再確認放進的那幾套沒有和 `apart` 裡的主題同一套。同主題兩個情境的焦點（配對對象、筆記段落）也要不同。
4. **跑測試**：`uv run pytest -q`（主題檔的規則在 `tests/test_topics_s23.py`、`tests/test_topics_s4.py`、`tests/test_locale.py`，分配表在 `tests/test_allocation.py`）、`uv run ruff check .`；再每個情境抽一次看題目卷：`uv run python -m src draw --topic <id> --variant <情境> --seed 1 --out /tmp/x`。
5. **實際出一套**：`uv run python -m src run --new --topic <id> --variant <情境> --text claude`，看驗證、盲答、AI 審稿。被擋先懷疑主題檔寫得不好（見〈被 AI 審稿擋下時怎麼辦〉）。`--new` 取號只看本機（這個 worktree）的 `results/sets/`，在不同 worktree 各出一套會撞名（例如兩邊都有 `s4-coral-0001`，見 #319）；搬到同一個地方或組卷前先確認名稱。

### 刪除主題

`uv run python -m src topic-remove <主題 id> [--dry-run]`：

- 刪掉 `content/topics/<id>.json`；分配表 `content/allocation.json` 裡用到它的格子改成 `null`（待補），`apart` 裡有它的那幾對刪掉。
- 印出刪了哪個檔、哪幾套的哪一段變成待補、刪了哪些 apart。`--dry-run` 只印不改；id 不存在就報錯、不改任何東西。
- 已產出的題組、完整考卷**不受影響**（不跟著刪）；要下架由管理員在網站手動刪。
- `tests/test_allocation.py` 允許 `null` 格子（其他檢查照舊）。待補的格子要補上新主題（照〈新增主題的步驟〉第 2 步）才能量產那一套。目前沒有程式讀分配表：分配表只是草案，量產時挑用得最少的情境，用 `--topic`／`--variant` 指定。之後若有程式讀它，碰到 `null` 必須報錯，不能靜默跳過。

## 環境變數

| 變數 | 用途 |
| --- | --- |
| `QG_PYTHON` | 指定呼叫 Kokoro 用的 Python |
| `QG_MIXED_PYTHON` | 指定呼叫混用模型用的 Python（預設 `speech/mixed/.venv/bin/python`） |
| `QG_RESULTS` | 把 `results/`（題組與輸出）放到別的位置，例如雲端硬碟或私有 repo |
| `QG_CLAUDE_BIN` | 指定 `claude` 指令的位置（測試或自訂安裝） |
