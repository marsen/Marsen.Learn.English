# Design: 反查主題被哪些題組與完整考卷用到，主題改過後標出不一致（#317）

**來源**：#317 驗收條件（判級 `build`：不寫 spec，要寫 design）。母 issue #316（主題增刪改與已產出考卷的連動），這張是它拆分的第 1 點。

| 編號 | 驗收條件 |
|---|---|
| AC-1 | 一個指令（例如 `qgen topic-usage <主題 id>`）列出用到該主題的題組（`results/sets/`）與完整考卷（`results/exams/`、`results/out/exams/`），含情境、產出日期、是否已打包 |
| AC-2 | 主題檔改過後，指令標出哪些題組的 `content.json` 快照和目前主題檔不一致（哪些欄位不同），並印出重產的指令 |
| AC-3 | 主題檔被刪除時，指令照樣列出還在用它的題組和考卷，並標成「來源已刪」 |
| AC-4 | 不改出題結果、不讓現有題組過期；原有測試全部通過；README 說明 |

不在這張：網站下架、自動換主題重組（#316 之後再剝）；分配表變成檔案（#316 第 4 點，這裡只給建議，見第 8 節）。

## 現況與問題

1. **快照讓題組不受主題檔影響，但也因此看不出主題改了**。抽題時 `draw` 把主題、配方、設定複製進題組的 `content.json`（`src/steps/draw.py` 第 212 行）；之後每一步都經 `content_for`（`src/content.py`）讀快照。指紋鏈（`src/core/meta.py` `check_chain`）比的 `meta.inputs.topic` 也是拿快照算的，所以主題檔改了，`status` 一律顯示「最新」。沒有任何地方會告訴你「這套題用的是舊版主題」。
2. **逐欄位比對會一片紅，沒有用**。用目前 main 的主題檔對 Marsen 的 `Question.Generator/results/sets/`（31 套，28 套有快照）逐欄位比，28 套**每一套**都有差異：主要是 #284 補上的 `country`、`host`，和 #260 改的 `fields_pool[phone].allowed_traps`。但這些差異多半不影響那套題：
   - `s2-volunteer-0002`（`open-day`）的快照和目前主題檔差在兩個情境的 `setting`（#301 改寫）。它自己的 `open-day` 改了，有影響；`s2-volunteer-0001`（`welcome-evening`）也列出 `open-day` 改了，但那不是它抽到的情境。
   - `s1-gym-0001` 差在 `country`、`host` 補上、`phone` 的陷阱清單少了 `similar_numbers`。但這套抽到的 Host 本來就是英國口音，`phone` 也沒抽到 `similar_numbers`，每一步看到的東西都一樣。
   - 真正有影響的，要看「這套實際用到的部分」：抽到的情境、抽到的欄位、選角時的國家。
3. **照「這套實際用到的部分」重算，結果就清楚了**（2026-11-27 用一支只讀的雛型跑 main 的主題檔，見第 1 節的做法）：

   | results 位置 | 題組 | 結果 |
   |---|---|---|
   | `Question.Generator/results` | S1 28 套（有快照） | 11 套沒影響（只差在 `country`、`host` 補上或沒抽到的欄位）；其餘 17 套骨架或選角不一致（有的同時有兩種）：14 套 **Host 是美國口音，主題現在寫 GB**（#284 之前抽的）；2 套抽到的 `phone` 用了現在不允許的 `similar_numbers`（#260 之前抽的，`s1-course-0001`、`s1-library-0002`）；5 套時間欄位現在多了 `max_value`（#260）。plan、稿子、題目卷的輸入全都沒變 |
   | `qg-accept/results` | `s2-volunteer-0001～0003` | plan、稿子的輸入變了（`setting` 改過，#301） |
   | `qg-accept/results` | `s1-car-0002`、`s2-volunteer-0001`、`s3-study-0001`、`s4-coral-0001` | Host 美國口音、主題寫 GB（`s1-car-0002` 就是 #284 起因的那一套） |
   | 同上，換成 `feat/314-next` 工作中的主題檔 | `s4-memory-0001`、`qg-284` 的 `s4-roman-0002` | **情境 `public` 已刪**，抽到的 10 個欄位都掛到新情境 |

   3 套沒有快照的舊題組（`s1-car-0002`、`s1-library-0003`、`s1-nb-0001`）跟著題庫走，看不到當時的主題內容，只能比指紋。
4. **完整考卷記的是題組路徑，不是主題**：`results/exams/<id>/exam.json` 的 `sections[].set_dir` 是絕對路徑，常常指到 team worktree（例如 `qg-284/results/exams/exam-284-s134/exam.json` 指到 `qg-284/results/sets/…`）；成品 `results/out/exams/<id>/set.json` 的 `sections[]` 有 `source_set_id` 和 `topic`，沒有情境。例：`qg-accept` 的 `s1-car-0003` 考卷用了 `s4-memory-0001`，#314 合併後這份考卷有一段的情境已刪。`qg-284` 的 `s1-tour-0002` 考卷用了 `s2-volunteer-0001`（setting 改過）。
5. **results 不只一個地方**：Marsen 的成品在 `~/Repo/Marsen/Question.Generator/results/`；team worktree 各有自己的 `results/`（`qg-accept`、`qg-284`、`qg-292`…），裡面是試跑和驗收用的題組。同一個題組編號在不同地方可能是不同的題（`s1-car-0002` 在 main 的 results 沒有快照，在 `qg-accept` 有）。所有指令都用 `src/paths.py` 的 `results_dir()`（`QG_RESULTS` 或專案根目錄的 `results/`），一次只看一個地方。
6. **要用新主題重產，現在沒有指令**：README〈Section 2、3〉寫「改了主題檔，進行中的題組要同步 `content.json` 再 `accept <set> skeleton`」，但「同步」是手改 JSON。`snapshot` 指令在已經有快照時直接拒絕。另外，`accept skeleton` 之後骨架指紋沒變，下游不會過期，要 `--force` 才會重做；`run --from draw --force` 對已抽好的題組不會重抽（`orchestrator.decide` 對 draw 不看 `--force`）。

## 做法

### 1. 怎麼判斷「有影響」：重算每一步會看到的輸入，不是逐欄位比

把快照裡的主題換成目前主題檔，**其他東西（骨架、plan、配方、設定）都用這套題自己的**，重算每一步用到主題的那一份輸入，和用快照算的比：

| 檢查 | 怎麼算（都是現有的函式，不呼叫 AI） | 不一樣代表 |
|---|---|---|
| 骨架還合不合 | 情境還在；抽到的每個欄位還在欄位池、`type`／`answer_policy`／`max_words` 一樣、陷阱還允許、`only_variants` 還包含這個情境（和 `validate` 的 V13 同一套規則，把 V13 的骨架對主題那段抽成函式共用）；`max_value` 新加的話，看 plan 的答案有沒有超過（`plan.too_big`），沒超過就不算 | 要重抽（換新題組） |
| 國家、Host | `declared_country(目前主題, 情境)`、`host_of(目前主題)` 和這套的 `locale_of(skeleton)` 比 | 要重新選角 |
| plan | `build_plan_prompt(主題, skeleton, profile)` | 從 plan 重出 |
| 題目卷 | `build_paper(主題, plan, skeleton)` | 從 paper 重組（盲答、審稿跟著重跑） |
| 稿子 | `build_script_prompt(主題, plan, profile)`（有 plan 才算） | 從 script 重寫 |
| 錄音播報 | 情境 → 主題的 `announce`、`about`（和 `speak.section_options` 同一個順序） | 只要重錄 |

- 「最早影響到哪一步」決定重產指令（第 4 節），順序照 `STEPS`：骨架 → 選角 → plan → paper → script → speak。
- **不另外維護「哪些欄位有影響」的清單**。哪一步讀了主題的哪個欄位，就是那一步的函式；比的是函式算出來的東西，所以以後有人在 prompt 加一個主題欄位，這裡自動算進去，不會漏。現在每個主題欄位都有步驟在讀（表在第 2 節），沒有純說明的欄位；以後加了只給人看的欄位（例如備註），沒有步驟讀它，自然判成「不影響」。
- 舊主題或新主題讓某個函式出錯（例如新主題拿掉了那一步要的欄位）：當成「有影響」，原因寫出錯訊息，不讓整個指令停下來。
- 只比主題。配方、設定也在快照裡，改了一樣看不出來，但不在這張（issue 只問主題）；函式介面留好，之後要加配方、設定只是多比兩樣。

### 2. 欄位差異怎麼列（AC-2 的「哪些欄位不同」）

影響的判斷照第 1 節；另外逐欄位比一次快照和主題檔，**只是用來告訴人改了哪裡**，分兩欄印：

- **相關**：主題層的欄位、這套抽到的情境、抽到的欄位和它的表格列、`printed` 列。
- **不影響這套**：別的情境、沒抽到的欄位和表格列。

陣列照 `id`／`field_id`／`label` 對齊（不照位置），新增、刪除、改了分開標。相關欄位有差異、但第 1 節每一步都一樣時，標「有差異，這套看到的內容沒變」（例如 `country` 補上的值和這套的 Host 口音一樣）。

目前每個欄位是誰在讀（寫進 README，給改主題的人看；判斷不靠這張表）：

| 欄位 | 誰讀 | 改了最早影響 |
|---|---|---|
| `id` | 全部 | 改 id 等於刪舊的、加新的：舊的那些題組標「來源已刪」 |
| `section`、`speakers` 的增減、`host`、`country`（主題或情境） | 抽題、選角 | 骨架或選角 |
| `title`、`about`、`speakers[].role` | plan、script 的 prompt | plan |
| `paper_title`、`form.title`、`form.instruction`、`form.section_styles` | plan（S2、S3）、題目卷、script | plan |
| `variants[抽到的].setting` | plan、script | plan |
| `variants[抽到的].announce`、主題的 `announce` | 錄音播報、完整考卷的 scenario | speak |
| `form.rows[抽到的或 printed]` | plan（標籤）、題目卷、script（句型、`says`） | plan |
| `fields_pool[抽到的]` | 抽題、驗證 V13 | 骨架 |
| 別的情境、沒抽到的欄位和列 | 只有之後新抽的題會用 | 不影響這套 |

### 3. 指令

```
uv run python -m src topic-usage [<主題 id>] [<results 資料夾>…] [--json]
```

- 給主題 id：列這個主題的題組、完整考卷、比對結果、重產指令。主題檔已經沒有這個 id 也照樣找（AC-3）。
- 不給主題 id：每個主題一行總表（題組幾套、考卷幾份、不一致幾套），加上「被題組用到、但主題檔已經沒有」的主題。主題刪了不知道 id 的時候用這個。
- issue 寫的 `qgen` 是舉例；這個專案的入口是 `python -m src`，照現有指令的寫法。

**results 位置（決定 D5、D6）**

- 不給位置：用 `results_dir()`，和其他指令一樣（有設 `QG_RESULTS` 就看那裡）。在 Marsen 的 `Question.Generator` 跑，就是看他的成品。
- 給一個或多個位置：每個可以是 results 資料夾（底下有 `sets/` 或 `exams/`），也可以是 checkout 根目錄（底下有 `results/` 就用它）。用位置參數，shell 的萬用字元直接能用：`topic-usage coral-reefs ~/Repo/Marsen/.team-worktrees/*/results`。
- 不自動掃 team worktree：worktree 是暫時的、裡面多半是試跑，該看哪幾個由人決定。
- 同一個路徑給兩次只算一次；不同位置的同名題組各列各的（是不同的題）。
- **比的主題檔是「跑這個指令的 checkout」的 `content/topics/`**，輸出第一行印出路徑。所以在功能分支（例如 `feat/314-next`）跑，就能在合併前預覽「這次改主題會影響哪些已產出的題組」。

**找題組**：每個位置的 `sets/*/skeleton.json`，`topic` 等於這個 id 的。不看 `sets-backup-*` 這類備份資料夾。

**找完整考卷**：

- `exams/*/exam.json`：每段的 `set_dir`；路徑不存在（worktree 刪了）就到同一個位置的 `sets/<資料夾名>` 找；再找不到標「題組找不到」。
- `out/exams/*/set.json`：每段的 `source_set_id`、`topic`。有 `exam.json` 的以它為準；只有成品沒有 `exam.json` 的，用 `source_set_id` 到同一個位置的 `sets/` 找。
- 一份考卷只要有一段用到這個主題就列，並列出每一段的狀態。

### 4. 輸出

**給人看（預設）**，例（主題 `volunteer-programme`，位置 `qg-accept`）：

```
主題 volunteer-programme（Section 2「社區中心志工活動說明」）
比對的主題檔：/Users/marsen/Repo/Marsen/Question.Generator/content/topics/volunteer-programme.json

/Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results
  題組（3 套，3 套不一致）
    s2-volunteer-0001  情境 welcome-evening  抽題 2026-11-25  進度 voiced  不單獨打包（單選、配對）
      不一致，要重新選角：主題寫 GB，這套的 Host 是 en-US
      plan、稿子看到的內容變了
      相關欄位：country（新增）、host（新增）、variants[welcome-evening].setting（改了）
      不影響這套：variants[open-day].setting（改了）
    s2-volunteer-0002  情境 open-day  抽題 2026-11-25  進度 voiced  不單獨打包（單選、配對）
      不一致，從 plan 重出：plan、稿子看到的內容變了
      相關欄位：variants[open-day].setting（改了）
      不影響這套：variants[welcome-evening].setting（改了）
    …
  完整考卷（2 份，2 份要重組）
    s1-car-0002  4 段  已合成 2026-11-25  out/exams/s1-car-0002/set.json
      S2 s2-volunteer-0001 不一致（S1、S3、S4 是別的主題，不在這次比對）
    s1-car-0003  …

重產指令（在 /Users/marsen/Repo/Marsen/Question.Generator 執行）
  # s2-volunteer-0001：同步主題、重新選角、從 plan 重出
  QG_RESULTS=/Users/marsen/Repo/Marsen/.team-worktrees/qg-accept/results uv run python -m src snapshot <題組> --refresh-topic
  QG_RESULTS=… uv run python -m src cast <題組> --recast
  QG_RESULTS=… uv run python -m src accept <題組> skeleton --note "主題 volunteer-programme 改過，同步快照（topic-usage）"
  QG_RESULTS=… uv run python -m src run <題組> --from plan --force --text claude
  # 題組都重產完，再重組完整考卷
  QG_RESULTS=… uv run python -m src exam <S1 題組> <S2 題組> <S3 題組> <S4 題組>
```

（實際輸出的 `<題組>` 是完整的絕對路徑，可以直接複製。）

每套題組一行摘要（AC-1）：編號、情境、抽題日期（`meta.created_at`）、進度（`meta.status`，只讀，不重算）、打包狀態：

- Section 1：`out/<id>/set.json` 有沒有；有的話印打包時間（檔案修改時間），比題組最後一步的時間舊就標「成品比題組舊，要重新打包」。
- 單選、配對：不單獨打包，看完整考卷。

完整考卷一行摘要：編號、段數、合成時間（成品的修改時間）、成品路徑；沒有成品（`exam.json` 有、合成沒成功）標「沒合成完」；任一段比成品新也標「要重組」。

每套題組的狀態只會是其中一個：

| 狀態 | 意思 |
|---|---|
| 一致 | 快照和主題檔一樣 |
| 有差異，這套沒影響 | 只差在別的情境、沒抽到的欄位，或相關欄位改了但每一步看到的都一樣 |
| 不一致 | 第 1 節某一步看到的內容變了；寫最早從哪一步 |
| 情境已刪 | 主題還在，這套抽到的情境沒了 |
| 來源已刪 | 主題檔沒有這個 id（AC-3） |
| 沒有快照 | 舊題組跟著題庫走；只比指紋（`meta.inputs.topic`），不一樣時 `status` 本來就會標過期，指令只提示「看 status」 |

**JSON（`--json`）**：同樣的內容，給程式或之後 #316 的連動用。

```json
{
  "topics_dir": "/…/content/topics",
  "topic": "volunteer-programme",
  "topic_exists": true,
  "roots": [{
    "path": "/…/qg-accept/results",
    "sets": [{
      "set_id": "s2-volunteer-0001", "path": "/…/sets/s2-volunteer-0001",
      "section": 2, "variant": "welcome-evening", "created_at": "2026-11-25T20:18:18.620Z", "progress": "voiced",
      "bundle": {"kind": "exam_only"},
      "state": "inconsistent", "redo_from": "cast",
      "steps_changed": ["cast", "plan", "script"],
      "fields": {"related": [{"path": "variants[welcome-evening].setting", "change": "changed"}], "unrelated": [{"path": "variants[open-day].setting", "change": "changed"}]},
      "reasons": ["主題寫 GB，這套的 Host 是 en-US"],
      "commands": ["…"]
    }],
    "exams": [{"exam_id": "s1-car-0002", "path": "/…/out/exams/s1-car-0002/set.json", "composed_at": "…",
               "sections": [{"section": 2, "set_id": "s2-volunteer-0001", "set_path": "/…", "topic": "volunteer-programme", "state": "inconsistent"}],
               "needs_recompose": true, "commands": ["…"]}]
  }]
}
```

`state` 用英文代碼（`same`、`unaffected`、`inconsistent`、`variant_deleted`、`topic_deleted`、`no_snapshot`），文字只在給人看的格式。

**結束碼**：跑完就是 0，不管有沒有不一致（這是報告，不是檢查關卡）；參數錯是 2。

### 5. 重產指令怎麼印（決定 D7～D10）

依「最早影響到哪一步」：

| 最早 | 印出的指令 | 花不花 AI 額度 |
|---|---|---|
| speak（只有播報句變了） | `snapshot <set> --refresh-topic` → `accept <set> skeleton --note …` → `run <set> --from speak --force` | 不花 |
| script | 同上前兩行 → `run <set> --from script --force --text claude` | 稿子、盲答、審稿 |
| paper | 同上前兩行 → `run <set> --from paper --force --text claude` | 盲答、審稿（題目卷本身是程式組的） |
| plan | 同上前兩行 → `run <set> --from plan --force --text claude` | 整套 |
| 選角（國家、Host） | `snapshot --refresh-topic` → `cast <set> --recast` → `accept skeleton` → `run --from plan --force --text claude` | 整套 |
| 骨架不合（欄位改了、情境刪了） | **重抽一套新的**：`run --new --section <n> --topic <id> --variant <情境> --seed <原本的種子> --text claude`；情境刪了印 `--variant <從 a、b 選一個>`，列出目前的情境 | 整套，而且是新編號 |
| 來源已刪 | 不印指令，只標出來；換主題重組是 #316 之後的事 | — |

- **原地重做要先同步快照**。新增 `snapshot <set> --refresh-topic`：把 `content.json` 的 `topic` 換成目前主題檔（配方、設定不動），其他都不碰。主題檔沒有這個 id 就拒絕。這是這張唯一會寫檔的地方，而且只有人下了這個指令才寫；`topic-usage` 本身只讀。寫完 `status` 會顯示骨架「輸入已改：topic」，接著 `accept skeleton` 認可（留下修改記錄，現有機制）。
- 為什麼要 `--force`：`accept skeleton` 只換 `meta.inputs`，骨架檔案沒變，下游指紋對得上，不會自己過期。
- **骨架不合就換新題組，不在原資料夾重抽**：`run --from draw --force` 不會重抽；直接 `draw --out <原資料夾>` 會換掉 `meta.json`，但 `responses/` 的舊回覆還在，下一次 `run` 可能把舊回覆當成新的套用。新題組編號不同，用到它的完整考卷重組後考卷編號也會變（編號由各段題組編號算出來）。舊題組和網站上的舊考卷怎麼處理留給 #316 第 3 點。
- **完整考卷**：裡面任一段要重產，最後印一行 `exam <各段題組，照段序>`。原地重做的段落題組編號不變，算出來的考卷編號也不變，覆蓋原本的成品。原本的考卷編號不是算出來的（例如 `exam-284-s134` 是當時用 `--id` 給的），就帶 `--id <原編號>`；重抽換了新題組的段落，印新題組要放進來的提示，不帶舊編號。成品標題如果當初用 `--title` 給過，指令不知道，提示一句「標題要自己補」。網站上的考卷覆蓋上傳會回到待審，印一行提醒。
- **其他位置的題組**：`run`、`exam` 的打包和合成輸出位置跟著 `results_dir()`，不是跟著題組的資料夾。所以位置不是 `results_dir()` 的，每行指令前面加 `QG_RESULTS=<那個位置>`，成品才會寫回同一個 results。指令在跑 `topic-usage` 的那個 checkout 執行（第一行印出來），快照才會同步成剛剛比對的那份主題檔。
- 同一套題組只印一組指令；指令依位置、題組分組，可以整段複製。

### 6. 程式放哪裡

- `src/topic_usage.py`（和 `src/exam.py` 同一層）：找題組和考卷、比對、組指令、兩種輸出格式。要用 `src/steps/` 的 prompt 函式，所以不能放 `src/core/`（core 不 import steps）。
- 骨架合不合的規則從 `src/steps/validate.py` 的 `_check_consistency` 抽出「骨架對主題」那段成共用函式，`validate` 和 `topic_usage` 都用它；`validate` 的行為和訊息不變（golden 測試會擋）。
- `src/cli.py` 加 `topic-usage`；`src/commands.py` 的 `_snapshot` 加 `--refresh-topic`。
- 比對時傳入「目前的主題清單」，不直接讀 `content/topics/`，測試可以塞改過的主題，不用動真的主題檔。

### 7. 只讀（AC-4）

- `topic-usage` 不寫任何檔：不呼叫 `save_meta`（`status` 會呼叫它、會改 `updated_at`，這裡不用 `status` 那條路）、不寫報告、不碰 `results/`。進度直接讀 `meta.json` 的 `status`。
- 不改任何 `prompt*.md`、不改步驟的程式行為，指紋鏈不變；抽出 V13 共用函式是搬程式，不改規則。
- 測試：跑之前、之後把 fixture results 底下每個檔案的內容雜湊和修改時間記下來，要完全一樣。

### 8. 分配表要不要變成程式可讀的檔案（#316 第 4 點，只給建議）

**建議：要，另開一張 `build`，等 #314 合併、#278 定最後分配之前做；這張不做。**

- 現在 28 套的分配表只在 #301、#314 的 design 裡（markdown 表格），是當時用臨時程式排出來的；「不同套」清單也只寫在文字裡。#314 已經說「#301 的表改了，這欄要跟著重排」，人工同步遲早會錯。
- 做成檔案之後（2026-11-30 更新：#314 已做成 `content/allocation.json`，`sets` 28 列＋`apart` 衝突清單；後續測試與 `topic-usage` 欄位在 #318），可以：
  - 測試檢查：每個主題、情境都存在；同一列沒有踩到「不同套」；組合不重複；每個情境在 28 套只用一次。主題改名、刪情境時測試直接擋。
  - `topic-usage` 多一欄「分配表還要用它的套數（還沒產出）」，刪主題前就知道會缺哪幾套（#316 第 3 點的「完整考卷缺段」）。
  - #278 量產可以照表跑，不用手抄 `--topic`、`--variant`。
- 為什麼不在這張做：分配表還是草案（#301、#314 都寫「最後由 #278 定」），#314 還在做；現在做成檔案，S4 欄馬上要重排。這張的反查不依賴分配表。
- 這張留的接口：`topic-usage` 的 JSON 每個主題的結果是一個物件，之後加 `planned` 欄位不影響現有欄位。

## 任務

- [x] T0：在 `feat/317-next`（worktree `qg-317`，從最新 main 開）上工作
  - 影響：—
  - 驗證：`git -C qg-317 log --oneline -1` 是 main 最新
  - 對應：—（前置）
- [ ] T1：骨架對主題的檢查抽成共用函式
  - 影響：`src/steps/validate.py`（`_check_consistency` 裡骨架對欄位池、情境那段）
  - 驗證：`uv run pytest -q tests/test_golden.py tests/test_similar_number_fields.py` 不變；新函式的單元測試（欄位刪了、陷阱不允許、情境不對、`type` 改了各一條）
  - 對應：AC-2、AC-4
- [ ] T2：找出用到某主題的題組與完整考卷
  - 影響：`src/topic_usage.py`（新檔）
  - 內容：第 3 節的位置規則（results 或 checkout 根目錄、去重複）；題組從 `sets/*/skeleton.json`；考卷從 `exams/*/exam.json`（`set_dir` 找不到就用資料夾名在同位置找）和 `out/exams/*/set.json`；每套的情境、抽題日期、進度、打包狀態與「成品比題組舊」；每份考卷的段落、合成時間、沒合成完
  - 驗證：單元測試用 `tmp_path` 組兩個 results 位置（一個 S1 有打包、一個 S2 只在考卷裡、一份 `set_dir` 指到不存在路徑的考卷）
  - 對應：AC-1、AC-3
- [ ] T3：比對快照和目前主題檔
  - 影響：`src/topic_usage.py`
  - 內容：第 1 節的重算比對（骨架、選角、plan、paper、script、播報），算出最早影響的步驟；第 2 節的欄位差異分「相關」「不影響這套」；狀態六種（含情境已刪、來源已刪、沒有快照比指紋）；函式出錯當有影響
  - 驗證：單元測試，一個欄位一條：改抽到的情境 `setting` → plan；改別的情境 → 不影響；`country` 補上和 Host 口音相同 → 不影響、不同 → 選角；改 `announce` → speak；改抽到的表格列句型 → plan；改沒抽到的列 → 不影響；拿掉抽到的欄位 → 骨架；`max_value` 新增、答案沒超過 → 不影響；刪情境 → 情境已刪；刪主題 → 來源已刪
  - 對應：AC-2、AC-3
- [ ] T4：重產指令
  - 影響：`src/topic_usage.py`；`src/commands.py`（`_snapshot` 加 `--refresh-topic`）
  - 內容：第 5 節的對照表；其他位置加 `QG_RESULTS=`；考卷重組帶原編號 `--id`（編號和算出來的不同時）；重抽印 `run --new` 帶原種子；情境已刪列出可選情境；來源已刪不印
  - 驗證：單元測試比對印出的指令；`snapshot --refresh-topic` 的測試：只換 `topic`、配方設定不動、之後 `status` 骨架顯示「輸入已改：topic」、`accept skeleton` 後回到最新；主題不存在時拒絕；端到端一條：改 fixture 主題的 `announce` → 照印出的指令跑 `snapshot`、`accept`，`run --from speak --dry-run` 顯示要重錄
  - 對應：AC-2
- [ ] T5：`topic-usage` 指令和兩種輸出
  - 影響：`src/cli.py`（`COMMANDS`、`USAGE`）、`src/topic_usage.py`
  - 內容：有 id／沒 id（總表，含主題檔已沒有的 id）；文字格式照第 4 節；`--json`；結束碼 0／2
  - 驗證：`tests/test_topic_usage.py` 用 `qgen("topic-usage", …)` 跑文字和 JSON；只讀測試（跑前跑後每個檔案的雜湊和修改時間一樣）
  - 對應：AC-1、AC-2、AC-3、AC-4
- [ ] T6：README
  - 影響：`README.md`〈命令列〉表格加 `topic-usage`、`snapshot --refresh-topic`；〈指紋鏈與過期〉補一段「主題檔改了怎麼找影響範圍、怎麼重產」（含第 2 節欄位對照表、在功能分支跑可以預覽）；〈Section 2、3〉那句「要同步 `content.json` 再 accept」改成指向這段
  - 驗證：人工讀過，指令照抄能跑
  - 對應：AC-4
- [ ] T7：實地跑一次（只讀）
  - 影響：`docs/317-…/reviews/acceptance-<日期>.md`
  - 內容：在 `Question.Generator`（main）對 Marsen 的 results 和 `qg-accept`、`qg-284` 跑沒 id 的總表和 `volunteer-programme`；在 `qg-314` 跑 `memory-sleep`，確認 `s4-memory-0001` 標情境已刪、`s1-car-0003` 考卷要重組。結果和第「現況」第 3 點的雛型對得上。不照印出的指令重產（那要 Marsen 決定，見 M1）
  - 驗證：驗收紀錄附輸出；跑前跑後 `git -C … status` 和 results 檔案雜湊不變
  - 對應：AC-1、AC-2、AC-3
- [ ] T8：收尾
  - 影響：—
  - 驗證：`uv run pytest -q` 全過、`uv run ruff check`；`git diff main --stat` 只有 `src/topic_usage.py`、`src/cli.py`、`src/commands.py`、`src/steps/validate.py`、`tests/`、`README.md`、`docs/317-…/`；不含 `notebooks/pipeline.ipynb`、`content/`
  - 對應：AC-4

### 產出前對照

- 未被任務負責的 AC：無（AC-1：T2、T5、T7；AC-2：T1、T3、T4、T5、T7；AC-3：T2、T3、T5、T7；AC-4：T1、T5、T6、T8）
- 對不到 AC 的任務：無；T0 是前置。`snapshot --refresh-topic`（T4）是為了讓 AC-2 印出的指令能直接跑，沒有它重產要手改 JSON

## 測試方式

- 單元測試（`uv run pytest -q`）：T1 骨架檢查、T3 每個欄位一條的影響判斷、T4 指令和 `--refresh-topic`、T5 文字和 JSON 輸出、只讀。fixture 用 `tests/fixtures/set-sample`（S1）和測試裡用 `draw` 抽的 S2、S4 題組，主題用傳進去的改過的副本，不動 `content/topics/`。
- golden 回歸基準不變（`tests/golden/`）：V13 搬成共用函式後，驗證結果要一字不差。
- 實地（T7）：對真的 results 只讀跑一次，和雛型結果對照。

## 會不會讓現有題組過期

- **不會**。`topic-usage` 只讀；不改 prompt 指示檔、不改步驟行為，指紋鏈不變；V13 只是搬位置。
- `snapshot --refresh-topic` 只在人下指令時寫那一套的 `content.json`，寫了之後那一套的骨架會標「輸入已改」，這是預期的（接著 `accept skeleton`）。
- 已打包的成品、完整考卷、網站上的考卷都不動。

## 風險

- **R1 第一次跑會列出一堆舊題組**：Marsen 的 results 裡 17 套 S1 是 #260、#284 之前抽的，照目前主題檔是不一致的（有的同時有兩種：Host 美國口音 14 套、`phone` 用了 `similar_numbers` 2 套、`max_value` 待確認 5 套，`max_value` 這 5 套看答案後可能大多是「沒影響」）。這是真的不一致，不是誤報；要不要重產見 M1。
- **R2 有步驟讀主題但沒列進比對**：目前讀主題的是抽題、選角、plan、paper、script、validate、speak；validate 讀的部分和骨架檢查、題目卷重疊，沒有單獨比。T3 的「一個欄位一條」測試把主題檔每個欄位都改一次，任何一個欄位改了卻判成「不影響」而不在預期清單裡就會失敗，有人新增欄位時測試會提醒。
- **R3 重新選角會連聲音一起換**：`cast --recast` 照目前聲音名單重抽，不只換國家。題目本來就要從 plan 重出，可以接受。
- **R4 重抽換新編號**：重抽後完整考卷編號也變，網站上的舊考卷不會自己下架（#316 第 3 點）。指令會提醒，不處理。
- **R5 其他位置的題組要在對的 checkout 跑**：印出的指令前綴 `QG_RESULTS`、第一行印出執行位置；在別的 checkout 跑，快照會同步成那邊的主題檔。
- **R6 配方、設定改了一樣看不出來**：不在這張，函式留了接口。

## 決定紀錄

| # | 誰決定的 | 決定了什麼 | 選了哪個 | 依據 |
|---|---|---|---|---|
| D1 | 團隊 | 怎麼判斷有影響 | 重算每一步會看到的輸入（骨架合不合、選角國家、plan／稿子 prompt、題目卷、播報句），用快照和目前主題各算一次比 | 雛型：逐欄位比 28 套 S1 全部有差異，重算只剩真的受影響的；不用另外維護欄位清單，prompt 加欄位自動算進去 |
| D2 | 團隊 | 「說明文字不影響」怎麼處理 | 不設固定清單；沒有步驟讀的欄位自然判成不影響。現在每個欄位都有步驟讀（`title` 也進 prompt） | 清單會跟程式脫節；用 D1 的方法本來就涵蓋 |
| D3 | 團隊 | 欄位差異怎麼呈現 | 逐欄位比只用來告訴人改了哪裡，分「相關」「不影響這套」兩欄；陣列照 id 對齊 | AC-2 要「哪些欄位不同」；分兩欄才看得出為什麼這套沒事 |
| D4 | 團隊 | 比什麼 | 只比主題；配方、設定不比 | issue 只問主題（YAGNI）；介面留著 |
| D5 | 團隊 | results 位置 | 預設 `results_dir()`；其他位置用位置參數給（可用萬用字元），接受 results 或 checkout 根目錄；不自動掃 worktree | 和其他指令一致；worktree 是暫時的，看哪些由人決定 |
| D6 | 團隊 | 比哪一份主題檔 | 跑指令的 checkout 的 `content/topics/`，輸出印出路徑 | 在功能分支跑就能在合併前預覽影響（例：#314 會讓 `s4-memory-0001`、`s4-roman-0002` 情境已刪） |
| D7 | 團隊 | 重產方式 | 原地重做：`snapshot --refresh-topic` → `accept skeleton` → `run --from <最早的步驟> --force`；國家、Host 加 `cast --recast`；骨架不合就重抽新題組；來源已刪不印 | 原地重做保留歷史和編號，完整考卷編號不變；在原資料夾重抽會誤套舊回覆 |
| D8 | 團隊 | 同步快照 | 新增 `snapshot --refresh-topic`，只換 `topic` | 現在只能手改 JSON；AC-2 要印得出能跑的指令 |
| D9 | 團隊 | 其他位置的指令 | 加 `QG_RESULTS=<位置>` 前綴 | 打包、合成的輸出位置跟著 `results_dir()`，不加會寫到別的 results |
| D10 | 團隊 | 完整考卷重組 | 印 `exam <各段>`；編號不是算出來的就帶 `--id <原編號>` | `exam-284-s134` 這類舊編號是手給的；原地重做的段落編號不變，覆蓋原成品 |
| D11 | 團隊 | 輸出格式 | 預設給人看；`--json` 給程式；狀態用英文代碼 | issue 要求；JSON 給 #316 之後的連動用 |
| D12 | 團隊 | 結束碼 | 跑完就是 0，參數錯 2 | 這是報告不是關卡；要判斷用 JSON |
| D13 | 團隊 | 程式位置 | `src/topic_usage.py`；V13 骨架檢查抽成共用 | 要用 steps 的 prompt 函式，core 不能 import steps；骨架規則只寫一次（DRY） |
| D14 | 團隊 | `max_value` 新加 | 看 plan 的答案有沒有超過，沒超過不算影響 | #260 加 `max_value` 是限制答案範圍，舊答案在範圍內就沒差 |
| D15 | 團隊 | 沒快照的舊題組 | 只比指紋，提示看 `status` | 沒有當時的主題內容；它們本來就跟著題庫走，`status` 會標 |
| D16 | 團隊 | 分配表做成檔案 | 建議另開 `build`，#314 合併後、#278 定案前做；這張不做 | 分配表還是草案；這張的反查不依賴它 |

## 待 Marsen 決定

- [x] **M1：17 套 S1 舊題組要不要重產**（`Question.Generator/results`，#260、#284 之前抽的，見風險 R1）。**建議**：這張不重產，只讓指令列得出來。#278 量產時本來就要決定 28 套的 S1 用哪幾套，到時用 `topic-usage` 挑掉不一致的，或照印出的指令重產（Host 口音那 14 套要重新選角、從 plan 重出，等於整套重做）。
- [x] **M2：分配表做成程式可讀的檔案**（#316 第 4 點，第 8 節）。**建議**：要。（2026-11-30 更新：#314 已做成 `content/allocation.json`；剩下的測試和 `topic-usage` 的「分配表還要用它幾套」已開成 #318，排在這張之後。）

（2026-12-01 Marsen：「繼續作 317」，M1、M2 照建議。）
