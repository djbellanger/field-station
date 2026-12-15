#!/usr/bin/env python3
"""Field Station launcher, v2.0.

Runs the v1 app in field_station.py and adds five screens on top:
  OPEN LOOPS   problem notes with no "Fix done" yet; checkbox to close, tap for details
  CAPTURE PAD  jump straight to one prompt (Who/What/When/Where/Why/How)
  SPIN         one small task picked for you, with a 10 minute timer
  TODAY        your goal sheet: where you are in the day and what's next
  STATUS       up/down lights for things on the network (Grove server, etc.)
plus a phone-style keyboard (hold DEL to repeat, hold a letter for its symbol, 123 page, auto caps),
DELETE on any note (moves it to ~/FieldNotes/.trash, so it's recoverable),
and UPDATE, which pulls the newest code from GitHub and restarts.

Settings live as plain text in ~/FieldNotes/settings so you can edit them in Obsidian on the phone:
  microtasks.md   one "- task" per line, mixed into SPIN
  today.md        one "HH:MM thing" per line, for TODAY
  status.txt      one "Name host port" per line, for STATUS
"""
import os, sys, re, time, math, random, socket, colorsys, threading, datetime, subprocess

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import field_station as fs   # noqa: E402
import pygame                # noqa: E402

fs.VERSION = "2.1.2"
REPO = os.path.dirname(HERE)
TEXT_SIZES = {"S": 0.88, "M": 1.0, "L": 1.15}
SPIN_MINS = (5, 10, 15, 25)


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
    new = fs.run(["git", "-C", path, "rev-parse", "HEAD"])
    return r.returncode == 0, old != new, f"{path}: exit {r.returncode}, {old[:7]} -> {new[:7]}\n{r.stdout}{r.stderr}"


def apply_prefs(state):
    """Settings that aren't colors: text size scales every font."""
    fs.TEXT_SCALE = TEXT_SIZES.get(state.get("text_size"), 1.0)


def spin_mins(state):
    m = state.get("spin_min")
    return m if m in SPIN_MINS else 10


# Home tiles: id, label. The order here is the default layout.
TILES = [("problem", "PROBLEM\nNOTE"), ("quick", "QUICK\nNOTE"), ("voice", "VOICE\nNOTE"),
         ("pad", "CAPTURE\nPAD"), ("loops", "OPEN\nLOOPS"), ("spin", "SPIN"), ("today", "TODAY"),
         ("log", "NOTE\nLOG"), ("status", "STATUS"), ("system", "SYSTEM")]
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
        self.jasper_mod = load_jasper()
        self.jasper = None
        if self.jasper_mod:
            try:
                self.jasper = self.jasper_mod.Engine(notes_dir=fs.NOTES)
            except Exception:
                self.jasper = None
        self.jlisten = self.jscreen = None
        self.jstatus = ""
        self.jpaused_for_voice = False
        if self.jasper and self.state.get("hey_jasper", True):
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
               "spin": self.open_spin, "today": self.open_today, "log": self.open_log, "status": self.open_status,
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
        while size > 10 and fs.font(size).size(line)[0] > fs.W - 336:   # keep clear of UPDATE
            size -= 1
        self.text(line, (16, 446), size, fs.MID)
        self.button((fs.W - 316, 436, 148, 38), "UPDATE", self.update_app, size=18)
        self.button((fs.W - 160, 436, 148, 38), "THEME", self.open_theme, size=18)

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

    def spin_flash(self):
        """For 10 seconds after a Spin timer ends, flash a thick border on whatever screen is showing."""
        sp = self.spin
        if not sp or not sp.get("t0"):
            return
        over = time.time() - sp["t0"] - sp["secs"]
        if 0 <= over < 10 and int(over * 2) % 2 == 0:
            pygame.draw.rect(self.s, fs.WARN, (0, 0, fs.W, fs.H), 12)

    def refresh_sys(self):
        super().refresh_sys()
        self.sysinfo["JASPER"] = self.jasper_label()

    def jasper_label(self):
        if self.jasper:
            v = "v" + getattr(self.jasper_mod, "__version__", "?")
            if self.jlisten:
                return v + ", " + (self.jstatus or "starting").replace("“", '"').replace("”", '"')
            return v + " loaded" + (", Hey Jasper off" if not self.state.get("hey_jasper", True) else "")
        return "installed, didn't load" if os.path.isdir(JASPER_DIR) else "not installed"

    # ----- Hey Jasper: always listening while Field Station runs, answers shown on screen (#37)
    def jasper_listen(self, on):
        """Start, pause or resume the listener. Needs JASPER 0.5 or newer; older ones just don't listen."""
        try:
            if on and not self.jlisten:
                from jasper.listener import Listener
                from jasper.screen import Overlay
                self.jscreen = Overlay((fs.W, fs.H))
                self.jlisten = Listener(self.jasper, on_event=lambda k, d: fs.post("jasper", what=k, data=d))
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
            if self.jlisten and self.state.get("hey_jasper", True):
                self.jlisten.pause(False)

    def toggle_voice(self):
        # VOICE NOTE needs the mic: JASPER lets go of it while recording
        if not self.voice.recording and self.jlisten and not self.jpaused_for_voice:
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
        self.mode = "settings"
        self.dirty = True

    def system_second(self):
        return ("SETTINGS", self.open_settings)

    def set_pref(self, key, val):
        self.state[key] = val
        fs.save_state(self.state)
        apply_prefs(self.state)
        self.dirty = True

    def draw_settings(self):
        st = self.state
        self.header("SETTINGS")
        self.text("TEXT SIZE", (16, 60), 20, fs.MID)
        cur = st.get("text_size") if st.get("text_size") in TEXT_SIZES else "M"
        bw = (fs.W - 24 - 2 * 10) // 3
        for i, (k, name) in enumerate([("S", "SMALL"), ("M", "MEDIUM"), ("L", "LARGE")]):
            self.button((12 + i * (bw + 10), 88, bw, 66), name, lambda k=k: self.set_pref("text_size", k),
                        active=k == cur, size=24)
        self.text("SPIN TIMER", (16, 172), 20, fs.MID)
        cur = spin_mins(st)
        bw = (fs.W - 24 - 3 * 10) // 4
        for i, m in enumerate(SPIN_MINS):
            self.button((12 + i * (bw + 10), 200, bw, 66), f"{m} MIN", lambda m=m: self.set_pref("spin_min", m),
                        active=m == cur, size=24)
        self.text("The screen flashes when a Spin timer ends.", (16, 284), 18, fs.DIM)
        self.button((12, 314, 380, 62), "HOME LAYOUT", self.open_layout, size=22)
        if self.jasper:
            on = self.state.get("hey_jasper", True)
            self.button((404, 314, 384, 62), "HEY JASPER: " + ("ON" if on else "OFF"), self.jasper_toggle,
                        size=22, active=on)
        else:
            label = "GET JASPER (add-on)" if not os.path.isdir(JASPER_DIR) else "JASPER DIDN'T LOAD"
            self.button((404, 314, 384, 62), label, self.jasper_install, size=22)
        y = fs.H - 74
        self.button((12, y, 200, 62), "< HOME", self.go_home)
        self.button((224, y, 200, 62), "THEME", self.open_theme)
        self.button((436, y, 200, 62), "SYSTEM", self.open_system)

    # ----- HOME LAYOUT
    def open_layout(self):
        self.mode = "layout"
        self.dirty = True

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
        self.header("HOME LAYOUT", "name: show/hide   square: color")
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
        y = fs.H - 74
        self.button((12, y, 200, 62), "< HOME", self.go_home)
        self.button((224, y, 250, 62), "RESET LAYOUT", self.layout_reset)
        self.button((588, y, 200, 62), "SETTINGS", self.open_settings)

    def spin_done(self):
        if self.spin.get("file"):
            mark_done(self.spin["file"])
        self.say("Done. That counts.", None, 2)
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
        self.mode = "status"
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
        self.header("STATUS", "checks every 15s")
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
        self.footer_home([("CHECK NOW", self.refresh_status, None)])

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
        super().open_theme()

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
        self.header("THEME", ("dark mode" if dark else "light mode") + ("  |  swipe for more" if more else ""))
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
        self.button((12, fs.H - 74, 200, 62), "< HOME", self.go_home)
        self.button((224, fs.H - 74, 200, 62), "SYSTEM", self.open_system)
        self.button((436, fs.H - 74, 200, 62), "SETTINGS", self.open_settings)
        self.button((648, fs.H - 74, 140, 62), "LAYOUT", self.open_layout)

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
        return super().current_text()

    def set_text(self, t):
        if self.mode == "tname":
            self.tname["text"] = t[:16]
            self.dirty = True
            return
        super().set_text(t)

    def key_press(self, ch):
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
        enter = "SAVE" if self.mode == "tname" else "ENTER" if self.kind == "quick" else "NEXT"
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
        if self.mode in ("edit", "tname") and self.keyboard:
            for r, kind, val, alt in self.kb_keys:
                if r.collidepoint(pos):
                    self.held = ((time.time(), kind, val), alt, time.time())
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
        if not self.held or self.held[0][1] != "del" or self.mode not in ("edit", "tname"):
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
        except Exception:
            self.say("Couldn't delete that note", fs.RED, 4)
        self.open_log()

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

    def handle_user(self, e):
        if e.kind == "jasper":
            if e.what == "status":
                self.jstatus = e.data.get("text", "")
            if self.jscreen:
                self.jscreen.event(e.what, e.data)
            self.dirty = True
            return
        if e.kind == "update":
            self.updating = False
            self.say(e.msg, fs.WARN if not e.restart else None, 3)
            if e.restart:
                if self.jlisten:
                    self.jlisten.pause(True)
                self.draw()
                time.sleep(1.5)
                pygame.quit()
                os.execv(sys.executable, [sys.executable, os.path.abspath(__file__)] + sys.argv[1:])
            return
        super().handle_user(e)


def main():
    fs.App = App2
    fs.main()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
