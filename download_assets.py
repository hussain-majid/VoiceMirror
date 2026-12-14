"""Download a character's reference clip + RVC model.

Usage:
    python download_assets.py --agent clove
    python download_assets.py --agent omen --ref-text "They fear death, they should fear so much more than that."

Without --ref-text it picks a clean 4.5-7s clip closest to 5.5s, like the
Colab notebook. With --ref-text it searches the dataset for that exact line.

Outputs in ./assets/:
    <agent>_ref_24k.wav   ~5.5s clean clip, 24 kHz mono (Qwen zero-shot prompt)
    <agent>_ref_text.txt  the transcript of that clip
    <agent>.pth           RVC v2 model
    <agent>.index         RVC index (if the repo has one — 17 of 26 agents)
"""
import argparse
import zipfile
from pathlib import Path

import librosa
import numpy as np
import soundfile as sf
from huggingface_hub import HfApi, hf_hub_download

from characters import get_character, rvc_files
from voice_mirror.config import ASSETS_DIR, REF_DATASET, RVC_REPO


def download_ref_clip(agent: str, target_text: str | None = None):
    _id, _name, zip_name, _folder, _has_idx, _style = get_character(agent)
    zpath = hf_hub_download(repo_id=REF_DATASET, filename=zip_name, repo_type="dataset")
    raw_dir = ASSETS_DIR / f"{agent}_ref_tmp"
    with zipfile.ZipFile(zpath) as zf:
        zf.extractall(raw_dir)
    meta = next(raw_dir.rglob("metadata.csv"))
    wav_root = meta.parent / "wavs"
    best = None
    if target_text:
        needle = target_text.lower()
        for line in meta.read_text(encoding="utf-8").splitlines():
            if "|" not in line:
                continue
            cid, txt = line.split("|", 1)
            if "|" in txt:
                continue
            clean = txt.strip().strip('"')
            if needle in clean.lower():
                wpath = wav_root / f"{cid.strip()}.wav"
                if wpath.exists():
                    audio, sr = sf.read(wpath)
                    best = (len(audio) / sr, wpath, clean)
                    print(f"Found chosen line: {clean} ({best[0]:.2f}s)")
                    break
        if best is None:
            print(f"Chosen line not found for {agent}, falling back to auto-pick")
    if best is None:
        for line in meta.read_text(encoding="utf-8").splitlines():
            if "|" not in line:
                continue
            cid, txt = line.split("|", 1)
            if "|" in txt:
                continue
            wpath = wav_root / f"{cid.strip()}.wav"
            if not wpath.exists():
                continue
            audio, sr = sf.read(wpath)
            dur = len(audio) / sr
            if 4.5 <= dur <= 7.0:
                if best is None or abs(dur - 5.5) < abs(best[0] - 5.5):
                    best = (dur, wpath, txt.strip().strip('"'))
    assert best is not None, f"No suitable clip found in {zip_name}"
    dur, ref_wav_in, ref_text = best
    audio, sr = sf.read(ref_wav_in)
    if audio.ndim > 1:
        audio = audio.mean(axis=1)
    out = ASSETS_DIR / f"{agent}_ref_24k.wav"
    sf.write(out, librosa.resample(audio.astype(np.float32), orig_sr=sr, target_sr=24000), 24000, subtype="PCM_16")
    (ASSETS_DIR / f"{agent}_ref_text.txt").write_text(ref_text, encoding="utf-8")
    print(f"Reference clip ({dur:.2f}s): {ref_text}")
    print(f"Saved: {out}")
    return out, ref_text


def download_rvc(agent: str):
    pth_file, idx_file = rvc_files(agent)
    print(f"RVC files for {agent}: {pth_file}, {idx_file or '(no index)'}")
    pth = Path(hf_hub_download(repo_id=RVC_REPO, filename=pth_file, repo_type="model"))
    dest_pth = ASSETS_DIR / f"{agent}.pth"
    dest_pth.write_bytes(pth.read_bytes())
    dest_idx = None
    if idx_file:
        idx = Path(hf_hub_download(repo_id=RVC_REPO, filename=idx_file, repo_type="model"))
        dest_idx = ASSETS_DIR / f"{agent}.index"
        dest_idx.write_bytes(idx.read_bytes())
    print(f"RVC model: {dest_pth}")
    print(f"RVC index: {dest_idx or '(none)'}")
    return dest_pth, dest_idx


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent", default="clove")
    ap.add_argument("--ref-text", default=None, help="exact voiceline to use as reference")
    args = ap.parse_args()
    ASSETS_DIR.mkdir(exist_ok=True)
    download_ref_clip(args.agent, args.ref_text)
    download_rvc(args.agent)
    print(f"Done for {args.agent}. Now run the virtual-mic setup for your OS, then ./run.sh")
