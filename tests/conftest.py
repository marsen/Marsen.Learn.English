"""共用 fixture：fake 是假的 claude 指令（見 fake_claude.py），test_auto、test_usage 都用。"""
import json
import stat
import sys
from pathlib import Path

import pytest

FAKE = Path(__file__).resolve().parent / "fake_claude.py"


@pytest.fixture
def fake(tmp_path, monkeypatch):
    exe = tmp_path / "bin" / "claude"
    exe.parent.mkdir()
    exe.write_text(f"#!/bin/sh\nexec {sys.executable} {FAKE} \"$@\"\n")
    exe.chmod(exe.stat().st_mode | stat.S_IEXEC)
    log = tmp_path / "calls.jsonl"

    class Fake:
        def queue(self, *items):
            monkeypatch.setenv("FAKE_QUEUE", json.dumps([str(i) for i in items]))
            monkeypatch.setenv("FAKE_STATE", str(tmp_path / "state"))
            (tmp_path / "state").unlink(missing_ok=True)

        def calls(self):
            return [json.loads(l) for l in log.read_text().splitlines()] if log.exists() else []

    monkeypatch.setenv("QG_CLAUDE_BIN", str(exe))
    monkeypatch.setenv("FAKE_LOG", str(log))
    return Fake()
