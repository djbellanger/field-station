"""Bluetooth for the BLUETOOTH screen: see devices, pair, connect, disconnect, forget, turn Bluetooth on or off.
Uses bluetoothctl (BlueZ), which comes with Raspberry Pi OS. Every call is slow (seconds), so call them off the
main thread. Nothing here raises: failures come back as (False, message).

Sound to a Bluetooth speaker: once it's connected, use_for_sound() makes it the Pi's sound output (PipeWire's
wpctl), so Field Station's sounds and JASPER's voice play there. PipeWire comes with Raspberry Pi OS Bookworm's
desktop; on a Pi without it, setup_pipewire() installs it (one tap: GET BT SOUND).
"""
import datetime
import getpass
import os
import queue
import re
import shutil
import subprocess
import threading
import time

ANSI = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]|\x01|\x02|\r")
MAC = re.compile(r"(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}")
NO_NAME = re.compile(r"^(?:[0-9A-Fa-f]{2}[-:]){5}[0-9A-Fa-f]{2}$")     # what BlueZ shows when a device has no name
# BlueZ's icon name -> what the screen calls it. Audio ones can be used for sound.
KINDS = {"audio-card": "SPEAKER", "audio-headset": "HEADSET", "audio-headphones": "HEADPHONES",
         "input-keyboard": "KEYBOARD", "input-mouse": "MOUSE", "input-gaming": "CONTROLLER",
         "input-tablet": "TABLET", "phone": "PHONE", "computer": "COMPUTER", "multimedia-player": "PLAYER"}
AUDIO = {"SPEAKER", "HEADSET", "HEADPHONES"}


def ctl(args, timeout=15):
    """Run one bluetoothctl command: (ok, output)."""
    try:
        r = subprocess.run(["bluetoothctl"] + args, capture_output=True, text=True, timeout=timeout)
        out = ANSI.sub("", r.stdout + r.stderr)
        bad = ("Failed", "not available", "Error", "No default controller")
        return r.returncode == 0 and not any(b in out for b in bad), out
    except subprocess.TimeoutExpired:
        return False, "Timeout"
    except OSError as e:
        return False, str(e)


def parse_devices(out):
    """'Device AA:BB:CC:DD:EE:FF Name' lines -> [(mac, name)]."""
    devs = []
    for ln in out.splitlines():
        m = re.match(r"\s*Device\s+(" + MAC.pattern + r")\s*(.*)$", ln)
        if m:
            devs.append((m.group(1).upper(), m.group(2).strip()))
    return devs


def parse_info(out):
    """'bluetoothctl info' -> {"name", "kind", "paired", "connected", "trusted"}."""
    def field(key):
        m = re.search(r"^\s*" + key + r":\s*(.*)$", out, re.M)
        return m.group(1).strip() if m else ""
    icon = field("Icon")
    kind = KINDS.get(icon, "")
    if not kind and "audio" in icon:
        kind = "SPEAKER"
    if not kind and re.search(r"UUID: (Audio Sink|Headset|Handsfree)", out):
        kind = "SPEAKER"
    return {"name": field("Alias") or field("Name"), "kind": kind or "OTHER",
            "paired": field("Paired") == "yes", "connected": field("Connected") == "yes",
            "trusted": field("Trusted") == "yes"}


def error(out):
    """bluetoothctl's answer, in words that fit a toast."""
    o = out.lower()
    if "blocked" in o or "rfkill" in o:
        return "Bluetooth is blocked. Try BLUETOOTH ON again."
    if "authenticationfailed" in o or "authentication failed" in o or "authenticationrejected" in o:
        return "Pairing was refused. Try again, close by."
    if "authenticationcanceled" in o or "authentication canceled" in o:
        return "Pairing was cancelled."
    if "pageTimeout".lower() in o or "page-timeout" in o or "timeout" in o or "host is down" in o:
        return "No answer. Is it on and in pairing mode?"
    if "not available" in o and "device" in o:
        return "Can't see it any more. SCAN, then try again."
    if "notready" in o or "not ready" in o:
        return "Bluetooth isn't ready. Turn it on first."
    if "not authorized" in o or "access denied" in o or "permission" in o:
        return "Not allowed to change Bluetooth on this Pi."
    if "no default controller" in o:
        return "This Pi has no Bluetooth."
    if "set power on" in o and "error.failed" in o:
        return "Bluetooth didn't start. Tap REBOOT, then try again."
    last = [ln.strip() for ln in out.splitlines() if ln.strip()]
    return (last[-1] if last else "Bluetooth error.")[:46]


def state(scan=False):
    """Everything the BLUETOOTH screen shows. scan=True looks for new devices for about 8 seconds first."""
    if not shutil.which("bluetoothctl"):
        return {"error": "nobluez", "power": False, "devs": [], "name": ""}
    ok, out = ctl(["show"], timeout=8)
    if "No default controller" in out or not ok and "Controller" not in out:
        return {"error": "noctl", "power": False, "devs": [], "name": ""}
    power = bool(re.search(r"Powered:\s*yes", out))
    alias = re.search(r"Alias:\s*(.*)", out)
    if power and scan:
        ctl(["--timeout", "8", "scan", "on"], timeout=20)
    ok, out = ctl(["devices"])
    devs = []
    for mac, name in parse_devices(out):
        _, info = ctl(["info", mac], timeout=8)
        d = parse_info(info)
        d["mac"] = mac
        d["name"] = d["name"] or name
        if not d["paired"] and NO_NAME.match(d["name"] or mac):
            continue              # unnamed passers-by (beacons, other people's gadgets) only clutter the list
        d["audio"] = d["kind"] in AUDIO
        devs.append(d)
    devs.sort(key=lambda d: (not d["connected"], not d["paired"], d["kind"] == "OTHER", d["name"].lower()))
    return {"error": None, "power": power, "devs": devs, "name": alias.group(1).strip() if alias else "",
            "output": sound_output(), "pipewire": have_pipewire()}


def summary():
    """One line for SYSTEM and DEVICE INFO: 'off', 'on', 'JBL Go connected', 'not found'. Quick-ish."""
    if not shutil.which("bluetoothctl"):
        return "not installed"
    ok, out = ctl(["show"], timeout=5)
    if "No default controller" in out or "Powered" not in out:
        return "not found"
    if not re.search(r"Powered:\s*yes", out):
        return "off"
    ok, out = ctl(["devices", "Connected"], timeout=5)
    names = [n for _, n in parse_devices(out)] if ok else []
    if not names:
        return "on"
    return names[0] + " connected" if len(names) == 1 else f"{len(names)} connected"


LOG = os.path.expanduser("~/FieldNotes/settings/bluetooth-log.txt")


def log(text):
    """Keeps the last 80 lines of what Bluetooth said, readable on the phone: FieldNotes/settings/bluetooth-log.txt."""
    try:
        try:
            with open(LOG) as f:
                old = f.read().splitlines()[-79:]
        except OSError:
            old = []
        with open(LOG, "w") as f:
            f.write("\n".join(old + [f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {text}"]) + "\n")
    except OSError:
        pass


def unblock():
    """rfkill: switch the Bluetooth radio back on. rfkill lives in /usr/sbin, which apps often can't see."""
    tried = []
    for cmd in (["rfkill", "unblock", "bluetooth"], ["/usr/sbin/rfkill", "unblock", "bluetooth"],
                ["sudo", "-n", "/usr/sbin/rfkill", "unblock", "bluetooth"]):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=5)
            tried.append(f"{' '.join(cmd)}: {r.returncode} {r.stderr.strip()[:60]}")
            if r.returncode == 0:
                break
        except Exception as e:
            tried.append(f"{' '.join(cmd)}: {e.__class__.__name__}")
    return tried


def rfkill_list():
    for cmd in (["rfkill", "list", "bluetooth"], ["/usr/sbin/rfkill", "list", "bluetooth"]):
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout.strip().replace("\n", " | ")
        except Exception:
            continue
    return "rfkill not found"


def power(on):
    ok, out = ctl(["power", "on" if on else "off"])
    if not ok and on:
        # Most often the radio is switched off (rfkill). Newer BlueZ says "org.bluez.Error.Failed" for that,
        # not "Blocked", so unblock on any failure. The chip can also need a moment after unblocking.
        log("power on failed: " + " ".join(out.split())[-160:] + " | rfkill: " + rfkill_list())
        for wait in (1.5, 4):
            for line in unblock():
                log("  " + line)
            time.sleep(wait)
            ok, out = ctl(["power", "on"])
            log(("  retry ok" if ok else "  retry failed: " + " ".join(out.split())[-120:]))
            if ok:
                break
        if not ok:
            log("  gave up. rfkill: " + rfkill_list())
    return ok, ("Bluetooth on." if on else "Bluetooth off.") if ok else error(out)


def connect(mac, name):
    ok, out = ctl(["connect", mac], timeout=30)
    return ok, f"Connected to {name}." if ok else error(out)


def disconnect(mac, name):
    ok, out = ctl(["disconnect", mac], timeout=15)
    return ok, f"Disconnected {name}." if ok else error(out)


def forget(mac, name):
    ok, out = ctl(["remove", mac], timeout=15)
    return ok, f"Forgot {name}." if ok else error(out)


def pair(mac, name, on_code=None, timeout=45):
    """Pair, trust (so it reconnects on its own) and connect. A keyboard may ask for a code: on_code(code) is
    called with it so the screen can show "type 123456 on the keyboard". Returns (ok, message)."""
    try:
        p = subprocess.Popen(["bluetoothctl"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True, bufsize=1)
    except OSError as e:
        return False, str(e)
    lines = queue.Queue()

    def read():
        for ln in p.stdout:
            lines.put(ANSI.sub("", ln))
        lines.put(None)
    threading.Thread(target=read, daemon=True).start()

    def send(cmd):
        try:
            p.stdin.write(cmd + "\n")
            p.stdin.flush()
        except OSError:
            pass

    def wait(good, bad, secs):
        """Read until a line has one of good (True) or bad (False, line). Answers the agent's questions."""
        end = time.time() + secs
        while time.time() < end:
            try:
                ln = lines.get(timeout=0.5)
            except queue.Empty:
                continue
            if ln is None:
                return False, "bluetoothctl stopped"
            if "Confirm passkey" in ln or "Request confirmation" in ln or "Authorize service" in ln:
                send("yes")
            m = re.search(r"Passkey:\s*(\d+)", ln)
            if m and on_code:
                on_code(m.group(1).zfill(6))
            if "Enter PIN code" in ln:
                send("0000")            # older speakers and headsets
            if any(g in ln for g in good):
                return True, ln
            if any(b in ln for b in bad):
                return False, ln
        return False, "Timeout"

    try:
        send("agent KeyboardDisplay")
        send("default-agent")
        send(f"pair {mac}")
        ok, ln = wait(("Pairing successful", "AlreadyExists"), ("Failed to pair", "not available"), timeout)
        if not ok:
            send(f"cancel-pairing {mac}")
            return False, error(ln)
        send(f"trust {mac}")
        send(f"connect {mac}")
        ok, ln = wait(("Connection successful",), ("Failed to connect",), 25)
        if not ok:   # paired; some things (a phone, a computer) pair but have nothing to connect to
            return True, f"Paired with {name}. Tap it to connect."
        return True, f"Connected to {name}."
    finally:
        send("quit")
        try:
            p.wait(timeout=3)
        except Exception:
            p.kill()


# PipeWire, its Bluetooth audio, and the bridges that send pygame (PulseAudio) and aplay (ALSA) sound through it
PIPEWIRE = ["pipewire", "pipewire-pulse", "pipewire-alsa", "wireplumber", "libspa-0.2-bluetooth"]


def have_pipewire():
    return bool(shutil.which("wpctl"))


NEEDS_PASSWORD = "Needs your Pi password."
WRONG_PASSWORD = "Wrong password. Try again."


def setup_pipewire(log_path=None, password=None):
    """Install PipeWire and make it the Pi's sound system, so Bluetooth speakers can play. Takes a few minutes and
    needs the internet and sudo. Without password, sudo must not ask for one (the default Pi user); if it does,
    this returns (False, NEEDS_PASSWORD) and the screen asks for it. The password only goes to sudo's stdin: it
    is never saved or logged. Writes every step to log_path. Returns (ok, message). Field Station restarts
    afterwards so its sound connects to PipeWire."""
    log = []
    sudo = ["sudo", "-S", "-p", ""] if password else ["sudo", "-n"]
    feed = (password + "\n") if password else None

    def step(cmd, timeout=60):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                               input=feed if cmd[0] == "sudo" else None)
            log.append(f"$ {' '.join(cmd)}\n{r.stdout}{r.stderr}(exit {r.returncode})\n")
            return r.returncode == 0, r.stdout + r.stderr
        except Exception as e:
            log.append(f"$ {' '.join(cmd)}\n{e}\n")
            return False, str(e)

    def done(ok, msg):
        if log_path:
            try:
                with open(log_path, "w") as f:
                    f.write(time.strftime("%Y-%m-%d %H:%M") + "\n\n" + "\n".join(log))
            except OSError:
                pass
        return ok, msg

    apt = sudo + ["env", "DEBIAN_FRONTEND=noninteractive", "apt-get"]
    ok, out = step(apt + ["install", "-y", "--no-install-recommends"] + PIPEWIRE, timeout=900)
    o = out.lower()
    if not ok and ("incorrect password" in o or "sorry, try again" in o):
        return done(False, WRONG_PASSWORD)
    if not ok and "not in the sudoers" in o:
        return done(False, "This Pi user can't install. See the README.")
    if not ok and "password" in o:
        return done(False, NEEDS_PASSWORD)
    if not ok:                     # an old package list: refresh it once, then try again
        step(apt + ["update"], timeout=600)
        ok, out = step(apt + ["install", "-y", "--no-install-recommends"] + PIPEWIRE, timeout=900)
    if not ok:
        offline = "could not resolve" in out.lower() or "temporary failure" in out.lower()
        return done(False, "No internet. Check Wi-Fi." if offline else "Couldn't install PipeWire. See bt-sound-log.")
    # PulseAudio (older Pi OS) steps aside; PipeWire starts now and at every boot, even with nobody logged in
    step(["systemctl", "--user", "disable", "--now", "pulseaudio.service", "pulseaudio.socket"])
    ok, _ = step(["systemctl", "--user", "enable", "--now", "pipewire", "pipewire-pulse", "wireplumber"])
    step(sudo + ["loginctl", "enable-linger", getpass.getuser()])
    step(sudo + ["systemctl", "restart", "bluetooth"])      # so PipeWire sees connected speakers
    if not ok or not have_pipewire():
        return done(False, "PipeWire installed but didn't start. Reboot, then try.")
    return done(True, "Bluetooth sound is ready.")


def sinks():
    """PipeWire's sound outputs: [(id, name, default)]. Empty without wpctl."""
    if not shutil.which("wpctl"):
        return []
    try:
        out = subprocess.run(["wpctl", "status"], capture_output=True, text=True, timeout=5).stdout
    except Exception:
        return []
    res, audio, in_sinks = [], False, False
    for ln in out.splitlines():
        if ln and not ln[0].isspace():           # top-level section: PipeWire, Audio, Video, Settings
            audio, in_sinks = ln.strip() == "Audio", False
            continue
        head = re.search(r"─\s*([\w ]+):\s*$", ln)
        if head:                                  # " ├─ Sinks:" starts the list; any other heading ends it
            in_sinks = audio and head.group(1).strip() == "Sinks"
            continue
        m = re.match(r"^[\s│]*(\*)?\s*(\d+)\.\s+(.+?)\s*(\[vol:.*\])?\s*$", ln)
        if in_sinks and m:
            res.append((m.group(2), m.group(3), bool(m.group(1))))
    return res


def use_for_sound(name):
    """Make the Bluetooth device called name the Pi's sound output. (ok, message)."""
    found = [(i, n, d) for i, n, d in sinks() if name.lower() in n.lower() or n.lower() in name.lower()]
    if not have_pipewire():
        return False, "Needs PipeWire: tap GET BT SOUND."
    if not found:
        return False, f"{name} isn't a sound output yet. Wait, then try."
    try:
        r = subprocess.run(["wpctl", "set-default", found[0][0]], capture_output=True, text=True, timeout=5)
    except Exception as e:
        return False, str(e)[:46]
    return (r.returncode == 0), (f"Sound plays on {name} now." if r.returncode == 0 else "Couldn't switch sound.")


def sound_output():
    """The default sound output's name, or ''."""
    return next((n for _, n, d in sinks() if d), "")
