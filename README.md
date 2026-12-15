# Field Station

A DIY wearable field note-taking computer built on a Raspberry Pi 3B+, plus an Android companion app. Write a note the moment you see something, check it off when it's done, and have it on both devices.

Both apps read and write the same **FieldNotes** folder, which Syncthing keeps in sync, so notes made on either device show up on the other in seconds. Notes are plain Markdown.

| App | Where | Releases |
|---|---|---|
| **Pi touchscreen app** | [`pi/`](pi/README.md) | tagged `pi-v2.x` |
| **Android companion** | this page, below | tagged `android-v1.x` (APK) |

See the [changelog](CHANGELOG.md) for what's new in both apps.

---

# Field Station for Android

## What it does

- **Problem notes** with a guided template: who, what, when it started, where, why, fix idea, fix done, tags
- **Quick notes** for anything else
- **Voice typing** and **photos** (camera or gallery), saved to `FieldNotes/photos`
- **Notes** list with search and filters (open problems, fixed, quick, with photos), and "Mark fixed"
- **Insights**: open vs fixed, notes per week, where problems show up, who they hit, top tags, oldest open problems
- **11 themes** (Wasteland, Cyberpsychosis, Medic, Amber Terminal, Bunker, Arctic, Tactical, Blueprint, Hazard, Night Shift, JASPER; JASPER is phone only for now), dark mode and outline colour
- **Two home screen widgets**: one-tap new note, and an open problems counter

## Install

Open the [latest release](../../releases/latest) on your phone, tap `FieldStation.apk`, and open it. Android asks you to allow installs from your browser the first time. On first launch, pick your FieldNotes folder.

## Build

Every push to `main` that touches the Android app builds the APK with GitHub Actions (`.github/workflows/build.yml`) and publishes it as a test pre-release (`android-vX.Y.Z-dev.N`). To publish a real release: set `versionName` in `app/build.gradle.kts`, add an `## Android vX.Y.Z (date)` section to the changelog, then run the workflow (Actions, Build APK, Run workflow). To build locally: `gradle assembleDebug` with JDK 17 and the Android SDK.

The first build creates a personal sideloading key in `signing/`, so later updates install over the previous version. It is not a release key for any store.
