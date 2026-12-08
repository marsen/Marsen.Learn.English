# Design: 工作室（審題、逐片聽、重錄、選版、打包）

> **入口（Marsen 2026-12-06）**：沒有獨立的工作室列表。入口只有 Sets 頁（`/admin/sets`），本機才多一欄「修改」→ `/admin/sets/<編號>/edit`。題目要先上傳才有入口；修改用編號到出題資料夾找工作資料（每一句的錄音、版本），改完重新打包、上傳覆蓋。雲端的 Sets 頁不變（沒有「修改」、`/edit` 一律 404）。

**來源**：marsen/Marsen.Backlog#291；#326 合併 repo 後做。Marsen 2026-12-06：「定案全做，含打包、修改、審題，進度樹除外」。
**範圍**：story 03（給程式讀的輸出，精簡版）、04（兩道關卡）、06（審題＋逐片播放）、09（重錄、選版按鈕，去掉鎖定）＋打包、重跑聽錄音作答的按鈕。
**不做**：story 02、05（進度樹，Marsen 除外）；story 07（notebook、預覽頁退役，要等 05）；story 10（按鈕出題，暫不做）；鎖定（第一版逐句換就延後了）。

## 架構

```
瀏覽器 ── /admin/sets/<編號>/edit 頁面、Server Action、錄音 route
            │  application/studio（關卡 checkStudio、用例、JSON 格式檢查）
            │  infrastructure/studio/QgCliWorkspace
            ▼
  cd generator && uv run python -m src studio|retake|pick|bundle|listen …   （QG_RESULTS=出題資料夾）
```

- **網站讀什麼**（story 03 待釐清的決定）：顯示用的資料一律呼叫 QG 指令 `studio`（只讀、JSON），不在網站重寫 QG 的邏輯——AI 審稿報告、指紋鏈、打包會被擋的原因都只在 Python 裡有。一次約 1 秒（`uv run` 啟動＋讀檔），工作室只有 Marsen 一個人用，可以接受。
- **錄音檔**直接照資料夾的固定位置讀（`audio/full.mp3`、`audio/takes.json` → `audio/takes/<片>/<n>.wav`，或第 1 版的 `generator/speech/mixed/slice_cache/<key>.npy` 轉 wav）。每片每版都叫一次 Python 太慢；位置是 QG 的設計（design.md〈版本存哪裡〉）定好的。
- **會改資料夾的動作**都交給 QG 原本的指令（`retake`、`pick`、`bundle`、`listen --text claude`），網站不自己寫檔。失敗時顯示 QG 印的原因（和終端機一樣）。
- **格式**：`studio` 輸出有大版號 `format`（目前 1），網站只收認得的；不相容才升。草稿和打包的 set.json 同格式（共用 `steps/bundle.build_set_json`），網站用上傳同一份 `parseSetJson` 讀，格式不對時明講哪個欄位，只有那一套顯示錯誤。正式的 JSON schema 檔沒寫（同一個 repo，網站的 zod 就是約定；兩邊的測試各自守住）。

## 兩道關卡（story 04）

| 關卡 | 怎麼判斷 | 沒過 |
|---|---|---|
| 環境 | `NODE_ENV` 不是 production **而且**設了 `STUDIO_QG_RESULTS`（`env.ts` 一處判斷） | 404；Sets 頁沒有「修改」 |
| 權限 | 新功能 `useStudio`，只有 admin | 沒登入 → 登入頁；沒權限 → `/admin?denied=1` |
| 資料夾 | 兩道都過才檢查：位置有 `sets/` | 顯示「找不到出題資料夾：{位置}」，不給半套資料 |

- 「不是正式環境」用 `NODE_ENV`：Cloud Run 一定是 production；映像檔也不含 `generator/`（.dockerignore），正式環境就算設了變數也打不開。
- 每個用例（一套、指令、錄音）自己都先跑 `checkStudio`，不靠頁面擋。出題資料夾裡找不到這一套（別台電腦出的）→ 頁面明講，不是 404。
- 編號（題組、片段）只收 `^[a-z0-9][a-z0-9-]*$`；錄音檔只讀 `audio/takes/` 底下和錄音快取裡的（`isInside` 檢查），快取檔名只收十六進位。QG 的 `studio` 也只收編號、不收路徑。

## 審題畫面（story 06）

- 重用老師審稿頁的 `ReviewForm`，加 `studio` 參數＝只看不審：沒有判定、意見、已處理、送出，不寫瀏覽器暫存，不碰資料庫（AC-2、AC-3、AC-4）。審稿頁改樣式或行為，工作室跟著變。子元件（`NoteCard`、`StepBar`、`SectionSummary`、`ReviewPaper`）各多一個唯讀參數；老師審稿頁不傳，行為不變。
- 沒有另外的片段清單（Marsen 2026-12-06：資訊太多太雜）：逐字稿一句一片，能重錄的片後面一個 ⟳（錄音檢查沒過加 ⚠；Kokoro、旁白不能重錄就不放），點了才在那一輪下面打開版本：試聽、選定、重錄（AC-6）。主錄音播到哪一片，那一片的文字亮起來。語速、聲音、種子不顯示。片段和主錄音同一時間只有一個在出聲（AC-6a）。
- 問題（AC-7）：選定版本錄音檢查沒過 → 標在那一片（⟳ 旁的 ⚠）。聽錄音作答只知道哪一輪、說的常是題目或拼字，標在片段上看不懂（Marsen 2026-12-06）→ 列在上面「整套」；錄音換過、結果是舊的就不列。
- 語速（AC-8）：只算對話，用選定那一版的秒數；同一位說話者至少 3 句算得出語速才比中位數，差超過 `pace_tolerance` 標偏慢／偏快；少於 `pace_min_words` 個字標「不計」。門檻在 `generator/qgen.toml [studio]`（0.3、5 字；s1-tour-0002 實測 0.2 會標 13 句太多，0.3 剩 4 句、含檢查沒過的那句），隨 `studio` 輸出給網站。
- 舊題組（沒有 `takes.json`）、完整考卷：審題畫面照常，片段那塊說明為什麼沒有。

## 重錄、選版、打包、聽錄音作答（story 09）

- 按鈕直接呼叫 QG；指令跑完（重錄要載入模型，十幾秒到一兩分鐘；聽錄音作答要等 AI，幾分鐘）畫面自動更新，不用重新整理。重錄不先問「確定嗎」（只多一版、不刪舊的）。
- 選版、重錄後 QG 自動重新組合（design.md），所以沒有「選了還沒組合」的狀態（AC-5 不適用）。組完聽錄音作答、打包顯示「過期」，各有按鈕重跑（AC-6）。
- 同一套題組工作室已經有指令在跑 → 再按擋下（AC-7，只擋工作室自己發起的；終端機同時在跑看不到，要等 story 02 的進度紀錄）。
- 完整考卷（Marsen 2026-12-06）：⟳ 的重錄、換版本只改那一段題組，不重組考卷；「打包」顯示「有句子換過，要重新打包」，都換好再按一次「打包」（＝`exam <各段> --id <原編號>`），再上傳。重組前主錄音是舊的，新版本單獨試聽。
- 鎖定、進度樹節點（AC-1 的鎖定、AC-2 的進度樹）不做。
- 錄音網址帶錄音指紋（`?v=`）、不快取：換了錄音馬上聽到新的。

## 本機測試

worktree 裡 `.env.local` 設 `STUDIO_QG_RESULTS=generator/results`（從正式資料夾複製幾套，不動正式的），`generator/speech/{kokoro/models,kokoro/slice_cache,mixed/slice_cache,mixed/.venv}` symlink 回 Question.Generator。
