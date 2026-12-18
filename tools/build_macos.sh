#!/usr/bin/env bash
# Build normally on a hosted Mac. Signing is opt-in and restricted to releases.
set -euo pipefail
package_app() {
    python tools/package_mac_app.py
    codesign --force --sign "$1" "${@:2}" dist/VoiceMirror.app
    codesign --verify --strict --verbose dist/VoiceMirror.app
    plutil -lint dist/VoiceMirror.app/Contents/Info.plist
}

archive_app() {
    ditto -c -k --keepParent dist/VoiceMirror.app dist/VoiceMirror-macOS.zip
}

if [[ ${SIGN_MAC_RELEASE:-false} != true ]]; then
    pyinstaller VoiceMirror.spec
    package_app -
    archive_app
    exit 0
fi
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]] || { echo "Signing requires an ephemeral GitHub-hosted runner"; exit 1; }
: "${MAC_CERTIFICATE_P12:?Missing Developer ID Application certificate}"
: "${MAC_CERTIFICATE_PASSWORD:?Missing certificate password}"
: "${MAC_NOTARY_KEY:?Missing App Store Connect API key}"
: "${MAC_KEY_ID:?Missing App Store Connect key ID}"
: "${MAC_ISSUER_ID:?Missing App Store Connect issuer ID}"

umask 077
work=$(mktemp -d "${RUNNER_TEMP:?}/voicemirror-sign.XXXXXXXX")
keychain="$work/voice.keychain-db"
password=$(openssl rand -hex 24)
cleanup() {
    security delete-keychain "$keychain" >/dev/null 2>&1 || true
    rm -rf "$work"
}
trap cleanup EXIT
printf '%s' "$MAC_CERTIFICATE_P12" | base64 -D > "$work/identity.p12"
printf '%s' "$MAC_NOTARY_KEY" | base64 -D > "$work/key.p8"
unset MAC_CERTIFICATE_P12 MAC_NOTARY_KEY
security create-keychain -p "$password" "$keychain"
security unlock-keychain -p "$password" "$keychain"
security import "$work/identity.p12" -k "$keychain" -P "$MAC_CERTIFICATE_PASSWORD" -T /usr/bin/codesign
unset MAC_CERTIFICATE_PASSWORD
security set-key-partition-list -S apple-tool:,apple:,codesign: -s -k "$password" "$keychain" >/dev/null
# This script runs on an ephemeral Actions VM, never on the user's Mac.
security list-keychains -d user -s "$keychain"
identity=$(security find-identity -v -p codesigning "$keychain" | awk '/Developer ID Application:/ {print $2}')
[[ "$identity" =~ ^[0-9A-Fa-f]{40}$ ]] || { echo "Expected one Developer ID Application identity"; exit 1; }

# PyInstaller signs embedded libraries before assembling the single-file launcher.
VOICEMIRROR_SIGN_ID="$identity" pyinstaller VoiceMirror.spec
codesign --verify --strict --verbose dist/VoiceMirror
package_app "$identity" --options runtime --timestamp
mkdir "$work/submission"
cp dist/VoiceMirror "$work/submission/"
ditto dist/VoiceMirror.app "$work/submission/VoiceMirror.app"
ditto -c -k "$work/submission" "$work/VoiceMirror.zip"
xcrun notarytool submit "$work/VoiceMirror.zip" --key "$work/key.p8" --key-id "$MAC_KEY_ID" \
    --issuer "$MAC_ISSUER_ID" --wait --timeout 20m --output-format json > "$work/result.json"
status=$(plutil -extract status raw "$work/result.json")
echo "Apple notarization status: $status"
[[ "$status" == Accepted ]]
xcrun stapler staple dist/VoiceMirror.app
spctl --assess --type execute --verbose=2 dist/VoiceMirror.app
spctl --assess --type execute --verbose=2 dist/VoiceMirror
archive_app
