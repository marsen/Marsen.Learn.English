# 混用模型語音提供者（預設）

`make_audio.py` 讀題組的 `script.json`、`paper.json`、選角（有 `voice.json` 就用它，沒有就用 `skeleton.json` 的 `cast`），輸出 `audio/full.mp3`、`audio/timing.json`、`audio/speech_check.json`。
由 `uv run python -m src speak <set>` 呼叫（工作目錄為本資料夾）。

- 每個聲音照 `content/voices.json` 的 `engine` 分派：`kokoro`（Kokoro）、`breeze`（Breeze TTS 2）、`higgs`（Higgs Audio v3）。新模型用 `speech/voices/` 的參考錄音仿聲。
- 拼字整串一次念，由該角色自己的聲音念。
- 每段念完用 Whisper large-v3 聽：漏字超過 15%，或語速超出每分鐘 85～310 字（#348 下限從 100 放寬、上限從 260 放寬到 285，2026-12-14 再放寬到 310），就換亂數種子重念，最多 3 次。拼字只比對字母。Kokoro 念的段落不重念，語速只記錄、不算沒過（Kokoro 的語速固定，已確認可以）。#373 起對話、演講不選 Kokoro，Kokoro 只念旁白；舊題組的 Kokoro 角色用 `python -m src revoice <題組> --no-kokoro` 換掉。結果寫在 `speech_check.json`，最後一行是還沒過的段數。
- 一句一片（#291）：每一句、拼字、旁白各自一片，有固定編號，版本記在 `audio/takes.json`；`--retake <片段編號>`、`--pick <片段編號> <N>`、`--compose` 只重錄一片、選版本、照紀錄重組（由 `python -m src retake／pick` 呼叫，見主 README〈逐句換〉）。沒有 `takes.json` 的舊題組合成完整考卷時照舊把幾句併成 230 字一段，只有舊池子 `slice_cache/` 還在時對得上。
- 一次只載入一個模型。合成好的片段存在題組資料夾 `audio/takes/<片段編號>/<n>.npy`；只有旁白（播報員念的固定句子）共用，存在 `announce_cache/`（不進版控）。重跑時已有的不再合成（同一套題組裡念過同一句話也算）。認的是 `Segment.key`：模型、聲音、念的文字，以及會影響聲音的設定（Kokoro 的語速、Breeze/Higgs 的參數、參考錄音的內容）；這些改了就會重念。#330 之前的共用池 `slice_cache/` 只讀，用 `python -m src move-slices` 搬進題組資料夾後清掉（見主 README〈錄音放哪〉）。

只能在 Apple Silicon 的 Mac 上跑。一題約 10 分鐘，第一次跑要下載約 20 GB 的模型。

## 準備

```bash
cd speech/mixed
uv venv .venv --python 3.12
uv pip install --python .venv/bin/python -r requirements.txt   # 已經裝過的環境，#348 加了 cmudict（錄音檢查的同音字比發音），要再跑一次
```

- Kokoro 的模型檔沿用 `speech/kokoro/models/`（見 `speech/kokoro/README.md`）
- 系統需有 `ffmpeg`
- 預設用 `speech/mixed/.venv/bin/python`；要用別的 Python，設 `QG_MIXED_PYTHON`
- 要改用舊的 Kokoro：`speak <set> --speech kokoro`
