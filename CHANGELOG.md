# Changelog

All notable changes to the Field Station Pi app. The Android app is released separately as `v1.0.x` builds.

## Pi v2.1.0 (2026-12-10)

First public release of the Pi app from this repo.

### Added
- Open Loops: problem notes without a fix, with checkboxes, a detail panel, MARK COMPLETE and a 5 second undo (#13)
- Capture Pad, Spin (10 minute timer), Today and Status screens
- Delete notes from the log; deleted notes move to `FieldNotes/.trash` (#11)
- Phone-style keyboard: hold DEL to repeat and delete words, hold a letter for its symbol, 123 page, auto caps, caps lock (#12)
- Tap any theme color to change it with a color wheel, saved per theme and per light/dark mode; RESET COLORS (#2)
- Scanline texture for every theme, including light ones: AUTO, OFF, SOFT, MEDIUM, STRONG (#15)
- One-tap UPDATE from GitHub, with automatic restart
- Settings as plain text files in `FieldNotes/settings` (today, micro tasks, status checks)

### Fixed
- UPDATE failing with "Check Wi-Fi" while online, caused by a file permission change from the installer; errors now show the real cause (#14)
- DEL squeezed off the edge on the 123 keyboard page (#15)

### Changed
- Outline presets replaced by the theme color row and color wheel
- Camera support is no longer part of the Pi build (dead code removal planned in #5)

### Known issues
- The first time the color wheel opens it can take about a second to draw on a Pi 3
- Camera code is still in `field_station.py` but unused (#5)
- No automated screenshots yet (#7)
