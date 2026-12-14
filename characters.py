"""VoiceMirror — all 26 Valorant agents.

Verified 2026-12-14 against Hugging Face:
- Reference dataset: fox3000foxy/valorant-ljspeech-piper — one .zip per agent
- RVC models: fox3000foxy/valorant_rvc — one folder per agent, .pth always,
  .index for 17 of 26 (the rest run with index_influence 0.0, like Clove).

Note the one naming quirk: the dataset zip is kayo.zip, the RVC folder/file
is kay_o / kay_o.pth.
"""

CHARACTERS = [
    # id, display name, dataset zip, RVC folder, has .index, voice style
    ("astra",   "Astra",     "astra.zip",     "astra",     True,  "Calm, cosmic, Ghanaian accent, smooth"),
    ("breach",  "Breach",    "breach.zip",    "breach",    False, "Deep, loud, Swedish accent, brash"),
    ("brimstone", "Brimstone", "brimstone.zip", "brimstone", True,  "Deep, commanding, American, military"),
    ("chamber", "Chamber",   "chamber.zip",   "chamber",   True,  "Smooth, French accent, elegant, confident"),
    ("clove",   "Clove",     "clove.zip",     "clove",     False, "Playful, Scottish accent, high energy"),
    ("cypher",  "Cypher",    "cypher.zip",    "cypher",    True,  "Calm, Moroccan accent, secretive, dry"),
    ("deadlock", "Deadlock", "deadlock.zip",  "deadlock",  True,  "Cold, Norwegian accent, stern"),
    ("fade",    "Fade",      "fade.zip",      "fade",      False, "Dark, Turkish accent, eerie, whispery"),
    ("gekko",   "Gekko",     "gekko.zip",     "gekko",     True,  "Young, American, energetic, friendly"),
    ("harbor",  "Harbor",    "harbor.zip",    "harbor",    False, "Warm, Indian accent, calm, deep"),
    ("iso",     "Iso",       "iso.zip",       "iso",       False, "Cool, Chinese accent, confident, quiet"),
    ("jett",    "Jett",      "jett.zip",      "jett",      True,  "Fast, Korean accent, cocky, energetic"),
    ("kayo",    "KAY/O",     "kayo.zip",      "kay_o",     False, "Robotic, flat, American, monotone"),
    ("killjoy", "Killjoy",   "killjoy.zip",   "killjoy",   True,  "Bright, German accent, cheerful, techy"),
    ("neon",    "Neon",      "neon.zip",      "neon",      True,  "Fast, Filipino accent, hyper, loud"),
    ("omen",    "Omen",      "omen.zip",      "omen",      True,  "Deep, slow, dark, raspy, eerie"),
    ("phoenix", "Phoenix",   "phoenix.zip",   "phoenix",   True,  "Playful, British accent, cocky, hot-headed"),
    ("raze",    "Raze",      "raze.zip",      "raze",      True,  "Loud, Brazilian accent, explosive, fun"),
    ("reyna",   "Reyna",     "reyna.zip",     "reyna",     False, "Smooth, Mexican accent, cold, confident"),
    ("sage",    "Sage",      "sage.zip",      "sage",      True,  "Calm, Chinese accent, soft, healing"),
    ("skye",    "Skye",      "skye.zip",      "skye",      True,  "Warm, Australian accent, friendly, nature"),
    ("sova",    "Sova",      "sova.zip",      "sova",      True,  "Deep, Russian accent, calm, hunter"),
    ("tejo",    "Tejo",      "tejo.zip",      "tejo",      False, "Confident, Colombian accent, tactical"),
    ("viper",   "Viper",     "viper.zip",     "viper",     True,  "Cold, American, sharp, controlled"),
    ("vyse",    "Vyse",      "vyse.zip",      "vyse",      False, "Dark, Scottish accent, metallic, menacing"),
    ("yoru",    "Yoru",      "yoru.zip",      "yoru",      True,  "Cool, Japanese accent, cocky, mysterious"),
]

BY_ID = {c[0]: c for c in CHARACTERS}

def get_character(agent_id: str):
    return BY_ID[agent_id.lower()]

def rvc_files(agent_id: str):
    """Return (pth_path_in_repo, index_path_in_repo or None) for an agent."""
    _id, _name, _zip, folder, has_index, _style = get_character(agent_id)
    pth = f"{folder}/{folder}.pth"
    idx = f"{folder}/{folder}.index" if has_index else None
    return pth, idx
