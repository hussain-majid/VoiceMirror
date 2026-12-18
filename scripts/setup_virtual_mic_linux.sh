#!/usr/bin/env bash
# Run as your desktop user, once per login. Safe to repeat.
set -euo pipefail
for tool in pactl paplay; do
    command -v "$tool" >/dev/null || { echo "Missing $tool. Install pulseaudio-utils." >&2; exit 1; }
done
pactl info >/dev/null || {
    echo "Cannot reach PulseAudio or pipewire-pulse. Run in your desktop session without sudo." >&2
    exit 1
}
has_device() {
    pactl list short "$1" | awk -v name="$2" '$2 == name {found=1} END {exit !found}'
}
if ! has_device sinks CloveVoiceSink; then
    pactl load-module module-null-sink sink_name=CloveVoiceSink \
        sink_properties=device.description=CloveVoiceSink
fi
if ! has_device sources CloveVoiceMic; then
    pactl load-module module-remap-source master=CloveVoiceSink.monitor \
        source_name=CloveVoiceMic source_properties=device.description=CloveVoiceMic
fi
for attempt in {1..20}; do
    if has_device sinks CloveVoiceSink && has_device sources CloveVoiceMic; then
        echo "Select CloveVoiceMic as the microphone in your call."
        exit 0
    fi
    sleep 0.1
done
echo "Could not verify CloveVoiceSink and CloveVoiceMic." >&2
exit 1
