"""Mic capture + simple silence-based sentence chunking.

Keeps the prototype dependency-free (no webrtcvad): it records in small
chunks, measures RMS energy, and ends a sentence after SILENCE_SECONDS of
quiet following at least MIN_SPEECH_SECONDS of speech.
"""
import queue
import threading

import numpy as np
import sounddevice as sd

from .config import (
    MAX_SPEECH_SECONDS,
    MIN_SPEECH_SECONDS,
    SAMPLE_RATE,
    SILENCE_RMS,
    SILENCE_SECONDS,
)


class MicListener:
    def __init__(self, on_sentence, sample_rate=SAMPLE_RATE, device=None):
        self.device = device
        self.level = 0.0
        self.on_sentence = on_sentence
        self.sample_rate = sample_rate
        self._running = False
        self._thread = None
        self._q: queue.Queue[np.ndarray] = queue.Queue()

    def _callback(self, indata, frames, time, status):
        if status:
            print("Mic status:", status)
        self._q.put(indata[:, 0].copy())

    def start(self):
        if self._running:
            return
        self._stream = sd.InputStream(
            device=self.device,
            samplerate=self.sample_rate,
            channels=1,
            dtype="float32",
            callback=self._callback,
            blocksize=1024,
        )
        try:
            self._stream.start()
            self._running = True
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()
        except Exception:
            self._running = False
            self._stream.close()
            raise

    def stop(self):
        self._running = False
        try:
            self._stream.stop()
            self._stream.close()
        except Exception:
            pass

    def _loop(self):
        buf: list[np.ndarray] = []
        speaking = False
        silence_len = 0.0
        chunk_sec = 1024 / self.sample_rate
        while self._running:
            try:
                chunk = self._q.get(timeout=0.2)
            except queue.Empty:
                continue
            rms = float(np.sqrt(np.mean(chunk**2))) if len(chunk) else 0.0
            self.level = rms
            if rms > SILENCE_RMS:
                speaking = True
                silence_len = 0.0
                buf.append(chunk)
            elif speaking:
                silence_len += chunk_sec
                buf.append(chunk)
                if silence_len >= SILENCE_SECONDS:
                    audio = np.concatenate(buf) if buf else np.array([], dtype=np.float32)
                    dur = len(audio) / self.sample_rate
                    buf, speaking, silence_len = [], False, 0.0
                    if MIN_SPEECH_SECONDS <= dur <= MAX_SPEECH_SECONDS:
                        self.on_sentence(audio)
            # else: silence before speech — discard
            if buf and len(buf) * chunk_sec > MAX_SPEECH_SECONDS:
                audio = np.concatenate(buf)
                buf, speaking, silence_len = [], False, 0.0
                self.on_sentence(audio)
