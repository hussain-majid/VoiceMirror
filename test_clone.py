"""VoiceMirror — generic zero-shot clone test (Test Subject 001).

Give it ANY voice sample and it speaks 3 test lines in that voice.
No training, no RVC model needed — Qwen3-TTS copies the voice from the sample.

Usage:
    .venv/bin/python test_clone.py \
        --sample samples/test001_sample.wav \
        --ref-text "exact words spoken in the sample" \
        --out outputs/test001

The sample should be 5-10 seconds, clean, one speaker, no music.
The ref text must match the sample word for word — that is what makes
the clone accurate.
"""
import argparse
from pathlib import Path

import soundfile as sf
import torch


TEST_LINES = [
    "Oi, they're rushing A site! Drop a smoke right now, yeah?",
    "No way you just clutched that, you absolute legend!",
    "Hold on, hold on, I've got my ult ready — don't die on me yet.",
]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sample", required=True, help="5-10s WAV/MP3 sample of the voice")
    ap.add_argument("--ref-text", required=True, help="exact transcript of the sample")
    ap.add_argument("--out", default="outputs/test001")
    ap.add_argument("--model", default="Qwen/Qwen3-TTS-12Hz-0.6B-Base")
    args = ap.parse_args()

    device = "cuda:0" if torch.cuda.is_available() else "cpu"
    print(f"Using device: {device}")

    from qwen_tts import Qwen3TTSModel

    print(f"Loading {args.model} on {device} ...")
    tts = Qwen3TTSModel.from_pretrained(
        args.model, device_map=device, dtype=torch.float32, attn_implementation="sdpa"
    )
    prompt = tts.create_voice_clone_prompt(
        ref_audio=args.sample, ref_text=args.ref_text, x_vector_only_mode=False
    )
    print("Voice prompt ready. Generating test lines...")

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    for i, line in enumerate(TEST_LINES):
        wavs, sr = tts.generate_voice_clone(
            text=line, language="English", voice_clone_prompt=prompt
        )
        path = out / f"clone_{i}.wav"
        sf.write(path, wavs[0], sr)
        print(f"[{i+1}/3] {line}")
        print(f"      -> {path}")

    print(f"Done. Listen to the files in {out}/ and score them in TEST_SUBJECT.md")


if __name__ == "__main__":
    main()
