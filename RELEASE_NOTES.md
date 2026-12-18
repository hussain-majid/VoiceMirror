## VoiceMirror 0.4.1

This release fixes the Apple Silicon voice conversion failure in v0.4.0. It also adds a Finder app alongside the standalone Mac launcher.

| Platform | Download |
| --- | --- |
| Apple Silicon Mac | `VoiceMirror-macOS.zip` contains `VoiceMirror.app` with the VoiceMirror icon |
| Apple Silicon Mac, standalone | `VoiceMirror-macOS` |
| Windows | `VoiceMirror-Windows.exe` |
| Linux | `VoiceMirror-Linux` |

**Mac security notice** — These Mac builds are ad hoc signed and lack Apple notarization. Gatekeeper may block them. Keep Gatekeeper enabled. The [Mac setup guide](https://github.com/hussain-majid/VoiceMirror/blob/v0.4.1/README.md#mac-setup) includes the source installation option.

### Changes

- Use a compatible PyTorch, TorchAudio and TorchVision combination on macOS. The build now runs RVC inference and SoX resampling before packaging.
- In Settings, **Set up virtual mic** can install SoX through Homebrew without reinstalling a working BlackHole driver.
- On Mac, use **Shift–Command–L** to listen or stop and **Shift–Command–M** for Compact. These leave Spotlight and Minimize available.
- Give portraits more headroom in short windows and show device numbers only when microphones share a name.

### Upgrading

Reopen an updater-enabled launcher while online to get the Studio and dependency fixes. Keep your existing voices. Download the Mac ZIP separately for the new Finder app. A first launch requires Python 3.12 and an internet connection. See the [Linux setup guide](https://github.com/hussain-majid/VoiceMirror/blob/v0.4.1/README.md#ubuntu-desktop-setup) for native audio requirements.
