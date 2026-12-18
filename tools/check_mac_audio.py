"""Exercise the installed RVC v2 inference path without downloading voice models."""

import subprocess
import tempfile
from pathlib import Path

import sounddevice
import soundfile
import torch
from infer_rvc_python import BaseLoader
from infer_rvc_python.lib.infer_pack.models import SynthesizerTrnMs768NSFsid
from qwen_tts import Qwen3TTSModel


def main():
    print("Torch", torch.__version__, Qwen3TTSModel.__name__, BaseLoader.__name__)
    print(sounddevice.query_devices())
    torch.manual_seed(1)
    torch.set_num_threads(1)
    # Small random weights exercise the same pitch-conditioned generator used by
    # real voices. No user audio or third-party checkpoints enter the build.
    model = SynthesizerTrnMs768NSFsid(
        spec_channels=513,
        segment_size=32,
        inter_channels=16,
        hidden_channels=16,
        filter_channels=32,
        n_heads=2,
        n_layers=2,
        kernel_size=3,
        p_dropout=0.0,
        resblock="1",
        resblock_kernel_sizes=[3],
        resblock_dilation_sizes=[[1, 3, 5]],
        upsample_rates=[10, 8, 2, 2],
        upsample_initial_channel=64,
        upsample_kernel_sizes=[16, 16, 4, 4],
        spk_embed_dim=1,
        gin_channels=16,
        sr=32000,
        is_half=False,
    ).eval()
    with torch.no_grad():
        wav = model.infer(
            torch.randn(1, 20, 768),
            torch.tensor([20]),
            torch.full((1, 20), 100),
            torch.full((1, 20), 220.0),
            torch.tensor([0]),
        )[0]
    if wav.numel() != 6400 or not torch.isfinite(wav).all() or not wav.abs().max():
        raise RuntimeError("Invalid RVC output")
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "RVC sample.wav"
        dest = Path(tmp) / "resampled.wav"
        soundfile.write(source, wav.flatten().numpy(), 32000)
        subprocess.run(["sox", str(source), "-r", "16000", str(dest)], check=True)
        result = soundfile.info(dest)
        if result.frames != 3200 or result.samplerate != 16000:
            raise RuntimeError("Invalid SoX output")
    print("RVC produced 6,400 samples and SoX resampled to 3,200.")


if __name__ == "__main__":
    main()
