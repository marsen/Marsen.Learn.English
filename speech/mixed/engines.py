"""各語音模型的接法。每個引擎提供 say(text, voice, seed) -> numpy 音訊（24 kHz）。
一次只載入一個模型（Breeze、Higgs 各要 8～10 GB），用完呼叫 close() 釋放。"""
import gc
import hashlib
from functools import lru_cache
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
VOICE_DIR = ROOT / "speech" / "voices"
KOKORO_MODELS = ROOT / "speech" / "kokoro" / "models"
SR = 24000


class Kokoro:
    name = "kokoro"

    def __init__(self):
        from kokoro_onnx import Kokoro as K
        self.k = K(str(KOKORO_MODELS / "kokoro-v1.0.onnx"), str(KOKORO_MODELS / "voices-v1.0.bin"))

    @staticmethod
    def speed_of(voice):
        return voice.get("speed") or (0.92 if voice.get("role") == "announcer" else 0.95)

    @classmethod
    def settings(cls, voice):
        """會影響念出來的聲音的設定；改了，錄音快取就不能再用。"""
        return {"speed": cls.speed_of(voice), "lang": voice["accent"].lower()}

    def say(self, text, voice, seed=0):
        s, sr = self.k.create(text, voice=voice["id"], speed=self.speed_of(voice), lang=voice["accent"].lower())
        assert sr == SR, sr
        return s.astype(np.float32)

    def close(self):
        self.k = None


@lru_cache(maxsize=None)
def ref_hash(ref):
    """參考錄音和逐字稿的指紋：換了參考錄音，錄音快取就不能再用。"""
    h = hashlib.sha1()
    for f in (VOICE_DIR / f"{ref}.wav", VOICE_DIR / f"{ref}.txt"):
        h.update(f.read_bytes())
    return h.hexdigest()[:16]


class Mlx:
    """Breeze、Higgs：用參考錄音仿聲。"""
    repo, extra = None, {}

    @classmethod
    def settings(cls, voice):
        """會影響念出來的聲音的設定；改了，錄音快取就不能再用。"""
        return {"repo": cls.repo, **cls.extra, "ref": ref_hash(voice["ref"])}

    def __init__(self):
        from mlx_audio.tts.utils import load_model
        self.m = load_model(self.repo)

    def say(self, text, voice, seed=0):
        import mlx.core as mx
        mx.random.seed(seed)
        ref = VOICE_DIR / voice["ref"]
        parts = []
        for r in self.m.generate(text=text, ref_audio=str(ref.with_suffix(".wav")), ref_text=ref.with_suffix(".txt").read_text().strip(), **self.extra):
            assert r.sample_rate == SR, r.sample_rate
            parts.append(np.array(r.audio, dtype=np.float32).reshape(-1))
        mx.clear_cache()
        return np.concatenate(parts) if parts else np.zeros(0, np.float32)

    def close(self):
        import mlx.core as mx
        self.m = None
        gc.collect()
        mx.clear_cache()


class Breeze(Mlx):
    name, repo, extra = "breeze", "mlx-community/Breeze-TTS-2-mlx", {"cfg_scale": 4, "max_tokens": 1500}


class Higgs(Mlx):
    name, repo, extra = "higgs", "bosonai/higgs-audio-v3-tts-4b", {"temperature": 1.0, "max_new_tokens": 2048}


ENGINES = {c.name: c for c in (Kokoro, Breeze, Higgs)}
ORDER = ["kokoro", "breeze", "higgs"]      # 先跑最輕的
