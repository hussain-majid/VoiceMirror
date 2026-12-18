---
name: VoiceMirror Studio
description: A desktop voice roster with two color modes and a persistent signal path.
colors:
  background: "#161819"
  surface: "#202325"
  field: "#2B2F32"
  line: "#41464A"
  text: "#F2F1EC"
  secondary: "#CDD0D0"
  muted: "#ADB3B5"
  artwork: "#303538"
  primary: "#B6BDCE"
  selected: "#353B44"
  live: "#A0BBAF"
  warning: "#D2BC98"
  error: "#D7A59C"
  disabled: "#979EA1"
  disabled-track: "#565D60"
typography:
  stage: {fontFamily: "DM Sans", fontSize: "44px", fontWeight: 600}
  stage-short: {fontFamily: "DM Sans", fontSize: "36px", fontWeight: 600}
  page: {fontFamily: "DM Sans", fontSize: "24px", fontWeight: 600}
  heading: {fontFamily: "DM Sans", fontSize: "20px", fontWeight: 600}
  panel: {fontFamily: "DM Sans", fontSize: "18px", fontWeight: 600}
  portrait: {fontFamily: "DM Sans", fontSize: "16px", fontWeight: 600}
  description: {fontFamily: "DM Sans", fontSize: "15px", fontWeight: 500}
  body: {fontFamily: "DM Sans", fontSize: "14px", fontWeight: 500}
  label: {fontFamily: "DM Sans", fontSize: "14px", fontWeight: 500}
  value: {fontFamily: "DM Sans", fontSize: "14px", fontWeight: 600}
  status: {fontFamily: "DM Sans", fontSize: "13px", fontWeight: 500}
  device: {fontFamily: "DM Sans", fontSize: "13px", fontWeight: 500}
  detail: {fontFamily: "DM Sans", fontSize: "12px", fontWeight: 500}
  badge: {fontFamily: "DM Sans", fontSize: "12px", fontWeight: 500}
spacing: {xs: "4px", sm: "8px", md: "12px", lg: "16px", xl: "20px", inset: "24px", gutter: "28px", wide: "32px"}
rounded: {check: "4px", control: "8px", portrait: "12px", stage: "16px"}
components:
  button-primary: {backgroundColor: "{colors.primary}", textColor: "{colors.background}", typography: "{typography.label}", rounded: "{rounded.control}", height: "40px", padding: "0 14px"}
  button-stop: {backgroundColor: "{colors.error}", textColor: "{colors.background}", height: "40px", width: "176px", rounded: "{rounded.control}"}
  button-normal: {backgroundColor: "{colors.field}", textColor: "{colors.text}", height: "40px", rounded: "{rounded.control}"}
  button-quiet: {textColor: "{colors.muted}", height: "40px", rounded: "{rounded.control}"}
  button-selected: {backgroundColor: "{colors.selected}", textColor: "{colors.primary}", height: "40px", rounded: "{rounded.control}"}
  button-disabled: {backgroundColor: "{colors.field}", textColor: "{colors.disabled}"}
  field: {backgroundColor: "{colors.field}", textColor: "{colors.text}", rounded: "{rounded.control}", padding: "0 12px"}
  tile: {textColor: "{colors.text}", typography: "{typography.portrait}", rounded: "{rounded.portrait}", height: "160px"}
  meter: {backgroundColor: "{colors.line}", height: "8px"}
---
# Design System: VoiceMirror Studio

## Overview
**Creative North Star: "Graphite audio console"**

A player glancing away from a game should recognize the selected voice by its portrait and find Stop in the same place every time. Each voice brings its own color through the portrait. The controls keep their contrast as voices change.

The studio keeps the device names, input level and destination together. Text explains what the microphone is doing even when both meters are silent.

**Key Characteristics**
- Color portraits with opaque captions
- Separate cues for selection, readiness and capture
- A fixed audio strip with a right-aligned transport

## Colors
In the default graphite mode, slate blue marks selection, primary actions and output levels. Sage marks readiness, listening and input levels. Amber signals setup, work in progress or mute. Clay red marks errors and Stop. Use graphite text on filled slate blue and clay red buttons. Keep character hues inside the artwork.

### Day mode
Settings → Day mode changes the palette immediately and saves the preference locally. Preserve layout, focus, voice, audio routing and tuning. Reuse the transparent cached artwork across both modes.

Use a warm gray canvas `#F3F3F0`, off-white panels, `#EBECE9` fields, `#CDD1CF` seams and `#E2E5E4` portrait backdrops. Text uses `#212628`, `#41494C` and `#555F62`. Use dark slate blue `#47566F` for the main action, selection and output, with `#DFE4EB` on selected tabs. Green `#3C6154` marks live signals, amber `#765727` indicates pending work and red `#8E443A` marks errors and Stop. Use light text on slate blue and red fills.

### Brand
Two mirrored halves of a V frame the microphone capsule. Pair the 28 px mark with the DM Sans name in the header. Compact mode uses just the 24 px symbol. Use one ink color on each surface. Keep the mark stationary and free of glow, shadow or gradient. The startup image, app icon and shell icons derive from `assets/brand/mark.svg` via `tools/export_icons.py`.

Keep portraits recognizable. Mix in 40% grayscale and a light neutral tint once during thumbnail preparation, preserving transparency and the original files. Use solid fills and outlines for selection and state.

## Typography
Use bundled DM Sans with the Qt application font as fallback. Qt supplies line metrics. Reserve the stage sizes for the selected name. Use page for Settings, heading for the brand and roster, and panel for section titles. Pair medium body copy with medium actions and semibold tuning values. Use tabular figures for meters. Use sentence case and left-align descriptions.

## Layout
Use Qt logical pixels. Studio starts at a minimum of 840 × 660. Align header, content and dock to the 28 px gutter. Use 16 px between major groups, 12 px between portraits, 8 px between actions and 8 px from each channel heading to its device.

Give stage and tuning a 2∶1 stretch ratio, with at least 264 px for tuning. Below 742 px window height, reduce both from 244 to 188 px and use the short stage name. Set the roster column count to the integer part of (viewport width + 8) / 162, minimum one. Only the roster scrolls in Studio.

Compact opens at 780 × 252 with a 690 × 240 minimum. Keep the voice selector, text entry and audio controls visible above other windows.

## Elevation & Depth
Use flat panels one tone above the window and fields one tone above panels. Separate the dock with a 1 px top seam. Keep shadows off. Give captions their own opaque strip beneath the image.

## Shapes
Use 8 px corners on buttons and fields, 12 px on portrait tiles and 16 px on the stage and panels. Keep native window controls. Use the bundled Lucide SVGs with round joins and 1.75-unit strokes on a 24-unit grid. Render action icons at 18 px, checks and chevrons at 16 px, the tile download icon at 14 px and the header mark at 28 px.

## Components
- **Buttons** are 40 px tall with an 8 px icon gap. Start and Stop share a 176 × 40 px target. Hover mixes in 13% text color, while quiet buttons fill with the field tone. Press mixes in 24% background. Keyboard focus adds a 2 px text-colored outline. Disabled actions use muted disabled text on the field tone.
- **Navigation** uses 36 px tabs. Show the current page with slate blue text on the field tone. Display platform shortcuts in Settings.
- **Fields** use a 1 px seam that turns slate blue on focus. Sliders use a 4 px track and 12 px handle with a 2 px focus edge. Dim unavailable index tuning and explain why it is off.
- **Portraits** use a 104 px crop above a 56 px name and state strip. The optional `thumbnail_top` in the manifest sets the crop offset on a 208 px square, from 0 to 104 with a default of 28. Lighten on hover. Selection adds a 2 px slate blue edge and a 20 px checked disc. Keyboard focus turns the edge white while preserving the check. Pair each state with text. Show initials until art loads.
- **Motion** uses Qt OutCubic over 180 ms for hover, portrait crossfades and page changes. Slide the fixed-height stage and tuning panel together above the shared roster between Studio and Library. Let the incoming page settle by 8 px when entering or leaving Settings. Keep the microphone dock stationary. Move the transport color between slate blue and clay red on the same curve. Apply control labels immediately. Reduce motion jumps to the final frame.
- **Meters** sit beside the device labels with up to 48 segments and 2 px gaps. Reserve 60 px for dB readings on meters at least 144 px wide. Update the figures at 10 Hz and clear them at the floor. Follow measured levels with exponential attack and release times of about 31 and 111 ms. Refresh every 16 ms during activity and every 100 ms when idle or minimized.

## Do's and Don'ts
### Do:
- **Do** keep Stop accessible during capture and show the output destination before sending.
- **Do** pair color with status text and keep keyboard focus distinct from selection.

### Don't:
- **Don't** animate an idle meter or mark a pending download ready.
- **Don't** let a portrait tint the controls or obscure the selected name.
