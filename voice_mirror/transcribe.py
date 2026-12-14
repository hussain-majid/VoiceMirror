"""Speech-to-text: Faster-Whisper, auto Hindi/English, translate to English."""
import numpy as np
import torch
from faster_whisper import WhisperModel

from .config import SAMPLE_RATE, WHISPER_DEVICE, WHISPER_MODEL


class Transcriber:
    def __init__(self):
        device = "cuda" if (WHISPER_DEVICE == "auto" and torch.cuda.is_available()) else "cpu"
        compute = "float16" if device == "cuda" else "int8"
        print(f"Loading Whisper {WHISPER_MODEL} on {device} ({compute}) ...")
        self.model = WhisperModel(WHISPER_MODEL, device=device, compute_type=compute)

    def transcribe_to_english(self, audio: np.ndarray) -> tuple[str, str]:
        """Return (english_text, detected_language). Empty text = nothing heard."""
        audio = audio.astype(np.float32)
        segments, info = self.model.transcribe(
            audio,
            language=None,          # auto-detect Hindi / English
            task="translate",       # translate whatever was said into English
            vad_filter=True,
            beam_size=5,
        )
        text = " ".join(s.text.strip() for s in segments).strip()
        return text, info.language or "?"
