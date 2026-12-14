# VoiceMirror — Windows virtual microphone setup.
# Run in PowerShell as Administrator.
# This script does NOT download VB-Cable for you (its installer needs a
# manual click-through). Steps:
#   1. Download VB-Cable from https://vb-audio.com/Cable/
#   2. Right-click VBCABLE_Setup_x64.exe > Run as administrator > Install
#   3. Restart Windows
#   4. Run this script — it checks the devices are there.
Write-Host "Checking for VB-Audio Virtual Cable..."
$out = Get-CimInstance Win32_SoundDevice | Where-Object { $_.Name -match "VB-Audio" }
if ($out) {
    $out | ForEach-Object { Write-Host "  Found: $($_.Name)" }
    Write-Host ""
    Write-Host "Done. In VoiceMirror, audio goes to: CABLE Input (VB-Audio Virtual Cable)"
    Write-Host "In Zoom / Valorant / CS2 / Discord, pick microphone: CABLE Output (VB-Audio Virtual Cable)"
} else {
    Write-Host "VB-Cable NOT found."
    Write-Host "Download it from https://vb-audio.com/Cable/ , install as Administrator, restart, then re-run this script."
    Write-Host "Alternative: Voicemeeter (https://vb-audio.com/Voicemeeter/) — its VAIO input works the same way."
    exit 1
}
