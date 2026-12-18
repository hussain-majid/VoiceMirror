# VoiceMirror — Clone Any Voice

**Any voice. One sample. Same to same.**

Speak Hindi or English into your mic. VoiceMirror translates it to English,
speaks it in your chosen character's voice, and sends it out through a
virtual microphone — so Zoom, WhatsApp, Discord, Valorant and CS2 all hear
that character, not you.

Works on **Ubuntu / Linux, macOS, and Windows**.

## Voice studio

Select a portrait in **Studio** or search **Library** with Ctrl+F. Installed
voices come first. Switching to another installed voice during a call drops
queued speech and reopens the microphone when the voice is ready. Selecting a
voice that needs a download stops listening. The pitch control uses semitones.
Index influence is available when the character has a downloaded index.

**Test voice** and **Speak** send audio to the virtual microphone. Enter sends
a typed English line. The meters show microphone input and rendered output
during playback, before device gain. Mute stops capture and clears queued speech.
Audio already playing can finish.

**Compact** keeps an always-on-top bar with a voice picker. With the window
focused, Ctrl+M switches views, Ctrl+Space toggles listening and Esc stops
capture or cancels pending speech. On macOS use Command for Ctrl shortcuts.
**Settings** provides virtual mic setup, device refresh, reduced motion,
release checks and the session log.

Launchers with an updater check GitHub Releases when opened online.
They download newer application code automatically and keep the existing models.
The launcher executable itself is not replaced. For v0.1.16 or earlier, download
the new launcher once. Source checkouts use Git for updates.

## Quick start — download the ONE file for YOUR system

From [Releases](https://github.com/hussain-majid/VoiceMirror/releases),
download the single running file for your computer — no zip, no unzipping:

- **Windows:** `VoiceMirror-Windows.exe` — double-click it
- **macOS:** `VoiceMirror-macOS` — double-click it
- **Linux:** `VoiceMirror-Linux` — run it

Each one is a small single file. First time you open it, it checks your
computer and downloads only what that computer needs:
- **NVIDIA GPU (Windows / Linux)** → CUDA torch, fast on GPU
- **No GPU / macOS** → CPU-only torch, small download

Then the app window opens. Next time, it just opens.
You need Python 3.12 installed first (on Windows, tick "Add to PATH").
The one-time runtime it downloads lives in a permanent folder on your
computer (macOS: `~/Library/Application Support/VoiceMirror`,
Windows: `%APPDATA%/VoiceMirror`, Linux: `~/.local/share/VoiceMirror`),
so it is installed once, not on every launch.

### Ubuntu desktop setup

Use a desktop session with PulseAudio or PipeWire's PulseAudio service.
For Ubuntu 24.04 with system Python 3.12, install the native dependencies first.

```bash
sudo apt update
sudo apt install python3-venv python3-tk libegl1 libgl1 libxcb-cursor0 libxkbcommon-x11-0 libportaudio2 libsndfile1 pulseaudio-utils sox ffmpeg
```

From the project directory, run `python3 install.py --check`, then
`python3 install.py` as your normal user. A missing runtime is expected
before first install. For other Ubuntu versions, use Python 3.10–3.12
with the corresponding Tk and venv packages. For a downloaded Linux
binary, run `chmod +x VoiceMirror-Linux` before `./VoiceMirror-Linux`.

1. Download a character and select your physical input microphone.
2. Click **Set up virtual mic** once per login. Select **CloveVoiceMic**
   as the microphone in your call. Leave your speakers as the default output.
3. **Test voice** sends a sample to the call. Watch its input meter.
   **Start listening** loads the models and opens the selected microphone.

If setup fails, run `pactl info` in the same desktop session. If it cannot
connect, check your audio service before retrying. Use **Refresh devices**
after reconnecting a microphone. If the app fails before the window opens,
run it from a terminal to capture the error.

### From source (same smart install)

```bash
git clone https://github.com/hussain-majid/VoiceMirror.git
cd VoiceMirror
python3 install.py  # On Windows use python install.py
```

## Pick a character

All 26 Valorant agents are built in — see [CHARACTERS.md](CHARACTERS.md).
Pick one in the voice library, or download its assets first:

```bash
.venv/bin/python download_assets.py --agent omen
.venv/bin/python download_assets.py --agent jett
.venv/bin/python download_assets.py --agent omen --ref-text "They fear death, they should fear so much more than that."
```

## How it works

```
Mic -> Faster-Whisper (Hindi/English -> English text)
    -> Qwen3-TTS-0.6B zero-shot (accent / rhythm from a 5-7s reference clip)
    -> RVC v2 (exact timbre — trained model per character)
    -> Virtual mic -> Zoom / WhatsApp / Discord / Valorant / CS2
```

Sentence mode: speak, pause ~1s, the character speaks. Expect 2–4s delay
per sentence on a GTX 1650. This is not instant live voice-changing.

### Two clone modes

1. **Quick Clone (zero-shot)** — one 5–10s sample, no training, 80–90% close.
2. **Exact Clone (RVC)** — Qwen + a trained RVC model per character, 95%+ close.
   Clove and Omen were both tested this way in Colab and passed.

## Platform notes

| OS | Virtual mic | Mic to pick in calls/games |
|---|---|---|
| Ubuntu / Linux | PipeWire null sink (`scripts/setup_virtual_mic_linux.sh`) | CloveVoiceMic |
| Windows | VB-Audio Virtual Cable (or Voicemeeter) | CABLE Output |
| macOS | BlackHole 2ch (`scripts/setup_virtual_mic_macos.sh`) | BlackHole 2ch |

Python 3.10–3.12 recommended. Python 3.14 needs a newer torch index —
`run.sh` handles this by preferring 3.12/3.11/3.10 and trying cu128 first.

## Desktop assets

The launcher installs Qt for Python (PySide6 Essentials) in the runtime.
Keep voice files in their existing data folder. For source testing with the
packaged app's models, set `VOICEMIRROR_DATA_DIR` to its persistent folder.
Run `python install.py` to sync runtime dependencies after a source upgrade.

To add a voice, register it in `characters.py`, then add a square
`assets/characters/<id>.webp` or `.png` and an optional accent and source
in `assets/characters/manifest.json`. Center the face near 40% of the image
height. A PNG takes priority over WebP. Files in the persistent data folder's
`assets/characters/` override bundled images. Missing art uses initials.

Character artwork © Riot Games, sourced from [Valorant-API](https://valorant-api.com/)
with individual URLs in the manifest. VoiceMirror is an independent project.
DM Sans and Lucide licenses are in `assets/fonts/OFL.txt` and `assets/icons/LICENSE`.

## Files

| File | What it does |
|---|---|
| `voice_mirror/app.py` | Qt studio, library, settings and compact bar |
| `voice_mirror/visuals.py` | Controls, character art and meters |
| `voice_mirror/studio.py` | Audio worker, inventory, device and update checks |
| `voice_mirror/tts_rvc.py` | Qwen + RVC, per-character |
| `voice_mirror/transcribe.py` | Faster-Whisper translate |
| `voice_mirror/virtual_mic.py` | Cross-platform virtual mic output |
| `characters.py` / `CHARACTERS.md` | All 26 Valorant agents, verified |
| `download_assets.py` | Download a character's clip + RVC model |
| `test_clone.py` | Generic zero-shot clone test |
| `TEST_SUBJECT.md` | Test plan — Omen was Test Subject 001 |

## Publishing to GitHub

This folder *is* the repo. To publish it (from your PC, after downloading it):

```bash
cd VoiceMirror
git init
git add .
git commit -m "VoiceMirror 0.1.0 — clone any voice, all 26 Valorant agents, Linux/macOS/Windows"
# Create an empty repo named VoiceMirror on github.com/hussain-majid first, then:
git remote add origin https://github.com/hussain-majid/VoiceMirror.git
git branch -M main
git push -u origin main
```

GitHub Actions (`.github/workflows/build.yml`) builds a Windows / macOS /
Linux executable on every version tag (`v0.1.0`, etc.).

## Use it right

- Only clone a voice you have permission to clone, or your own voice.
- Do not use it to impersonate a real person, scam anyone, or fake evidence.
- Game character voices are owned by their publishers. Personal use is fine;
  selling a character voice pack is not.
