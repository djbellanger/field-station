#!/usr/bin/env python3
"""Field Station launcher, v2.0.

Runs the v1 app in field_station.py and adds these screens on top:
  OPEN LOOPS   problem notes with no "Fix done" yet; checkbox to close, tap for details
  CAPTURE PAD  jump straight to one prompt (Who/What/When/Where/Why/How)
  SPIN         one small task picked for you, with a 10 minute timer
  TODAY        your goal sheet: where you are in the day and what's next
  SYSTEM       the hub for everything that isn't notes: WI-FI, BLUETOOTH, STATUS, THEME, SETTINGS,
               HOME LAYOUT, DEVICE INFO, UPDATE
  WI-FI        join, switch and forget Wi-Fi networks (NetworkManager)
  BLUETOOTH    pair, connect and forget speakers, headphones and keyboards (bluetoothctl, bt.py)
  STATUS       up/down lights for things on the network (Grove server, etc.)
plus a phone-style keyboard (hold DEL to repeat, hold a letter for its symbol, 123 page, auto caps),
DELETE on any note (moves it to ~/FieldNotes/.trash, so it's recoverable),
and UPDATE, which pulls the newest code from GitHub and restarts.
Sounds (sound.py) play on every Pi whether or not a speaker is plugged in.

Settings live as plain text in ~/FieldNotes/settings so you can edit them in Obsidian on the phone:
  microtasks.md   one "- task" per line, mixed into SPIN
  today.md        one "HH:MM thing" per line, for TODAY
  status.txt      one "Name host port" per line, for STATUS
"""
import os, sys, re, time, math, random, shutil, socket, colorsys, threading, datetime, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import field_station as fs   # noqa: E402
import pygame                # noqa: E402
import sound                 # noqa: E402
import bt                    # noqa: E402

fs.VERSION = "2.1.2"
REPO = os.path.dirname(HERE)
TEXT_SIZES = {"S": 0.88, "M": 1.0, "L": 1.15}
SPIN_MINS = (5, 10, 15, 25)
SOUND_LEVELS = [("off", "OFF"), ("low", "LOW"), ("medium", "MEDIUM"), ("high", "HIGH")]


# ---------------------------------------------------------------- JASPER add-on (#37)
JASPER_DIR = os.path.expanduser("~/jasper")
JASPER_URL = "https://github.com/djbellanger/JASPER"


def load_jasper():
    """The JASPER engine if it's installed in ~/jasper, else None. The app works the same without it."""
    if not os.path.isdir(os.path.join(JASPER_DIR, "jasper")):
        return None
    if JASPER_DIR not in sys.path:
        sys.path.append(JASPER_DIR)
    try:
        import jasper
        return jasper
    except Exception:
        return None


def git_pull(path):
    """ff-only pull of one repo: (ok, changed, git output)."""
    fs.run(["git", "-C", path, "config", "core.fileMode", "false"])   # ignore chmod-only changes
    old = fs.run(["git", "-C", path, "rev-parse", "HEAD"])
    r = subprocess.run(["git", "-C", path, "pull", "--ff-only"], capture_output=True, text=True, timeout=60)
    ok, extra = r.returncode == 0, ""
    if not ok and ("fast-forward" in r.stderr or "diverg" in r.stderr):
        # GitHub's history was rewritten. The Pi never makes commits of its own, so when nothing on it was
        # edited by hand, take GitHub's version as it is.
        st = subprocess.run(["git", "-C", path, "status", "--porcelain", "--untracked-files=no"],
                            capture_output=True, text=True, timeout=30)
        edited = st.stdout.strip() if st.returncode == 0 else "(git status failed)"
        if not edited:
            r2 = subprocess.run(["git", "-C", path, "reset", "--hard", "@{u}"], capture_output=True, text=True,
                                timeout=30)
            ok = r2.returncode == 0
            extra = f"\nhistory changed on GitHub, reset to it: exit {r2.returncode}\n{r2.stdout}{r2.stderr}"
        else:
            extra = "\nhistory changed on GitHub, but files here were edited, so nothing was changed:\n" + edited
    new = fs.run(["git", "-C", path, "rev-parse", "HEAD"])
    return ok, old != new, f"{path}: exit {r.returncode}, {old[:7]} -> {new[:7]}\n{r.stdout}{r.stderr}{extra}"


def git_branch(path=None):
    """The branch the Pi runs: "main" normally, a test version's branch otherwise."""
    return fs.run(["git", "-C", path or REPO, "rev-parse", "--abbrev-ref", "HEAD"]) or "main"


def version_name(branch):
    """feature/jasper-hub -> "jasper hub"."""
    return branch.split("/", 1)[-1].replace("-", " ").replace("_", " ")


def test_versions():
    """Test versions on GitHub: branches that change the Pi app and aren't in the normal version yet.
    Slow (it fetches): call it off the main thread. {"error", "current", "list": [{branch, name, date, what}]}"""
    def git(*args, timeout=60):
        try:
            r = subprocess.run(["git", "-C", REPO] + list(args), capture_output=True, text=True, timeout=timeout)
            return r.returncode, r.stdout.strip(), r.stderr.strip()
        except Exception as e:
            return 1, "", str(e)
    code, _, err = git("fetch", "--prune", "origin", "+refs/heads/*:refs/remotes/origin/*")
    if code:
        offline = "resolve host" in err or "unable to access" in err
        return {"error": "No internet. Check Wi-Fi." if offline else "Couldn't reach GitHub.",
                "current": git_branch(), "list": []}
    _, out, _ = git("for-each-ref", "--sort=-committerdate", "refs/remotes/origin/",
                    "--format=%(refname:lstrip=3)|%(committerdate:short)|%(subject)")
    found = []
    for ln in out.splitlines():
        branch, date, what = (ln.split("|", 2) + ["", ""])[:3]
        if branch in ("main", "HEAD") or not branch:
            continue
        _, ahead, _ = git("rev-list", "--count", f"origin/main..origin/{branch}")
        if not ahead.isdigit() or int(ahead) == 0:
            continue                      # already in the normal version
        if git("diff", "--quiet", f"origin/main...origin/{branch}", "--", "pi")[0] == 0:
            continue                      # doesn't change the Pi app (a phone or watch test)
        found.append({"branch": branch, "name": version_name(branch), "date": date,
                      "what": re.sub(r"\s*Refs #\d+\.?$", "", what)})
    return {"error": None, "current": git_branch(), "list": found[:8]}


def test_merged():
    """True when the test version running here is all in the normal version (merged), so it can go back."""
    try:
        subprocess.run(["git", "-C", REPO, "fetch", "origin", "+refs/heads/main:refs/remotes/origin/main"],
                       capture_output=True, timeout=60)
        r = subprocess.run(["git", "-C", REPO, "rev-list", "--count", "origin/main..HEAD"], capture_output=True,
                           text=True, timeout=30)
        return r.returncode == 0 and r.stdout.strip() == "0"
    except Exception:
        return False


def switch_version(branch):
    """Run another version of the app: a test version's branch, or "main". (ok, message)."""
    # a test version may have started JASPER as its own service; the next version starts it again if it wants it
    if os.path.exists(os.path.expanduser("~/.config/systemd/user/jasper.service")) and os.path.isdir(JASPER_DIR):
        try:
            subprocess.run([sys.executable, "-m", "jasper", "service", "remove"], cwd=JASPER_DIR,
                           capture_output=True, timeout=30)
        except Exception:
            pass
    try:
        subprocess.run(["git", "-C", REPO, "fetch", "origin", f"+refs/heads/{branch}:refs/remotes/origin/{branch}"],
                       capture_output=True, text=True, timeout=60)
        r = subprocess.run(["git", "-C", REPO, "checkout", "-f", "-B", branch, f"origin/{branch}"],
                           capture_output=True, text=True, timeout=60)
    except Exception as e:
        return False, f"Couldn't switch: {e.__class__.__name__}"
    if r.returncode:
        last = [ln for ln in r.stderr.splitlines() if ln.strip()]
        return False, ("Couldn't switch: " + (last[-1] if last else "git error"))[:46]
    name = "the normal version" if branch == "main" else "test version: " + version_name(branch)
    return True, f"Switched to {name}. Restarting..."


def apply_prefs(state):
    """Settings that aren't colors: text size scales every font."""
    fs.TEXT_SCALE = TEXT_SIZES.get(state.get("text_size"), 1.0)


def spin_mins(state):
    m = state.get("spin_min")
    return m if m in SPIN_MINS else 10


# Home tiles: id, label. The order here is the default layout.
TILES = [("problem", "PROBLEM\nNOTE"), ("quick", "QUICK\nNOTE"), ("voice", "VOICE\nNOTE"),
         ("pad", "CAPTURE\nPAD"), ("loops", "OPEN\nLOOPS"), ("spin", "SPIN"), ("today", "TODAY"),
         ("log", "NOTE\nLOG"), ("system", "SYSTEM")]
TILE_IDS = [t for t, _ in TILES]
TILE_NAME = {t: label.replace("\n", " ") for t, label in TILES}


def layout(state):
    """The saved home layout, cleaned up: every tile once, SYSTEM never hidden, colors as tuples."""
    lay = state.get("layout") if isinstance(state.get("layout"), dict) else {}
    order = [t for t in lay.get("order", []) if t in TILE_IDS] if isinstance(lay.get("order"), list) else []
    order = list(dict.fromkeys(order)) + [t for t in TILE_IDS if t not in order]
    hidden = lay.get("hidden") if isinstance(lay.get("hidden"), list) else []
    hidden = {t for t in hidden if t in TILE_IDS and t != "system"}
    colors = {}
    for t, c in (lay.get("colors") if isinstance(lay.get("colors"), dict) else {}).items():
        if t in TILE_IDS and isinstance(c, list) and len(c) == 3 and all(isinstance(v, int) for v in c):
            colors[t] = tuple(max(0, min(255, v)) for v in c)
    return order, hidden, colors


def save_layout(state, order, hidden, colors):
    state["layout"] = {"order": list(order), "hidden": sorted(hidden),
                       "colors": {t: list(c) for t, c in colors.items()}}
    fs.save_state(state)

DEFAULTS = {
    "microtasks.md": (
        "# Micro tasks\n"
        "One small thing per line, starting with \"- \". SPIN picks from these and your open loops.\n\n"
        "- Put 5 things back where they belong\n"
        "- Drink a glass of water\n"
        "- Clear one surface\n"
        "- Answer one message you've been putting off\n"
        "- Write one line in a note about today\n"),
    "today.md": (
        "# Today\n"
        "One line per block: HH:MM then what it is (24 hour time). Edit this on your phone.\n\n"
        "07:00 Wake up, meds, water\n"
        "07:30 Animals fed\n"
        "08:00 Work\n"
        "17:30 Home, eat\n"
        "18:30 Project time\n"
        "20:30 Wind down\n"
        "22:30 Bed\n"),
    "status.txt": (
        "# STATUS checks: Name host port (lines starting with # are ignored)\n"
        "Internet 1.1.1.1 53\n"
        "Syncthing 127.0.0.1 22000\n"
        "# Grove yourserver.example 7777\n"),
}


def setting(name):
    folder = os.path.join(fs.NOTES, "settings")
    path = os.path.join(folder, name)
    if not os.path.exists(path):
        os.makedirs(folder, exist_ok=True)
        with open(path, "w") as f:
            f.write(DEFAULTS[name])
    with open(path) as f:
        return f.read()


# ---------------------------------------------------------------- custom theme
SLOTS = ["BG", "PANEL", "TEXT", "ACCENT", "DIM", "WARN", "ALERT"]
SLOT_VARS = ["BG", "PANEL", "FG", "MID", "DIM", "WARN", "RED"]
_orig_apply = fs.apply_theme


def theme_id(key, dark):
    return f"{key}:{'dark' if dark else 'light'}"


# Themes the user makes on THEME (#31). Saved in .state.json as "custom_themes":
# [{"key": "my1", "name": "SUNSET", "dark": [[r,g,b] x 7], "light": [[r,g,b] x 7]}].
# They start black and white; the colors you change are saved as overrides, like any theme.
BUILT_IN = len(fs.THEMES)
BW_DARK = [(0, 0, 0), (22, 22, 22), (255, 255, 255), (200, 200, 200), (90, 90, 90), (235, 235, 235), (255, 255, 255)]
BW_LIGHT = [(255, 255, 255), (236, 236, 236), (0, 0, 0), (60, 60, 60), (170, 170, 170), (30, 30, 30), (0, 0, 0)]


def custom_themes(state):
    out = []
    for t in state.get("custom_themes", []) if isinstance(state.get("custom_themes"), list) else []:
        try:
            out.append((str(t["key"]), str(t.get("name") or "MY THEME")[:16],
                        [tuple(int(v) for v in c[:3]) for c in t.get("dark", BW_DARK)][:7],
                        [tuple(int(v) for v in c[:3]) for c in t.get("light", BW_LIGHT)][:7], False))
        except (KeyError, TypeError, ValueError):
            continue   # a broken entry is skipped, never a crash
    return [t for t in out if len(t[2]) == 7 and len(t[3]) == 7]


def load_custom(state):
    del fs.THEMES[BUILT_IN:]
    fs.THEMES.extend(custom_themes(state))


def apply_theme(key="wasteland", dark=True, outline=None):
    """v1 theme, then any colors the user changed for this theme (and mode) on top."""
    st = fs.load_state()
    load_custom(st)
    _orig_apply(key, dark, outline)
    ov = st.get("overrides", {}).get(theme_id(key, dark), {})
    for i, var in enumerate(SLOT_VARS):
        if str(i) in ov:
            setattr(fs, var, tuple(ov[str(i)]))


fs.apply_theme = apply_theme


# .state.json is shared with the phone through Syncthing (#26): notice when it changes on disk
_state_seen = [None]


def state_mtime():
    try:
        return os.path.getmtime(fs.STATE)
    except OSError:
        return None


_orig_save_state = fs.save_state


def save_state(s):
    """Same as v1, but remembers our own write so it isn't mistaken for a change from the phone."""
    _orig_save_state(s)
    _state_seen[0] = state_mtime()


fs.save_state = save_state


def luminance(c):
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (ch(v) for v in c[:3])
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


WHEEL_R = 150
_wheel = None


def wheel_surface():
    """Hue around the circle, saturation outward, full brightness. Built once, in 2 px steps."""
    global _wheel
    if _wheel is None:
        d = WHEEL_R * 2
        _wheel = pygame.Surface((d, d), pygame.SRCALPHA)
        for y in range(0, d, 2):
            for x in range(0, d, 2):
                dx, dy = x + 1 - WHEEL_R, y + 1 - WHEEL_R
                dist = math.hypot(dx, dy)
                if dist <= WHEEL_R:
                    h = (math.atan2(dy, dx) / (2 * math.pi)) % 1.0
                    r, g, b = colorsys.hsv_to_rgb(h, dist / WHEEL_R, 1.0)
                    _wheel.fill((int(r * 255), int(g * 255), int(b * 255), 255), (x, y, 2, 2))
    return _wheel


# ---------------------------------------------------------------- note data

def note_files():
    if not os.path.isdir(fs.NOTES):
        return []
    return sorted((f for f in os.listdir(fs.NOTES) if f.endswith(".md") and f[:4].isdigit()), reverse=True)


def read_note(fname):
    try:
        with open(os.path.join(fs.NOTES, fname)) as f:
            return f.read()
    except Exception:
        return ""


def open_loops():
    """Problem notes whose 'Fix done:' line is still empty. Newest first."""
    out = []
    for fn in note_files():
        txt = read_note(fn)
        m = re.search(r"^Fix done:[ \t]*(.*)$", txt, re.M)
        if m and not m.group(1).strip():
            title = txt.split("\n", 1)[0].lstrip("# ").strip() or fn[:-3]
            where = re.search(r"^Where:[ \t]*(.*)$", txt, re.M)
            out.append({"file": fn, "title": title, "where": where.group(1).strip() if where else "",
                        "when": fn[5:10] if len(fn) > 10 else ""})
    return out


def mark_done(fname, how="done"):
    path = os.path.join(fs.NOTES, fname)
    txt = read_note(fname)
    stamp = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
    new = re.sub(r"^Fix done:[ \t]*$", f"Fix done: {how} {stamp}", txt, count=1, flags=re.M)
    if new != txt:
        with open(path, "w") as f:
            f.write(new)
        return True
    return False


def micro_tasks():
    return [ln[2:].strip() for ln in setting("microtasks.md").splitlines() if ln.startswith("- ") and ln[2:].strip()]


DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]  # index = datetime.weekday()


def block_days(what):
    """Split '[Mon Thu] Gym' into ({'Mon', 'Thu'}, 'Gym'). No tag, or no real days in it, means every day."""
    m = re.match(r"^\[([^\]]*)\]\s*(.*)$", what)
    if not m:
        return set(DAYS), what
    days = {d for d in (t[:3].capitalize() for t in re.split(r"[\s,]+", m.group(1)) if t) if d in DAYS}
    return (days or set(DAYS)), m.group(2).strip()


def strip_remind(what):
    """'Work !10' -> 'Work'. The phone's reminder marker (!now, !5, !10...) isn't shown on the Pi."""
    return re.sub(r"\s*!(now|\d{1,3})$", "", what).strip()


def today_blocks(day=None):
    """Blocks for one day (3-letter name, default today), as (minutes, 'HH:MM', what), sorted by time."""
    day = day or DAYS[datetime.datetime.now().weekday()]
    blocks = []
    for ln in setting("today.md").splitlines():
        m = re.match(r"^\s*(\d{1,2}):(\d{2})\s+(.+)$", ln)
        if m:
            days, what = block_days(strip_remind(m.group(3).strip()))
            if day in days and what:
                blocks.append((int(m.group(1)) * 60 + int(m.group(2)), f"{int(m.group(1)):02d}:{m.group(2)}", what))
    return sorted(blocks)


def status_checks():
    out = []
    for ln in setting("status.txt").splitlines():
        parts = ln.split()
        if len(parts) >= 3 and not ln.lstrip().startswith("#") and parts[-1].isdigit():
            out.append((" ".join(parts[:-2]), parts[-2], int(parts[-1])))
    return out


def probe(host, port):
    t0 = time.time()
    try:
        with socket.create_connection((host, port), timeout=2):
            return True, int((time.time() - t0) * 1000)
    except Exception:
        return False, None


# ---------------------------------------------------------------- Wi-Fi (NetworkManager, the Bookworm default)
WIFI_TYPE = "802-11-wireless"


def nm_split(line):
    """One line of `nmcli -t` output into fields. nmcli escapes ':' and '\\' inside values with a backslash."""
    out, cur, esc = [], "", False
    for ch in line:
        if esc:
            cur += ch
            esc = False
        elif ch == "\\":
            esc = True
        elif ch == ":":
            out.append(cur)
            cur = ""
        else:
            cur += ch
    out.append(cur)
    return out


def nm(args, timeout=15):
    """Run nmcli: (ok, stdout, stderr). If NetworkManager says no, try once more through sudo -n."""
    def go(cmd):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            return r.returncode == 0, r.stdout, r.stderr.strip()
        except subprocess.TimeoutExpired:
            return False, "", "Timeout"
        except OSError as e:
            return False, "", str(e)
    ok, out, err = go(["nmcli"] + args)
    if not ok and ("authoriz" in err.lower() or "privileges" in err.lower()):
        ok2, out2, err2 = go(["sudo", "-n", "nmcli"] + args)
        if ok2:
            return ok2, out2, err2
    return ok, out, err


def wifi_saved():
    """Saved Wi-Fi profiles: {ssid: (profile name, active)}. Imager names its profile 'preconfigured', so ask each one."""
    ok, out, _ = nm(["-t", "-f", "NAME,TYPE,DEVICE", "connection", "show"])
    saved = {}
    for ln in out.splitlines():
        p = nm_split(ln)
        if len(p) >= 3 and p[1] == WIFI_TYPE:
            _, ssid, _ = nm(["-g", "802-11-wireless.ssid", "connection", "show", "id", p[0]])
            ssid = nm_split(ssid.strip())[0] if ssid.strip() else p[0]
            if ssid not in saved or p[2]:
                saved[ssid] = (p[0], bool(p[2]))
    return saved


def wifi_state(rescan=False):
    """Everything the WI-FI screen shows. Slow (a scan takes a few seconds): call it off the main thread."""
    if not shutil.which("nmcli"):
        return {"error": "nonm", "radio": False, "nets": [], "ip": ""}
    ok, out, err = nm(["radio", "wifi"])
    radio = out.strip() == "enabled"
    saved = wifi_saved()
    seen = {}
    if radio:
        args = ["-t", "-f", "IN-USE,SSID,SIGNAL,SECURITY", "device", "wifi", "list", "--rescan"]
        ok, out, _ = nm(args + ["yes" if rescan else "auto"], timeout=30)
        if not ok and rescan:   # NetworkManager refuses scans that come too close together
            ok, out, _ = nm(args + ["auto"], timeout=30)
        for ln in out.splitlines():
            p = nm_split(ln)
            if len(p) < 4 or not p[1].strip():
                continue          # hidden networks have no name to show
            ssid, sig = p[1], int(p[2]) if p[2].isdigit() else 0
            sec = "" if p[3].strip() in ("", "--") else p[3].strip()
            n = seen.get(ssid)
            if not n or sig > n["signal"]:
                seen[ssid] = {"ssid": ssid, "signal": sig, "security": sec, "active": p[0].strip() == "*" or
                              (n or {}).get("active", False)}
            elif p[0].strip() == "*":
                n["active"] = True
    nets = []
    for ssid, n in seen.items():
        con, active = saved.get(ssid, (None, False))
        n.update(saved=con, active=n["active"] or active)
        nets.append(n)
    for ssid, (con, active) in saved.items():
        if ssid not in seen:      # saved but not in range right now: still listed, so it can be forgotten
            nets.append({"ssid": ssid, "signal": None, "security": "", "saved": con, "active": active})
    nets.sort(key=lambda n: (not n["active"], n["signal"] is None, not n["saved"], -(n["signal"] or 0),
                             n["ssid"].lower()))
    ip = (fs.run(["hostname", "-I"]).split() or [""])[0]
    return {"error": None, "radio": radio, "nets": nets, "ip": ip}


def wifi_error(err):
    """nmcli's error, in words that fit a toast."""
    e = err.lower()
    if "secrets were required" in e or "psk" in e or "802-1x" in e or "wrong password" in e:
        return "Wrong password."
    if "no network with ssid" in e:
        return "Can't see that network. Move closer, then SCAN."
    if "authoriz" in e or "privileges" in e:
        return "Not allowed to change Wi-Fi on this Pi."
    if "timeout" in e:
        return "No answer from that network."
    last = [ln for ln in err.splitlines() if ln.strip()]
    msg = last[-1] if last else "Couldn't connect."
    return re.sub(r"^Error:\s*", "", msg)[:46]


def wifi_log(text):
    """The last 80 Wi-Fi events, readable on the phone: FieldNotes/settings/wifi-log.txt."""
    path = os.path.join(fs.NOTES, "settings", "wifi-log.txt")
    try:
        try:
            with open(path) as f:
                old = f.read().splitlines()[-79:]
        except OSError:
            old = []
        with open(path, "w") as f:
            f.write("\n".join(old + [f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {text}"]) + "\n")
    except OSError:
        pass


def wifi_no_powersave(profiles=None):
    """Pi Wi-Fi power saving is the usual reason a Pi drops off Wi-Fi. Turn it off for saved networks (it takes
    effect the next time each one connects) and, where allowed, right now."""
    for con in profiles if profiles is not None else [c for c, _ in wifi_saved().values()]:
        _, cur, _ = nm(["-g", "802-11-wireless.powersave", "connection", "show", "id", con])
        if not cur.strip().startswith("2"):
            ok, _, err = nm(["connection", "modify", "id", con, "802-11-wireless.powersave", "2"])
            wifi_log(f"power saving off for {con}: " + ("ok" if ok else err[:80]))
    for cmd in (["iw", "dev", "wlan0", "set", "power_save", "off"],
                ["sudo", "-n", "/usr/sbin/iw", "dev", "wlan0", "set", "power_save", "off"]):
        try:
            if subprocess.run(cmd, capture_output=True, timeout=5).returncode == 0:
                break
        except Exception:
            continue


def wifi_connect(ssid, password="", profile=None, hidden=False):
    """Join a network: a saved profile (optionally with a new password) or a new one. Returns (ok, message)."""
    t0 = time.time()
    ok, msg = _wifi_connect(ssid, password, profile, hidden)
    wifi_log(f"connect {ssid} ({'saved' if profile else 'new'}): {'ok' if ok else msg} in {time.time() - t0:.0f} s")
    if ok:
        con = profile or wifi_saved().get(ssid, (None, False))[0]
        if con:
            wifi_no_powersave([con])
    return ok, msg


def _wifi_connect(ssid, password="", profile=None, hidden=False):
    if profile:
        if password:
            ok, _, err = nm(["connection", "modify", "id", profile, "wifi-sec.key-mgmt", "wpa-psk",
                             "wifi-sec.psk", password])
            if not ok:
                return False, wifi_error(err)
        ok, _, err = nm(["--wait", "45", "connection", "up", "id", profile], timeout=60)
    else:
        before = {con for con, _ in wifi_saved().values()}
        args = ["--wait", "45", "device", "wifi", "connect", ssid]
        if password:
            args += ["password", password]
        if hidden:
            args += ["hidden", "yes"]
        ok, _, err = nm(args, timeout=60)
        if not ok:   # don't leave a half-made profile behind (wrong password, out of range)
            for con, _ in wifi_saved().values():
                if con not in before:
                    nm(["connection", "delete", "id", con])
    if not ok:
        wifi_log("nmcli said: " + " ".join(err.split())[-200:])
    return (True, f"Connected to {ssid}.") if ok else (False, wifi_error(err))


# ---------------------------------------------------------------- new screens

class App2(fs.App):
    def __init__(self, screen):
        super().__init__(screen)
        self.loops, self.loop_page = [], 0
        self.spin = None            # {"text", "file" or None, "t0"}
        self.stat = {}              # name -> (ok, ms)
        self.stat_t = 0
        self.updating = False
        self.undo = None
        self.kb_keys, self.held, self.sym, self.caps, self.shift_manual = [], None, False, False, False
        _state_seen[0] = state_mtime()
        self._state_t = 0
        apply_prefs(self.state)
        # sound on every Pi, speaker or not: with nothing plugged in it plays to no one and nothing breaks
        self.snd = sound.Sound(self.state.get("sound", "medium"), self.state.get("tap_sound", True))
        self.snd.play("start")
        if shutil.which("nmcli"):
            threading.Thread(target=self.wifi_startup, daemon=True).start()
        self.upd_branch = git_branch()
        self.versions = None
        self.jasper_mod = load_jasper()
        self.jasper = None
        if self.jasper_mod:
            try:
                self.jasper = self.jasper_mod.Engine(notes_dir=fs.NOTES)
            except Exception:
                self.jasper = None
        self.jlisten = self.jscreen = self.jhub = None
        self.jstatus = ""
        self.jpaused_for_voice = False
        if self.jasper:
            self.jasper_hub_start()
        if self.jasper and not self.jhub and self.state.get("hey_jasper", True):
            self.jasper_listen(True)
        _get = pygame.event.get

        def get(*a, **k):
            # A release is handled on the next poll, after the loop has handled the press from the same batch.
            if self._release_pending:
                self._release_pending = False
                self.kb_release()
            ev = _get(*a, **k)
            if any(e.type in (pygame.FINGERUP, pygame.MOUSEBUTTONUP) for e in ev):
                self._release_pending = True
            queued, self._tq = self._tq, []
            for e in queued:
                if getattr(self, "tdrag", None):
                    self.theme_drag(e)
            if self.mode == "theme":
                self._tq = [e for e in ev if e.type in (pygame.FINGERMOTION, pygame.MOUSEMOTION,
                                                        pygame.FINGERUP, pygame.MOUSEBUTTONUP)]
            else:
                self.tdrag = None
            if self.mode == "wheel" and time.time() - self.pick["t"] > 0.4:   # ignore the drag from the tap that opened it
                for e in ev:
                    if e.type == pygame.FINGERMOTION:
                        self.wheel_touch((int(e.x * fs.W), int(e.y * fs.H)))
                    elif e.type == pygame.MOUSEMOTION and e.buttons[0] and not getattr(e, "touch", False):
                        self.wheel_touch(self.to_local(e.pos))
            self.kb_repeat()
            self.jasper_tick()
            return ev
        self._release_pending = False
        self._tq = []
        self.tdrag = None
        pygame.event.get = get

    # ----- home: the visible tiles, in the saved order, in one or two rows with no holes
    def draw_home(self):
        loops = len(open_loops())
        self.header("FIELD STATION", datetime.datetime.now().strftime("%a %b %d  %H:%M"))
        order, hidden, colors = layout(self.state)
        cbs = {"problem": lambda: self.open_note("problem"), "quick": lambda: self.open_note("quick"),
               "voice": lambda: self.open_note("quick", "voice"), "pad": self.open_pad, "loops": self.open_loops,
               "spin": self.open_spin, "today": self.open_today, "log": self.open_log,
               "system": self.open_system}
        labels = dict(TILES)
        labels["loops"] += f"\n{loops}"
        tiles = [t for t in order if t not in hidden]
        rows = [tiles] if len(tiles) <= 5 else [tiles[:(len(tiles) + 1) // 2], tiles[(len(tiles) + 1) // 2:]]
        gap, top, area = 10, 56, 354
        th = (area - gap * (len(rows) - 1)) // len(rows)
        for ri, row in enumerate(rows):
            tw = (fs.W - 24 - gap * (len(row) - 1)) // len(row)
            for ci, t in enumerate(row):
                x, y = 12 + ci * (tw + gap), top + ri * (th + gap)
                col = fs.WARN if t == "loops" and loops else colors.get(t)
                self.button((x, y, tw, th), labels[t], cbs[t], col, size=22)
        if time.time() - getattr(self, "_sync_t", 0) > 10:
            self._sync = "SYNC ON" if fs.run(["pgrep", "-x", "syncthing"]) else "SYNC OFF"
            self._sync_t = time.time()
        j = f"  |  JASPER {getattr(self.jasper_mod, '__version__', '')}" if self.jasper else ""
        line, size = f"{self._sync}  |  voice {self.voice.status}  |  v{fs.VERSION}{j}", 17
        while size > 10 and fs.font(size).size(line)[0] > fs.W - 32:
            size -= 1
        self.text(line, (16, 446), size, fs.MID)

    def footer_home(self, extra=()):
        y = fs.H - 70
        self.button((12, y, 170, 58), "< HOME", self.go_home)
        x = fs.W - 12
        for label, cb, col in reversed(extra):
            x -= 170
            self.button((x, y, 160, 58), label, cb, col)
            x -= 10

    # ----- OPEN LOOPS
    def open_loops(self):
        self.loops, self.loop_page = open_loops(), 0
        self.mode = "loops"

    def draw_loops(self):
        per = 6
        pages = max(1, (len(self.loops) + per - 1) // per)
        self.loop_page = min(self.loop_page, pages - 1)
        self.header("OPEN LOOPS", f"{len(self.loops)} open")
        if not self.loops:
            self.text("Nothing open. Every loop is closed.", (fs.W // 2, 190), 24, fs.MID, center=True)
            self.text("Problem notes show up here until Fix done is filled.", (fs.W // 2, 230), 18, fs.DIM, center=True)
        tw, th, gap = (fs.W - 34) // 2, 108, 10
        for i, lp in enumerate(self.loops[self.loop_page * per:(self.loop_page + 1) * per]):
            x = 12 + (i % 2) * (tw + gap)
            y = 54 + (i // 2) * (th + gap)
            r = pygame.Rect(x, y, tw, th)
            pygame.draw.rect(self.s, fs.PANEL, r, border_radius=8)
            pygame.draw.rect(self.s, fs.OUTLINE or fs.FG, r, 2, border_radius=8)
            # checkbox: its own big tap zone on the left
            zone = pygame.Rect(x, y, 70, th)
            box = pygame.Rect(0, 0, 36, 36)
            box.center = zone.center
            pygame.draw.rect(self.s, fs.BG, box, border_radius=5)
            pygame.draw.rect(self.s, fs.FG, box, 3, border_radius=5)
            pygame.draw.line(self.s, fs.DIM, (x + 70, y + 12), (x + 70, y + th - 12), 1)
            # text: tap to open details
            lines = fs.wrap(lp["title"], fs.font(21), tw - 96)[:2]
            for j, ln in enumerate(lines):
                self.text(ln, (x + 82, y + 12 + j * 27), 21)
            sub = " ".join(s for s in (lp["when"], lp["where"]) if s)
            while fs.font(16).size(sub)[0] > tw - 96 and len(sub) > 4:
                sub = sub[:-4] + "..."
            self.text(sub, (x + 82, y + th - 28), 16, fs.MID)
            self.buttons.append((r, lambda f=lp["file"]: self.open_loop_detail(f)))
            self.buttons.append((zone, lambda f=lp["file"]: self.complete_loop(f, "loops")))
        self.footer_home([("PREV", lambda: self.loop_turn(-1, pages), None),
                          ("NEXT", lambda: self.loop_turn(1, pages), None)])
        self.draw_undo()
        if not self.undo_live():
            self.text(f"{self.loop_page + 1}/{pages}", (200, fs.H - 52), 20, fs.MID)

    def loop_turn(self, d, pages):
        self.loop_page = max(0, min(pages - 1, self.loop_page + d))

    # completing a loop, with a few seconds to undo
    def complete_loop(self, fname, back):
        before = read_note(fname)
        if mark_done(fname):
            self.undo = (fname, before, time.time() + 5)
            self.say("Checked off.", None, 1.5)
            self.snd.play("done")
        self.loops = open_loops()
        self.mode = back

    def undo_live(self):
        return getattr(self, "undo", None) and time.time() < self.undo[2]

    def draw_undo(self):
        if self.undo_live():
            self.button((200, fs.H - 70, 200, 58), "UNDO", self.do_undo, fs.WARN)

    def do_undo(self):
        fname, before, _ = self.undo
        with open(os.path.join(fs.NOTES, fname), "w") as f:
            f.write(before)
        self.undo = None
        self.loops = open_loops()
        self.say("Reopened.", None, 1.5)
        self.snd.play("undo")

    # detail panel
    def open_loop_detail(self, fname):
        self.loop_file = fname
        self.loop_lines = fs.wrap(read_note(fname), fs.font(22), fs.W - 48)
        self.loop_top = 0
        self.mode = "loopdetail"

    def draw_loopdetail(self):
        title = (self.loop_lines[0].lstrip("# ") if self.loop_lines else "Loop")[:40]
        self.header(title, "OPEN")
        f = fs.font(22)
        fit = (fs.H - 150) // f.get_linesize()
        y = 56
        for ln in self.loop_lines[1:][self.loop_top:self.loop_top + fit]:
            label, sep, rest = ln.partition(": ")
            if sep and (label in fs.LABEL.values() or label == "Noticed"):
                w = self.text(label + ":", (24, y), 22, fs.MID)
                self.text(rest, (24 + w + 10, y), 22)
            else:
                self.text(ln, (24, y), 22)
            y += f.get_linesize()
        n = len(self.loop_lines) - 1
        y = fs.H - 70
        self.button((12, y, 170, 58), "< LOOPS", self.open_loops)
        self.button((192, y, 120, 58), "UP", lambda: self.loop_scroll(-fit, n))
        self.button((322, y, 120, 58), "DOWN", lambda: self.loop_scroll(fit, n))
        self.button((fs.W - 292, y, 280, 58), "MARK COMPLETE", lambda: self.complete_loop(self.loop_file, "loops"),
                    fs.WARN, size=22)

    def loop_scroll(self, d, n):
        self.loop_top = max(0, min(max(0, n - 3), self.loop_top + d))

    # ----- CAPTURE PAD
    def open_pad(self):
        self.mode = "pad"

    def draw_pad(self):
        self.header("CAPTURE PAD", "tap one, fill one")
        pads = [("WHO", "who"), ("WHAT", "what"), ("WHEN", "started"),
                ("WHERE", "where"), ("WHY", "why"), ("HOW", "fix_idea")]
        tw, th, gap = (fs.W - 24 - 20) // 3, 150, 10
        for i, (label, key) in enumerate(pads):
            x = 12 + (i % 3) * (tw + gap)
            y = 56 + (i // 3) * (th + gap)
            self.button((x, y, tw, th), label, lambda k=key: self.pad_go(k), size=34)
        self.footer_home()
        self.text("Saves as a normal problem note.", (200, fs.H - 52), 18, fs.DIM)

    def pad_go(self, key):
        self.open_note("problem")
        self.step = next(i for i, (k, _) in enumerate(fs.PROMPTS) if k == key)
        self.keyboard = True

    # ----- SPIN
    def open_spin(self):
        self.mode = "spin"
        if not self.spin:
            self.respin()

    def respin(self):
        pool = [{"text": t, "file": None} for t in micro_tasks()]
        pool += [{"text": "Close: " + lp["title"], "file": lp["file"]} for lp in open_loops()]
        cur = self.spin["text"] if self.spin else None
        choices = [p for p in pool if p["text"] != cur] or pool
        self.spin = dict(random.choice(choices), t0=None) if choices else None

    def draw_spin(self):
        self.header("SPIN", "one thing. that's it.")
        if not self.spin:
            self.text("No tasks yet. Add lines to microtasks.md", (fs.W // 2, 200), 22, fs.MID, center=True)
            self.footer_home()
            return
        box = pygame.Rect(40, 64, fs.W - 80, 190)
        pygame.draw.rect(self.s, fs.PANEL, box, border_radius=12)
        pygame.draw.rect(self.s, fs.OUTLINE or fs.FG, box, 3, border_radius=12)
        lines = fs.wrap(self.spin["text"], fs.font(30), box.w - 40)[:4]
        y = box.centery - len(lines) * 20
        for ln in lines:
            self.text(ln, (box.centerx, y), 30, center=True)
            y += 40
        t0 = self.spin["t0"]
        if t0:
            secs = self.spin["secs"]
            left = max(0, secs - int(time.time() - t0))
            clock = f"{left // 60}:{left % 60:02d}"
            col = fs.WARN if left == 0 else fs.FG
            self.text("TIME'S UP. Done is better than perfect." if left == 0 else clock,
                      (fs.W // 2, 274), 40 if left else 24, col, center=True)
            pygame.draw.rect(self.s, fs.DIM, (40, 330, fs.W - 80, 10), border_radius=5)
            pygame.draw.rect(self.s, col, (40, 330, int((fs.W - 80) * (1 - left / secs)), 10), border_radius=5)
        else:
            self.text(f"{spin_mins(self.state)} minutes. Start the clock when you start.", (fs.W // 2, 284), 20, fs.MID,
                      center=True)
        self.footer_home([("SKIP", self.respin, None),
                          ("START" if not t0 else "RESTART", self.spin_start, None),
                          ("DONE", self.spin_done, fs.WARN)])

    def spin_start(self):
        self.spin["t0"] = time.time()
        self.spin["secs"] = spin_mins(self.state) * 60
        self.spin["rung"] = 0
        self.snd.play("go")

    def spin_flash(self):
        """For 10 seconds after a Spin timer ends, flash a thick border on whatever screen is showing."""
        sp = self.spin
        if not sp or not sp.get("t0"):
            return
        over = time.time() - sp["t0"] - sp["secs"]
        if 0 <= over < 10 and int(over * 2) % 2 == 0:
            pygame.draw.rect(self.s, fs.WARN, (0, 0, fs.W, fs.H), 12)
        if 0 <= over < 10 and sp.get("rung", 0) <= over // 5:     # the chime rings twice while it flashes
            sp["rung"] = int(over // 5) + 1
            self.snd.play("timer")

    def refresh_sys(self):
        super().refresh_sys()
        info = dict(self.sysinfo)   # build a new dict and swap it in: draw may be reading the old one
        info["JASPER"] = self.jasper_label()
        info["Sound"] = self.sound_label()
        info["Bluetooth"] = bt.summary()
        self.sysinfo = info

    def sys_tick(self):
        """Device facts for SYSTEM and DEVICE INFO, read off the main thread every 5 s so taps never wait on them."""
        if time.time() - self.sys_t > 5:
            self.sys_t = time.time()

            def work():
                try:
                    self.refresh_sys()
                except Exception:
                    pass
                self.dirty = True
            threading.Thread(target=work, daemon=True).start()

    # ----- navigation: SYSTEM is the hub; every screen under it has one way back, bottom left
    SUBS = ("settings", "theme", "layout", "wifi", "bt", "status", "info", "update")

    def enter(self, mode):
        """Open a screen under SYSTEM. Every one of them is reached from SYSTEM, so BACK goes there."""
        self.mode = mode
        self.dirty = True

    def go_back(self):
        self.open_system()

    def back_label(self):
        return "< SYSTEM"

    def back_button(self):
        self.button((12, fs.H - 74, 200, 62), "< SYSTEM", self.go_back)

    @staticmethod
    def crumb(name):
        return "SYSTEM > " + name

    def header(self, title, right=""):
        """v1 header, but the right side gives way when a long title (SYSTEM > ...) needs the room."""
        r = right or datetime.datetime.now().strftime("%H:%M")
        if fs.font(24).size(title)[0] + fs.font(22).size(r)[0] + 44 > fs.W:
            r = " "
        super().header(title, r)

    def open_system(self):
        self.mode = "system"
        self.dirty = True

    def draw_system(self):
        self.sys_tick()
        info = self.sysinfo
        self.header("SYSTEM", "v" + fs.VERSION)
        st = self.state
        theme = next((t[1] for t in fs.THEMES if t[0] == st.get("theme", "wasteland")), "WASTELAND")
        order, hidden, _ = layout(st)
        wifi = info.get("Wi-Fi", "...")
        blue = info.get("Bluetooth", "...")
        if blue.endswith(" connected") and not blue[0].isdigit():
            blue = blue[:-len(" connected")]          # just the device's name; the tile has no room for more
        down = [n for n, (ok, _) in self.stat.items() if ok is False]
        status = (f"{len(down)} down" if down else f"{len(self.stat)} up") if self.stat else "up/down lights"
        tiles = [("WI-FI", wifi, self.open_wifi, fs.WARN if wifi == "not connected" else None),
                 ("BLUETOOTH", blue, self.open_bt, None),
                 ("STATUS", status, self.open_status, fs.WARN if down else None),
                 ("THEME", theme.lower(), self.open_theme, None),
                 ("SETTINGS", f"sound {st.get('sound', 'medium')}", self.open_settings, None),
                 ("HOME LAYOUT", f"{len(order) - len(hidden)} of {len(order)} shown", self.open_layout, None),
                 ("DEVICE INFO", "IP " + info.get("IP", "...") if info else "IP ...", self.open_info, None),
                 ("UPDATE", "newest version" if self.upd_branch == "main" else "test: " +
                  version_name(self.upd_branch), self.open_update, None if self.upd_branch == "main" else fs.WARN)]
        cols, gap = 4, 10
        tw, th = (fs.W - 24 - (cols - 1) * gap) // cols, 158
        for i, (name, sub, cb, col) in enumerate(tiles):
            x, y = 12 + (i % cols) * (tw + gap), 56 + (i // cols) * (th + gap)
            r = pygame.Rect(x, y, tw, th)
            self.button(r, "", cb, col)
            n = 26
            while n > 12 and fs.font(n).size(name)[0] > tw - 16:
                n -= 1
            self.text(name, (r.centerx, r.y + 46), n, col or fs.FG, center=True)
            f, sub = fs.font(16), sub or ""
            while f.size(sub)[0] > tw - 16 and len(sub) > 4:
                sub = sub[:-4] + "..."
            self.text(sub, (r.centerx, r.y + 96), 16, fs.MID, center=True)
        y = fs.H - 70
        self.button((12, y, 200, 58), "< HOME", self.go_home)
        bw = 150
        for i, (label, cb, col) in enumerate([("EXIT APP", self.exit_app, fs.WARN), ("REBOOT", self.reboot, fs.WARN),
                                              ("POWER OFF", self.poweroff, fs.RED)]):
            self.button((fs.W - 12 - (3 - i) * bw - (2 - i) * 8, y, bw, 58), label, cb, col, size=20)

    def open_info(self):
        self.enter("info")

    def draw_info(self):
        self.sys_tick()
        self.header(self.crumb("DEVICE INFO"))
        rows = list(self.sysinfo.items())
        step = min(36, (fs.H - 130) // max(1, len(rows)))     # every row clears the back button
        for i, (k, v) in enumerate(rows):
            y = 56 + i * step
            self.text(k, (30, y), 22, fs.MID)
            self.text(v[:40], (230, y), 22)
        self.back_button()

    def jasper_label(self):
        if self.jasper:
            v = "v" + getattr(self.jasper_mod, "__version__", "?")
            if self.jhub:
                if not self.state.get("hey_jasper", True):
                    return v + " hub, Hey Jasper off"
                return v + " hub, " + (self.jstatus or "starting").replace("“", '"').replace("”", '"')
            if self.jlisten:
                return v + ", " + (self.jstatus or "starting").replace("“", '"').replace("”", '"')
            return v + " loaded" + (", Hey Jasper off" if not self.state.get("hey_jasper", True) else "")
        return "installed, didn't load" if os.path.isdir(JASPER_DIR) else "not installed"

    # ----- JASPER hub (JASPER 0.11+): Field Station owns the notes, the hub owns the mic and the speaker
    def jasper_hub_start(self):
        """Connect to the JASPER hub as an app, starting the hub if it isn't running. Older JASPER: no-op."""
        try:
            import jasper_hub
            if not jasper_hub.supported(JASPER_DIR):
                return
            from jasper.screen import Overlay
            self.jhub = jasper_hub.HubLink(fs.NOTES, fs.post, JASPER_DIR, fs.VERSION)
            self.jhub.holds = set() if self.state.get("hey_jasper", True) else {"off"}
            self.jscreen = Overlay((fs.W, fs.H))
            self.jhub.start()
        except Exception as ex:
            self.jhub = None
            self.jstatus = f"JASPER hub failed: {ex.__class__.__name__}"

    # ----- Hey Jasper: always listening while Field Station runs, answers shown on screen (#37)
    def jasper_listen(self, on):
        """Start, pause or resume the listener. Needs JASPER 0.5 or newer; older ones just don't listen."""
        if self.jhub:
            self.jhub.hold("off", not on)
            return
        try:
            if on and not self.jlisten:
                from jasper.listener import Listener
                from jasper.screen import Overlay
                self.jscreen = Overlay((fs.W, fs.H))
                self.jlisten = Listener(self.jasper, on_event=lambda k, d: fs.post("jasper", what=k, data=d))
                sp = getattr(self.jlisten, "speaker", None)
                if sp is not None:        # JASPER ignores the mic while he talks; a chime counts as talking
                    talking = sp.busy
                    sp.busy = lambda: talking() or self.snd.busy()
                self.jlisten.start()
            elif self.jlisten:
                self.jlisten.pause(not on)
                self.jstatus = "" if on else "Hey Jasper off"
        except Exception as ex:
            self.jlisten = None
            self.jstatus = f"Hey Jasper failed: {ex.__class__.__name__}"

    def jasper_toggle(self):
        on = not self.state.get("hey_jasper", True)
        self.set_pref("hey_jasper", on)
        self.jasper_listen(on)
        self.say("Hey Jasper on" if on else "Hey Jasper off", None, 2)

    def jasper_tick(self):
        if self.jscreen and self.jscreen.active:
            self.dirty = True
        if self.jpaused_for_voice and not self.voice.recording:
            self.jpaused_for_voice = False
            if self.jhub:
                self.jhub.hold("voice-note", False)
            elif self.jlisten and self.state.get("hey_jasper", True):
                self.jlisten.pause(False)

    def toggle_voice(self):
        # VOICE NOTE needs the mic: JASPER lets go of it while recording
        if not self.voice.recording and self.jhub and not self.jpaused_for_voice:
            self.jhub.hold("voice-note", True, wait=True)   # the hub lets go of the mic before recording opens it
            self.jpaused_for_voice = True
        elif not self.voice.recording and self.jlisten and not self.jpaused_for_voice:
            self.jlisten.pause(True)
            self.jpaused_for_voice = True
        super().toggle_voice()

    def jasper_install(self):
        """One tap from SETTINGS: clone JASPER into ~/jasper and restart. No typing on the Pi."""
        if self.jasper or self.updating:
            return
        if os.path.isdir(JASPER_DIR):
            self.say("~/jasper is there but didn't load.", fs.WARN, 3)
            return
        if not self.ask_confirm("jasper", "Tap again to download JASPER"):
            return
        self.updating = True
        self.say("Getting JASPER...", fs.WARN, 60)

        def work():
            r = subprocess.run(["git", "clone", "--depth", "1", JASPER_URL, JASPER_DIR],
                               capture_output=True, text=True, timeout=120)
            if r.returncode == 0:
                fs.post("update", msg="JASPER installed. Restarting...", restart=True)
            else:
                offline = "resolve host" in r.stderr or "unable to access" in r.stderr
                fs.post("update", msg="No internet. Check Wi-Fi." if offline else "Couldn't get JASPER.", restart=False)
        threading.Thread(target=work, daemon=True).start()

    # ----- SETTINGS
    def open_settings(self):
        self.enter("settings")

    def set_pref(self, key, val):
        self.state[key] = val
        fs.save_state(self.state)
        apply_prefs(self.state)
        self.dirty = True

    def set_sound(self, level=None, taps=None):
        if level:
            self.set_pref("sound", level)
        if taps is not None:
            self.set_pref("tap_sound", taps)
        self.snd.set(level, taps)
        if level:
            self.snd.play("saved", level)      # hear the new level right away
        self.sys_t = 0                         # DEVICE INFO picks up the change

    def sound_label(self):
        """For DEVICE INFO. Runs off the main thread."""
        if self.snd.backend == "none":
            return "no sound output"
        out = self.state.get("sound", "medium") + (" (aplay)" if self.snd.backend == "aplay" else "")
        card = re.search(r"card \d+: .*?\[(.*?)\]", fs.run(["aplay", "-l"]))
        return out + (", " + card.group(1) if card else "")

    def draw_settings(self):
        st = self.state
        self.header(self.crumb("SETTINGS"))
        self.text("TEXT SIZE", (16, 54), 20, fs.MID)
        cur = st.get("text_size") if st.get("text_size") in TEXT_SIZES else "M"
        bw = (fs.W - 24 - 2 * 10) // 3
        for i, (k, name) in enumerate([("S", "SMALL"), ("M", "MEDIUM"), ("L", "LARGE")]):
            self.button((12 + i * (bw + 10), 78, bw, 54), name, lambda k=k: self.set_pref("text_size", k),
                        active=k == cur, size=24)
        self.text("SPIN TIMER  (flashes and chimes when it ends)", (16, 146), 20, fs.MID)
        cur = spin_mins(st)
        bw = (fs.W - 24 - 3 * 10) // 4
        for i, m in enumerate(SPIN_MINS):
            self.button((12 + i * (bw + 10), 170, bw, 54), f"{m} MIN", lambda m=m: self.set_pref("spin_min", m),
                        active=m == cur, size=24)
        self.text("SOUND", (16, 238), 20, fs.MID)
        cur = st.get("sound") if st.get("sound") in sound.LEVELS else "medium"
        taps = st.get("tap_sound", True)
        bw = (fs.W - 24 - 4 * 10) // 5
        for i, (k, name) in enumerate(SOUND_LEVELS):
            self.button((12 + i * (bw + 10), 262, bw, 54), name, lambda k=k: self.set_sound(level=k),
                        active=k == cur, size=22)
        self.button((12 + 4 * (bw + 10), 262, bw, 54), "TAPS: " + ("ON" if taps else "OFF"),
                    lambda: self.set_sound(taps=not taps), active=taps and cur != "off", size=20)
        self.text("JASPER", (16, 348), 20, fs.MID)
        if self.jasper:
            on = self.state.get("hey_jasper", True)
            self.button((160, 332, 400, 54), "HEY JASPER: " + ("ON" if on else "OFF"), self.jasper_toggle,
                        size=22, active=on)
        else:
            label = "GET JASPER (add-on)" if not os.path.isdir(JASPER_DIR) else "JASPER DIDN'T LOAD"
            self.button((160, 332, 400, 54), label, self.jasper_install, size=22)
        self.back_button()

    # ----- HOME LAYOUT
    def open_layout(self):
        self.enter("layout")

    def layout_toggle(self, t):
        order, hidden, colors = layout(self.state)
        if t == "system":
            self.say("SYSTEM always stays. It's the way back.", None, 2)
            return
        hidden ^= {t}
        save_layout(self.state, order, hidden, colors)
        self.dirty = True

    def layout_move(self, t, d):
        order, hidden, colors = layout(self.state)
        i = order.index(t)
        j = i + d
        if 0 <= j < len(order):
            order[i], order[j] = order[j], order[i]
            save_layout(self.state, order, hidden, colors)
        self.dirty = True

    def layout_reset(self):
        if self.ask_confirm("resetlay", "Tap again to reset the home layout"):
            self.state.pop("layout", None)
            fs.save_state(self.state)
            self.say("Layout reset.", None, 2)

    def draw_layout(self):
        order, hidden, colors = layout(self.state)
        self.header(self.crumb("HOME LAYOUT"), "name: show/hide   square: color")
        cw, rh, gap = (fs.W - 34) // 2, 62, 7
        for i, t in enumerate(order):
            x = 12 + (i // 5) * (cw + 10)
            y = 52 + (i % 5) * (rh + gap)
            shown = t not in hidden
            col = colors.get(t)
            name = TILE_NAME[t]
            label = name if shown else name + "\nhidden"
            self.button((x, y, cw - 186, rh), f"{i + 1}. " + label, lambda t=t: self.layout_toggle(t),
                        fs.DIM if not shown else col, active=shown, size=18)
            self.button((x + cw - 180, y, 56, rh), "UP", lambda t=t: self.layout_move(t, -1), size=18)
            self.button((x + cw - 118, y, 56, rh), "DN", lambda t=t: self.layout_move(t, 1), size=18)
            r = pygame.Rect(x + cw - 56, y, 56, rh)
            pygame.draw.rect(self.s, col or fs.PANEL, r, border_radius=8)
            pygame.draw.rect(self.s, fs.FG if col else fs.DIM, r, 2, border_radius=8)
            if not col:
                img = fs.fixed_font(13).render("AUTO", True, fs.MID)
                self.s.blit(img, img.get_rect(center=r.center))
            self.buttons.append((r, lambda t=t, c=col: self.open_wheel("tile:" + t, c or fs.FG, "layout")))
        self.back_button()
        self.button((fs.W - 262, fs.H - 74, 250, 62), "RESET LAYOUT", self.layout_reset)

    def spin_done(self):
        if self.spin.get("file"):
            mark_done(self.spin["file"])
        self.say("Done. That counts.", None, 2)
        self.snd.play("done")
        self.respin()

    # ----- TODAY
    def open_today(self):
        self.mode = "today"

    def draw_today(self):
        now = datetime.datetime.now()
        mins = now.hour * 60 + now.minute
        blocks = today_blocks()
        self.header("TODAY", now.strftime("%a %H:%M"))
        if not blocks:
            self.text("Add lines like '08:00 Work' to today.md", (fs.W // 2, 200), 22, fs.MID, center=True)
            self.footer_home()
            return
        cur = max((i for i, b in enumerate(blocks) if b[0] <= mins), default=None)
        nxt = (cur + 1) if cur is not None else 0
        nxt = nxt if nxt < len(blocks) else None
        self.text("NOW", (24, 58), 18, fs.MID)
        self.text(blocks[cur][2] if cur is not None else "Before your day starts", (24, 80), 32)
        if nxt is not None:
            left = blocks[nxt][0] - mins
            self.text(f"NEXT in {left // 60}h {left % 60}m: {blocks[nxt][2]}" if left >= 60 else
                      f"NEXT in {left} min: {blocks[nxt][2]}", (24, 124), 22, fs.WARN)
        else:
            self.text("That's the last block. Finish line.", (24, 124), 22, fs.WARN)
        top = max(0, (cur or 0) - 2)
        for j, (m, hhmm, what) in enumerate(blocks[top:top + 6]):
            i = top + j
            y = 166 + j * 40
            col = fs.FG if i == cur else (fs.DIM if cur is not None and i < cur else fs.MID)
            if i == cur:
                pygame.draw.rect(self.s, fs.PANEL, (12, y - 4, fs.W - 24, 36), border_radius=6)
            self.text(hhmm, (24, y), 22, col)
            self.text(what[:48], (120, y), 22, col)
        self.footer_home()
        self.text("Edit today.md on your phone.", (200, fs.H - 52), 18, fs.DIM)

    # ----- STATUS
    def open_status(self):
        self.enter("status")
        self.stat_t = 0

    def refresh_status(self):
        def work():
            res = {}
            for name, host, port in status_checks():
                res[name] = probe(host, port)
            self.stat = res
            self.dirty = True
        self.stat_t = time.time()
        threading.Thread(target=work, daemon=True).start()

    def draw_status(self):
        if time.time() - self.stat_t > 15:
            self.refresh_status()
        checks = status_checks()
        self.header(self.crumb("STATUS"), "checks every 15s")
        if not checks:
            self.text("Add lines like 'Grove host 7777' to status.txt", (fs.W // 2, 200), 22, fs.MID, center=True)
        for i, (name, host, port) in enumerate(checks[:8]):
            y = 60 + i * 44
            ok, ms = self.stat.get(name, (None, None))
            col = fs.MID if ok is None else (fs.FG if ok else fs.RED)
            pygame.draw.circle(self.s, col, (34, y + 14), 10)
            self.text(name, (58, y), 24)
            self.text("checking" if ok is None else (f"UP {ms} ms" if ok else "DOWN"), (330, y + 2), 22, col)
            self.text(f"{host}:{port}"[:26], (520, y + 4), 17, fs.DIM)
        self.back_button()
        self.button((fs.W - 212, fs.H - 74, 200, 62), "CHECK NOW", self.refresh_status)

    # ----- WI-FI: see networks, join one, forget one, turn Wi-Fi on or off
    WIFI_PER = 5

    def open_wifi(self):
        back_from_net = self.mode in ("wifinet", "wifipw")
        self.enter("wifi")
        self.keyboard = False
        if not back_from_net or getattr(self, "wifi", None) is None:
            self.wifi_page = 0
            self.wifi_refresh(rescan=getattr(self, "wifi", None) is None)
        self.dirty = True

    @staticmethod
    def wifi_startup():
        try:
            wifi_no_powersave()
            ok, out, _ = nm(["-t", "-f", "DEVICE,STATE,CONNECTION", "device", "status"])
            wifi_log("app start: " + "; ".join(ln for ln in out.splitlines() if ln.startswith("wlan")))
        except Exception as ex:
            wifi_log(f"startup check failed: {ex.__class__.__name__}")

    def wifi_work(self, busy, fn=None, rescan=False):
        """Run fn() (returns (ok, message)) off the main thread, then reload the list.
        With no busy text it's a quiet refresh: it never blocks a tap, and is skipped while anything else runs."""
        if busy and getattr(self, "wifi_job", False):
            self.say("Wait, still busy.", fs.WARN, 2)
            return
        if not busy and (getattr(self, "wifi_job", False) or getattr(self, "wifi_quiet", False)):
            return
        self.wifi_gen = getattr(self, "wifi_gen", 0) + 1
        gen = self.wifi_gen
        if busy:
            self.wifi_job, self.wifi_busy = True, busy
        else:
            self.wifi_quiet = True
        self.wifi_t = time.time()
        self.dirty = True

        def work():
            ok, msg = True, ""
            try:
                if fn:
                    ok, msg = fn()
            except Exception as ex:
                ok, msg = False, f"Wi-Fi error: {ex.__class__.__name__}"
            try:
                state = wifi_state(rescan)
            except Exception:
                state = None
            fs.post("wifi", ok=ok, msg=msg, state=state, gen=gen, quiet=not busy)
        threading.Thread(target=work, daemon=True).start()

    def wifi_refresh(self, rescan=False):
        self.wifi_work("Scanning..." if rescan else "", rescan=rescan)

    def wifi_scan(self):
        self.wifi_work("Scanning...", rescan=True)

    def wifi_done(self, e):
        """A Wi-Fi job finished (main thread)."""
        if e.quiet:
            self.wifi_quiet = False
            if getattr(self, "wifi_job", False):
                return            # an action started meanwhile; its own reload is newer
        else:
            self.wifi_job, self.wifi_busy = False, ""
        if e.state is not None:
            self.wifi = e.state
            if self.mode == "wifinet":   # keep the open network's details current
                self.wifi_net = next((n for n in self.wifi_nets() if n["ssid"] == self.wifi_net["ssid"]),
                                     self.wifi_net)
        if e.msg:
            self.say(e.msg, None if e.ok else fs.WARN, 3)
            self.snd.play("done" if e.ok else "error")

    def wifi_nets(self):
        return (getattr(self, "wifi", None) or {}).get("nets", [])

    def wifi_active(self):
        return next((n for n in self.wifi_nets() if n["active"]), None)

    @staticmethod
    def wifi_bars(sig):
        return 0 if sig is None else 1 + (sig >= 30) + (sig >= 55) + (sig >= 80)

    def draw_bars(self, x, y, sig, col):
        on = self.wifi_bars(sig)
        for i in range(4):
            h = 6 + i * 5
            pygame.draw.rect(self.s, col if i < on else fs.DIM, (x + i * 8, y + 22 - h, 5, h), border_radius=1)

    def draw_wifi(self):
        w = getattr(self, "wifi", None)
        busy = getattr(self, "wifi_busy", "")
        if w and not busy and not w.get("error") and time.time() - getattr(self, "wifi_t", 0) > 20:
            self.wifi_refresh()   # quiet refresh, no new scan
        act = self.wifi_active()
        right = "off" if w and not w["radio"] and not w.get("error") else (act["ssid"][:22] if act else "not connected")
        self.header(self.crumb("WI-FI"), right)
        nets = self.wifi_nets()
        pages = max(1, (len(nets) + self.WIFI_PER - 1) // self.WIFI_PER)
        self.wifi_page = min(getattr(self, "wifi_page", 0), pages - 1)
        cx = fs.W // 2
        if w is None:
            self.text("Looking for networks...", (cx, 190), 24, fs.MID, center=True)
        elif w.get("error") == "nonm":
            self.text("Wi-Fi settings need NetworkManager.", (cx, 170), 24, fs.MID, center=True)
            self.text("It comes with Raspberry Pi OS Bookworm and newer.", (cx, 210), 18, fs.DIM, center=True)
        elif not w["radio"]:
            self.text("Wi-Fi is off.", (cx, 170), 28, fs.MID, center=True)
            self.text("Tap WI-FI ON to turn it back on. Sync needs it.", (cx, 214), 18, fs.DIM, center=True)
        elif not nets:
            self.text("No networks found.", (cx, 170), 24, fs.MID, center=True)
            self.text("Tap SCAN to look again, or HIDDEN for one that doesn't show.", (cx, 210), 18, fs.DIM,
                      center=True)
        rh, gap = 56, 8
        for i, n in enumerate(nets[self.wifi_page * self.WIFI_PER:(self.wifi_page + 1) * self.WIFI_PER]):
            y = 54 + i * (rh + gap)
            r = pygame.Rect(12, y, fs.W - 24, rh)
            away = n["signal"] is None
            pygame.draw.rect(self.s, fs.PANEL, r, border_radius=8)
            pygame.draw.rect(self.s, fs.FG if n["active"] else (fs.OUTLINE or fs.DIM), r, 3 if n["active"] else 2,
                             border_radius=8)
            self.draw_bars(r.x + 16, y + 16, n["signal"], fs.FG)
            tag = ("CONNECTED" if n["active"] else "OUT OF RANGE" if away else "SAVED" if n["saved"] else
                   "OPEN" if not n["security"] else "")
            tcol = fs.FG if n["active"] else fs.WARN if tag == "OPEN" else fs.DIM if away else fs.MID
            tw = fs.font(16).size(tag)[0] if tag else 0
            name, f = n["ssid"], fs.font(22)
            while f.size(name)[0] > r.w - 90 - tw and len(name) > 4:
                name = name[:-4] + "..."
            self.text(name, (r.x + 66, y + 14), 22, fs.DIM if away else fs.FG)
            if tag:
                self.text(tag, (r.right - 16 - tw, y + 19), 16, tcol)
            self.buttons.append((r, lambda n=n: self.wifi_tap(n)))
        # status line: what it's doing, or where you are
        if busy:
            line, col = busy, fs.WARN
        elif act:
            line, col = f"On {act['ssid']}" + (f"   IP {w['ip']}" if w.get("ip") else ""), fs.MID
        else:
            line, col = ("Not connected. Tap a network to join." if w and w["radio"] else ""), fs.MID
        size = 17
        while size > 10 and fs.font(size).size(line)[0] > fs.W - 48:
            size -= 1
        self.text(line, (24, 380), size, col)
        # footer
        y, bw = fs.H - 70, (fs.W - 24 - 5 * 8) // 6
        on = bool(w and w["radio"])
        nm_ok = bool(w and not w.get("error"))
        row = [(self.back_label(), self.go_back, None, False),
               ("WI-FI\n" + ("ON" if on else "OFF"), self.wifi_toggle, None, on),
               ("HIDDEN", lambda: self.open_wform(None, hidden=True), None, False),
               ("SCAN", self.wifi_scan, None, False),
               ("PREV", lambda: self.wifi_turn(-1, pages), fs.DIM if self.wifi_page == 0 else None, False),
               ("NEXT", lambda: self.wifi_turn(1, pages), fs.DIM if self.wifi_page >= pages - 1 else None, False)]
        for i, (label, cb, col, active) in enumerate(row):
            if 0 < i < 4 and not nm_ok:
                col, cb = fs.DIM, (lambda: None)
            self.button((12 + i * (bw + 8), y, bw, 58), label, cb, col, active=active, size=18)

    def wifi_turn(self, d, pages):
        self.wifi_page = max(0, min(pages - 1, self.wifi_page + d))

    def wifi_toggle(self):
        w = getattr(self, "wifi", None)
        if not w or w.get("error"):
            return
        if w["radio"]:
            if not self.ask_confirm("wifioff", "Tap again. Sync stops until Wi-Fi is on."):
                return
            self.wifi_work("Turning Wi-Fi off...", lambda: self.wifi_radio(False))
        else:
            self.wifi_work("Turning Wi-Fi on...", lambda: self.wifi_radio(True))

    @staticmethod
    def wifi_radio(on):
        ok, _, err = nm(["radio", "wifi", "on" if on else "off"])
        if ok and on:
            time.sleep(4)   # give it a moment to find networks before the list reloads
        return ok, ("Wi-Fi on." if on else "Wi-Fi off.") if ok else wifi_error(err)

    def wifi_tap(self, n):
        if n["saved"] or n["active"]:
            self.wifi_net = n
            self.mode = "wifinet"
        elif not n["security"]:
            self.wifi_join(n["ssid"])
        else:
            self.open_wform(n)

    def wifi_join(self, ssid, password="", profile=None, hidden=False):
        self.mode = "wifi"
        self.wifi_work(f"Connecting to {ssid}...", lambda: wifi_connect(ssid, password, profile, hidden))

    # one saved network: connect, new password, forget
    def draw_wifinet(self):
        n = self.wifi_net
        self.header("WI-FI", "saved network")
        name, f = n["ssid"], fs.font(30)
        while f.size(name)[0] > fs.W - 48 and len(name) > 4:
            name = name[:-4] + "..."
        self.text(name, (24, 62), 30)
        rows = [("Status", "connected" if n["active"] else "out of range" if n["signal"] is None else "in range"),
                ("Signal", "-" if n["signal"] is None else f"{n['signal']}%"),
                ("Security", n["security"] or ("open" if n["signal"] is not None else "-")),
                ("Saved as", n["saved"] or "-")]
        if n["active"] and (self.wifi or {}).get("ip"):
            rows.append(("IP", self.wifi["ip"]))
        for i, (k, v) in enumerate(rows):
            y = 116 + i * 40
            self.text(k, (24, y), 22, fs.MID)
            self.text(v[:34], (200, y), 22)
        if n["signal"] is not None:
            self.draw_bars(330, 116 + 40, n["signal"], fs.FG)
        armed = self.confirm and self.confirm[0] == "wififorget" and time.time() < self.confirm[1]
        y, bw = fs.H - 70, (fs.W - 24 - 3 * 8) // 4
        self.button((12, y, bw, 58), "< WI-FI", self.open_wifi, size=20)
        self.button((12 + (bw + 8), y, bw, 58), "CONNECTED" if n["active"] else "CONNECT",
                    (lambda: None) if n["active"] else (lambda: self.wifi_join(n["ssid"], profile=n["saved"])),
                    fs.DIM if n["active"] else fs.WARN, size=20)
        self.button((12 + 2 * (bw + 8), y, bw, 58), "NEW\nPASSWORD", lambda: self.open_wform(n), size=18)
        self.button((12 + 3 * (bw + 8), y, bw, 58), "SURE?" if armed else "FORGET", self.wifi_forget, fs.RED,
                    active=armed, size=20)

    def wifi_forget(self):
        n = self.wifi_net
        msg = "Tap again. You'll drop off this network." if n["active"] else "Tap FORGET again to remove it"
        if not self.ask_confirm("wififorget", msg):
            return
        self.mode = "wifi"

        def go():
            ok, _, err = nm(["connection", "delete", "id", n["saved"]])
            return ok, f"Forgot {n['ssid']}." if ok else wifi_error(err)
        self.wifi_work(f"Forgetting {n['ssid']}...", go)

    # ----- BLUETOOTH: see devices, pair, connect, disconnect, forget, send sound to a speaker
    BT_PER = 5

    def open_bt(self):
        back_from_dev = self.mode == "btdev"
        self.enter("bt")
        if not back_from_dev or getattr(self, "bt", None) is None:
            self.bt_page = 0
            self.bt_work("")                       # quiet: the devices it already knows
        self.dirty = True

    def bt_work(self, busy, fn=None, scan=False, chime=None):
        """Run fn() (returns (ok, message)) off the main thread, then reload the list. No busy text: a quiet
        refresh that never blocks a tap and is skipped while anything else runs. Same as WI-FI."""
        if busy and getattr(self, "bt_job", False):
            self.say("Wait, still busy.", fs.WARN, 2)
            return
        if not busy and (getattr(self, "bt_job", False) or getattr(self, "bt_quiet", False)):
            return
        if busy:
            self.bt_job, self.bt_busy = True, busy
        else:
            self.bt_quiet = True
        self.bt_t = time.time()
        self.dirty = True

        def work():
            ok, msg = True, ""
            try:
                if fn:
                    ok, msg = fn()
            except Exception as ex:
                ok, msg = False, f"Bluetooth error: {ex.__class__.__name__}"
            try:
                state = bt.state(scan)
            except Exception:
                state = None
            fs.post("bt", ok=ok, msg=msg, state=state, quiet=not busy, chime=chime)
        threading.Thread(target=work, daemon=True).start()

    def bt_done(self, e):
        if e.quiet:
            self.bt_quiet = False
            if getattr(self, "bt_job", False):
                return
        else:
            self.bt_job, self.bt_busy, self.bt_code = False, "", None
            self.sys_t = 0                          # SYSTEM's tile shows the change
        if e.state is not None:
            self.bt = e.state
            if self.mode == "btdev":
                self.bt_dev = next((d for d in self.bt_devs() if d["mac"] == self.bt_dev["mac"]), self.bt_dev)
        if e.msg:
            self.say(e.msg, None if e.ok else fs.WARN, 3)
            self.snd.play((e.chime or "done") if e.ok else "error")

    def bt_devs(self):
        return (getattr(self, "bt", None) or {}).get("devs", [])

    def draw_bt(self):
        b = getattr(self, "bt", None)
        busy = getattr(self, "bt_busy", "")
        if b and not busy and not b.get("error") and time.time() - getattr(self, "bt_t", 0) > 20:
            self.bt_work("")
        on = bool(b and b["power"])
        conn = [d for d in self.bt_devs() if d["connected"]]
        right = "off" if b and not on and not b.get("error") else (conn[0]["name"][:22] if conn else "")
        self.header(self.crumb("BLUETOOTH"), right)
        devs = self.bt_devs()
        pages = max(1, (len(devs) + self.BT_PER - 1) // self.BT_PER)
        self.bt_page = min(getattr(self, "bt_page", 0), pages - 1)
        cx = fs.W // 2
        if b is None:
            self.text("Looking for Bluetooth...", (cx, 190), 24, fs.MID, center=True)
        elif b.get("error") == "nobluez":
            self.text("Bluetooth settings need bluetoothctl.", (cx, 170), 24, fs.MID, center=True)
            self.text("sudo apt install bluez, then restart.", (cx, 210), 18, fs.DIM, center=True)
        elif b.get("error") == "noctl":
            self.text("No Bluetooth found on this Pi.", (cx, 170), 24, fs.MID, center=True)
            self.text("A Pi 3B+ has it built in. A USB dongle works on others.", (cx, 210), 18, fs.DIM,
                      center=True)
        elif not on:
            self.text("Bluetooth is off.", (cx, 170), 28, fs.MID, center=True)
            self.text("Tap BLUETOOTH ON to use a speaker, headphones or a keyboard.", (cx, 214), 18, fs.DIM,
                      center=True)
        elif not devs:
            self.text("No devices yet.", (cx, 170), 24, fs.MID, center=True)
            self.text("Put your speaker or keyboard in pairing mode, then tap SCAN.", (cx, 210), 18, fs.DIM,
                      center=True)
        rh, gap = 56, 8
        for i, d in enumerate(devs[self.bt_page * self.BT_PER:(self.bt_page + 1) * self.BT_PER]):
            y = 54 + i * (rh + gap)
            r = pygame.Rect(12, y, fs.W - 24, rh)
            pygame.draw.rect(self.s, fs.PANEL, r, border_radius=8)
            pygame.draw.rect(self.s, fs.FG if d["connected"] else (fs.OUTLINE or fs.DIM), r,
                             3 if d["connected"] else 2, border_radius=8)
            self.text(d["kind"][:10], (r.x + 14, y + 19), 15, fs.MID)
            sound_here = d["connected"] and d["audio"] and b.get("output") and \
                d["name"].lower() in b["output"].lower()
            tag = ("SOUND HERE" if sound_here else "CONNECTED" if d["connected"] else "PAIRED" if d["paired"]
                   else "TAP TO PAIR")
            tcol = fs.FG if d["connected"] else fs.MID if d["paired"] else fs.WARN
            tw = fs.font(16).size(tag)[0]
            name, f = d["name"], fs.font(22)
            while f.size(name)[0] > r.w - 160 - tw and len(name) > 4:
                name = name[:-4] + "..."
            self.text(name, (r.x + 130, y + 14), 22)
            self.text(tag, (r.right - 16 - tw, y + 19), 16, tcol)
            self.buttons.append((r, lambda d=d: self.bt_tap(d)))
        code = getattr(self, "bt_code", None)
        if busy and code:                # a keyboard asks you to type a code on it
            box = pygame.Rect(60, 120, fs.W - 120, 210)
            pygame.draw.rect(self.s, fs.PANEL, box, border_radius=12)
            pygame.draw.rect(self.s, fs.WARN, box, 3, border_radius=12)
            self.text("On the keyboard, type", (box.centerx, box.y + 30), 22, fs.MID, center=True)
            self.text(code, (box.centerx, box.y + 76), 56, fs.WARN, center=True)
            self.text("then press Enter", (box.centerx, box.y + 160), 22, fs.MID, center=True)
        if busy:
            line, col = busy, fs.WARN
        elif conn and not b.get("pipewire", True) and any(d["audio"] for d in conn):
            line, col = "Sound stays on the Pi until you tap the speaker, then GET BT SOUND.", fs.WARN
        elif conn:
            line, col = "Connected: " + ", ".join(d["name"] for d in conn), fs.MID
        elif b and on and devs:
            line, col = "Tap a device to pair or connect.", fs.MID
        else:
            line, col = "", fs.MID
        size = 17
        while size > 10 and fs.font(size).size(line)[0] > fs.W - 48:
            size -= 1
        self.text(line, (24, 380), size, col)
        y, bw = fs.H - 70, (fs.W - 24 - 4 * 8) // 5
        ok = bool(b and not b.get("error"))
        row = [(self.back_label(), self.go_back, None, False),
               ("BLUETOOTH\n" + ("ON" if on else "OFF"), self.bt_toggle, None if ok else fs.DIM, on),
               ("SCAN", self.bt_scan, None if ok and on else fs.DIM, False),
               ("PREV", lambda: self.bt_turn(-1, pages), fs.DIM if self.bt_page == 0 else None, False),
               ("NEXT", lambda: self.bt_turn(1, pages), fs.DIM if self.bt_page >= pages - 1 else None, False)]
        for i, (label, cb, col, active) in enumerate(row):
            self.button((12 + i * (bw + 8), y, bw, 58), label, cb, col, active=active, size=18)

    def bt_turn(self, d, pages):
        self.bt_page = max(0, min(pages - 1, self.bt_page + d))

    def bt_scan(self):
        b = getattr(self, "bt", None)
        if b and b["power"] and not b.get("error"):
            self.bt_work("Looking for devices (8 seconds)...", scan=True)

    def bt_toggle(self):
        b = getattr(self, "bt", None)
        if not b or b.get("error"):
            return
        if b["power"]:
            if any(d["connected"] for d in self.bt_devs()) and \
                    not self.ask_confirm("btoff", "Tap again. Connected devices drop off."):
                return
            self.bt_work("Turning Bluetooth off...", lambda: bt.power(False))
        else:
            self.bt_work("Turning Bluetooth on...", lambda: bt.power(True))

    def bt_tap(self, d):
        if d["paired"]:
            self.bt_dev = d
            self.mode = "btdev"
        else:
            self.bt_code = None
            self.bt_work(f"Pairing with {d['name']}... say yes on it if it asks.",
                         lambda: bt.pair(d["mac"], d["name"], on_code=lambda c: fs.post("btcode", code=c)),
                         chime="saved")

    # one paired device: connect or disconnect, use it for sound, forget
    def draw_btdev(self):
        d = self.bt_dev
        out = (getattr(self, "bt", None) or {}).get("output", "")
        here = d["connected"] and d["audio"] and out and d["name"].lower() in out.lower()
        self.header("BLUETOOTH", d["kind"].lower())
        name, f = d["name"], fs.font(30)
        while f.size(name)[0] > fs.W - 48 and len(name) > 4:
            name = name[:-4] + "..."
        self.text(name, (24, 62), 30)
        rows = [("Status", "connected" if d["connected"] else "paired, not connected"),
                ("Type", d["kind"].lower()),
                ("Reconnects", "on its own" if d.get("trusted") else "when you tap CONNECT"),
                ("Address", d["mac"])]
        if d["audio"]:
            rows.append(("Sound", "plays here" if here else "plays on " + (out or "the Pi")))
        for i, (k, v) in enumerate(rows):
            y = 116 + i * 40
            self.text(k, (24, y), 22, fs.MID)
            self.text(v[:34], (220, y), 22)
        armed = self.confirm and self.confirm[0] == "btforget" and time.time() < self.confirm[1]
        y, bw = fs.H - 70, (fs.W - 24 - 3 * 8) // 4
        self.button((12, y, bw, 58), "< BLUETOOTH", self.open_bt, size=18)
        if d["connected"]:
            self.button((12 + (bw + 8), y, bw, 58), "DISCONNECT",
                        lambda: self.bt_act(f"Disconnecting {d['name']}...", lambda: bt.disconnect(d["mac"], d["name"])),
                        size=18)
        else:
            self.button((12 + (bw + 8), y, bw, 58), "CONNECT",
                        lambda: self.bt_act(f"Connecting to {d['name']}...", lambda: bt.connect(d["mac"], d["name"])),
                        fs.WARN, size=20)
        pw = (getattr(self, "bt", None) or {}).get("pipewire", True)
        if d["audio"] and not pw:        # Bluetooth sound needs PipeWire: one tap gets it
            armed_pw = self.confirm and self.confirm[0] == "btsound" and time.time() < self.confirm[1]
            self.button((12 + 2 * (bw + 8), y, bw, 58), "SURE?" if armed_pw else "GET BT\nSOUND",
                        self.bt_get_sound, fs.WARN, active=armed_pw, size=18)
        else:
            can_sound = d["audio"] and d["connected"] and not here
            self.button((12 + 2 * (bw + 8), y, bw, 58), "SOUND\nHERE" if here else "USE FOR\nSOUND",
                        (lambda: self.bt_act("Switching sound...", lambda: bt.use_for_sound(d["name"]), "saved"))
                        if can_sound else (lambda: None), None if can_sound else fs.DIM, active=here, size=18)
        self.button((12 + 3 * (bw + 8), y, bw, 58), "SURE?" if armed else "FORGET", self.bt_forget, fs.RED,
                    active=armed, size=20)

    def bt_get_sound(self, password=None):
        """One tap (and a second to be sure): install PipeWire so sound can play on Bluetooth, then restart.
        If sudo wants a password, the password screen asks for it and this runs again with it."""
        if password is None and not self.ask_confirm("btsound", "Tap again: installs PipeWire, a few minutes"):
            return

        def go():
            ok, msg = bt.setup_pipewire(os.path.join(fs.NOTES, "settings", "bt-sound-log.txt"), password)
            if ok:      # restart so pygame's sound reconnects through PipeWire
                fs.post("update", msg=msg + " Restarting...", restart=True)
            elif msg in (bt.NEEDS_PASSWORD, bt.WRONG_PASSWORD):
                fs.post("btsudo", msg=msg if password else "")
                return False, ""
            return ok, "" if ok else msg
        self.bt_act("Getting Bluetooth sound. A few minutes, keep the Pi on...", go)

    def open_sudo_form(self, msg=""):
        """The Wi-Fi password screen, asking for the Pi's own password (for sudo). Never saved."""
        self.wform = {"ssid": "", "pw": "", "profile": None, "hidden": False, "step": "pw", "show": False,
                      "back": "btdev", "sudo": True}
        self.mode = "wifipw"
        self.keyboard = True
        self.sym = self.caps = self.shift = self.shift_manual = False
        if msg:
            self.say(msg, fs.WARN, 3)
            self.snd.play("error")
        self.dirty = True

    def bt_act(self, busy, fn, chime=None):
        self.mode = "bt"
        self.bt_work(busy, fn, chime=chime)

    def bt_forget(self):
        d = self.bt_dev
        if not self.ask_confirm("btforget", f"Tap again to forget {d['name'][:20]}"):
            return
        self.bt_act(f"Forgetting {d['name']}...", lambda: bt.forget(d["mac"], d["name"]))

    # typing a network name (hidden networks) and password, with the on-screen keyboard
    def open_wform(self, n, hidden=False):
        if hidden and not (getattr(self, "wifi", None) or {}).get("radio"):
            return
        self.wform = {"ssid": n["ssid"] if n else "", "pw": "", "profile": n["saved"] if n else None,
                      "hidden": hidden, "step": "ssid" if hidden else "pw", "show": False,
                      "back": "wifinet" if n and n["saved"] else "wifi"}
        self.mode = "wifipw"
        self.keyboard = True
        self.sym = self.caps = self.shift = self.shift_manual = False
        self.dirty = True

    def wform_cancel(self):
        self.wform["pw"] = ""
        self.keyboard = False
        self.mode = self.wform["back"]
        self.dirty = True

    def wform_next(self):
        f = self.wform
        if f.get("sudo"):
            if not f["pw"]:
                self.say("Type your Pi password first.", fs.WARN, 2)
                return
            pw, f["pw"] = f["pw"], ""             # don't keep it on the form
            self.keyboard = False
            self.mode = "btdev"
            self.bt_get_sound(pw)
            return
        if f["step"] == "ssid":
            if not f["ssid"].strip():
                self.say("Type the network name first.", fs.WARN, 2)
                return
            f["step"] = "pw"
            self.dirty = True
            return
        pw = f["pw"]
        if (pw or not f["hidden"]) and not 8 <= len(pw) <= 63:
            self.say("Wi-Fi passwords are 8 to 63 characters.", fs.WARN, 3)
            return
        self.keyboard = False
        self.wifi_join(f["ssid"].strip() if f["hidden"] else f["ssid"], pw, f["profile"], f["hidden"])

    def wform_show(self):
        self.wform["show"] = not self.wform["show"]
        self.dirty = True

    def draw_wifipw(self):
        f = self.wform
        pw_step = f["step"] == "pw"
        sudo = f.get("sudo")
        title = ("PI PASSWORD" if sudo else "HIDDEN NETWORK" if f["hidden"] else "NEW PASSWORD" if f["profile"]
                 else "JOIN NETWORK")
        self.header(title, "to install Bluetooth sound" if sudo else
                    (f["ssid"][:24] if pw_step else "step 1 of 2: name") if f["hidden"] or pw_step else "")
        label = ("Your Pi login password (sudo). Used once, never saved." if sudo else
                 ("Password" + ("  (leave empty for an open network)" if f["hidden"] else "")) if pw_step
                 else "Network name (exactly as it is, capitals count)")
        self.text(label, (16, 52), 16, fs.MID)
        box = pygame.Rect(12, 74, fs.W - 24, 56)
        pygame.draw.rect(self.s, fs.PANEL, box, border_radius=10)
        pygame.draw.rect(self.s, fs.OUTLINE or fs.FG, box, 2, border_radius=10)
        val = f["pw"] if pw_step else f["ssid"]
        shown = val if (not pw_step or f["show"]) else "*" * len(val)
        cursor = "_" if int(time.time() * 2) % 2 else " "
        fnt = fs.font(26)
        while fnt.size(shown + "_")[0] > box.w - 100 and shown:
            shown = shown[1:]   # long text scrolls: show the end you're typing
        self.text(shown + cursor, (box.x + 14, box.y + 12), 26)
        self.text(f"{len(val)}", (box.right - 50, box.y + 18), 16, fs.DIM)
        y, bw = 140, (fs.W - 24 - 2 * 10) // 3
        self.button((12, y, bw, 52), "CANCEL", self.wform_cancel, size=20)
        if pw_step:
            self.button((12 + bw + 10, y, bw, 52), "HIDE" if f["show"] else "SHOW", self.wform_show, size=20,
                        active=f["show"])
        self.button((12 + 2 * (bw + 10), y, bw, 52), "INSTALL" if sudo else "CONNECT" if pw_step else "NEXT",
                    self.wform_next,
                    fs.WARN, size=20)
        self.draw_keyboard()

    # ----- SCANLINE TEXTURE (any theme, light or dark)
    SCAN_LEVELS = [("AUTO", None), ("OFF", 0.0), ("SOFT", 0.25), ("MEDIUM", 0.45), ("STRONG", 0.7)]

    def scan_amount(self):
        """0..1 darkening for each line. AUTO keeps each theme's original look."""
        name = self.state.get("scan", "AUTO")
        amt = dict(self.SCAN_LEVELS).get(name)
        if amt is None:
            return 1.0 if fs.SCAN else 0.0
        return amt

    def cycle_scan(self):
        names = [n for n, _ in self.SCAN_LEVELS]
        cur = self.state.get("scan", "AUTO")
        self.state["scan"] = names[(names.index(cur) + 1) % len(names)] if cur in names else "AUTO"
        fs.save_state(self.state)
        self.dirty = True

    # ----- THEME: a two-row strip of theme cards that scrolls sideways. Swipe it, or tap < >.
    THEME_AREA = pygame.Rect(60, 54, 680, 192)
    THEME_TW, THEME_TH, THEME_GAP = 150, 92, 8

    def theme_max(self):
        cols = (len(fs.THEMES) + 2) // 2   # +1 for the NEW THEME card
        return max(0, cols * (self.THEME_TW + self.THEME_GAP) - self.THEME_GAP - self.THEME_AREA.w)

    def theme_scroll_to_current(self):
        """Open THEME with the theme in use on screen."""
        keys = [t[0] for t in fs.THEMES]
        cur = self.state.get("theme", "wasteland")
        col = (keys.index(cur) + 1) // 2 if cur in keys else 0
        step = self.THEME_TW + self.THEME_GAP
        off = getattr(self, "theme_off", 0)
        if col * step < off or col * step + self.THEME_TW > off + self.THEME_AREA.w:
            off = col * step - (self.THEME_AREA.w - self.THEME_TW) // 2
        self.theme_off = max(0, min(self.theme_max(), off))

    def open_theme(self):
        self.tdrag = None
        self.theme_scroll_to_current()
        self.enter("theme")

    def theme_page(self, d):
        step = self.THEME_TW + self.THEME_GAP
        self.theme_off = max(0, min(self.theme_max(), getattr(self, "theme_off", 0) + d * step * 4))
        self.dirty = True

    def theme_at(self, pos):
        """The theme card under a screen point, or None."""
        if not self.THEME_AREA.collidepoint(pos):
            return None
        step = self.THEME_TW + self.THEME_GAP
        x = pos[0] - self.THEME_AREA.x + getattr(self, "theme_off", 0)
        y = pos[1] - self.THEME_AREA.y
        col, row = x // step, y // (self.THEME_TH + self.THEME_GAP)
        if x % step >= self.THEME_TW or row > 1 or y % (self.THEME_TH + self.THEME_GAP) >= self.THEME_TH:
            return None
        i = col * 2 + row - 1
        if i == -1:
            return "+new"
        return fs.THEMES[i][0] if 0 <= i < len(fs.THEMES) else None

    def theme_drag(self, e):
        """Finger or mouse on the theme strip: drag scrolls it, a tap without a drag picks the theme."""
        d = self.tdrag
        if e.type == pygame.FINGERMOTION:
            pos = (int(e.x * fs.W), int(e.y * fs.H))
        elif e.type == pygame.MOUSEMOTION and e.buttons[0] and not getattr(e, "touch", False):
            pos = self.to_local(e.pos)
        elif e.type == pygame.FINGERUP or (e.type == pygame.MOUSEBUTTONUP and not getattr(e, "touch", False)):
            self.tdrag = None
            if not d["moved"]:
                key = self.theme_at(d["start"])
                if key == "+new":
                    self.open_tname()
                elif key:
                    self.set_theme(key=key)
            self.dirty = True
            return
        else:
            return
        dx = pos[0] - d["start"][0]
        if abs(dx) > 14:
            d["moved"] = True
        if d["moved"]:
            self.theme_off = max(0, min(self.theme_max(), d["off"] - dx))
            self.dirty = True

    def draw_theme(self):
        st = self.state
        cur, dark = st.get("theme", "wasteland"), st.get("dark", True)
        more = self.theme_max() > 0
        self.header(self.crumb("THEME"), ("dark mode" if dark else "light mode") + ("  |  swipe for more" if more else ""))
        area, tw, th, gap = self.THEME_AREA, self.THEME_TW, self.THEME_TH, self.THEME_GAP
        off = getattr(self, "theme_off", 0)
        self.s.set_clip(area)
        r = pygame.Rect(area.x - off, area.y, tw, th)
        if r.right >= area.x:
            pygame.draw.rect(self.s, fs.PANEL, r, border_radius=10)
            pygame.draw.rect(self.s, fs.OUTLINE or fs.FG, r, 2, border_radius=10)
            self.text("+", (r.centerx, r.y + 4), 40, fs.FG, center=True)
            self.text("NEW THEME", (r.centerx, r.y + 56), 16, fs.FG, center=True)
        for i, t in enumerate(fs.THEMES):
            x = area.x + ((i + 1) // 2) * (tw + gap) - off
            y = area.y + ((i + 1) % 2) * (th + gap)
            if x + tw < area.x or x > area.right:
                continue
            pal = list(t[2] if dark else t[3])
            for k, c in st.get("overrides", {}).get(theme_id(t[0], dark), {}).items():   # show your color changes
                if k.isdigit() and int(k) < 7:
                    pal[int(k)] = tuple(c[:3])
            r = pygame.Rect(x, y, tw, th)
            pygame.draw.rect(self.s, pal[0], r, border_radius=10)
            pygame.draw.rect(self.s, pal[1], r.inflate(-16, -40).move(0, 10), border_radius=6)
            pygame.draw.rect(self.s, pal[2] if t[0] == cur else pal[4], r, 4 if t[0] == cur else 2, border_radius=10)
            for j, word in enumerate(t[1].split(" ")[:2]):
                size = 15
                img = fs.fixed_font(size).render(word, True, pal[2])
                while img.get_width() > tw - 10 and size > 9:   # long custom names shrink to fit
                    size -= 1
                    img = fs.fixed_font(size).render(word, True, pal[2])
                self.s.blit(img, (r.centerx - img.get_width() // 2, y + 8 + j * 18))
            for k, c in enumerate(pal[2:7]):
                pygame.draw.circle(self.s, c, (x + 30 + k * 22, y + th - 18), 6)
        self.s.set_clip(None)
        if more:
            max_off = self.theme_max()
            self.button((12, area.y, 42, area.h), "<", lambda: self.theme_page(-1), size=24,
                        color=fs.FG if off > 0 else fs.DIM)
            self.button((area.right + 6, area.y, 42, area.h), ">", lambda: self.theme_page(1), size=24,
                        color=fs.FG if off < max_off else fs.DIM)
            # scroll bar under the strip: where you are in the list
            track = pygame.Rect(area.x, area.bottom + 3, area.w, 5)
            pygame.draw.rect(self.s, fs.DIM, track, border_radius=3)
            bw = max(30, int(track.w * area.w / (area.w + max_off)))
            bx = track.x + int((track.w - bw) * off / max_off)
            pygame.draw.rect(self.s, fs.FG, (bx, track.y, bw, track.h), border_radius=3)
        # colors row: outline + the active theme's 7 colors, tap any to change it
        y, g = 256, 8
        w = (fs.W - 24 - 7 * g) // 8
        ol = tuple(st["outline"]) if st.get("outline") else None
        cols = [("OUTLINE", ol or fs.OUTLINE or fs.FG, "outline")] + \
               [(SLOTS[i], getattr(fs, v), i) for i, v in enumerate(SLOT_VARS)]
        ov = st.get("overrides", {}).get(theme_id(cur, dark), {})
        for i, (name, col, slot) in enumerate(cols):
            r = pygame.Rect(12 + i * (w + g), y, w, 48)
            pygame.draw.rect(self.s, col, r, border_radius=8)
            changed = (slot == "outline" and ol) or (slot != "outline" and str(slot) in ov)
            pygame.draw.rect(self.s, fs.FG if changed else fs.DIM, r, 3 if changed else 1, border_radius=8)
            lbl = "AUTO" if slot == "outline" and not ol else name
            img = fs.fixed_font(13).render(lbl, True, (0, 0, 0) if luminance(col) > 0.35 else (255, 255, 255))
            self.s.blit(img, img.get_rect(center=r.center))
            self.buttons.append((r, lambda sl=slot, c=col: self.open_wheel(sl, c, "theme")))
        y = 318
        if self.is_custom(cur):
            w5 = (fs.W - 24 - 4 * 8) // 5
            x5 = [12 + k * (w5 + 8) for k in range(5)]
            self.button((x5[0], y, w5, 62), "DARK: " + ("ON" if dark else "OFF"), lambda: self.set_theme(dark=not dark),
                        active=dark, size=18)
            self.button((x5[1], y, w5, 62), "RESET", self.reset_colors, size=18)
            self.button((x5[2], y, w5, 62), "LINES:\n" + st.get("scan", "AUTO"), self.cycle_scan, size=16)
            self.button((x5[3], y, w5, 62), "RENAME", lambda: self.open_tname(cur), size=18)
            armed = self.confirm and self.confirm[0] == "deltheme" and time.time() < self.confirm[1]
            self.button((x5[4], y, w5, 62), "SURE?" if armed else "DELETE", self.delete_theme, fs.RED,
                        active=armed, size=18)
            self.text("Your theme. Tap a color to change it; it saves on its own.", (fs.W // 2, 384), 15, fs.DIM,
                      center=True)
        else:
            self.button((12, y, 250, 62), "DARK MODE: " + ("ON" if dark else "OFF"),
                        lambda: self.set_theme(dark=not dark), active=dark, size=20)
            self.button((274, y, 250, 62), "RESET COLORS", self.reset_colors, size=20)
            self.button((536, y, 252, 62), "LINES: " + st.get("scan", "AUTO"), self.cycle_scan, size=20)
            self.text("Tap a color to change it.", (fs.W // 2, 384), 15, fs.DIM, center=True)
        self.back_button()

    def is_custom(self, key):
        return any(t[0] == key for t in custom_themes(self.state))

    def open_tname(self, key=None):
        """Name screen for a new theme (key None) or a rename. Uses the on-screen keyboard."""
        name = next((t[1] for t in fs.THEMES if t[0] == key), "") if key else ""
        self.tname = {"key": key, "text": name}
        self.mode = "tname"
        self.keyboard = True
        self.sym = False
        self.caps, self.shift, self.shift_manual = True, True, True
        self.tdrag = None
        self.dirty = True

    def tname_cancel(self):
        self.keyboard = False
        self.caps = self.shift = False
        self.mode = "theme"
        self.dirty = True

    def tname_save(self):
        name = " ".join(self.tname["text"].split()).upper()[:16]
        if not name:
            self.say("Type a name first.", fs.WARN, 2)
            return
        st = self.state
        lst = st.get("custom_themes")
        lst = [t for t in lst if isinstance(t, dict) and "key" in t] if isinstance(lst, list) else []
        key = self.tname["key"]
        if key:
            for t in lst:
                if t["key"] == key:
                    t["name"] = name
        else:
            n = 1
            while any(t["key"] == f"my{n}" for t in lst):
                n += 1
            key = f"my{n}"
            lst.append({"key": key, "name": name, "dark": [list(c) for c in BW_DARK],
                        "light": [list(c) for c in BW_LIGHT]})
        st["custom_themes"] = lst
        fs.save_state(st)   # apply_theme reads the list from disk, so save first
        self.tname_cancel()
        self.set_theme(key=key)
        self.theme_scroll_to_current()
        self.say("Saved " + name + ". Tap a color to change it.", None, 3)

    def delete_theme(self):
        st = self.state
        key = st.get("theme")
        if not self.is_custom(key) or not self.ask_confirm("deltheme", "Tap again to delete this theme"):
            return
        st["custom_themes"] = [t for t in st.get("custom_themes", []) if isinstance(t, dict) and t.get("key") != key]
        for mode in ("dark", "light"):
            st.get("overrides", {}).pop(f"{key}:{mode}", None)
        fs.save_state(st)
        self.set_theme(key="wasteland")
        self.theme_scroll_to_current()
        self.say("Theme deleted.", None, 2)

    def draw_tname(self):
        t = self.tname
        self.header("RENAME THEME" if t["key"] else "NEW THEME", "starts black and white" if not t["key"] else "")
        box = pygame.Rect(12, 60, fs.W - 24, 64)
        pygame.draw.rect(self.s, fs.PANEL, box, border_radius=10)
        pygame.draw.rect(self.s, fs.OUTLINE or fs.FG, box, 2, border_radius=10)
        shown = t["text"].upper() + ("_" if int(time.time() * 2) % 2 else " ")
        self.text(shown if t["text"] else "_  type a name", (box.x + 16, box.y + 16), 28,
                  fs.FG if t["text"] else fs.DIM)
        self.text(f"{len(t['text'])}/16", (box.right - 70, box.y + 22), 16, fs.DIM)
        y = 140
        self.button((12, y, 250, 58), "CANCEL", self.tname_cancel, size=20)
        self.button((fs.W - 262, y, 250, 58), "SAVE", self.tname_save, size=20, active=True)
        self.draw_keyboard()

    def current_text(self):
        if self.mode == "tname":
            return self.tname["text"]
        if self.mode == "wifipw":
            return self.wform[self.wform["step"]]
        return super().current_text()

    def set_text(self, t):
        if self.mode == "tname":
            self.tname["text"] = t[:16]
            self.dirty = True
            return
        if self.mode == "wifipw":
            self.wform[self.wform["step"]] = t[:32 if self.wform["step"] == "ssid" else 63]
            self.dirty = True
            return
        super().set_text(t)

    def key_press(self, ch):
        if self.mode == "wifipw":
            if ch == "ENTER":
                self.wform_next()
            elif ch == "BACK":
                self.set_text(self.current_text()[:-1])
            elif ch != "\n":
                if self.shift:
                    ch = ch.upper()
                    self.shift = False
                self.set_text(self.current_text() + ch)
            return
        if self.mode == "tname":
            if ch == "ENTER":
                self.tname_save()
            elif ch == "BACK":
                self.set_text(self.tname["text"][:-1])
            elif ch != "\n":
                self.set_text(self.tname["text"] + ch.upper())
            return
        super().key_press(ch)

    def reset_colors(self):
        st = self.state
        if self.ask_confirm("resetcol", "Tap again to reset this theme's colors"):
            st.get("overrides", {}).pop(theme_id(st.get("theme", "wasteland"), st.get("dark", True)), None)
            fs.save_state(st)   # apply_theme reads overrides from disk, so save first
            self.set_theme(outline=None)
            self.say("Colors reset.", None, 2)

    # ----- COLOR WHEEL
    def open_wheel(self, slot, color, back):
        h, s_, v = colorsys.rgb_to_hsv(*(c / 255 for c in color[:3]))
        self.pick = {"slot": slot, "h": h, "s": s_, "v": v, "orig": tuple(color[:3]), "back": back,
                     "t": time.time()}
        self.mode = "wheel"

    def pick_color(self):
        p = self.pick
        r, g, b = colorsys.hsv_to_rgb(p["h"], p["s"], p["v"])
        return (int(r * 255), int(g * 255), int(b * 255))

    WHEEL_C = (190, 252)  # wheel centre on the 800x480 screen
    SLIDER = pygame.Rect(372, 102, 46, 300)

    def wheel_touch(self, pos):
        cx, cy = self.WHEEL_C
        dx, dy = pos[0] - cx, pos[1] - cy
        dist = math.hypot(dx, dy)
        if dist <= WHEEL_R + 12:
            self.pick["h"] = (math.atan2(dy, dx) / (2 * math.pi)) % 1.0
            self.pick["s"] = min(1.0, dist / WHEEL_R)
            if self.pick["v"] < 0.15:
                self.pick["v"] = 1.0
            self.dirty = True
            return True
        if self.SLIDER.inflate(30, 20).collidepoint(pos):
            self.pick["v"] = max(0.0, min(1.0, 1 - (pos[1] - self.SLIDER.y) / self.SLIDER.h))
            self.dirty = True
            return True
        return False

    def draw_wheel(self):
        p = self.pick
        tile = str(p["slot"]).startswith("tile:")
        name = "OUTLINE" if p["slot"] == "outline" else TILE_NAME[p["slot"][5:]] if tile else SLOTS[p["slot"]]
        self.header("PICK COLOR: " + name)
        cx, cy = self.WHEEL_C
        self.s.blit(wheel_surface(), (cx - WHEEL_R, cy - WHEEL_R))
        if p["v"] < 1.0:   # dim the wheel to show the chosen brightness
            shade = pygame.Surface((WHEEL_R * 2, WHEEL_R * 2), pygame.SRCALPHA)
            pygame.draw.circle(shade, (0, 0, 0, int(255 * (1 - p["v"]))), (WHEEL_R, WHEEL_R), WHEEL_R)
            self.s.blit(shade, (cx - WHEEL_R, cy - WHEEL_R))
        a = p["h"] * 2 * math.pi
        mx, my = cx + math.cos(a) * p["s"] * WHEEL_R, cy + math.sin(a) * p["s"] * WHEEL_R
        pygame.draw.circle(self.s, (255, 255, 255), (int(mx), int(my)), 11, 3)
        pygame.draw.circle(self.s, (0, 0, 0), (int(mx), int(my)), 13, 2)
        # brightness slider
        sl = self.SLIDER
        r, g, b = colorsys.hsv_to_rgb(p["h"], p["s"], 1.0)
        for i in range(sl.h):
            f = 1 - i / sl.h
            pygame.draw.line(self.s, (int(r * 255 * f), int(g * 255 * f), int(b * 255 * f)), (sl.x, sl.y + i), (sl.right, sl.y + i))
        pygame.draw.rect(self.s, fs.FG, sl, 2)
        ky = int(sl.y + (1 - p["v"]) * sl.h)
        pygame.draw.rect(self.s, fs.FG, (sl.x - 6, ky - 4, sl.w + 12, 8), border_radius=3)
        self.text("BRIGHT", (sl.x - 14, sl.bottom + 6), 14, fs.MID)
        # preview: new on top, old below
        col = self.pick_color()
        new = pygame.Rect(452, 62, 336, 150)
        pygame.draw.rect(self.s, col, new, border_radius=10)
        pygame.draw.rect(self.s, fs.FG, new, 2, border_radius=10)
        old = pygame.Rect(452, 220, 336, 50)
        pygame.draw.rect(self.s, p["orig"], old, border_radius=8)
        pygame.draw.rect(self.s, fs.DIM, old, 2, border_radius=8)
        self.text("was", (old.x + 10, old.y + 14), 18, (255, 255, 255) if luminance(p["orig"]) < 0.4 else (0, 0, 0))
        self.text("#%02X%02X%02X" % col, (452, 284), 26)
        self.text("drag the wheel, then brightness", (452, 324), 16, fs.DIM)
        if tile:
            self.button((452, 350, 336, 46), "USE THEME COLOR", self.wheel_default, size=18)
        self.button((452, fs.H - 74, 160, 62), "CANCEL", self.wheel_back)
        self.button((628, fs.H - 74, 160, 62), "DONE", self.wheel_done, fs.WARN)

    def wheel_back(self):
        self.mode = self.pick["back"]

    def wheel_done(self):
        col = list(self.pick_color())
        slot = self.pick["slot"]
        if slot == "outline":
            self.set_theme(outline=col)
        elif str(slot).startswith("tile:"):
            order, hidden, colors = layout(self.state)
            colors[slot[5:]] = tuple(col)
            save_layout(self.state, order, hidden, colors)
        else:
            st = self.state
            tid = theme_id(st.get("theme", "wasteland"), st.get("dark", True))
            st.setdefault("overrides", {}).setdefault(tid, {})[str(slot)] = col
            fs.save_state(st)
            self.set_theme()   # re-applies the theme with the new color
        self.wheel_back()

    def wheel_default(self):
        order, hidden, colors = layout(self.state)
        colors.pop(self.pick["slot"][5:], None)
        save_layout(self.state, order, hidden, colors)
        self.wheel_back()

    def sync_state(self):
        """Once a second: if .state.json changed on disk (the phone changed theme or colors), reload and re-apply."""
        if time.time() - self._state_t < 1:
            return
        self._state_t = time.time()
        m = state_mtime()
        if m == _state_seen[0]:
            return
        _state_seen[0] = m
        self.state = fs.load_state()
        fs.apply_theme(self.state.get("theme", "wasteland"), self.state.get("dark", True), self.state.get("outline"))
        apply_prefs(self.state)
        self.dirty = True

    def draw(self):
        self.sync_state()
        self.buttons = []
        self.s.fill(fs.BG)
        getattr(self, "draw_" + self.mode)()
        self.spin_flash()
        tap = getattr(self, "tap", None)
        if tap and tap[2] == self.mode and time.time() - tap[1] < 0.25:   # the button you touched lights up
            pygame.draw.rect(self.s, fs.WARN, tap[0].inflate(6, 6), 4, border_radius=10)
        msg, until, col = self.toast
        if msg and time.time() < until:
            col = col or fs.FG
            img = fs.font(22).render(msg, True, fs.BG)
            r = img.get_rect(center=(fs.W // 2, fs.H // 2))
            pygame.draw.rect(self.s, col, r.inflate(36, 24), border_radius=10)
            self.s.blit(img, r)
        amt = self.scan_amount()
        if amt > 0:
            # a see-through layer of dark lines: darkens whatever is under it, so it works on light themes too
            a = int(255 * amt)
            if getattr(self, "_scan_a", None) != a:
                self._scan = pygame.Surface((fs.W, fs.H), pygame.SRCALPHA)
                for y in range(0, fs.H, 4):
                    pygame.draw.line(self._scan, (0, 0, 0, a), (0, y), (fs.W, y))
                self._scan_a = a
            self.s.blit(self._scan, (0, 0))
        if self.jscreen:
            try:
                self.jscreen.draw(self.s)
            except Exception:
                self.jscreen = None
        if self.screen.get_size() == (fs.W, fs.H):
            self.screen.blit(self.s, (0, 0))
        else:
            self.screen.blit(pygame.transform.smoothscale(self.s, self.screen.get_size()), (0, 0))
        pygame.display.flip()

    # ----- PHONE-STYLE KEYBOARD
    ROWS = [("qwertyuiop", "1234567890"), ("asdfghjkl", "@#&*-+=()"), ("zxcvbnm", "_$\"':;/")]
    SYM = ["1234567890", "@#$_&-+()/", "*\"':;!?%"]

    def want_caps(self):
        if self.mode == "wifipw":
            return False          # names and passwords: no automatic capitals
        t = self.current_text().rstrip(" ")
        return t == "" or t.endswith((".", "?", "!", "\n"))

    def draw_keyboard(self):
        y0 = fs.H - fs.KB_H
        pygame.draw.rect(self.s, fs.BG, (0, y0, fs.W, fs.KB_H))
        if not self.caps and not self.shift_manual:
            self.shift = self.want_caps()
        self.kb_keys = []
        kh, gap, unit = 50, 4, (fs.W - 8) // 10
        held = self.held[0] if self.held else None

        def key(x, y, w, kind, val, label, alt=""):
            r = pygame.Rect(x + 2, y, w - gap, kh)
            on = held is not None and held[1:] == (kind, val)
            hot = kind == "shift" and (self.shift or self.caps)
            pygame.draw.rect(self.s, fs.MID if (on or hot) else fs.PANEL, r, border_radius=7)
            pygame.draw.rect(self.s, fs.OUTLINE or fs.DIM, r, 1, border_radius=7)
            col = fs.BG if (on or hot) else fs.FG
            if alt:
                self.text(alt, (r.x + 5, r.y + 2), 13, fs.BG if on else fs.MID)
            img = fs.font(22).render(label, True, col)
            self.s.blit(img, (r.centerx - img.get_width() // 2, r.centery - img.get_height() // 2 + (4 if alt else 0)))
            self.kb_keys.append((r, kind, val, alt))

        rows = [(r, "") for r in self.SYM] if self.sym else self.ROWS
        for i, (chars, alts) in enumerate(rows):
            y = y0 + 4 + i * (kh + gap)
            x = 4
            if i == 1 and len(chars) < 10:
                x += (10 - len(chars)) * unit // 2
            if i == 2 and not self.sym:
                key(4, y, int(unit * 1.5), "shift", None, "CAPS" if self.caps else "SHIFT")
                x = 4 + int(unit * 1.5)
            for j, ch in enumerate(chars):
                lab = ch.upper() if (self.shift and not self.sym) else ch
                key(x + j * unit, y, unit, "char", ch, lab, alts[j] if alts else "")
            if i == 2:
                dx = x + len(chars) * unit
                key(dx, y, fs.W - 4 - dx, "del", None, "DEL <")
        y = y0 + 4 + 3 * (kh + gap)
        enter = ("SAVE" if self.mode == "tname" else
                 ("INSTALL" if self.wform.get("sudo") else "JOIN" if self.wform["step"] == "pw" else "NEXT")
                 if self.mode == "wifipw" else
                 "ENTER" if self.kind == "quick" else "NEXT")
        row = [(int(unit * 1.5), "sym", None, "ABC" if self.sym else "123"), (unit, "char", ",", ","),
               (unit * 5, "char", " ", "SPACE"), (unit, "char", ".", "."), (0, "enter", None, enter)]
        x = 4
        for w, kind, val, lab in row:
            w = w or (fs.W - 4 - x)
            key(x, y, w, kind, val, lab)
            x += w

    def click(self, pos):
        if self.jscreen and self.jscreen.tap(pos):
            self.dirty = True
            return
        if self.mode == "wheel" and self.wheel_touch(pos):
            return
        if self.mode == "theme" and self.THEME_AREA.collidepoint(pos):
            self.tdrag = {"start": pos, "off": getattr(self, "theme_off", 0), "moved": False}
            return
        hit = next((r for r, _ in reversed(self.buttons) if r.collidepoint(pos)), None)
        self.tap = (hit, time.time(), self.mode) if hit else None
        if hit:
            self.snd.play("tap")
        if self.mode in ("edit", "tname", "wifipw") and self.keyboard:
            for r, kind, val, alt in self.kb_keys:
                if r.collidepoint(pos):
                    self.held = ((time.time(), kind, val), alt, time.time())
                    self.snd.play("tap")
                    if kind == "del":
                        self.key_press("BACK")
                    self.dirty = True
                    return
        super().click(pos)

    def kb_type(self, ch):
        self.key_press(ch)
        if self.caps:
            self.shift = True
        self.shift_manual = False

    def kb_release(self):
        if not self.held:
            return
        (t0, kind, val), alt, _ = self.held
        self.held = None
        long = time.time() - t0 > 0.45
        if kind == "char":
            self.kb_type(alt if (long and alt) else val)
        elif kind == "shift":
            if self.caps:
                self.caps, self.shift, self.shift_manual = False, False, True
            elif self.shift and time.time() - getattr(self, "_shift_t", 0) < 0.4:
                self.caps = True
            else:
                self.shift, self.shift_manual = not self.shift, True
            self._shift_t = time.time()
        elif kind == "sym":
            self.sym = not self.sym
        elif kind == "enter":
            self.key_press("ENTER")
        self.dirty = True

    def kb_repeat(self):
        """Holding DEL repeats: letters first, then whole words after 1.5 s."""
        if not self.held or self.held[0][1] != "del" or self.mode not in ("edit", "tname", "wifipw"):
            return
        (t0, _, _), alt, last = self.held
        now = time.time()
        if now - t0 < 0.45 or now - last < (0.06 if now - t0 < 1.5 else 0.18):
            return
        t = self.current_text()
        if now - t0 >= 1.5:
            t = re.sub(r"\S*\s*$", "", t) if not t.endswith(" ") else re.sub(r"\s*\S*\s*$", "", t)
            self.set_text(t)
        else:
            self.key_press("BACK")
        self.held = (self.held[0], alt, now)
        self.dirty = True

    # ----- DELETE (note view)
    def draw_view(self):
        super().draw_view()
        armed = self.confirm and self.confirm[0] == "delete" and time.time() < self.confirm[1]
        self.button((204, fs.H - 70, 180, 58), "SURE?" if armed else "DELETE", self.delete_note, fs.RED, active=armed)

    def delete_note(self):
        if not self.ask_confirm("delete", "Tap DELETE again to remove this note"):
            return
        trash = os.path.join(fs.NOTES, ".trash")
        os.makedirs(trash, exist_ok=True)
        src = os.path.join(fs.NOTES, self.view_name)
        dst = os.path.join(trash, self.view_name)
        try:
            if os.path.exists(dst):
                dst = os.path.join(trash, f"{int(time.time())}_{self.view_name}")
            os.replace(src, dst)
            self.say("Deleted. Kept a copy in .trash", None, 3)
            self.snd.play("delete")
        except Exception:
            self.say("Couldn't delete that note", fs.RED, 4)
            self.snd.play("error")
        self.open_log()

    # ----- UPDATE screen: update now, or try a test version (a branch on GitHub) without typing anything
    VERSIONS_PER = 4

    def open_update(self):
        self.enter("update")
        self.upd_page = 0
        if self.versions is None:
            self.versions_refresh()

    def versions_refresh(self):
        if getattr(self, "versions_busy", False):
            return
        self.versions_busy = True
        self.dirty = True

        def work():
            try:
                v = test_versions()
            except Exception as ex:
                v = {"error": f"Couldn't look: {ex.__class__.__name__}", "current": git_branch(), "list": []}
            fs.post("versions", state=v)
        threading.Thread(target=work, daemon=True).start()

    def version_pick(self, branch):
        if self.updating or branch == self.upd_branch:
            return
        label = "the normal version" if branch == "main" else version_name(branch)
        if not self.ask_confirm("ver:" + branch, f"Tap again to switch to {label}"):
            return
        self.updating = True
        self.say("Switching...", fs.WARN, 60)

        def work():
            ok, msg = switch_version(branch)
            fs.post("update", msg=msg, restart=ok)
        threading.Thread(target=work, daemon=True).start()

    def draw_update(self):
        test = self.upd_branch != "main"
        self.header(self.crumb("UPDATE"), "test version" if test else "normal version")
        cx = fs.W // 2
        now = ("Running test version: " + version_name(self.upd_branch)) if test else "Running the normal version."
        self.text(now, (24, 62), 20, fs.WARN if test else fs.MID)
        self.button((12, 94, fs.W - 24, 58), "UPDATE NOW", self.update_app, size=24)
        self.text("TEST VERSIONS", (24, 166), 18, fs.MID)
        v = self.versions
        rows = ([{"branch": "main", "name": "normal version", "date": "", "what": "Go back to the normal version"}]
                if test else []) + ([x for x in v["list"] if x["branch"] != self.upd_branch] if v else [])
        pages = max(1, (len(rows) + self.VERSIONS_PER - 1) // self.VERSIONS_PER)
        self.upd_page = min(getattr(self, "upd_page", 0), pages - 1)
        if getattr(self, "versions_busy", False) and not rows:
            self.text("Looking on GitHub...", (cx, 250), 22, fs.MID, center=True)
        elif v and v.get("error") and not rows:
            self.text(v["error"], (cx, 250), 22, fs.WARN, center=True)
        elif v is not None and not rows:
            self.text("No test versions right now.", (cx, 240), 22, fs.MID, center=True)
            self.text("When there's one to try, it shows here.", (cx, 274), 17, fs.DIM, center=True)
        rh, gap = 50, 6
        for i, x in enumerate(rows[self.upd_page * self.VERSIONS_PER:(self.upd_page + 1) * self.VERSIONS_PER]):
            y = 192 + i * (rh + gap)
            r = pygame.Rect(12, y, fs.W - 24, rh)
            pygame.draw.rect(self.s, fs.PANEL, r, border_radius=8)
            pygame.draw.rect(self.s, fs.OUTLINE or fs.DIM, r, 2, border_radius=8)
            name = x["name"].upper()
            self.text(name, (r.x + 16, y + 6), 20, fs.FG)
            what, f = (x["date"] + "  " if x["date"] else "") + x["what"], fs.font(15)
            while f.size(what)[0] > r.w - 32 and len(what) > 4:
                what = what[:-4] + "..."
            self.text(what, (r.x + 16, y + 29), 15, fs.MID)
            self.buttons.append((r, lambda b=x["branch"]: self.version_pick(b)))
        y = fs.H - 74
        self.back_button()
        self.button((222, y, 170, 62), "LOOK AGAIN", self.versions_refresh, size=20)
        if pages > 1:
            self.button((fs.W - 12 - 2 * 120 - 8, y, 120, 62), "PREV",
                        lambda: setattr(self, "upd_page", max(0, self.upd_page - 1)), size=20)
            self.button((fs.W - 12 - 120, y, 120, 62), "NEXT",
                        lambda: setattr(self, "upd_page", min(pages - 1, self.upd_page + 1)), size=20)

    # ----- UPDATE
    def update_app(self):
        if self.updating:
            return
        self.updating = True
        self.say("Checking GitHub...", fs.WARN, 30)

        def work():
            try:
                # Python rewrites its cache files; drop those local changes so they can't block the pull
                fs.run(["git", "-C", REPO, "checkout", "--", "pi/__pycache__"])
                ok, changed, log = git_pull(REPO)
                j_ok, j_changed = True, False
                if os.path.isdir(os.path.join(JASPER_DIR, ".git")):   # the JASPER add-on updates with the app
                    j_ok, j_changed, j_log = git_pull(JASPER_DIR)
                    log += "\n" + j_log
                try:   # full result, readable on the phone: FieldNotes/settings/update-log.txt
                    with open(os.path.join(fs.NOTES, "settings", "update-log.txt"), "w") as f:
                        f.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M}\n\n{log}")
                except OSError:
                    pass
                if git_branch() != "main" and (
                        not ok and ("no such ref was fetched" in log or "couldn't find remote ref" in log)
                        or ok and test_merged()):
                    # the test version is finished (merged into the normal version, or removed): go back to normal
                    ok2, msg = switch_version("main")
                    fs.post("update", msg=("Test version finished. " + msg) if ok2 else msg, restart=ok2)
                    return
                if not ok:
                    offline = "resolve host" in log or "unable to access" in log
                    err = [ln for ln in log.splitlines() if ln.strip()][-1][:38]
                    fs.post("update", msg="No internet. Check Wi-Fi." if offline else "Update failed: " + err, restart=False)
                elif changed or j_changed:
                    note = "" if j_ok else " (JASPER update failed)"
                    fs.post("update", msg="Updated" + note + ". Restarting...", restart=True)
                else:
                    fs.post("update", msg="Already up to date." if j_ok else "JASPER update failed.", restart=False)
            except Exception:
                fs.post("update", msg="Update failed.", restart=False)
        threading.Thread(target=work, daemon=True).start()

    def handle_key(self, e):
        if self.mode == "wifipw":
            if e.key == pygame.K_ESCAPE:
                self.wform_cancel()
            elif e.key == pygame.K_BACKSPACE:
                self.set_text(self.current_text()[:-1])
            elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
                self.wform_next()
            elif e.unicode and e.unicode.isprintable():
                self.set_text(self.current_text() + e.unicode)
            return
        if e.key == pygame.K_ESCAPE and self.mode == "wifinet":
            self.open_wifi()
            return
        if e.key == pygame.K_ESCAPE and self.mode == "btdev":
            self.open_bt()
            return
        if e.key == pygame.K_ESCAPE and self.mode in self.SUBS:
            self.go_back()
            return
        super().handle_key(e)

    def handle_user(self, e):
        if e.kind == "wifi":
            self.wifi_done(e)
            self.dirty = True
            return
        if e.kind == "bt":
            self.bt_done(e)
            self.dirty = True
            return
        if e.kind == "versions":
            self.versions_busy = False
            self.versions = e.state
            self.upd_branch = e.state.get("current") or self.upd_branch
            self.dirty = True
            return
        if e.kind == "btsudo":
            self.open_sudo_form(e.msg)
            return
        if e.kind == "btcode":
            self.bt_code = e.code
            self.snd.play("warn")
            self.dirty = True
            return
        if e.kind == "jasper":
            if e.what == "changed":       # the hub had Field Station save or close a note
                self.dirty = True
                return
            if e.what == "status":
                self.jstatus = e.data.get("text", "")
            elif e.what == "wake":
                self.snd.play("wake")
            elif e.what == "answer":
                speaker = getattr(self.jlisten, "speaker", None)
                spoken = e.data.get("spoken", False) if self.jhub else getattr(speaker, "speak", False)
                if not spoken:                              # when JASPER speaks the answer, his voice is the cue
                    self.snd.play("answer" if e.data.get("ok", True) else "nothing")
                mins = (e.data.get("data") or {}).get("minutes")
                if e.data.get("action") == "start_timer" and e.data.get("ok", True) and mins:
                    # "Hey Jasper, start timer 25 minutes": the Spin timer runs it, so it flashes and chimes
                    self.spin = {"text": f"JASPER timer: {mins} min", "file": None, "t0": time.time(),
                                 "secs": int(mins) * 60, "rung": 0}
            elif e.what == "nothing":
                self.snd.play("nothing")
            if self.jscreen:
                self.jscreen.event(e.what, e.data)
            self.dirty = True
            return
        if e.kind == "update":
            self.updating = False
            self.say(e.msg, fs.WARN if not e.restart else None, 3)
            if not e.restart:             # a restart plays the start chime instead
                self.snd.play("answer" if e.msg.startswith("Already") else "error")
            if e.restart:
                if self.jlisten:
                    self.jlisten.pause(True)
                self.draw()
                time.sleep(1.5)
                pygame.quit()
                os.execv(sys.executable, [sys.executable, os.path.abspath(__file__)] + sys.argv[1:])
            return
        if e.kind == "voice" and e.error:
            self.snd.play("error")
        super().handle_user(e)

    # ----- sounds for the v1 app's actions
    def save_note(self):
        ok = self.has_content()
        super().save_note()
        self.snd.play("saved" if ok else "warn")

    def ask_confirm(self, key, msg):
        sure = super().ask_confirm(key, msg)
        if not sure:
            self.snd.play("warn")
        return sure


def main():
    fs.App = App2
    pygame.mixer.pre_init(22050, -16, 1, 512)    # small, quick sounds; set before pygame.init() opens the mixer
    fs.main()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
