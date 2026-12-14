"""Qwen3-TTS zero-shot + RVC v2 — load once, generate many lines.

Same models as the Colab notebook. Loading takes a while on first run
(model downloads); later runs use the HF cache.
Works for any character in characters.py — pass agent="omen", "jett", etc.
"""
import torch
import soundfile as sf
from pathlib import Path

from .config import INDEX_INFLUENCE, PITCH_SHIFT, TTS_MODEL, agent_paths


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
        self.agent = agent
        paths = agent_paths(agent)
        self.ref_audio = paths["ref_audio"]
        self.ref_text_file = paths["ref_text"]
        self.rvc_model = paths["rvc_model"]
        self.rvc_index = paths["rvc_index"]
        if not self.ref_audio.exists():
            raise FileNotFoundError(
                f"No assets for '{agent}'. Run: python download_assets.py --agent {agent}"
            )
        self.device = "cuda:0" if torch.cuda.is_available() else "cpu"
        print(f"Loading {TTS_MODEL} on {self.device} ...")
        from qwen_tts import Qwen3TTSModel

        self.tts = Qwen3TTSModel.from_pretrained(
            TTS_MODEL,
            device_map=self.device,
            dtype=torch.float32,
            attn_implementation="sdpa",
            # CRITICAL (v0.1.13): with device_map set, transformers loads
            # with meta-device init (low_cpu_mem_usage=True). Any submodule
            # whose weights are not in the checkpoint — e.g. parts of the
            # speech tokenizer loaded lazily during generate — stays a
            # META tensor, and the first .to() on it crashes generate with:
            #   "Cannot copy out of meta tensor; no data!
            #    Please use torch.nn.Module.to_empty() instead of
            #    torch.nn.Module.to() ..."
            # (Seen on Mac, torch 2.15 + transformers 4.57, at Test Voice.)
            # low_cpu_mem_usage=False loads real weights straight onto
            # the device, no meta tensors anywhere. This kwarg is also
            # forwarded to the speech tokenizer's own from_pretrained.
            low_cpu_mem_usage=False,
        )
        # Fail loudly at load time (not at first Test) if anything is
        # still a meta tensor after loading.
        _meta = [n for n, p in self.tts.model.named_parameters() if p.is_meta]
        _meta += [n for n, b in self.tts.model.named_buffers() if b.is_meta]
        if _meta:
            raise RuntimeError(
                f"Qwen model still has meta tensors after load: {_meta[:5]}. "
                "Generation would crash — check low_cpu_mem_usage/device_map."
            )
        ref_text = self.ref_text_file.read_text(encoding="utf-8").strip()
        self.voice_prompt = self.tts.create_voice_clone_prompt(
            ref_audio=str(self.ref_audio),
            ref_text=ref_text,
            x_vector_only_mode=False,
        )
        print("Loading RVC v2 converter ...")
        _patch_rvc_hubert()
        from infer_rvc_python import BaseLoader

        self.rvc = BaseLoader(
            only_cpu=(self.device == "cpu"),
            hubert_path=None,
            rmvpe_path=None,
        )
        idx = str(self.rvc_index) if self.rvc_index.exists() else ""
        self.rvc.apply_conf(
            tag=agent,
            file_model=str(self.rvc_model),
            pitch_algo="rmvpe+",
            pitch_lvl=PITCH_SHIFT,
            file_index=idx,
            index_influence=INDEX_INFLUENCE if idx else 0.0,
            respiration_median_filtering=3,
            envelope_ratio=0.25,
            consonant_breath_protection=0.33,
        )
        print(f"Both models loaded and ready for {agent}!")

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
