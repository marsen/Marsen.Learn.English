# Design: 錄音混用語音模型，換聲音重錄全部題目

**來源**：issue #271 的驗收條件（判級 `build`：寫 design，不寫 spec）

| 編號 | 驗收條件 |
|---|---|
| AC-1 | 念拼字的角色，聲音只從 Marsen 試聽後標「拼字可用」的名單選 |
| AC-2 | 不念拼字的角色，可以用新模型的聲音，也可以用 Kokoro 已分類的聲音；Kokoro 的聲音不念拼字 |
| AC-3 | 每一類聲音（口音 × 性別 × 年齡）至少 1 個可用，目標 2 個 |
| AC-4 | 拼字改成整串一次念；同一個角色講話和拼字聽起來是同一個人 |
| AC-5 | 每段念完自動檢查漏字和語速，拼字段不檢查語速 |
| AC-6 | 全部題目重新生成，時間標記檔一併更新 |
| AC-7 | 全程本機跑，不花錢 |

## 內容

### 背景

#267 調研後，Marsen 決定混用模型：Breeze TTS 2、Higgs Audio v3 念對話的能力差不多，字母整串念最好。2026-11-15 選角試聽（`results/tts-trial/pool.json`）留下 47 個新聲音：

- 25 個對話、拼字都可用
- 1 個只能念對話（`breeze-gb-f-middle-2`）
- 21 個對話可用、拼字還沒聽（全是美式），交給老師評估（評估頁 https://claude.ai/artifact/RLhLggafgkrh9di35NcchC）

### Marsen 的決定（2026-11-15）

1. **只換聲音，不重寫對話**（2026-11-15 修正）：每個角色沿用原本的口音、性別、年齡和拼字角色，從新名單裡同一類的聲音隨機挑一個；念拼字的角色只挑可以拼字的聲音。題目和對話都不動，只重錄。
2. **拼字待確認的 21 個先當作可以拼字**，標「拼字待老師確認」。老師評「不可用」的，移出拼字名單，已經在念拼字的題目單獨重錄。
3. **Kokoro 留在名單裡**，可以被抽到念對話，一律不念拼字。
4. **播報照舊用 Kokoro 的 `bm_george`**。

### 聲音

一個新聲音 = 一個模型 + 一段參考錄音。`breeze-x` 是 Breeze 仿參考錄音 `x`，`higgs-x` 是 Higgs 仿同一段參考錄音（試聽時就是這樣產的）。

`content/voices.json` 每個聲音的欄位：

| 欄位 | 說明 |
|---|---|
| `id` | 例：`breeze-gb-f-young-1`、`af_heart` |
| `engine` | `kokoro`、`breeze`、`higgs` |
| `ref` | 參考錄音的名字（只有新模型有），檔案在 `speech/voices/{ref}.wav`、`.txt` |
| `accent`、`gender`、`age` | 和現在一樣 |
| `can_spell` | 能不能念拼字。Kokoro 一律 `false` |
| `spell_checked` | 拼字是否經人聽過。`false` 表示待老師確認 |

### 換聲音不換角色

寫對話時，AI 照角色的性別、年齡、口音寫稱謂和用詞，所以換錄音聲音時角色不能變，對話才不用重寫。

- 新增 `revoice` 指令：照原本角色的類別（口音 × 性別 × 年齡）和拼字角色，從目前的聲音名單重抽聲音。結果由題組種子決定，同一份名單重抽結果一樣。
- 抽到的聲音寫進題組的 `voice.json`，`skeleton.json` 不動，所以 plan、script 不會過期。錄音優先讀 `voice.json`，沒有才用 `skeleton.json` 的 `cast`。
- `voice.json` 列入錄音的指紋，換了聲音，錄音會標為過期。
- `cast --recast` 仍保留，是用在要換角色的時候；換了角色，對話要從 plan 重寫。這次沒有用。

### 錄音

- `speech/kokoro/make_audio.py` 裡和模型無關的部分（分段、停頓、播報詞、時間軸、輸出）抽到 `speech/common/`，Kokoro 和新的錄音程式共用。`spoken.py` 一起搬過去。
- 新增 `speech/mixed/`：獨立的 Python 環境（mlx-audio、kokoro-onnx、mlx-whisper），照每個聲音的 `engine` 分派給 Breeze、Higgs、Kokoro。只能在 Apple Silicon 的 Mac 上跑。
- `src/providers/speech/` 登記新的語音提供者 `mixed`，設為預設；`kokoro` 留著可以指定。
- `timing.json` 的格式不變。

### 拼字和品質檢查

- 拼字整串一次念（`B, A, R, F, O, R, D.`），由該角色自己的聲音念，前後各停一下。
- 每段念完用 Whisper 聽：漏字超過 15%，或語速超出每分鐘 100～260 字，就換亂數種子重念，最多 3 次，留最好的一次。
- 拼字段只比對字母，不檢查語速。
- Kokoro 念的段落結果固定，不重念，只記錄。
- 錄音記錄列出每段的漏字率和重念次數，最後統計還沒過的段落。

## 任務

- [x] T1：聲音素材和名單
  - 影響：新增 `speech/voices/`（參考錄音和逐字稿）；`content/voices.json` 新增 47 個聲音、加 `engine`、`ref`、`spell_checked`；Kokoro 全部 `can_spell: false`
  - 驗證：測試檢查每個新聲音都有參考錄音，Kokoro 沒有一個能拼字
  - 對應：AC-1、AC-2
- [x] T2：選角規則和重選角
  - 影響：`src/core/cast.py`、`src/commands.py`（`cast --recast`）、`tests/test_cast.py`
  - 驗證：用 28 題的種子跑選角，念拼字的角色全部 `can_spell`，Kokoro 沒被派去拼字，兩人聽得出差別
  - 對應：AC-1、AC-2
- [x] T3：每類聲音數量檢查
  - 影響：`src/doctor.py`：列出 12 類各有幾個能念對話、幾個能拼字；有一類 0 個就標「缺」
  - 驗證：`doctor` 的輸出；測試拿掉一類的聲音時要報缺
  - 對應：AC-3
- [x] T4：錄音程式改成可以混用模型
  - 影響：`speech/common/`、`speech/kokoro/make_audio.py`、新增 `speech/mixed/`、`src/providers/speech/`、`tests/test_spoken.py` 的匯入路徑
  - 驗證：用假的語音模型測分派和時間軸；現有測試全過；Kokoro 提供者錄一題結果和改之前一樣長
  - 對應：AC-4、AC-7
- [x] T5：拼字和品質檢查
  - 影響：`speech/mixed/`
  - 驗證：測試用假的檢查結果，確認拼字段不會因為語速被重念、超過門檻會換種子重念；實際錄一題，看錄音記錄
  - 對應：AC-4、AC-5
- [x] T6：28 題換聲音重錄（題目和對話不動）
  - 影響：新增 `revoice` 指令（`src/core/cast.py`、`src/commands.py`），聲音寫在題組的 `voice.json`，錄音改讀它，換聲音會讓錄音標過期（`src/core/meta.py`）；`results/sets/` 28 題從備份還原 → `revoice` → 從 speak 重跑
  - 改做法的原因：第一輪照「重選角 → 從 plan 重跑」做，題目和對話全被重寫，9 題卡在審稿。Marsen 要的只是重錄。新做法沿用舊角色的口音、性別、年齡和拼字角色，只換聲音，第一輪的結果移到 `results/sets-regen-271-discarded/`
  - 驗證：28 題都到「已錄音」狀態，每題都有新的 `full.mp3` 和 `timing.json`；統計還沒過的段落；Marsen 抽聽
  - 對應：AC-6、AC-7

### 產出前對照

- 未被任務負責的 AC：無
- 對不到 AC 的任務：無
- 留意：T6 只重錄，不用 `claude` 額度（第一輪重寫對話的做法已放棄）

## 待釐清

- [ ] 老師評完拼字後：Marsen 貼結果，Claude 改 `voices.json`；評「不可用」又已經在念拼字的題目，用 `revoice` 換聲音後單獨重錄
- [x] review 20261116-01 的修正（2026-11-16）：design 內文改成換聲音做法；錄音快取改認語速、模型參數和參考錄音；Kokoro 的語速只記錄、不算沒過
