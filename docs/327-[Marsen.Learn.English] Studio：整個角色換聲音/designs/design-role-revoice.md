# Design: 工作室：整個角色換聲音

**來源**：marsen/Marsen.Backlog#327（判級 `build`：不寫 spec，用 issue 的驗收條件）。延用 #291 的工作室（`generator/docs/291-…/designs/studio.md`）和 #373 的 `revoice --no-kokoro`（只換一個角色、只重錄它的片段的那一套）。

| AC | 驗收條件 |
|---|---|
| AC-1 | 可以只換一個角色，另一個角色的錄音不動 |
| AC-2 | 列出可選的聲音，每個都能先試聽 |
| AC-3 | 換好後只重錄這個角色的句子；換聲音之前的錄音留著，可以換回來 |
| AC-4 | 完整考卷照工作室現在的流程：換完顯示「要重新打包」 |

**決定紀錄**：交辦給 AI 團隊，各點由團隊決定（2026-12-14），理由寫在各段。

## 要定的三件事

### 1. 聲音存在哪：`voice.json` 格式不改，指令只換一個角色

`voice.json` 本來就是每個角色各一份完整的聲音資料（`{"A": {...}, "B": {...}, "speller": "B"}`），錄音（`make_audio.load_set`）、`studio`、#373 都讀這個格式。要「只換一個角色」不用改格式，改的是寫它的指令：

```
revoice <題組> --role A                     列出 A 能換的聲音（同口音、性別、年齡；拼字的角色只列能拼字的），不改檔
revoice <題組> --role A --to <聲音> [--dry-run]   只換 A：B 原封不動抄過去，skeleton.json 不動，接著只重錄 A 的片段
```

- 能換的聲音（`core/cast.py` 新的 `role_candidates`）：對話用的聲音（`dialogue_pool`，不含播報員、Kokoro），和這個角色**現在的聲音**同口音、同性別、同年齡；這個角色拼字的話只列 `can_spell`；不能和另一個角色同一個聲音或同一段參考錄音（同 #373 的硬規則）。現在的聲音也列出來（標「目前」）。
- 換：先替要換的角色的舊版本補記 `voice`（#373 的 `tag_old_takes`），寫 `voice.json`，再照片段紀錄重新組合（`--compose --allow-resynth`，同 #373 的 `record`）：另一個角色、旁白的片段用原本選定的版本，不重念。錄完登記錄音的指紋（speak），聽錄音作答、打包變過期。
- 沒錄過音的新題組（沒有 `audio/full.mp3`、沒登記 speak）：只寫 `voice.json`，之後照常錄音（同 #373）。有整段錄音但沒有片段紀錄的舊題組：擋下（不能只重錄一個角色）。
- 為什麼不改成每個角色一個檔、或在 `voice.json` 記歷史：格式不變，舊程式（錄音、#373、打包時抄 cast）全部照舊；用過哪些聲音從片段紀錄每一版的 `voice` 就查得到，不用另存一份會不同步的歷史。
- 為什麼不沿用依種子抽的 `revoice <題組>`：那條保留給終端機（A、B 一起換），工作室要的是人挑，所以多一個 `--role`。

### 2. 試聽用什麼句子：這套題組裡這個角色自己的一句（拼字的角色再加一段拼字）

```
audition <題組> <角色> <聲音>     用那個聲音念試聽句，存在 audio/auditions/<聲音>.npy（＋.json 記念了什麼）
```

- 句子從片段紀錄挑（QG 端，純 Python、可測）：這個角色第一句 8～30 個字的對話（沒有就挑最長的一句）；這個角色在這套負責拼字時，再接它的第一段拼字。理由：同一句話換不同聲音比較才聽得出差別；用這套自己的句子，聽到的就是換上後的樣子；拼字清不清楚是換聲音最容易出事的地方（`can_spell` 只是名單上的標記）。
- 念的方法交給 `make_audio.py --audition`（混用模型的環境，和錄音同一套 `Segment`、口語念法、音量），**不用 Whisper 檢查**（只是試聽，要快；換上之後的正式錄音照常檢查）。
- 存在題組資料夾 `audio/auditions/`，不進片段紀錄、不進打包。已經有就直接播（不會過期：試聽只是聽聲音，逐字稿改過也不影響判斷）。
- 為什麼不用固定的一句、跨題組共用：共用快取可以省錄，但聽不出放進這套對話的感覺，拼字也不一定有；工作室一次只看一套，一個聲音錄一次十幾秒，可以接受。
- 為什麼不播參考錄音（`speech/voices/<ref>.wav`）：那是仿聲的來源，不是模型念出來的聲音，Breeze／higgs 念出來會不一樣。

### 3. 舊聲音的錄音怎麼存成版本：留在片段紀錄，換回來時直接選回

- 換聲音不刪任何版本：每片多一版（新聲音念的）並選它，舊版本留在 `audio/takes.json`、`audio/takes/<片>/<n>.npy`（#291、#373 已經是這樣）。
- 每一版多記 `voice`（哪個聲音念的）：新錄的版本錄音時就記；換聲音前補記舊版本（`tag_old_takes`）。候選清單照這個算「換上要錄幾句」（這個角色的片段裡，沒有那個聲音念過的版本的片數）。
- **換回來不重念**（`make_audio.Takes`，新的 `reusable`）：一片的聲音或文字變了、而同一片裡已經有同一個 key（同一個聲音念同一句）的版本，就直接選回那一版，不多一版也不重念。選哪一版：離開那個聲音時選定的那一版（記在片段的 `picked`：`{key: 第幾版}`），沒記到就選最新的一版。所以 A 換成 X、聽了不喜歡再換回原本的聲音，錄音和原本一模一樣（連逐句挑好的版本都還在）。這條也順便讓「逐字稿改了又改回來」不用重念。
- 舊版本在工作室的版本清單裡照舊標「文字或聲音改之前錄的」、不能單獨選（#291 的規則）：要用舊聲音就整個角色換回來，不會一句舊聲音、一句新聲音。

## 工作室畫面

- 上面的狀態區多一塊「角色聲音」：每個角色一行（現在的聲音、模型、口音／性別／年齡、要不要拼字），按「換聲音」打開候選清單。完整考卷照段分組（第 1 段 A、B，第 2 段 A…），換的是那一段的題組（和逐句換一樣）。
- 候選清單每個聲音一行：聲音、模型、拼字標記、狀態（目前的聲音／這套錄過，換回來不用重錄／換上要錄 N 句）、「試聽」「換上」。
  - 試聽：沒錄過試聽就先跑 `audition`（十幾秒，按鈕顯示「準備試聽…」），好了直接播；錄過就直接播。和整段錄音、片段同一時間只有一個在出聲。
  - 換上：先問一次「換成 X？要重錄 N 句（約 M 分鐘），舊的錄音留著，可以換回來」，確定才跑（一次重錄好幾十句要幾分鐘，和單片重錄不同，誤按代價大）。跑完畫面自動更新，打包顯示「有句子換過，要重新打包」（AC-4，單一題組看 speak 的指紋、完整考卷看段的錄音比成品新，兩個都是現成的判斷）。
- 同一套（或同一份考卷）有指令在跑時，試聽、換上一樣被擋（沿用 `RunStudioCommand` 的 busy）。

## 資料流

```
StudioSetView ──run({kind:"audition"|"revoice", id, section, role, voice})──▶ studioCommandAction
  → RunStudioCommand（關卡、參數檢查、busy）→ QgCliWorkspace.run
      audition → uv run python -m src audition <題組> <角色> <聲音>
      revoice  → uv run python -m src revoice <題組> --role <角色> --to <聲音>
    完整考卷：section 對到那一段的題組資料夾（同 retake）
試聽錄音：GET /admin/sets/<編號>/edit/auditions/<聲音>（完整考卷 s<段>-<聲音>）→ GetStudioAudio.audition → audio/auditions/<聲音>.npy 轉 wav
studio JSON 多 roles 欄位（加欄位，格式版本不升）
```

- `studio` 的 `roles`：`[{section, role, speller, voice: {id, engine, accent, gender, age}, candidates: [{id, engine, can_spell, spell_checked, current, todo, audition}]}]`；沒有片段紀錄的舊題組是 `null`（不能只重錄一個角色）。
- 參數檢查：角色只收 `A`、`B`；聲音只收 `isStudioId`（小寫英數和 -，Breeze／higgs 的 id 都是）；段 1～4 或 null。QG 端再檢查一次聲音在不在候選裡。
- 試聽檔只讀 `audio/auditions/` 底下（`isInside`），檔名就是聲音 id。

## 任務

- [x] T1：`core/cast.py` 加 `role_candidates`；`make_audio.Takes` 加 `reusable`、`picked`，新版本記 `voice`
  - 影響：`generator/src/core/cast.py`、`generator/speech/mixed/make_audio.py`
  - 驗證：`tests/test_role_voice.py`（候選規則、換回來選回原本那一版不重念）
  - 對應：AC-1、AC-2、AC-3
- [x] T2：`revoice <題組> --role R [--to V] [--dry-run]`（新模組 `src/role_voice.py`，重用 #373 的 `tag_old_takes`、`record`）
  - 影響：`generator/src/role_voice.py`、`generator/src/commands.py`、`generator/src/no_kokoro.py`、`generator/src/cli.py`
  - 驗證：pytest：只念這個角色的片段、另一個角色和旁白的版本不動、換回來一片都不念
  - 對應：AC-1、AC-3
- [x] T3：`audition <題組> <角色> <聲音>`、`make_audio.py --audition`
  - 影響：`generator/src/role_voice.py`、`generator/speech/mixed/make_audio.py`
  - 驗證：pytest：挑句規則（8～30 字、拼字的角色加拼字）、用假的模型寫出 `audio/auditions/<聲音>.npy`
  - 對應：AC-2
- [x] T4：`studio` 輸出 `roles`（題組、完整考卷各段）
  - 影響：`generator/src/studio.py`
  - 驗證：`tests/test_studio.py`
  - 對應：AC-2、AC-4
- [x] T5：網站：`StudioCommand` 加 `audition`、`revoice`；`studioView` 收 `roles`；`QgCliWorkspace` 跑指令、讀試聽錄音；試聽的錄音 route
  - 影響：`src/application/studio/*`、`src/infrastructure/studio/qgCliWorkspace.ts`、`src/app/actions/studio.ts`、`src/app/admin/sets/[setId]/edit/auditions/[voice]/route.ts`、`src/app/lib/localeProxy.ts`（新的 route 加進 `UNLOCALIZED_PATHS`）
  - 驗證：`pnpm test`（用例參數檢查、指令對應、檔案位置）
  - 對應：AC-1、AC-2、AC-3
- [x] T6：畫面：`RoleVoices`（角色聲音、候選清單、試聽、換上確認），翻譯檔兩種語言
  - 影響：`src/presentation/components/studio/RoleVoices.tsx`、`StudioSetView.tsx`、`messages/*.json`
  - 驗證：`pnpm lint && pnpm build`；真的模型在複製出來的 s1-airport-0001 實測指令（試聽約 20 秒；B 換聲音重錄 40 片約 7 分鐘；換回原本的聲音 2 秒、一片都不念、`full.mp3` 位元組和換之前一樣）；畫面由 Marsen 驗收
  - 對應：AC-2、AC-4
- [x] T7：文件：`generator/README.md`（指令表、〈選角〉）、`CLAUDE.md` 不用改
  - 影響：`generator/README.md`
  - 驗證：讀一次
  - 對應：—（說明文件）

### 產出前對照

- 未被任務負責的 AC：無
- 對不到 AC 的任務：T7（說明文件，屬於交付的一部分）

## 待釐清

- 無。（完整考卷裡跨段避開同一個聲音只做硬規則以外的提示嗎？第一版不做：候選清單不標「別段用過」，由人聽了決定；要的話再開 PBI。）
