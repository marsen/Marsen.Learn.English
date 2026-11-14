# Kokoro 語音提供者

`make_audio.py` 讀題組的 `script.json`、`paper.json`，輸出 `audio/full.mp3` 與 `audio/timing.json`。分段、停頓、時間軸和念法在 `speech/common/`。預設的語音提供者已改成 `speech/mixed/`，要用 Kokoro 時加 `--speech kokoro`。
由 `uv run python -m src speak <set>` 呼叫（工作目錄為本資料夾）。

準備：
- Python 3.10+，安裝 `kokoro-onnx`、`soundfile`、`numpy`、`faster-whisper`（只在加 `--asr` 時需要）、系統需有 `ffmpeg`
- 把 Kokoro 模型檔放進本資料夾的 `models/`（不進版控）
- `QG_PYTHON=/path/to/venv/bin/python` 指定 Python（預設用執行這個專案的那個 Python）
