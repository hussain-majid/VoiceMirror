"""Speech-to-text: Faster-Whisper, auto Hindi/English, translate to English."""
import numpy as np
import torch
from faster_whisper import WhisperModel

from .config import SAMPLE_RATE, WHISPER_DEVICE, WHISPER_MODEL, cuda_vram_gb


class Transcriber:
    def __init__(self):
        # Apple Silicon GPU (MPS) first on a Mac — ctranslate2's MPS
        # backend is ~2x faster than CPU; fall back to CPU if it fails.
        # CUDA OOM fix (2026-12-15): on GPUs with < 6 GB VRAM (e.g. a
        # 4 GB GTX 1650, 3.63 GiB) Whisper stays on CPU (int8) — it is
        # already fast on CPU and saves ~1 GB of VRAM for Qwen3-TTS,
        # which is the one model that needs the GPU. An explicit
        # WHISPER_DEVICE ("cuda"/"mps"/"cpu") is still respected.
        vram_gb = cuda_vram_gb()
        if WHISPER_DEVICE == "auto" and torch.cuda.is_available() and vram_gb >= 6.0:
            device, compute = "cuda", "float16"
        elif WHISPER_DEVICE == "auto" and torch.backends.mps.is_available():
            device, compute = "mps", "float16"
        elif WHISPER_DEVICE != "auto":
            device = WHISPER_DEVICE
            compute = "float16" if device in ("cuda", "mps") else "int8"
        else:
            device, compute = "cpu", "int8"
        if vram_gb:
            print(f"Whisper: GPU VRAM {vram_gb:.2f} GiB — "
                  f"{'CUDA' if device == 'cuda' else 'CPU (saving VRAM for Qwen)'}")
        print(f"Loading Whisper {WHISPER_MODEL} on {device} ({compute}) ...")
        try:
            self.model = WhisperModel(WHISPER_MODEL, device=device, compute_type=compute)
        except Exception as e:  # noqa: BLE001
            print(f"Whisper {device} failed ({e}), falling back to cpu (int8)")
            self.model = WhisperModel(WHISPER_MODEL, device="cpu", compute_type="int8")

    def transcribe_to_english(self, audio: np.ndarray) -> tuple[str, str]:
        """Return (english_text, detected_language). Empty text = nothing heard."""
        audio = audio.astype(np.float32)
        segments, info = self.model.transcribe(
            audio,
            language=None,          # auto-detect Hindi / English
            task="translate",       # translate whatever was said into English
            vad_filter=True,
            beam_size=1,  # was 5 — beam 1 is much faster, barely less accurate
        )
        text = " ".join(s.text.strip() for s in segments).strip()
        return text, info.language or "?"
