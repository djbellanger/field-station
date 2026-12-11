# Field Station: notes for Claude

DIY wearable field notes computer. Two apps share one `FieldNotes` folder that Syncthing keeps in sync:

- **Pi app** (`pi/`): Raspberry Pi 3B+ with a 5" 800x480 touchscreen, Python + pygame. `pi/field_station.py` is the v1 base app; `pi/run.py` subclasses its `App` and adds the v2 screens. Releases tagged `pi-vX.Y.Z`. The Pi updates itself with its UPDATE button (`git pull` then restart).
- **Android app** (`app/`): Java shell + WebView UI in `app/src/main/assets/`. Releases tagged `android-vX.Y.Z`; test builds `android-vX.Y.Z-dev.N`. Updates install from the app's Setup tab (UPDATE button).

Dennis is the product owner. He tests on the real devices and often works from his phone, so give him copy-paste-ready steps and links, never long command lists.

## Backlog and sprints (GitHub issues are the source of truth)

- Read open issues before starting. Labels: `sprint-N`, `backlog`, `pi`, `android`, `bug`, `chore`, `test`, `enhancement`.
- Epics hold their tasks as sub-issues: **#20** Android catches up to Pi (Android 1.1.0, sprint 2), **#29** Pi v2.2 (sprint 3).
- Product decisions are written as comments on the issues. Read them before building.
- A new idea goes into a new issue (usually `backlog`), never into the current sprint without Dennis saying so.

## Rules

- Commit messages use `Refs #N`, never `Closes`/`Fixes`. An issue closes only after Dennis tests it on the device and it meets every acceptance criterion. Then comment the test result and close.
- Small commits. Keep both apps working with old note files.
- Add a line to `CHANGELOG.md` under the matching "unreleased" section for every user-facing change.
- Writing for Dennis (issues, changelog, docs, messages): plain and short, no em dashes.
- Before calling something done: compile/syntax check what you can, then give Dennis a short device test checklist.

## Shared file formats (both apps must agree)

- **Notes**: Markdown in `FieldNotes/`, named `YYYY-MM-DD_HHMM_slug.md`. Problem notes have `Who/What/Started/Where/Why/Fix idea/Fix done/Tags` lines; a note is an open loop when `Fix done:` is empty. Photos: `![](photos/name.jpg)` lines under `Photos:` / `After photos:`, files in `FieldNotes/photos/`. Never change this format.
- **Settings**: `FieldNotes/settings/` holds `today.md`, `microtasks.md`, `status.txt`. Defaults and parsing live in `pi/run.py` (`DEFAULTS`, `setting()`, `today_blocks()`, `micro_tasks()`, `status_checks()`).
  - `today.md` lines are `HH:MM thing`, with an optional day tag: `08:00 [Mon Tue Wed Thu Fri] Work`. No tag means every day. Days are 3-letter English (decided in #23).
- **Theme state**: `FieldNotes/.state.json`. Keys `theme`, `dark`, `overrides` (per `theme:dark|light`, slot index to RGB), `scan`. Colors sync between devices (decided in #26). Only touch theme keys; keep other keys as they are.
- **Delete**: move the note to `FieldNotes/.trash/`, never erase (#28; the Pi already does this).

## Android notes

- `Notes.java`: all FieldNotes file access goes through the Storage Access Framework tree URI.
- `MainActivity.Bridge`: Java exposed to JS as `window.FS`. Async work calls back into JS with `js("window.onSomething && onSomething(...)")`.
- Android-only UI lives in its own asset file loaded by `MainActivity.onPageFinished` (see `assets/update.js`, which adds the App card to the Setup tab). Prefer this over growing `index.html`.
- `Updater.java` + `UpdateProvider.java`: in-app update from GitHub Releases.
- Version: `versionName` in `app/build.gradle.kts` is the real version; `versionCode` is the CI run number.

## CI (`.github/workflows/build.yml`)

- Runs on pushes to `main` except `pi/**` and `**.md` (and by manual run). Every run publishes a test pre-release. A full release is published only when `CHANGELOG.md` has an `## Android vX.Y.Z (date)` section matching `versionName` and that tag doesn't exist yet.
- If you can't edit workflow files (permissions), give Dennis the exact text to paste in the GitHub web editor.
- The signing key in `signing/` is reused on every build so updates install over the old app. Don't regenerate it.

## Pi notes

- Install and update flow: `pi/install.sh`, `pi/README.md`. `git config core.fileMode false` is set so permission changes never block UPDATE.
- The workspace usually has no pygame; test logic with small stubs and `python -m py_compile`.
