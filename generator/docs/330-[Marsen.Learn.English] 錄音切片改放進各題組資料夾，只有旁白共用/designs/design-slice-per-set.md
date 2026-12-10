# Design: 錄音片段放進各題組資料夾，只有旁白共用

**來源**：marsen/Marsen.Backlog#330（判級 `build`：寫 design、不寫 spec；驗收條件取自 issue「要做的」）

| AC | 內容 |
| --- | --- |
| AC-1 | 片段放進各自題組的資料夾，資料夾結構一眼看得出是哪組、哪一句、第幾版 |
| AC-2 | 只有旁白的固定句子共用，對話台詞不再跨題組共用 |
| AC-3 | 現有 10 份考卷的 40 組題組搬到新結構，錄音成品不變 |
| AC-4 | 清掉沒人用的舊片段；確認 `speech/kokoro/slice_cache` 還有沒有用 |

## 現況（2026-12-10 在 Marsen 目錄唯讀盤點）

- `speech/mixed/slice_cache/`：5015 片、3.29 GB，檔名是 `Segment.key`（雜湊），對話、拼字、旁白混在一起。
- 10 份完整考卷用到 40 套題組，40 套都有片段紀錄 `audio/takes.json`（一句一片之後錄的）。
  - 40 套的片段紀錄引用 2479 個 key（1.11 GB），全部還在池子裡；其中旁白 74 個、對話／拼字 2405 個，兩者不重疊。
  - 對話 key 被兩套以上題組共用的只有 6 個（同一句短話）。
  - 考卷另外用到 11 個不屬於任何題組的 key（5 MB）：題號變了的播報句、全卷最後一句，都是旁白。
  - 手動重錄的版本（`takes/<片段>/<n>.wav`）10 個，本來就在題組資料夾。
- 沒人用的 2525 片（2.18 GB）：31 套沒有片段紀錄的舊題組（一句一片之前錄的，不在任何考卷）和歷次重錄、改稿留下的。
- 3 份考卷（10987537、43452687、85085672）的成品比題組舊：題組重錄過一句、考卷還沒重組。這和搬移無關，驗證時會標出來。

### `speech/kokoro/slice_cache` 還有沒有用（AC-4 結論）

**現在的流程用不到，可以刪；這次不刪，交給 Marsen 決定。**

- 只有 `speech/kokoro/make_audio.py` 讀寫它（`Voice("slice_cache")`，工作目錄是 `speech/kokoro/`），也就是 `speak --speech kokoro` 的舊做法（只能錄 Section 1）。
- 預設的混用模型（`speech/mixed/`）即使念 Kokoro 的聲音，也不讀這個資料夾（自己的鍵值、自己的池子）；工作室、`exam`、`recheck` 都不碰它。
- 40 套考卷題組都有 `takes.json`，只有混用模型會寫這個檔，所以都不是用 Kokoro 舊做法錄的；資料夾裡最新的檔是 2026-11-07，之後沒有寫入。
- 它只是快取：刪了之後真的再用 `--speech kokoro`，Kokoro 會重新念（不用 GPU、念法固定），不會壞任何成品。
- 要刪：`rm -rf generator/speech/kokoro/slice_cache`（2.0 GB）。

## 新結構

```
results/sets/<題組>/audio/
  takes.json                        片段紀錄（不變；每一版的 file 指到下面的檔）
  takes/<片段編號>/<n>.npy           第 n 版（float32、24 kHz）：一般錄音念的、搬過來的、#330 之後重錄的
  takes/<片段編號>/<n>.wav           #330 之前手動重錄的版本（照舊，不轉檔）
speech/mixed/announce_cache/<key>.npy（＋ .json 檢查紀錄）   旁白共用：播報員念的固定句子
speech/mixed/slice_cache/           舊池子：只讀，搬移、驗證後由 move-slices --clean 刪掉
```

- **哪組、哪一句、第幾版**（AC-1）：`s1-gym-0003/audio/takes/t12-2/1.npy` 就是 s1-gym-0003 第 12 輪第 2 句的第 1 版；片段編號和 `slices`、網站工作室顯示的一樣。
- **共用的只有旁白**（AC-2）：`Segment.turn is None`（播報、看題、題號、結尾、全卷最後一句）才放 `announce_cache`，用 key 共用；這些句子每套都一樣，共用才省。對話、演講、拼字的每一版都存在題組自己的資料夾，就算兩套題組念同一句也各存一份（現況只有 6 句，沒差）。
- 為什麼用 `.npy` 不用 `.wav`：池子裡本來就是 float32 的 npy，組錄音一直用它；轉成 16 bit wav 會改變取樣值，錄音成品就不再一模一樣（AC-3）。舊的重錄 wav 照舊讀。
- 旁白不存在題組裡：同一句播報在 40 套重複 40 次沒有意義；旁白不能重錄（Kokoro 念法固定），沒有「第幾版」可言。

## 程式怎麼找錄音

`speech/mixed/make_audio.py`

| 函式 | 改了什麼 |
| --- | --- |
| `shared(seg)`（新） | 旁白才共用 |
| `stored(seg)`（新） | 已有的錄音：旁白看 `announce_cache`；其他看 `seg.book`（所屬題組的 `Takes`）裡同一個 key 的任何一版；都沒有再看舊池子 |
| `synthesize` | 用 `stored` 判斷要不要念；新念的旁白存 `announce_cache`，其他不存（交給 `Takes.update`） |
| `Takes.audio_of` | 題組資料夾的 `.npy` → 搬移前的版本（沒有 file，或第 1 版只有 1.wav）看舊池子（和以前一模一樣）→ wav |
| `Takes.find(key)`（新） | 題組裡任何一片念過這句話就拿來用（改稿後句子換了片段編號，不用重念） |
| `Takes.fetch` | 標上 `seg.book`，選定的版本拿得到就用它 |
| `Takes.update` | 新的一版存 `takes/<片段>/<n>.npy`；選定的版本還在舊池子的，順便複製進題組資料夾（位元組相同） |
| `retake` | 新版本存 `.npy`；不再另存 1.wav |
| `compose`、`retake` 的「缺錄音」檢查 | 改用 `stored`（以前看池子裡有沒有 key） |

`speech/mixed/make_exam.py`：每段題組的講話用它自己 `takes.json` 選定的版本。題組缺講話的錄音（改稿後沒重錄、在別的工作目錄錄的）就停下，請先在題組重錄；以前會在組考卷時念、存進共用池，現在念了也存不回題組（考卷只讀不寫題組資料夾），所以不念。

**搬移前不會壞**：程式仍讀舊池子（只讀），Marsen 合併後還沒跑搬移指令，錄音、重錄、組考卷都照舊；任何一次重組也會把選定的版本複製進題組資料夾。

### 工作室（Studio）與其他讀片段的地方

| 位置 | 影響 |
| --- | --- |
| `src/infrastructure/studio/qgCliWorkspace.ts` `takeAudio` | 讀片段改成同一套找法：`audio/takes/` 底下的 `.npy`（轉 wav 給瀏覽器）或 wav；搬移前的版本看 `slice_cache`；旁白看 `announce_cache`。仍只讀這三處，路徑跑出 `audio/takes/` 一律拒絕 |
| `generator/src/studio.py` `_slices` | 每一版的「有沒有錄音」改用 `takes.take_file`，旁白看 `announce_cache` |
| `generator/src/takes.py` `slices --play`、列版本的「檔案」 | 同上（`take_file`） |
| `generator/src/recheck.py` | 題組片段的檢查紀錄本來就在 `takes.json`；共用池的 `.json` 改成 `announce_cache` 和舊池子兩處 |

網站畫面、按鈕、API 都不變。

## 搬移指令 `move-slices`

```bash
cd generator
uv run python -m src move-slices --dry-run --clean   # 1. 只列出：要搬幾片、多大、沒人用的有多少、會刪多少；不改任何檔
uv run python -m src move-slices                     # 2. 複製＋改 takes.json＋驗證；舊池子不動
uv run python -m src move-slices --clean             # 3. 再驗證一次，全過才刪 speech/mixed/slice_cache
```

1. **複製**：每套有 `takes.json` 的題組，每一片的版本照錄音程式原本的找法（沒有 file 的版本、第 1 版）從舊池子複製到 `takes/<片段>/<n>.npy`，寫進那一版的 `file`；旁白、考卷的播報句複製到 `announce_cache`（連 `.json`）。複製後比 sha256，不一樣就停。只複製不刪；`takes.json` 保留原本的修改時間（錄音沒變，`exam`、工作室不會誤判成「題組比成品新」）。再跑一次只補沒搬的。
2. **驗證**（AC-3）：每套題組、每份考卷各排兩次整段錄音（不念、不載入模型）：
   - 舊找法：只看舊池子（＋舊的重錄 wav），等於 #330 之前的程式；
   - 新找法：只看題組資料夾＋`announce_cache`，**刻意把舊池子換成不存在的路徑**，證明新位置自己就組得起來；
   - 兩邊的 PCM（寫 mp3 前的 16 bit 取樣）sha256 要一樣；再把新找法的 PCM 用錄音時同樣的 ffmpeg 參數轉 mp3，和現在的 `full.mp3` 比 sha256。
   - 結果：`✓` 一模一樣；`△` 兩種找法一樣，但成品本來就比片段舊（上面那 3 份考卷），重組一次就好、和搬移無關；`✗` 新位置缺錄音或組出來不同，`--clean` 不會刪。
3. **清掉**（AC-4）：`--clean` 只在驗證沒有 `✗`、考卷沒有用到不屬於任何題組的講話片段時，刪整個 `speech/mixed/slice_cache`。31 套沒有片段紀錄的舊題組用的片段也一起刪（會列出名字）：它們不在任何考卷，之後要用就整套重錄。

實測（複製到 scratchpad 的樣本：8 套題組＋2 份考卷）：

- 原本的程式重組 4 套題組，mp3 和 Marsen 的 `full.mp3` sha256 一模一樣（ffmpeg 寫到檔案時輸出是固定的），所以「mp3 雜湊相同」能當成錄音不變的證據。
- `move-slices`：8 套 ✓，考卷 17248649 ✓，考卷 10987537 △（s1-gym-0003 12/08 重錄過 t12-2，考卷是 12/06 組的）。
- `--clean` 之後：`make_audio.py --compose` 重組 s1-gym-0003、`make_exam.py` 重組考卷 17248649，mp3 sha256 和原本一樣，0 段重念；工作室 JSON 98 版全部聽得到。

## 其他文件

- `generator/README.md`：資料夾一節、〈逐句換〉、〈沿用舊題組的錄音〉、完整考卷「錄音」那一點改成新結構，加 `move-slices`。
- `generator/speech/mixed/README.md`：快取那一點。
- 根目錄 `CLAUDE.md`〈工作室〉、`generator/README.md`〈在新的 git worktree 錄音〉：worktree 不用再 symlink `slice_cache`（片段在題組資料夾，題組在 `QG_RESULTS` 指的地方）；`announce_cache` 沒有也沒關係，Kokoro 幾秒念完。

## 任務

- [x] T1：錄音程式改成片段存題組資料夾、旁白存 `announce_cache`，搬移前照讀舊池子
  - 影響：`speech/mixed/make_audio.py`、`speech/mixed/make_exam.py`、`.gitignore`
  - 驗證：`tests/test_takes.py`（對話在題組資料夾、旁白共用、搬移前錄的題組組出來一樣並自動複製、缺檔不重念）、`tests/test_mixed_audio.py`（只有旁白跨題組命中、舊池子照讀）
  - 對應：AC-1、AC-2
- [x] T2：工作室與 `slices`、`recheck` 讀片段的位置
  - 影響：`src/infrastructure/studio/qgCliWorkspace.ts`、`generator/src/takes.py`、`generator/src/studio.py`、`generator/src/recheck.py`
  - 驗證：`qgCliWorkspace.test.ts`（題組資料夾的 npy、旁白讀 `announce_cache`、對話不讀旁白池）、`test_studio.py`、`test_takes_cli.py`、`test_recheck.py`
  - 對應：AC-1、AC-2
- [x] T3：`move-slices` 指令（`--dry-run`、`--clean`），複製比雜湊、驗證 PCM 與 mp3
  - 影響：`generator/src/move_slices.py`、`generator/src/cli.py`
  - 驗證：`tests/test_move_slices.py`；scratchpad 樣本實跑（上面實測）
  - 對應：AC-3、AC-4
- [x] T4：查 `speech/kokoro/slice_cache` 有沒有用，寫結論（不刪）
  - 影響：本文件
  - 驗證：程式碼搜尋、Marsen 目錄唯讀盤點
  - 對應：AC-4
- [x] T5：文件
  - 影響：`generator/README.md`、`generator/speech/mixed/README.md`、根目錄 `CLAUDE.md`
  - 驗證：人工讀
  - 對應：AC-1、AC-3
- [ ] T6：Marsen 在自己目錄跑 `move-slices`（見 PR 說明）
  - 影響：Marsen 的 `generator/results/sets/*/audio/`、`speech/mixed/`
  - 驗證：指令印出的 ✓／△／✗
  - 對應：AC-3、AC-4

### 產出前對照

- 未被任務負責的 AC：無
- 對不到 AC 的任務：無

## 待釐清

- [ ] 3 份成品比題組舊的考卷（10987537、43452687、85085672）要不要重組、重新上傳：和本案無關，由 Marsen 決定
- [ ] `speech/kokoro/slice_cache`、`speech/kokoro/make_audio.py`（`--speech kokoro`）要不要整個拿掉：另開 PBI 再決定
