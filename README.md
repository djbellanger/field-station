# Field Station for Android

Phone companion for the Field Station, a DIY wearable field note-taking computer built on a Raspberry Pi 3B+.

The app reads and writes notes straight into the **FieldNotes** folder that Syncthing keeps in sync with the Pi, so notes made on either device show up on the other in seconds. Notes are plain Markdown in the same format the Pi uses.

## What it does

- **Problem notes** with a guided template: who, what, when it started, where, why, fix idea, fix done, tags
- **Quick notes** for anything else
- **Voice typing** and **photos** (camera or gallery), saved to `FieldNotes/photos`
- **Notes** list with search and filters (open problems, fixed, quick, with photos), and "Mark fixed"
- **Insights**: open vs fixed, notes per week, where problems show up, who they hit, top tags, oldest open problems
- **10 themes** (Wasteland, Cyberpsychosis, Medic, Amber Terminal, Bunker, Arctic, Tactical, Blueprint, Hazard, Night Shift), dark mode and outline colour
- **Two home screen widgets**: one-tap new note, and an open problems counter

## Install

Open the [latest release](../../releases/latest) on your phone, tap `FieldStation.apk`, and open it. Android asks you to allow installs from your browser the first time. On first launch, pick your FieldNotes folder.

## Build

Every push to `main` builds the APK with GitHub Actions (`.github/workflows/build.yml`) and publishes it as a release. To build locally: `gradle assembleDebug` with JDK 17 and the Android SDK.

The first build creates a personal sideloading key in `signing/`, so later updates install over the previous version. It is not a release key for any store.
