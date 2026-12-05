# Design: 逐句換第一版（一句一片、重錄、選版、重新組合）

**來源**：marsen/Marsen.Backlog#291，判級 `build`；story 01、08 精簡版（2026-12-05）。其他 story 延後，理由寫在各檔開頭。

## 指令

| 指令 | 做什麼 |
|---|---|
| `slices <題組>` | 列出全部片段（照播放順序）：編號、種類、說話者和聲音、起訖秒數、有幾版選哪版、檢查沒過的標 ⚠。只讀，不寫事件紀錄 |
| `slices <題組> <片段>` [`--play N`] | 列出那一片的所有版本：種子、秒數、檢查結果、Whisper 聽到的、檔案路徑；`--play` 用 `afplay` 播第 N 版 |
| `retake <題組> <片段>` [`--allow-resynth`] | 重錄那一片：多一版並選它，**接著自動重新組合** |
| `pick <題組> <片段> <N>` [`--allow-resynth`] | 選第 N 版（其他版不刪），**接著自動重新組合** |

- 不另外做 `compose` 指令：retake／pick 一定接著組，`full.mp3` 永遠等於目前的選擇，不會有「選了但還沒組」的中間狀態；組合只讀快取、不載入模型，幾秒鐘。`make_audio.py --compose` 留給 `--allow-resynth` 補念用。
- retake、pick 成功後重新登記 `speak`（錄音指紋），所以照現有規則：`listen` 的結果看 mp3 的 sha1 變了 → 過期；`topic-usage` 看打包成品比題組舊 → 要重新打包。進度不倒退（錄音仍是最新）。
- 片段的重錄、組合在 `speech/mixed/make_audio.py`（要 numpy 和模型，在混用模型的環境跑），`src/takes.py` 只轉交參數、登記指紋、列清單（標準函式庫；`--play` 第 1 版要 numpy 轉 wav）。

## 一句一片

- `make_audio` 一般錄音一律一句一片（`timeline.sentences`）：照 `. ! ?` 後面接大寫、數字、引號才切；`Mr.`、`Dr.`、`St.`、`No.` 等縮寫和單一大寫字母（`J. K.`）後面不切，不然會切出只有「Mr.」的一片。
- 片之間的間隔沿用 `CHUNK_GAP` 0.18 秒，拼字前後 0.35／0.45 秒，都在組合時插入。
- 編號：輪 `t4-1`…，拼字照順序接下去；旁白照時間軸 id `intro-1`、`now1-1`、`end-1`。旁白一句播報（例如 `Section 1. Listen and answer… You will hear…`）維持一片：旁白不能重錄、切開只會多出停頓、播報節奏變了。
- **超過 230 字的單句**：不切開、照樣整句念，錄音時印警告並在 `takes.json` 標 `long: true`。不做成驗證規則：驗證的警示會進 AI 審稿、`provenance.warnings`，影響所有題組；之後看實際有多少再決定。
- **舊題組**：沒有 `audio/takes.json` 的就是舊做法錄的。`slices`、`retake`、`pick` 明講不支援；`exam` 組完整考卷時照舊用 230 字併段（`lay_out(slicing="chunk")`），快取才對得上、舊題組不會整段重念。舊題組重跑 `speak --force` 就變成新做法（等於整套重錄）。

## 版本存哪裡

```
<題組>/audio/takes.json           片段紀錄
<題組>/audio/takes/<片段>/<n>.wav  重錄過的那一片的每個版本（第一次重錄時把第 1 版也存一份）
```

`takes.json`：`{version, set_id, slicing: "sentence", layout: {pause, check, scenario, section, first_question}, slices: [...]}`，每片 `{id, turn, kind, speaker, voice, engine, text, key, start, end, long, selected, takes: [{n, key, engine, seed, heard, score, why, tries, ok, seconds, at, file}]}`。

- 第 1 版的音訊就是 `slice_cache/<key>.npy`（一般錄音念的那次），不複製：每套題組 6 分鐘的音訊複製一份是十幾 MB，`QG_RESULTS` 可能是 git repo。只有真的重錄過的片才把第 1 版存成 wav，之後快取被清掉也聽得到、比得到。
- 重錄的版本存 wav（16 bit），Finder 按空白鍵就能聽；組合時讀回來，和 float 的差別聽不出來（最後還要轉 64k mp3）。
- `layout` 記錄錄音當時的排法：retake／pick 照它組，停頓秒數、播報句和原本一樣，不靠指令列再給一次。
- 每版各自記 `key`（`Segment.key`）。選定的版本只有在 key 和目前的一樣時才用；文字或聲音變了（改稿、`revoice`）→ 印警告、改用快取（沒有就念），紀錄多一版並選它；舊版留著、標不能選。句數變了、不見了的片段留在紀錄裡標 `gone`，不刪。
- `--speech kokoro` 錄音時刪掉 `takes.json`（片段紀錄只有混用模型有，留著會對不上）。

## 重錄

- 種子：第 n 版從 `(n-1)×3` 開始試 3 個（第 1 版用 0～2，第 2 版 3～5…）；`check.best_take` 多一個 `start` 參數。快取的 json 現在也記 `seed`、`engine`。
- 次數上限照現在的規則（Breeze、Higgs 3 次）；都沒過 → `best_take` 本來就留分數最低的一次，標 `ok: false`，照樣選它並印「檢查沒過」，要換回舊版用 `pick`。
- **Kokoro 不能重錄**：旁白（Marsen 決定）和 Kokoro 的對話聲音（Kokoro 每次念的都一樣，重錄只會得到同一段聲音）都明講不支援，什麼都不改。
- 先檢查再念：其他片要有快取或選定的版本，缺了就停下列出是哪幾片（多半是在別的工作目錄錄的），不花時間念；`--allow-resynth` 才補念。
- 錯誤（片段、版本不存在、旁白、Kokoro、舊題組、缺快取）：`make_audio.py` 結束碼 2，任何檔案都沒寫；指令印原因、結束碼 1，`meta.json` 不動。

## 時間軸（story 08 AC-7）

組合就是重跑一次 `lay_out`，時間軸本來就是照實際音訊長度一段一段累加，片段長度變了，後面的輪、停頓、播報自動跟著移。片段的起訖秒數 = 那一輪（或旁白）在時間軸的起點 + 片在那一輪裡的位置，組完寫回 `takes.json`。完整考卷（`exam`）每次都重排，題組選定的版本經 `Takes.fetch` 帶進去。

## 沒做（延後）

鎖定、舊題組轉換、逐字稿改寫後的片段對應、只重組受影響的那一段考卷、進度樹與 LE 工作室、版本清理指令（手動刪 `audio/takes/<片段>/` 再 `pick` 回別版即可，第一版不做指令）。

## 任務

- [x] T1 `timeline.sentences`、`check.best_take(start=)`
- [x] T2 `make_audio.lay_out(slicing, places)`、`Takes`、`compose`／`retake`／`pick`、指令列 `--retake`／`--pick`／`--compose`／`--allow-resynth`
- [x] T3 `make_exam` 用片段紀錄（沒有的舊題組照舊做法）
- [x] T4 `src/takes.py`：`slices`、`retake`、`pick`；`speak --speech kokoro` 刪紀錄
- [x] T5 測試 `tests/test_takes.py`（假模型、假 Whisper）、`tests/test_takes_cli.py`；README
