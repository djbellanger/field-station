# Field Station for Raspberry Pi

A touchscreen field-notes computer for the Raspberry Pi 3B+ and a 5" 800x480 DSI screen. Write a note the moment you see something, check it off when it's fixed, and let Syncthing carry every note to your phone.

Notes are plain Markdown files in `~/FieldNotes`. The [Android app](../README.md) reads and writes the same folder.

## What it does

- **Problem notes** with guided prompts: who, what, when it started, where, why, fix idea, fix done, tags
- **Quick notes** and **voice notes** (offline speech-to-text with Vosk)
- **Open Loops:** every problem note without a fix yet. Tap the checkbox to close it (5 second undo), or tap the note for full details
- **Capture Pad:** jump straight to one prompt
- **Spin:** one small task picked for you, with a 10 minute timer
- **Today:** what you should be doing now and what's next, from your own schedule file
- **Status:** up/down lights for things on your network. Open it from SYSTEM > STATUS
- **Wi-Fi:** see nearby networks, join one with a password, add a hidden network, switch between saved ones, forget one, or turn Wi-Fi off. Open it from SYSTEM > WI-FI
- **Note log** with delete (deleted notes go to `FieldNotes/.trash`, so they can be recovered)
- **Phone-style keyboard:** hold DEL to repeat, hold a letter for its symbol, 123 page, auto caps
- **10 themes**, dark or light. Tap any theme color to change it with a color wheel, saved per theme. Optional CRT scanlines (AUTO, OFF, SOFT, MEDIUM, STRONG)
- **Bluetooth:** pair a speaker, headphones or a keyboard right on the touchscreen. SCAN finds devices in pairing mode; tap one to pair (a keyboard shows a code to type on it). Tap a paired device to connect, disconnect, forget it, or **USE FOR SOUND** so the app's sounds and JASPER's voice play on it. Open it from SYSTEM > BLUETOOTH
- **SYSTEM** is the hub for everything that isn't notes: WI-FI, BLUETOOTH, STATUS, THEME, SETTINGS, HOME LAYOUT, DEVICE INFO and UPDATE, each showing its current value, plus EXIT, REBOOT and POWER OFF. Every screen under it has one way back to SYSTEM, bottom left, and the title shows where you are (`SYSTEM > WI-FI`)
- **Sound:** chimes for saves, check-offs, the Spin timer, errors and JASPER, and a soft click on taps. Every Pi plays them, speaker or not; plug headphones, a speaker or an HDMI screen with speakers into any Pi and you hear them. SETTINGS > SOUND sets OFF / LOW / MEDIUM / HIGH and turns tap clicks on or off
- **One-tap UPDATE** (in SYSTEM) pulls the newest version from GitHub and restarts

## Parts

- Raspberry Pi 3 Model B+ (a 3B works too)
- 5" DSI touchscreen, 800x480
- USB microphone (optional, for voice notes)
- Speaker or headphones (optional): the 3.5 mm jack, HDMI or USB audio
- Power bank or 5V supply
- Optional: a Bluetooth keyboard, speaker or headphones (the Pi 3B+ has Bluetooth built in)

## Install

On Raspberry Pi OS (Bookworm), with the screen working and the Pi online:

```
sudo apt install -y git python3-pygame
git clone https://github.com/djbellanger/field-station ~/field-station
python3 ~/field-station/pi/run.py
```

Voice notes also need Vosk and its small English model in `~/models/vosk-model-small-en-us-0.15`:

```
pip install --break-system-packages vosk
```

To start the app on boot, add `python3 /home/<you>/field-station/pi/run.py` to your desktop autostart.

**Upgrading from the original single-file app:** run `bash ~/field-station/pi/install.sh` once. It points your old launcher at the repo version and keeps a `.bak` copy of the old file.

## Update

Tap **SYSTEM**, then **UPDATE**. It pulls the latest code and restarts. If it fails, the message shows the real error. "No internet" means check Wi-Fi.

## Phone sync

Install Syncthing on the Pi and your phone and share the `FieldNotes` folder between them. Notes, deletes and check-offs sync both ways.

## Settings files

Plain text in `~/FieldNotes/settings/`, so you can edit them from your phone:

| File | What it's for | Format |
|---|---|---|
| `today.md` | your daily schedule for TODAY | one `HH:MM thing` per line, 24 hour time. Optional days: `08:00 [Mon Tue Wed Thu Fri] Work`. No days means every day. |
| `microtasks.md` | small tasks for SPIN | one `- task` per line |
| `status.txt` | checks for STATUS | one `Name host port` per line |

Theme, colors and scanlines are saved in `~/FieldNotes/.state.json`.

## Troubleshooting

- **UPDATE says it failed:** run `cd ~/field-station && git config core.fileMode false && git checkout -- . && git pull`
- **No voice:** SYSTEM shows the mic and the voice model status. Check that the USB mic is plugged in and the model folder exists
- **WI-FI says it needs NetworkManager:** the Wi-Fi screen uses `nmcli`, which comes with Raspberry Pi OS Bookworm. On older systems, add networks with `sudo raspi-config` instead
- **WI-FI says "Not allowed":** your user needs permission to change networks. The default Pi user has it; for another user run `sudo usermod -aG netdev $USER` and reboot
- **No sound:** check SETTINGS > SOUND isn't OFF, and that DEVICE INFO doesn't say "no sound output". Run `python3 ~/field-station/pi/sound.py` to hear every sound. On Raspberry Pi OS, pick the output (headphones or HDMI) from the speaker icon on the desktop or with `sudo raspi-config`, System Options, Audio
- **BLUETOOTH says "Not allowed":** your user needs permission to use Bluetooth. The default Pi user has it; for another user run `sudo usermod -aG bluetooth $USER` and reboot
- **A Bluetooth speaker connects but there's no sound:** open it in BLUETOOTH and tap USE FOR SOUND. If the button says **GET BT SOUND**, this Pi doesn't have PipeWire, the sound system that plays through Bluetooth: tap it twice and it installs PipeWire (a few minutes, needs internet). If your Pi user needs a password for `sudo`, it asks for it on the screen; it's used for this install only and never saved, turns it on for every boot and restarts the app. Then tap USE FOR SOUND. If it fails, the steps are in `FieldNotes/settings/bt-sound-log.txt`, or do it by hand:
  ```
  sudo apt install -y pipewire pipewire-pulse pipewire-alsa wireplumber libspa-0.2-bluetooth
  systemctl --user enable --now pipewire pipewire-pulse wireplumber
  sudo loginctl enable-linger $USER
  ```
- **SYNC OFF on the home screen:** Syncthing isn't running on the Pi
- **Deleted a note by mistake:** it's in `~/FieldNotes/.trash`; move it back to `~/FieldNotes`

## Files

- `run.py`: the app you run (v2 screens on top of v1)
- `field_station.py`: the original v1 app, still used underneath
- `bt.py`: Bluetooth for the BLUETOOTH screen, through `bluetoothctl`
- `sound.py`: the app's sounds, made in code (no sound files)
- `install.sh`: one-time switch from the old single-file install
