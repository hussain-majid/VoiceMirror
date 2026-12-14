# VoiceMirror — All Valorant Characters

All **26 agents** are in VoiceMirror, each with a different name / voice.
Verified 2026-12-14 against Hugging Face — every agent has both a
reference dataset zip *and* an RVC model.

- Reference clips: `fox3000foxy/valorant-ljspeech-piper` — `<agent>.zip`
- RVC models: `fox3000foxy/valorant_rvc` — `<agent>/<agent>.pth`
  (+ `.index` for 17 of 26; the other 9 run without an index, like Clove)

## The roster

| # | Character | Voice style | RVC index? | Status |
|---|---|---|---|---|
| 1 | Astra | Calm, cosmic, Ghanaian accent | Yes | Ready |
| 2 | Breach | Deep, loud, Swedish, brash | No | Ready |
| 3 | Brimstone | Deep, commanding, military | Yes | Ready |
| 4 | Chamber | Smooth, French, elegant | Yes | Ready |
| 5 | Clove | Playful, Scottish, high energy | No | **Tested — works** |
| 6 | Cypher | Calm, Moroccan, secretive | Yes | Ready |
| 7 | Deadlock | Cold, Norwegian, stern | Yes | Ready |
| 8 | Fade | Dark, Turkish, eerie | No | Ready |
| 9 | Gekko | Young, energetic, friendly | Yes | Ready |
| 10 | Harbor | Warm, Indian, calm, deep | No | Ready |
| 11 | Iso | Cool, Chinese, confident | No | Ready |
| 12 | Jett | Fast, Korean, cocky | Yes | Ready |
| 13 | KAY/O | Robotic, flat, monotone | No | Ready |
| 14 | Killjoy | Bright, German, cheerful | Yes | Ready |
| 15 | Neon | Fast, Filipino, hyper | Yes | Ready |
| 16 | Omen | Deep, slow, dark, raspy | Yes | **Tested — works, RVC good** |
| 17 | Phoenix | Playful, British, cocky | Yes | Ready |
| 18 | Raze | Loud, Brazilian, explosive | Yes | Ready |
| 19 | Reyna | Smooth, Mexican, cold | No | Ready |
| 20 | Sage | Calm, Chinese, soft | Yes | Ready |
| 21 | Skye | Warm, Australian, friendly | Yes | Ready |
| 22 | Sova | Deep, Russian, calm | Yes | Ready |
| 23 | Tejo | Confident, Colombian, tactical | No | Ready |
| 24 | Viper | Cold, American, sharp | Yes | Ready |
| 25 | Vyse | Dark, Scottish, menacing | No | Ready |
| 26 | Yoru | Cool, Japanese, cocky | Yes | Ready |

## How it works in the app

The user picks a character from a list in the app. VoiceMirror then:

1. Downloads that character's reference zip (first time only)
2. Picks a clean 5–7s reference clip from it
3. Downloads that character's `.pth` (+ `.index` if it exists)
4. Uses Qwen3-TTS for the words + RVC for that character's voice

No code change per character — the same pipeline, just a different
`AGENT` name. That is why adding all 26 was just a roster, not 26 apps.

The full roster in code is `characters.py` — `CHARACTERS`, `get_character()`,
`rvc_files()`.

## Naming quirk

KAY/O is `kayo.zip` in the dataset, but `kay_o/kay_o.pth` in the RVC repo.
`characters.py` handles that mapping — don't guess the filename.

## Next step

Add a character picker dropdown to the Ubuntu app (`clove-voice-app`),
so the user can switch Clove → Omen → Jett etc. without editing code.
Then the same picker goes into the Windows installer build.
