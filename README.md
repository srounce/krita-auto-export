# Krita Auto Export

Exports the active document after a short period of inactivity. This is a
Krita Python plugin that adds an "Auto Export" docker with simple controls
for delay, output location, file format, and filename mode.

![Auto Export docker screenshot](_docs/screenshot.png)

## Compatibility

- Krita 6.x (Qt6/PyQt6)
- Krita 5.x (Qt5/PyQt5)

## Features

- Debounced export after user activity stops (mouse, tablet, or keyboard)
- Output folder selection with sensible defaults
- Base name override or default-to-document name
- Format selector (png, jpg/jpeg, tif/tiff, webp, tga)
- Filename modes: overwrite, increment, or timestamp

## Install

1) Copy `auto_export/` and `auto_export.desktop` into your Krita `pykrita`
   resources folder.
2) In Krita: `Settings` → `Configure Krita...` → `Python Plugin Manager`,
   enable "Auto Export", then restart Krita.
3) Show the docker: `Settings` → `Dockers` → `Auto Export`.

Common locations for the `pykrita` folder:

- Linux: `~/.local/share/krita/pykrita`
- Windows: `%APPDATA%\\krita\\pykrita`
- macOS: `~/Library/Application Support/Krita/pykrita`

## Usage

1) Open the "Auto Export" docker.
2) Enable auto export.
3) Set your delay, output folder, base name, format, and filename mode.

Exports happen once the timer expires after your last input event.

## Notes

- If "Output folder" is empty, exports go next to the document file (if saved),
  otherwise to your home directory.
- If "Base name" is empty, the document name is used and sanitized.
- "Increment" mode writes `name_001.ext`, `name_002.ext`, etc.
- "Timestamp" mode writes `name_YYYYMMDD_HHMMSS.ext`.

## Development

The plugin entry point is `auto_export/__init__.py`. The docker, controller,
and export logic live in `auto_export/auto_export.py`.
