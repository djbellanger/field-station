# Changelog

All notable changes to both Field Station apps. Pi releases are tagged `pi-vX.Y.Z`, Android releases `android-vX.Y.Z`.

## Android: unreleased (v1.2.0)

### Added
- Schedule reminders: in the schedule editor, **Remind me** Off / Start / 5 / 10 / 15 min before. The phone shows "Now: Gym" or "In 10 min: Work" on the block's days; tap it to open Today. Asks once for notification permission. Saved in `today.md` as `!now` or `!10` at the end of the line, so you can also type it in Obsidian. The Today tab, the widgets and the Pi hide the marker (#34)
- Reminders: ON / QUIET switch on the schedule list (phone only) (#34)
- Reminders keep working with the app closed, after a restart and after an app update. Blocks changed on the Pi are picked up within 30 minutes, or right away when you open the app (#34)
- JASPER is its own app now (github.com/djbellanger/JASPER). Field Station has no JASPER tab or tile: you reach JASPER by voice (long-press power once JASPER is your phone's assistant), and notes JASPER makes show up here through FieldNotes (#18)
- New **JASPER** theme on the Style tab: JASPER's dark navy, cyan and gold, in dark and light, and on the widgets too. The Pi has it too (Pi v2.2) (#32)
- **Calendar** widget: your month from the phone's calendars, so Google Calendar events show up, in your Field Station theme and colors. Each event keeps its calendar color as a small bar. Today is circled. < and > change month, tap the month name to come back to this month. Tap a day to open it in your calendar app, + to add an event there. Fits more events per day when you make it taller. Asks once for calendar permission (tap "Tap here to show your events"). Updates within seconds when a calendar changes and at midnight (#38)
- Calendar widget: pick which calendars show. Setup tab > **Calendar widget** lists every calendar on the phone by account; tap one to turn it on or off. The widget's new menu button (the three lines next to the month) opens it. The first time, calendars hidden in your calendar app start off (#38)
- Calendar widget: busy days no longer cut off the "+2 more" line (#38)
- **New theme** on the Style tab, same as the Pi: the first card makes your own theme. Name it and tap Save; it starts black and white. Tap a color to change it. Rename theme and Delete theme (asks twice) show under Colors while your theme is picked. Themes made on either device show on both, with your colors, and on the widgets (#31)
- Theme cards show the colors you changed (#31)
- Watch: each click of the bezel turns one full page, with a small buzz on each click
- Setup tab > Watch: **Install JASPER on the watch** sends the JASPER watch app from its newest release straight to the watch, no computer needed. Tap Install on the watch once. The watch only accepts the JASPER app signed with JASPER's own key

### Changed
- Setup tab: the Watch card sits right under the App card, so both updaters are together

## Android v1.1.0 (2026-12-13)

### Added
- Today tab: NOW, NEXT with time left, and today's blocks (past ones dimmed), from `settings/today.md`. Day tags like `[Mon Thu]` work the same as on the Pi (#23)
- Theme sync with the Pi: theme, dark mode, outline, custom colors and scanlines are shared through `FieldNotes/.state.json`, so a change on either device shows on both. The phone only changes theme keys and keeps the rest of the file (#26)
- Colors on the Style tab: tap OUTLINE or any of the 7 theme colors to open a color wheel with brightness and a before/after preview. Saved per theme and per dark/light mode. Reset colors puts this theme back (#26)
- Scanlines on the Style tab: AUTO, OFF, SOFT, MEDIUM, STRONG (#26)
- Widgets use your custom colors (#26)
- Capture Pad at the top of Capture: WHO, WHAT, WHEN, WHERE, WHY, HOW jump straight to that prompt of a problem note, same as the Pi. A problem note already in progress keeps its answers (#25)
- Status card on the Setup tab: up/down lights for the hosts in `settings/status.txt`, same as the Pi's STATUS. Checks every 15 seconds while Setup is open, plus a Check now button (#27)
- Spin (button on the Today tab): one small thing from your micro tasks and open loops, with Skip, Start (10 minute timer with a progress bar) and Done. Done on a "Close:" task fills that note's `Fix done:` line, same as the Pi. The timer keeps going with the app closed and a notification says when time's up; Android asks once for permission to show it (#24)
- Today widget (2x1): NOW and NEXT with time left. Redraws when the next block starts, at least every 15 minutes, and right after you save the schedule. Tap it to open the Today tab (#23)
- Schedule editor on the Today tab: + Add block with the phone's time picker, S M T W T F S day toggles with Every day / Weekdays / Weekend buttons, tap a block to edit or delete it, preview any day. Saves the same `HH:MM [days] thing` lines the Pi reads and keeps the file's header and comments (#23)
- Settings card on the Setup tab: edit Today, Micro tasks and Status checks (the same `FieldNotes/settings/` files the Pi uses). Missing files are created with the Pi's defaults, so either device can be first. Edits sync both ways through Syncthing (#22)
- UPDATE button on the Setup tab: checks GitHub for the newest Android build, downloads it in the app and opens Android's installer (one tap). A quiet check runs at most once a day and puts a dot on the Setup tab when an update is waiting. "Test builds" switch picks work-in-progress builds or finished releases only (#30)
- App version shown on the Setup tab (#21)

### Changed
- Delete moves the note to `FieldNotes/.trash/` instead of erasing it, same as the Pi, so it can be recovered. Photos stay in place (#28)
- Notes filters show counts, e.g. Open (4) · Done (1) · All (5), updated with search, check-off and delete (#28)
- The Folder tab is now called Setup
- Real version numbers: the app is now versioned 1.1.0 instead of `1.0.<build number>`. Test builds are published as pre-releases named `android-v1.1.0-dev.<build>`; a full `android-v1.1.0` release is published only when its section is added here (#21)
- Pi-only and docs-only pushes no longer build an Android release (#19)

## Pi: unreleased (v2.2.0)

### Added
- **JASPER as the hub** (needs JASPER 0.11 or newer; the answer chime is left out when JASPER says the answer, with JASPER 0.15.1): JASPER runs on its own as a service that starts at boot, owns the mic and the speaker, and talks out loud. Field Station connects to it as an app: when JASPER is asked to save a note or a problem, read or close loops, say what's next or pick a SPIN task, he asks Field Station, and Field Station does it in FieldNotes. The answer card and sounds work as before. Field Station starts the JASPER service by itself the first time. HEY JASPER: OFF and VOICE NOTE ask JASPER to let go of the mic. SYSTEM shows the hub's status. With an older JASPER, it works the old way
- **UPDATE screen** (SYSTEM > UPDATE): UPDATE NOW does what the tile used to do. Below it, **TEST VERSIONS** lists versions of the Pi app being tried out on GitHub, with what each one changes. Tap one, tap again, and the Pi switches to it and restarts, no typing. NORMAL VERSION goes back. While a test version runs, SYSTEM's UPDATE tile says so in the warning color, and UPDATE NOW updates that test version. When a test version is finished (merged into the normal version, or removed from GitHub), UPDATE goes back to the normal version by itself
- **Sound** on every Pi, speaker or not: a chime when the app starts, a soft click on taps and keys, and sounds for a saved note, a check-off, UNDO, delete, a "tap again" confirm, errors and update results. The Spin timer chimes twice while the screen flashes. With JASPER: a rising tone when he hears "Hey Jasper", a blip with his answer, and JASPER ignores the mic while a chime plays. Nothing checks for a speaker first: with nothing plugged into the headphone jack, HDMI or USB, the sounds play to no one and nothing breaks
- **BLUETOOTH** in SYSTEM: turn Bluetooth on or off, SCAN for devices in pairing mode, and tap one to pair. A keyboard that asks for a code shows it big on the screen to type on the keyboard. Paired devices reconnect on their own. Tap a paired device to CONNECT or DISCONNECT, FORGET it (asks twice), or **USE FOR SOUND** to send the app's sounds and JASPER's voice to a speaker or headphones (Raspberry Pi OS desktop). The list marks the device sound plays on. SYSTEM's tile and DEVICE INFO show what's connected
- **GET BT SOUND**: on a Pi without PipeWire (the sound system that plays through Bluetooth), a speaker's or headphones' BLUETOOTH screen shows GET BT SOUND instead of USE FOR SOUND. Two taps install PipeWire with its Bluetooth audio, turn it on at every boot (even with nobody logged in, so a Pi with no screen plays too) and restart the app. If the Pi's `sudo` needs a password, a PI PASSWORD screen asks for it (used once, never saved or logged; a wrong one asks again). Steps go to `FieldNotes/settings/bt-sound-log.txt`. The BLUETOOTH list says so when a speaker is connected but sound can't reach it yet
- When JASPER talks out loud, his voice is the answer: the answer chime only plays when he's quiet
- "Hey Jasper, start timer 25 minutes" starts a real timer on the Pi (it used to say "Timer set" and do nothing). It runs as the Spin timer, so SPIN shows it counting down and it flashes and chimes when it ends
- SETTINGS > SOUND: OFF, LOW, MEDIUM (default) or HIGH, plus TAPS ON/OFF for the click. Tapping a level plays a chime at that level. DEVICE INFO shows the sound setting and the Pi's sound output. `python3 ~/field-station/pi/sound.py` plays every sound, for testing
- SETTINGS screen (in SYSTEM). Text size SMALL / MEDIUM / LARGE changes text on every screen; button labels shrink to fit so nothing spills out (#4)
- Spin timer length: 5, 10, 15 or 25 minutes, set in SETTINGS (#4)
- When a Spin timer ends, the screen edge flashes for 10 seconds, on whatever screen you're on (#4)
- HOME LAYOUT screen (in SYSTEM): show or hide each home tile, move tiles up or down, and give any tile its own color or the theme color. SYSTEM can't be hidden. RESET LAYOUT puts it back (#3)
- The home grid resizes to the tiles you show: one row for 5 or fewer, two rows for more, no empty spots (#3)
- JASPER add-on: SETTINGS > GET JASPER downloads the JASPER engine into `~/jasper` and restarts (two taps, no typing). When it's there, the home status line and SYSTEM show its version. Without it, the app works exactly as before (#37)
- UPDATE also updates JASPER when it's installed (#37)
- **Hey Jasper** on the Pi: with JASPER installed, Field Station listens for "Hey Jasper" all the time. Say "Hey Jasper, what's next" and the answer shows in a card at the bottom of whatever screen you're on, with JASPER's glowing border while he listens. Tap the card to close it. "Hey Jasper, introduce yourself" plays JASPER's full-screen intro (#37)
- SETTINGS: once JASPER is installed, its button turns Hey Jasper ON or OFF. SYSTEM shows what it's doing ("Say Hey Jasper", "No mic found", ...) (#37)
- VOICE NOTE borrows the mic from JASPER while it records, then gives it back (#37)
- The first start after updating installs JASPER's wake word spotter in the background (about 30 MB, needs internet). Until the next restart, Hey Jasper uses the voice note model, which is a bit looser (#37)
- THEME: the theme cards scroll sideways. Swipe the cards, or tap the big < and > buttons on each side; the bar under the cards shows where you are. THEME opens with the theme you're using in view. Tapping a card still picks it; a swipe doesn't (#32)
- New **JASPER** theme on the Pi, same colors as on the phone, so picking JASPER on either device shows it on both (#32)
- **NEW THEME**: the first card on THEME makes your own theme. Type a name and tap SAVE; it starts black and white and shows up in the list. Tap any color to change it, in dark and light mode; changes save on their own. Your themes get RENAME and DELETE buttons (DELETE asks twice). Saved in `.state.json` as `custom_themes`, so they sync to the phone (#31)
- Theme cards show the colors you changed, not just the theme's starting colors (#31)
- **WI-FI** screen (SYSTEM > WI-FI): nearby networks with signal bars, the one you're on, saved ones (even out of range) and open ones. Tap a new network to type its password (SHOW to check it) and join; tap a saved one to CONNECT, set a NEW PASSWORD, or FORGET it (asks twice). HIDDEN joins a network that doesn't broadcast its name. SCAN looks again, WI-FI ON/OFF turns the radio off to save battery (asks twice, since sync stops). A wrong password doesn't leave a broken saved network behind. Uses NetworkManager (`nmcli`), standard on Raspberry Pi OS Bookworm

### Fixed
- BLUETOOTH ON failed with "org.bluez.Error.Failed" when the Pi's Bluetooth radio was switched off (rfkill). It now switches the radio back on and tries again on any failure, and says "Bluetooth didn't start. Tap REBOOT, then try again." if it still can't. What happened is kept in FieldNotes/settings/bluetooth-log.txt
- The Pi dropping off Wi-Fi: Wi-Fi power saving, the usual cause on a Pi, is turned off for every saved network when the app starts and after joining one. Joins, how long they took, and errors are kept in FieldNotes/settings/wifi-log.txt
- UPDATE failed with "Not possible to fast-forward" after the code's history changed on GitHub. When nothing on the Pi was edited by hand, it now takes GitHub's version

### Changed
- Wi-Fi joins, switches and forgets chime when they finish, or sound the error tone when they fail
- **Simpler menus.** SYSTEM is now one hub with eight big tiles in a 4 by 2 grid: WI-FI, BLUETOOTH, STATUS, THEME, SETTINGS, HOME LAYOUT, DEVICE INFO (the old SYSTEM list) and UPDATE. Each tile shows its current value (your network, what's connected, how many checks are up, your theme, the sound level...). EXIT APP, REBOOT and POWER OFF sit along the bottom. The screens under SYSTEM no longer link to each other: each has one way back to SYSTEM, bottom left, and the title shows where you are (`SYSTEM > THEME`). ESC goes back one level
- STATUS moved from the home screen into SYSTEM, and the UPDATE and THEME buttons are gone from the bottom of the home screen, so the home status line has the full width. A saved home layout that had STATUS just drops it
- The button you tap lights up for a moment, so you can see the tap landed
- SYSTEM reads device info in the background, so opening it never waits on the mic or network checks
- HOME LAYOUT moved from SETTINGS to the SYSTEM hub

### Removed
- The mouse pointer: the Pi is touch only now, so no pointer shows even if a mouse or touchpad is plugged in
- Dead camera code (the camera was cut on Dec 9). Notes with photos from the phone still show their photo lines. The app no longer looks for picamera2 (#5)

### Fixed
- The last color swatch on THEME (ALERT) ran off the right edge of the screen
- NOTE LOG: dates no longer get cut off, and the page number no longer sits under PREV
- A Python cache file was stored in git; the Pi rewrote it, which could make UPDATE fail. It is no longer tracked
- UPDATE drops Python cache changes before pulling, and saves the full result to `settings/update-log.txt` so you can read it on the phone

## Pi v2.1.2 (2026-12-13)

### Changed
- Theme and colors sync with the phone: when `.state.json` changes (the phone changed theme, colors or scanlines), the Pi reloads it within a second. The Pi no longer writes an old copy over the phone's changes (#26)
- TODAY reads day tags in `today.md`: `08:00 [Mon Tue Wed Thu Fri] Work` shows only on those days. No tag means every day, so old files work as before (#23)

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
