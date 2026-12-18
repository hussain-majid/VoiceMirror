---
name: VoiceMirror Studio
description: A dark desktop voice roster with a persistent signal path.
colors:
  background: "#101119"
  surface: "#1A1B27"
  field: "#242534"
  line: "#36374A"
  text: "#F5F4FC"
  secondary: "#B4B4CA"
  primary: "#BAA5FF"
  selected: "#302843"
  live: "#69E4BD"
  warning: "#FFD393"
  error: "#FF939F"
  disabled: "#9595AC"
  disabled-track: "#58586C"
typography:
  stage: {fontFamily: "DM Sans", fontSize: "44px", fontWeight: 700}
  stage-short: {fontFamily: "DM Sans", fontSize: "34px", fontWeight: 700}
  page: {fontFamily: "DM Sans", fontSize: "24px", fontWeight: 700}
  heading: {fontFamily: "DM Sans", fontSize: "21px", fontWeight: 700}
  panel: {fontFamily: "DM Sans", fontSize: "18px", fontWeight: 700}
  portrait: {fontFamily: "DM Sans", fontSize: "17px", fontWeight: 700}
  description: {fontFamily: "DM Sans", fontSize: "15px", fontWeight: 500}
  body: {fontFamily: "DM Sans", fontSize: "14px", fontWeight: 500}
  label: {fontFamily: "DM Sans", fontSize: "14px", fontWeight: 600}
  value: {fontFamily: "DM Sans", fontSize: "14px", fontWeight: 700}
  status: {fontFamily: "DM Sans", fontSize: "13px", fontWeight: 500}
  device: {fontFamily: "DM Sans", fontSize: "13px", fontWeight: 600}
  detail: {fontFamily: "DM Sans", fontSize: "12px", fontWeight: 500}
  badge: {fontFamily: "DM Sans", fontSize: "12px", fontWeight: 600}
spacing: {xs: "4px", tight: "6px", sm: "8px", dock: "10px", md: "12px", lg: "16px", xl: "20px", gutter: "28px"}
rounded: {check: "4px", control: "8px", portrait: "12px", stage: "16px"}
components:
  button-primary: {backgroundColor: "{colors.primary}", textColor: "{colors.background}", typography: "{typography.label}", rounded: "{rounded.control}", height: "38px", padding: "0 14px"}
  button-stop: {backgroundColor: "{colors.error}", textColor: "{colors.background}", height: "46px", width: "176px", rounded: "{rounded.control}"}
  button-normal: {backgroundColor: "{colors.field}", textColor: "{colors.text}", height: "38px", rounded: "{rounded.control}"}
  button-quiet: {textColor: "{colors.secondary}", height: "38px", rounded: "{rounded.control}"}
  button-selected: {backgroundColor: "{colors.selected}", textColor: "{colors.primary}", height: "38px", rounded: "{rounded.control}"}
  button-disabled: {backgroundColor: "{colors.field}", textColor: "{colors.disabled}"}
  field: {backgroundColor: "{colors.field}", textColor: "{colors.text}", rounded: "{rounded.control}", padding: "0 12px"}
  tile: {textColor: "{colors.text}", typography: "{typography.portrait}", rounded: "{rounded.portrait}", height: "160px"}
  meter: {backgroundColor: "{colors.line}", height: "6px"}
---
# Design System: VoiceMirror Studio

## Overview
**Creative North Star: "Broadcast lineup"**

A player glancing away from a game should recognize the selected voice by its portrait and find Stop in the same place every time. A change of speaker changes the face and the light behind it.

The dark studio keeps the device names, input level and destination together. Text explains what the microphone is doing even when both meters are silent.

**Key Characteristics**
- Lit portraits against indigo graphite
- Separate cues for selection, readiness and capture
- A fixed audio strip with a right-aligned transport

## Colors
Lavender marks selection, the Active tile label, primary actions and output levels. Mint marks readiness, listening and input levels. Amber signals setup, work in progress or mute. Coral marks errors and Stop. Use graphite text on filled lavender and coral buttons. Keep character hues inside the artwork.

## Typography
Use bundled DM Sans with the Qt application font as fallback. Qt supplies line metrics. Reserve the stage sizes for the selected name. Use page for Settings, heading for the brand and roster, and panel for section titles. Pair medium body copy with semibold actions and bold tuning values. Use sentence case and left-align descriptions.

## Layout
Use Qt logical pixels. Studio starts at a minimum of 840 × 660. Align header, content and dock to the 28 px gutter. Use 16 px between major groups, 12 px between portraits, 8 px between actions and 6 px between device labels, fields and meters.

Give stage and tuning a 2∶1 stretch ratio, with at least 264 px for tuning. Below 742 px window height, reduce both from 244 to 188 px and use the short stage name. Set the roster column count to the integer part of (viewport width + 8) / 162, minimum one. Only the roster scrolls in Studio.

Compact opens at 780 × 252 with a 690 × 240 minimum. Keep the voice selector, text entry and audio controls visible above other windows.

## Elevation & Depth
Use flat panels one tone above the window and fields one tone above panels. Separate the dock with a 1 px top seam. Keep shadows off. Use a dark lower fade beneath portrait captions.

## Shapes
Use 8 px corners on buttons and fields, 12 px on portrait tiles and 16 px on the stage and panels. Keep native window controls. Use the bundled Lucide SVGs with round joins and 2-unit strokes on a 24-unit grid. Render action icons at 18 px, checks and chevrons at 16 px, the tile download icon at 13 px and the header mark at 32 px.

## Components
- **Buttons** are 38 px tall with an 8 px icon gap. Start and Stop share a 176 × 46 px target. Hover mixes in 13% text color, while quiet buttons fill with the field tone. Press mixes in 24% background. Keyboard focus adds a 2 px text-colored outline. Disabled actions use muted disabled text on the field tone.
- **Navigation** uses quiet buttons. Show the current page and Unmute with lavender text on deep violet.
- **Fields** use a 1 px seam that turns lavender on focus. Sliders use a 5 px track and 14 px handle with a 2 px focus edge. Dim unavailable index tuning and explain why it is off.
- **Portraits** use a 1 px seam. Lighten on hover. Selection adds a 2 px lavender edge and a checked disc. Keyboard focus turns the edge white while preserving the check. Pair each state with text. Show initials until art loads.
- **Motion** uses Qt OutCubic over 180 ms for hover, portrait crossfades and page changes. Slide the fixed-height stage and tuning panel together above the shared roster between Studio and Library. Let the incoming page settle by 12 px when entering or leaving Settings. Keep the microphone dock stationary. Move the transport color between lavender and coral on the same curve. Apply control labels immediately. Reduce motion jumps to the final frame.
- **Meters** show 48 fixed segments per channel with 2 px gaps. Follow measured levels with exponential attack and release times of about 31 and 111 ms. Refresh every 16 ms during activity and every 100 ms when idle or minimized.

## Do's and Don'ts
### Do:
- **Do** keep Stop accessible during capture and show the output destination before sending.
- **Do** pair color with status text and keep keyboard focus distinct from selection.

### Don't:
- **Don't** animate an idle meter or mark a pending download ready.
- **Don't** let a portrait tint the controls or obscure the selected name.
