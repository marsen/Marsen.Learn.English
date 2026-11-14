"""花時間的步驟要邊跑邊顯示進度（錄音一句一句、等 claude 回覆），不是跑完才一次印。"""
import sys

import pytest

from src.providers.speech.kokoro import create_kokoro_provider


def fake_engine(tmp_path, body):
    (tmp_path / "make_audio.py").write_text(body, encoding="utf-8")
    return tmp_path


def synth(provider, tmp_path):
    return provider["synthesize"](set_dir=tmp_path, out_dir=tmp_path / "audio")


def test_speech_progress_is_forwarded_line_by_line(tmp_path, capsys):
    engine = fake_engine(tmp_path, "import time\nfor i in range(3):\n    print('  [%d/3] A：hello' % (i + 1), flush=True)\n")
    out = synth(create_kokoro_provider(python=sys.executable, engine_dir=engine), tmp_path)
    err = capsys.readouterr().err
    assert "[1/3]" in err and "[3/3]" in err and out["audio_path"].name == "full.mp3"


def test_speech_failure_reports_the_last_lines(tmp_path, capsys):
    engine = fake_engine(tmp_path, "print('載入模型')\nraise SystemExit('缺 ffmpeg')\n")
    with pytest.raises(RuntimeError) as e:
        synth(create_kokoro_provider(python=sys.executable, engine_dir=engine), tmp_path)
    assert "結束碼" in str(e.value) and "缺 ffmpeg" in str(e.value)


def test_real_engine_prints_progress_per_sentence():
    from pathlib import Path
    src = (Path(__file__).resolve().parent.parent / "speech" / "kokoro" / "make_audio.py").read_text(encoding="utf-8")
    assert "載入 Kokoro 模型" in src
    common = (Path(__file__).resolve().parent.parent / "speech" / "common" / "timeline.py").read_text(encoding="utf-8")
    assert "[%d/%d]" in common and "ffmpeg）" in common


def test_mixed_provider_always_checks_and_runs_in_its_own_folder(tmp_path, capsys):
    from src.providers.speech import DEFAULT_SPEECH
    from src.providers.speech.mixed import create_mixed_provider
    engine = fake_engine(tmp_path, "import os, sys\nprint('cwd', os.getcwd(), 'args', ' '.join(sys.argv[1:]), flush=True)\n")
    out = synth(create_mixed_provider(python=sys.executable, engine_dir=engine), tmp_path)
    assert str(tmp_path) in out["log"] and "--no-asr" not in out["log"] and DEFAULT_SPEECH == "mixed"
    capsys.readouterr()
