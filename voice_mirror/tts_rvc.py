"""Qwen3-TTS zero-shot + RVC v2 — load once, generate many lines.

Same models as the Colab notebook. Loading takes a while on first run
(model downloads); later runs use the HF cache.
Works for any character in characters.py — pass agent="omen", "jett", etc.
"""
import os

# Must be set BEFORE torch is imported.
# MPS fallback: any Metal op PyTorch can't run falls back to CPU instead
# of crashing the whole generate.
os.environ.setdefault("PYTORCH_ENABLE_MPS_FALLBACK", "1")
# torch 2.6+ defaults torch.load to weights_only=True, which breaks old
# RVC .pth checkpoints. This env var restores the old behaviour for
# callsites (like infer-rvc-python) that don't set weights_only explicitly.
os.environ.setdefault("TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD", "1")

import numpy as np
import torch
import soundfile as sf
from pathlib import Path

from .config import INDEX_INFLUENCE, PITCH_SHIFT, TTS_MODEL, agent_paths, cuda_vram_gb


def _patch_numpy_compat():
    """numpy 2.x removed np.int / np.float / np.bool, but infer-rvc-python
    still uses np.int (root_pipe.py). Restore the aliases so RVC doesn't
    crash with AttributeError on numpy 2."""
    for name, val in (("int", int), ("float", float), ("bool", bool),
                      ("object", object), ("str", str)):
        if not hasattr(np, name):
            setattr(np, name, val)


def _patch_rvc_hubert():
    """Load HuBERT with low_cpu_mem_usage=False to avoid meta-tensor .to() crash.

    Root cause (v0.1.13 follow-up): the crash is NOT in Qwen — it is inside
    infer-rvc-python, which lazily loads HuBERT (r3gm/hubert_base) on the
    FIRST speak() call. Its FairseqHubertWrapper calls
    HubertModelWithFinalProj.from_pretrained("r3gm/hubert_base") with no
    low_cpu_mem_usage=False, so (accelerate installed by qwen-tts makes
    transformers default to meta-device init) the model loads with meta
    tensors — and load_hu_bert() then immediately calls
    hubert_model.to(config.device), which raises:
        "Cannot copy out of meta tensor; no data!"
    Patch the wrapper's __init__ once, before BaseLoader is created, so
    HuBERT initialises directly on CPU/CUDA with real tensors.
    """
    import infer_rvc_python.main as rvc_main

    _patch_numpy_compat()
    if getattr(rvc_main, "_voicemirror_patched", False):
        return

    def _patched_init(self, model_path_or_name="r3gm/hubert_base"):
        torch.nn.Module.__init__(self)
        try:
            self.model = rvc_main.HubertModelWithFinalProj.from_pretrained(
                model_path_or_name, low_cpu_mem_usage=False
            )
        except Exception:
            self.model = rvc_main.HubertModel.from_pretrained(
                model_path_or_name, low_cpu_mem_usage=False
            )

    rvc_main.FairseqHubertWrapper.__init__ = _patched_init
    rvc_main._voicemirror_patched = True


class CloveVoice:
    """Kept name for backwards compat — this is now the generic VoiceMirror voice."""

    def __init__(self, agent: str = "clove"):
        if not agent_paths(agent)["ref_audio"].exists():
            raise FileNotFoundError(
                f"No assets for '{agent}'. Run: python download_assets.py --agent {agent}"
            )
        # Device: NVIDIA GPU > Apple Silicon GPU (MPS) > CPU.
        # Old code only checked torch.cuda, so a Mac mini ran everything
        # on CPU (0% GPU). MPS uses float16; CPU uses float32.
        # CUDA OOM fix (2026-12-15): on a 4 GB GPU (GTX 1650 = 3.63 GiB)
        # Qwen3-TTS fp16 alone takes ~1.2 GB. Whisper (~0.7-1 GB) and
        # RVC/HuBERT (~1 GB) on the same card push it over the edge, so
        # on GPUs with < 6 GB VRAM only Qwen gets the GPU — RVC stays
        # on CPU (see rvc_cpu below). Qwen was already fp16 here; the
        # OOM came from all three models sharing one small GPU at once.
        vram_gb = cuda_vram_gb()
        if torch.cuda.is_available() and vram_gb >= 3.0:
            self.device = "cuda:0"
            # Qwen can overflow float16 during sampling on small CUDA cards.
            # BF16 keeps the same memory footprint with a wider exponent range.
            tts_dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
        elif torch.backends.mps.is_available():
            self.device = "mps"
            tts_dtype = torch.float16
        else:
            self.device = "cpu"
            tts_dtype = torch.float32
        if vram_gb:
            print(f"GPU VRAM: {vram_gb:.2f} GiB")
        print(f"Loading {TTS_MODEL} on {self.device} ({tts_dtype}) ...")
        from qwen_tts import Qwen3TTSModel

        self.tts = Qwen3TTSModel.from_pretrained(
            TTS_MODEL,
            device_map=self.device,
            dtype=tts_dtype,
            attn_implementation="sdpa",
        )
        # NOTE: do NOT add low_cpu_mem_usage=False here — transformers
        # raises ValueError("Passing along a `device_map` requires
        # `low_cpu_mem_usage=True`") when both are given. Qwen loaded and
        # generated fine with device_map alone; the meta-tensor crash was
        # only in RVC's HuBERT loader, fixed by _patch_rvc_hubert() below.
        # Fail loudly at load time (not at first Test) if anything is
        # still a meta tensor after loading.
        _meta = [n for n, p in self.tts.model.named_parameters() if p.is_meta]
        _meta += [n for n, b in self.tts.model.named_buffers() if b.is_meta]
        if _meta:
            raise RuntimeError(
                f"Qwen model still has meta tensors after load: {_meta[:5]}. "
                "Generation would crash — check low_cpu_mem_usage/device_map."
            )
        self.select_voice(agent)
        print("Loading RVC v2 converter ...")
        _patch_rvc_hubert()
        from infer_rvc_python import BaseLoader

        # On 4 GB GPUs, Qwen fp16 uses ~2 GB at peak; keep RVC on CPU
        # to avoid OOM (RVC on CPU is slower per line, but it runs).
        rvc_cpu = (self.device == "cpu") or (
            self.device.startswith("cuda") and vram_gb < 6.0
        )
        print(f"RVC on {'CPU' if rvc_cpu else 'GPU'}"
              f"{' — < 6 GB VRAM, saving GPU for Qwen' if rvc_cpu and vram_gb else ''}")
        self.rvc = BaseLoader(
            only_cpu=rvc_cpu,
            hubert_path=None,
            rmvpe_path=None,
            # Load HuBERT + RMVPE up front on the right device (MPS on Mac)
            # instead of lazily on the first speak() call.
            preload_models=True,
        )
        # NOTE: on MPS, infer-rvc-python runs RVC in half precision
        # (is_half=True) by default — fastest. If the RVC output sounds
        # like static / NaNs on a Mac, uncomment the next line to force
        # float32 on MPS:  self.rvc.config.is_half = False
        self.configure(PITCH_SHIFT, INDEX_INFLUENCE)
        print(f"Both models loaded and ready for {agent}!")

    def select_voice(self, agent: str):
        """Only the prompt and converter weights change between characters."""
        paths = agent_paths(agent)
        prompt = self.tts.create_voice_clone_prompt(
            ref_audio=str(paths["ref_audio"]),
            ref_text=paths["ref_text"].read_text(encoding="utf-8").strip(),
            x_vector_only_mode=False,
        )
        # Publish only after successful prompt creation. A failed switch
        # leaves the previous speaker usable.
        self.agent = agent
        self.ref_audio = paths["ref_audio"]
        self.ref_text_file = paths["ref_text"]
        self.rvc_model = paths["rvc_model"]
        self.rvc_index = paths["rvc_index"]
        self.voice_prompt = prompt

    def configure(self, pitch: int, influence: float):
        """Refresh the RVC configuration without rebuilding Qwen or HuBERT."""
        has_index = self.rvc_index.is_file() and self.rvc_index.stat().st_size > 0
        idx = str(self.rvc_index) if has_index else ""
        self.rvc.apply_conf(
            tag=self.agent,
            file_model=str(self.rvc_model),
            pitch_algo="rmvpe+",
            pitch_lvl=pitch,
            file_index=idx,
            index_influence=influence if idx else 0.0,
            respiration_median_filtering=3,
            envelope_ratio=0.25,
            consonant_breath_protection=0.33,
        )

    def speak(self, text: str, out_dir: Path, tag: str = "out") -> tuple[Path, int]:
        """Generate one line in the character's voice. Returns (wav_path, sample_rate)."""
        out_dir.mkdir(parents=True, exist_ok=True)
        raw_wav = out_dir / f"{self.agent}_tts_{tag}.wav"
        rvc_wav = out_dir / f"{self.agent}_rvc_{tag}.wav"

        wavs, sr = self.tts.generate_voice_clone(
            text=text,
            language="English",
            voice_clone_prompt=self.voice_prompt,
        )
        sf.write(raw_wav, wavs[0], sr)

        audio_rvc, sr_rvc = self.rvc.generate_from_cache(
            audio_data=str(raw_wav), tag=self.agent
        )
        sf.write(rvc_wav, audio_rvc, sr_rvc)
        return rvc_wav, sr_rvc
