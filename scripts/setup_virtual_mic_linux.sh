#!/usr/bin/env bash
# VoiceMirror — Linux (Ubuntu) virtual microphone.
# PipeWire / PulseAudio null sink. Run once per login.
set -e
command -v pactl >/dev/null || { echo "pactl not found — install pulseaudio-utils"; exit 1; }
pactl load-module module-null-sink sink_name=CloveVoiceSink \
    sink_properties=device.description=CloveVoiceSink || true
pactl load-module module-remap-source master=CloveVoiceSink.monitor \
    source_name=CloveVoiceMic source_properties=device.description=CloveVoiceMic || true
echo "Done. Virtual mic is now: CloveVoiceMic"
echo "In Zoom / WhatsApp / Discord, pick microphone: CloveVoiceMic"
