# Test Subject 001 — "Any Voice" Proof Test

**Goal:** Prove VoiceMirror can clone a voice it has never seen before,
from just one short sample — not just Clove.

## Test subject

- **Name / character:** Omen (Valorant) — chosen by Majid 2026-12-14 18:52 IST
- **Why this one:** deep, slow, dark voice — completely different pitch and
  style from Clove (Scottish, playful, higher). If Omen passes, "any voice"
  is real, not just one voice.
- **Sample source:** same dataset as Clove — `fox3000foxy/valorant-ljspeech-piper`,
  `omen.zip`, with RVC model `omen.pth` from `fox3000foxy/valorant_rvc`.
  The test notebook picks a 4.5–7s clip automatically, same as Clove.
- **Sample needed:** one clean clip, **5–10 seconds**, one person speaking,
  no music, no background noise. WAV or MP3.
- **Transcript needed:** exactly what the person says in that clip, word for word.

## How to run the test

On Ubuntu (inside the clove-voice-app venv, or the VoiceMirror venv later):

```bash
# 1. Put the sample here:
#    voice-mirror/samples/test001_sample.wav
#    and write its exact words in samples/test001_ref.txt

# 2. Run the generic clone test:
.venv/bin/python test_clone.py \
  --sample samples/test001_sample.wav \
  --ref-text "$(cat samples/test001_ref.txt)" \
  --out outputs/test001

# 3. Listen to outputs/test001/*.wav
```

Or in Colab: upload the sample, run the same Qwen zero-shot steps as the
Clove notebook, with the new sample as the reference.

## Test lines (same for every subject, so results are comparable)

1. "Oi, they're rushing A site! Drop a smoke right now, yeah?"
2. "No way you just clutched that, you absolute legend!"
3. "Hold on, hold on, I've got my ult ready — don't die on me yet."

## Pass / fail — listen and score 1–5

| Check | Pass is |
|---|---|
| Sounds like the test person/character, not a generic voice | 4 or 5 |
| Accent / rhythm matches the sample | 4 or 5 |
| Words are clear and correct | 4 or 5 |
| Emotion fits the line (excited / calm) | 3 or higher |
| No robot / metallic artefacts | 3 or higher |

**Overall pass:** first three checks are 4+, and it is clearly recognisable
as the test voice.

## Results log

| Date | Subject | Sample length | Mode | Score | Notes |
|---|---|---|---|---|---|
| 2026-12-14 | Clove (baseline) | 5.5s | Qwen + RVC | — | Colab, CPU, all 3 lines generated. RVC samples in `clove_samples.zip`. This is the baseline, not Test 001. |
| 2026-12-14 | Omen (Test 001) | 5.49s | Qwen + RVC | — | Colab, CPU (GPU re-checked, T4 still refused: "Cannot connect to GPU backend — usage limits"). All 4 cells completed, no errors. Ref clip: "They have brought Fade, a consciousness as strained as my own. This will be interesting." RVC: omen.pth 55.2 MB + omen.index 113 MB (unlike Clove, Omen had an index). 3 lines generated, 6 wav files in `omen_samples.zip`. Majid said Omen RVC is good, TTS-only is bad. |
| 2026-12-14 | Omen, chosen line | 3.99s | Qwen + RVC | — | Colab, CPU (T4 refused again, usage limits). All 4 cells completed, no errors, 13 min run. FORCED ref clip found in dataset, id OmenMatchStart2: "They fear death, they should fear so much more than that." (3.99s, shorter than the usual 4.5-7s pick, but it worked). Same RVC omen.pth + omen.index. 3 lines generated, 6 wav files in `omen_fear_death_samples.zip`. Awaiting Majid's listening score vs the first Omen run. |

## If Test 001 fails

- Try a cleaner / longer sample (7–10s, not 3s).
- Try a sample with more emotion / clearer words.
- If Qwen alone is not close enough, that subject needs Exact Clone
  (RVC training) — note it, don't force a pass.
