#!/usr/bin/env python3
"""Field Station UI v1.0
Touchscreen field notes for the Pi 3B+ and the WildBerry 5" DSI screen (800x480).
Notes save as markdown in ~/FieldNotes (same format as Field Notes v0.1),
photos go in ~/FieldNotes/photos, and Syncthing carries both to the phone.
Exit with ESC on the home screen or SYSTEM > EXIT APP."""
import os, sys, re, json, time, datetime, threading, subprocess, socket, shutil, signal

os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
import pygame

# FS_CURSOR v2: theme colored pointer, hidden until the touchpad or mouse moves; touch never shows it
def _fs_cursor():
    _flip, _get = pygame.display.flip, pygame.event.get
    st = {"show": False, "pos": (0, 0), "touch": 0.0}
    def flip(*a, **k):
        s = pygame.display.get_surface()
        if s is None or not st["show"]:
            return _flip()
        x, y = st["pos"]
        r = pygame.Rect(x, y, 15, 23).clip(s.get_rect())
        under = s.subsurface(r).copy() if r.w and r.h else None
        pts = [(x, y), (x, y + 17), (x + 4, y + 13), (x + 7, y + 20),
               (x + 10, y + 19), (x + 7, y + 12), (x + 12, y + 12)]
        g = globals()
        pygame.draw.polygon(s, g.get("FG", (255, 255, 255)), pts)
        pygame.draw.polygon(s, g.get("BG", (0, 0, 0)), pts, 1)
        _flip()
        if under is not None:
            s.blit(under, r.topleft)
    def get(*a, **k):
        ev = _get(*a, **k)
        redraw = False
        now = time.time()
        for e in ev:
            if e.type in (pygame.FINGERDOWN, pygame.FINGERMOTION, pygame.FINGERUP):
                st["touch"] = now
                if st["show"]:
                    st["show"] = False
                    redraw = True
            elif e.type == pygame.MOUSEMOTION and not getattr(e, "touch", False) and now - st["touch"] > 0.5:
                st["pos"] = e.pos
                st["show"] = True
                redraw = True
        if redraw:
            flip()
        return ev
    pygame.display.flip = flip
    pygame.display.update = lambda *a, **k: flip()
    pygame.event.get = get
_fs_cursor()


VERSION = "1.1"
W, H = 800, 480
NOTES = os.path.expanduser("~/FieldNotes")
PHOTOS = os.path.join(NOTES, "photos")
STATE = os.path.join(NOTES, ".state.json")
MODEL = os.path.expanduser("~/models/vosk-model-small-en-us-0.15")
WAV = "/tmp/fieldstation_voice.wav"

# ---- themes: (key, name, dark palette, light palette, scanlines)
# palette order: background, panel, text, mid, dim, warning, alert
THEMES = [
    ("wasteland", "WASTELAND", [(5,11,6),(10,24,13),(80,255,140),(45,170,90),(25,90,50),(255,195,70),(255,95,75)],
     [(214,232,200),(196,218,182),(18,70,30),(40,110,55),(120,160,110),(150,95,0),(170,40,30)], True),
    ("cyber", "CYBERPSYCHOSIS", [(10,4,18),(26,10,40),(0,240,255),(255,60,200),(90,40,120),(250,235,40),(255,40,90)],
     [(245,236,255),(230,215,250),(120,0,140),(0,130,160),(190,160,220),(170,120,0),(200,0,70)], True),
    ("medic", "MEDIC", [(14,22,36),(22,34,54),(225,235,248),(110,170,235),(60,85,120),(255,190,80),(255,95,95)],
     [(250,252,255),(234,241,250),(16,42,80),(30,100,190),(170,190,215),(190,110,0),(200,30,40)], False),
    ("amber", "AMBER TERMINAL", [(14,8,0),(30,18,2),(255,176,0),(200,120,0),(100,60,0),(255,230,150),(255,90,60)],
     [(250,238,210),(240,224,190),(110,60,0),(160,95,0),(210,180,130),(170,90,0),(180,40,20)], True),
    ("bunker", "BUNKER", [(6,14,34),(14,28,60),(255,210,60),(90,150,230),(40,70,120),(255,150,50),(255,90,80)],
     [(232,238,250),(214,224,244),(20,50,120),(180,130,0),(160,175,210),(190,100,0),(190,40,40)], False),
    ("arctic", "ARCTIC", [(8,18,28),(16,32,46),(200,240,255),(110,200,240),(50,90,120),(255,200,120),(255,110,120)],
     [(240,248,252),(222,238,246),(20,70,100),(40,140,190),(170,205,222),(180,110,20),(190,40,60)], False),
    ("tactical", "TACTICAL", [(20,22,14),(34,38,24),(210,200,150),(140,150,90),(70,76,46),(230,170,60),(220,90,60)],
     [(232,226,200),(220,212,180),(55,60,30),(100,110,55),(180,175,140),(160,100,0),(170,50,30)], False),
    ("blueprint", "BLUEPRINT", [(10,40,90),(16,52,110),(235,245,255),(150,200,255),(70,110,170),(255,220,120),(255,130,130)],
     [(236,244,255),(220,234,252),(10,50,120),(40,100,190),(170,195,230),(170,110,0),(190,40,40)], False),
    ("hazard", "HAZARD", [(16,16,16),(32,30,28),(255,140,0),(230,230,220),(80,76,70),(255,215,0),(255,70,50)],
     [(245,243,238),(232,228,220),(30,30,30),(220,110,0),(190,185,175),(190,120,0),(200,40,20)], False),
    ("night", "NIGHT SHIFT", [(10,0,0),(26,4,4),(255,60,50),(180,40,35),(90,20,18),(255,120,60),(255,160,120)],
     [(250,232,230),(240,215,212),(120,10,10),(170,40,35),(215,170,165),(170,70,0),(200,30,20)], True),
]
OUTLINES = [("AUTO", None), ("GREEN", (80,255,140)), ("CYAN", (0,220,255)), ("PINK", (255,70,200)),
            ("AMBER", (255,176,0)), ("WHITE", (235,235,235)), ("RED", (255,70,60)), ("BLUE", (60,120,255))]
BG = PANEL = FG = MID = DIM = WARN = RED = OUTLINE = None
SCAN = True


def apply_theme(key="wasteland", dark=True, outline=None):
    global BG, PANEL, FG, MID, DIM, WARN, RED, OUTLINE, SCAN
    t = next((t for t in THEMES if t[0] == key), THEMES[0])
    BG, PANEL, FG, MID, DIM, WARN, RED = t[2] if dark else t[3]
    SCAN = t[4] and dark
    OUTLINE = tuple(outline) if outline else None


apply_theme()

PROMPTS = [
    ("title", "Short title (optional)"),
    ("who", "Who's it a problem for?"),
    ("what", "What's the problem?"),
    ("started", "When did it start?"),
    ("where", "Where is it?"),
    ("why", "Why's it a problem?"),
    ("fix_idea", "Fix idea"),
    ("fix_done", "Fix done"),
    ("tags", "Tags"),
]
LABEL = {"who": "Who", "what": "What", "started": "Started", "where": "Where",
         "why": "Why", "fix_idea": "Fix idea", "fix_done": "Fix done", "tags": "Tags"}

FONT_PATHS = ["/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf",
              "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"]
_fonts = {}


def font(size):
    if size not in _fonts:
        f = None
        for p in FONT_PATHS:
            if os.path.exists(p):
                f = pygame.font.Font(p, size)
                break
        _fonts[size] = f or pygame.font.Font(None, int(size * 1.35))
    return _fonts[size]


def slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:40] or "note"


def load_state():
    try:
        with open(STATE) as f:
            return json.load(f)
    except Exception:
        return {}


def save_state(s):
    try:
        with open(STATE, "w") as f:
            json.dump(s, f)
    except Exception:
        pass


def wrap(text, fnt, width):
    lines = []
    for para in text.split("\n"):
        words = para.split(" ")
        cur = ""
        for w in words:
            test = (cur + " " + w) if cur else w
            if fnt.size(test)[0] <= width:
                cur = test
            else:
                if cur:
                    lines.append(cur)
                while fnt.size(w)[0] > width and len(w) > 1:
                    cut = len(w)
                    while cut > 1 and fnt.size(w[:cut])[0] > width:
                        cut -= 1
                    lines.append(w[:cut])
                    w = w[cut:]
                cur = w
        lines.append(cur)
    return lines


def post(kind, **data):
    try:
        pygame.event.post(pygame.event.Event(pygame.USEREVENT, kind=kind, **data))
    except Exception:
        pass


def run(cmd):
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout.strip()
    except Exception:
        return ""


# ---------------------------------------------------------------- hardware

class Voice:
    """Records from the USB mic with arecord and transcribes offline with Vosk."""

    def __init__(self):
        self.model = None
        self.status = "loading"
        self.proc = None
        self.t0 = 0
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self):
        try:
            import vosk
            vosk.SetLogLevel(-1)
            self.model = vosk.Model(MODEL)
            self.status = "ready"
        except Exception:
            self.status = "no model"

    @staticmethod
    def find_mic():
        out = run(["arecord", "-l"])
        for m in re.finditer(r"card (\d+): .*?\[(.*?)\]", out):
            if "Composite" not in m.group(2):   # skip the keyboard dongle's fake mic
                return m.group(1), m.group(2)
        return None

    @property
    def recording(self):
        return self.proc is not None

    def start(self):
        mic = self.find_mic()
        if not mic:
            return "No mic found. Plug in the USB mic."
        try:
            os.remove(WAV)
        except OSError:
            pass
        self.proc = subprocess.Popen(
            ["arecord", "-q", "-D", f"plughw:{mic[0]},0", "-f", "S16_LE",
             "-r", "16000", "-c", "1", "-d", "90", WAV],
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.t0 = time.time()
        return None

    def stop(self):
        if not self.proc:
            return
        p, self.proc = self.proc, None
        try:
            p.send_signal(signal.SIGINT)
            p.wait(timeout=3)
        except Exception:
            p.kill()
        threading.Thread(target=self._transcribe, daemon=True).start()

    def _transcribe(self):
        for _ in range(60):
            if self.status != "loading":
                break
            time.sleep(0.5)
        if not self.model:
            post("voice", text="", error="Voice model missing")
            return
        try:
            import vosk
            with open(WAV, "rb") as f:
                data = f.read()[44:]
            r = vosk.KaldiRecognizer(self.model, 16000)
            for i in range(0, len(data), 8000):
                r.AcceptWaveform(data[i:i + 8000])
            text = json.loads(r.FinalResult()).get("text", "")
            post("voice", text=text, error=None if text else "Didn't catch that")
        except Exception as e:
            post("voice", text="", error=f"Voice error: {e.__class__.__name__}")


class Camera:
    """Takes stills with picamera2. Stops the sensor between shots to save battery."""

    def __init__(self):
        self.cam = None
        self.busy = False

    def capture(self):
        if self.busy:
            return
        self.busy = True
        threading.Thread(target=self._capture, daemon=True).start()

    def _capture(self):
        try:
            from picamera2 import Picamera2
            if self.cam is None:
                self.cam = Picamera2()
                self.cam.configure(self.cam.create_still_configuration())
            self.cam.start()
            time.sleep(1.2)
            os.makedirs(PHOTOS, exist_ok=True)
            name = datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S") + ".jpg"
            path = os.path.join(PHOTOS, name)
            self.cam.capture_file(path)
            self.cam.stop()
            post("photo", path=path, error=None)
        except Exception:
            self.cam = None
            post("photo", path=None, error="Camera not found. Check the ribbon.")
        finally:
            self.busy = False


# ---------------------------------------------------------------- app

KB_ROWS = ["1234567890", "qwertyuiop", "asdfghjkl'", "zxcvbnm,.?"]
KB_H = 220


class App:
    def __init__(self, screen):
        self.screen = screen
        self.s = pygame.Surface((W, H))
        self.voice = Voice()
        self.state = load_state()
        apply_theme(self.state.get("theme", "wasteland"), self.state.get("dark", True), self.state.get("outline"))
        self.mode = "home"
        self.buttons = []
        self.toast = ("", 0, None)
        self.keyboard = False
        self.shift = False
        self.confirm = None
        self.running = True
        self.dirty = True
        self.busy_text = ""
        self.reset_note("problem")
        self.log_files, self.log_page, self.view_lines, self.view_top = [], 0, [], 0
        self.thumbs = {}
        self.sysinfo, self.sys_t = {}, 0

    def _check_camera(self):
        try:
            from picamera2 import Picamera2
            info = Picamera2.global_camera_info()
            self.cam_info = info[0].get("Model", "detected") if info else "not detected"
        except Exception:
            self.cam_info = "not detected"

    # ----- helpers
    def say(self, msg, color=None, secs=3):
        self.toast = (msg, time.time() + secs, color or FG)
        self.dirty = True

    def button(self, rect, label, cb, color=None, fill=None, size=22, active=False):
        border = color or OUTLINE or FG
        color = color or FG
        fill = fill or PANEL
        r = pygame.Rect(rect)
        pygame.draw.rect(self.s, color if active else fill, r, border_radius=8)
        pygame.draw.rect(self.s, border, r, 2, border_radius=8)
        f = font(size)
        lines = label.split("\n")
        total = len(lines) * f.get_linesize()
        y = r.centery - total // 2
        for ln in lines:
            img = f.render(ln, True, BG if active else color)
            self.s.blit(img, (r.centerx - img.get_width() // 2, y))
            y += f.get_linesize()
        self.buttons.append((r, cb))

    def text(self, txt, pos, size=20, color=None, center=False):
        img = font(size).render(txt, True, color or FG)
        x, y = pos
        if center:
            x -= img.get_width() // 2
        self.s.blit(img, (x, y))
        return img.get_width()

    def header(self, title, right=""):
        pygame.draw.rect(self.s, PANEL, (0, 0, W, 44))
        pygame.draw.line(self.s, OUTLINE or MID, (0, 44), (W, 44), 2)
        self.text(title, (14, 9), 24)
        r = right or datetime.datetime.now().strftime("%H:%M")
        img = font(22).render(r, True, MID)
        self.s.blit(img, (W - img.get_width() - 14, 10))

    def ask_confirm(self, key, msg):
        """Second tap within 3 s confirms. Returns True when confirmed."""
        if self.confirm and self.confirm[0] == key and time.time() < self.confirm[1]:
            self.confirm = None
            return True
        self.confirm = (key, time.time() + 3)
        self.say(msg, WARN)
        return False

    # ----- notes
    def reset_note(self, kind):
        self.kind = kind
        self.step = 0
        self.fields = {k: "" for k, _ in PROMPTS}
        self.body = ""
        self.photos = []
        self.noticed = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")
        if kind == "problem":
            self.fields["where"] = self.state.get("last_where", "")

    def current_text(self):
        return self.body if self.kind == "quick" else self.fields[PROMPTS[self.step][0]]

    def set_text(self, t):
        if self.kind == "quick":
            self.body = t
        else:
            self.fields[PROMPTS[self.step][0]] = t
        self.dirty = True

    def has_content(self):
        if self.kind == "quick":
            return bool(self.body.strip() or self.photos)
        return bool(self.photos or any(v.strip() for k, v in self.fields.items() if k != "where"))

    def save_note(self):
        if not self.has_content():
            self.say("Nothing written yet", WARN)
            return
        os.makedirs(NOTES, exist_ok=True)
        if self.kind == "problem":
            f = self.fields
            title = f["title"].strip() or f["what"].strip() or "Problem note"
            lines = [f"# {title}", f"Noticed: {self.noticed}"]
            lines += [f"{LABEL[k]}: {f[k].strip()}" for k, _ in PROMPTS if k != "title"]
            body = "\n".join(lines) + "\n"
            if f["where"].strip():
                self.state["last_where"] = f["where"].strip()
                save_state(self.state)
        else:
            first = self.body.strip().split("\n")[0][:40] if self.body.strip() else ""
            title = first or ("Photo " + self.noticed[-5:] if self.photos else "Quick note")
            body = f"# {title}\nNoticed: {self.noticed}\n\n{self.body.strip()}\n"
        if self.photos:
            body += "\nPhotos:\n" + "".join(f"![](photos/{os.path.basename(p)})\n" for p in self.photos)
        now = datetime.datetime.now()
        name = f"{now:%Y-%m-%d_%H%M}_{slug(title)}.md"
        path = os.path.join(NOTES, name)
        n = 2
        while os.path.exists(path):
            path = os.path.join(NOTES, f"{now:%Y-%m-%d_%H%M}_{slug(title)}-{n}.md")
            n += 1
        with open(path, "w") as fh:
            fh.write(body)
        self.keyboard = False
        self.mode = "home"
        self.say("Saved. Syncing to phone.", None, 4)

    def open_note(self, kind, auto=None):
        self.reset_note(kind)
        self.mode = "edit"
        self.keyboard = False
        if auto == "voice":
            self.toggle_voice()

    # ----- actions
    def toggle_voice(self):
        if self.voice.recording:
            self.voice.stop()
            self.busy_text = "Transcribing..."
        else:
            err = self.voice.start()
            if err:
                self.say(err, WARN, 4)
        self.dirty = True

    def take_photo(self):
        if self.camera.busy:
            return
        self.busy_text = "Taking photo..."
        self.camera.capture()
        self.dirty = True

    def key_press(self, ch):
        t = self.current_text()
        if ch == "BACK":
            self.set_text(t[:-1])
        elif ch == "ENTER":
            if self.kind == "quick":
                self.set_text(t + "\n")
            else:
                self.next_step()
        else:
            if self.shift:
                ch = ch.upper()
                self.shift = False
            self.set_text(t + ch)

    def next_step(self):
        if self.kind == "problem" and self.step < len(PROMPTS) - 1:
            self.step += 1
        else:
            self.save_note()
        self.dirty = True

    def clear_text(self):
        if not self.current_text() or self.ask_confirm("clear", "Tap CLEAR again to erase the text"):
            self.set_text("")

    def prev_step(self):
        if self.step > 0:
            self.step -= 1
        self.dirty = True

    def cancel_note(self):
        if self.voice.recording:
            self.voice.proc.kill()
            self.voice.proc = None
        if not self.has_content() or self.ask_confirm("cancel", "Tap CANCEL again to discard"):
            self.keyboard = False
            self.mode = "home"

    # ----- screens
    def draw_home(self):
        count = len([f for f in os.listdir(NOTES) if f.endswith(".md")]) if os.path.isdir(NOTES) else 0
        self.header("FIELD STATION", datetime.datetime.now().strftime("%a %b %d  %H:%M"))
        tiles = [
            ("PROBLEM\nNOTE", lambda: self.open_note("problem")),
            ("QUICK\nNOTE", lambda: self.open_note("quick")),
            ("VOICE\nNOTE", lambda: self.open_note("quick", "voice")),
            ("NOTE\nLOG", self.open_log),
            ("SYSTEM", self.open_system),
        ]
        tw, th, gap = 244, 170, 16
        x0, y0 = (W - (tw * 3 + gap * 2)) // 2, 62
        for i, (label, cb) in enumerate(tiles):
            row = i // 3
            n = min(3, len(tiles) - row * 3)
            w = (tw * 3 + gap * 2 - gap * (n - 1)) // n
            x = x0 + (i % 3) * (w + gap)
            y = y0 + row * (th + gap)
            self.button((x, y, w, th), label, cb, size=30)
        if time.time() - getattr(self, "_sync_t", 0) > 10:
            self._sync = "SYNC ON" if run(["pgrep", "-x", "syncthing"]) else "SYNC OFF"
            self._sync_t = time.time()
        sync = self._sync
        self.text(f"{sync}  |  voice {self.voice.status}", (24, 446), 18, MID)
        self.button((W - 168, 436, 152, 38), "THEME", self.open_theme, size=18)

    def draw_edit(self):
        kb = self.keyboard
        if self.kind == "problem":
            title = f"PROBLEM NOTE  {self.step + 1}/{len(PROMPTS)}"
            prompt = PROMPTS[self.step][1]
        else:
            title, prompt = "QUICK NOTE", "Type or talk"
        self.header(title, self.noticed[-5:])
        # progress dots
        if self.kind == "problem":
            for i in range(len(PROMPTS)):
                c = FG if i == self.step else (MID if self.fields[PROMPTS[i][0]].strip() else DIM)
                pygame.draw.circle(self.s, c, (470 + i * 18, 22), 6 if i == self.step else 4)
        self.text(prompt, (16, 54), 26 if not kb else 22)
        # text box
        top = 92 if not kb else 84
        bottom = (H - 84) if not kb else (H - KB_H - 58)
        box = pygame.Rect(12, top, W - 24 - (110 if self.photos and not kb else 0), bottom - top)
        pygame.draw.rect(self.s, PANEL, box, border_radius=8)
        pygame.draw.rect(self.s, OUTLINE or DIM, box, 2, border_radius=8)
        f = font(24 if not kb else 20)
        t = self.current_text()
        cursor = "_" if int(time.time() * 2) % 2 else " "
        lines = wrap(t + cursor, f, box.w - 24)
        fit = max(1, (box.h - 16) // f.get_linesize())
        y = box.y + 8
        for ln in lines[-fit:]:
            self.s.blit(f.render(ln, True, FG), (box.x + 12, y))
            y += f.get_linesize()
        if not t and self.kind == "problem" and not kb:
            self.text("tap KEYS, or TALK and speak", (box.x + 12, box.bottom - 34), 18, DIM)
        # photo thumbs
        if self.photos and not kb:
            for i, p in enumerate(self.photos[-3:]):
                th = self.thumb(p)
                if th:
                    self.s.blit(th, (W - 112, top + i * 74))
        # recording / busy banner
        if self.voice.recording:
            secs = int(time.time() - self.voice.t0)
            pygame.draw.rect(self.s, RED, (box.x, box.y, box.w, 34), border_radius=8)
            self.text(f"RECORDING {secs}s  -  tap STOP when done", (box.centerx, box.y + 6), 20, BG, center=True)
        elif self.busy_text:
            pygame.draw.rect(self.s, WARN, (box.x, box.y, box.w, 34), border_radius=8)
            self.text(self.busy_text, (box.centerx, box.y + 6), 20, BG, center=True)
        # action row
        y = H - 74 if not kb else H - KB_H - 50
        bh = 62 if not kb else 44
        last = self.kind == "quick" or self.step == len(PROMPTS) - 1
        row = [
            ("CANCEL", self.cancel_note, RED),
            ("< BACK" if self.kind == "problem" else "CLEAR", self.prev_step if self.kind == "problem" else self.clear_text, FG),
            ("STOP" if self.voice.recording else "TALK", self.toggle_voice, RED if self.voice.recording else FG),
            ("KEYS", self.toggle_kb, FG),
            ("SAVE" if last else "NEXT >", self.next_step, WARN if last else FG),
        ]
        bw = (W - 24 - 4 * 8) // 5
        for i, (label, cb, col) in enumerate(row):
            self.button((12 + i * (bw + 8), y, bw, bh), label, cb, col, size=20 if not kb else 18,
                        active=(label == "KEYS" and kb) or label == "STOP")
        if kb:
            self.draw_keyboard()

    def toggle_kb(self):
        self.keyboard = not self.keyboard
        self.dirty = True

    def draw_keyboard(self):
        y0 = H - KB_H
        pygame.draw.rect(self.s, BG, (0, y0, W, KB_H))
        kh, gap = 40, 4
        for r, row in enumerate(KB_ROWS):
            kw = (W - 8 - gap * (len(row) - 1)) // len(row)
            for i, ch in enumerate(row):
                label = ch.upper() if self.shift else ch
                x = 4 + i * (kw + gap)
                self.button((x, y0 + 4 + r * (kh + gap), kw, kh), label,
                            (lambda c=ch: self.key_press(c)), MID, size=20)
        y = y0 + 4 + 4 * (kh + gap)
        specials = [("SHIFT", 110, self.toggle_shift), ("-", 70, lambda: self.key_press("-")),
                    ("SPACE", 330, lambda: self.key_press(" ")), ("DEL", 120, lambda: self.key_press("BACK")),
                    ("ENTER" if self.kind == "quick" else "NEXT", 0, lambda: self.key_press("ENTER"))]
        x = 4
        for label, w, cb in specials:
            w = w or (W - 4 - x)
            self.button((x, y, w - gap, kh), label, cb, MID, size=18, active=(label == "SHIFT" and self.shift))
            x += w

    def toggle_shift(self):
        self.shift = not self.shift
        self.dirty = True

    def thumb(self, path):
        if path not in self.thumbs:
            try:
                img = pygame.image.load(path)
                self.thumbs[path] = pygame.transform.smoothscale(img, (100, 66))
            except Exception:
                self.thumbs[path] = None
        return self.thumbs[path]

    # ----- log
    def open_log(self):
        files = sorted((f for f in os.listdir(NOTES) if f.endswith(".md")), reverse=True) if os.path.isdir(NOTES) else []
        self.log_files, self.log_page = files, 0
        self.mode = "log"

    def note_title(self, fname):
        try:
            with open(os.path.join(NOTES, fname)) as fh:
                first = fh.readline().strip()
            return first[2:] if first.startswith("# ") else fname[:-3]
        except Exception:
            return fname[:-3]

    def draw_log(self):
        per = 5
        pages = max(1, (len(self.log_files) + per - 1) // per)
        self.header("NOTE LOG", f"{len(self.log_files)} notes")
        if not self.log_files:
            self.text("No notes yet. Go make one.", (W // 2, 200), 24, MID, center=True)
        chunk = self.log_files[self.log_page * per:(self.log_page + 1) * per]
        for i, fn in enumerate(chunk):
            y = 56 + i * 66
            when = fn[:10] + " " + fn[11:13] + ":" + fn[13:15] if len(fn) > 15 else ""
            label = self.note_title(fn)
            r = pygame.Rect(12, y, W - 24, 58)
            pygame.draw.rect(self.s, PANEL, r, border_radius=8)
            pygame.draw.rect(self.s, OUTLINE or DIM, r, 2, border_radius=8)
            f = font(22)
            while f.size(label)[0] > W - 260 and len(label) > 4:
                label = label[:-2]
            self.text(label, (26, y + 15), 22)
            self.text(when, (W - 210, y + 18), 18, MID)
            self.buttons.append((r, lambda f=fn: self.open_view(f)))
        y = H - 70
        self.button((12, y, 180, 58), "< HOME", self.go_home)
        self.button((W - 392, y, 180, 58), "PREV", lambda: self.page(-1, pages))
        self.button((W - 192, y, 180, 58), "NEXT", lambda: self.page(1, pages))
        self.text(f"page {self.log_page + 1}/{pages}", (300, y + 18), 20, MID)

    def page(self, d, pages):
        self.log_page = max(0, min(pages - 1, self.log_page + d))
        self.dirty = True

    def open_view(self, fname):
        try:
            with open(os.path.join(NOTES, fname)) as fh:
                txt = fh.read()
        except Exception:
            txt = "(could not open note)"
        self.view_name = fname
        self.view_lines = wrap(txt, font(22), W - 48)
        self.view_top = 0
        self.mode = "view"

    def draw_view(self):
        self.header(self.view_name[:46])
        f = font(22)
        fit = (H - 150) // f.get_linesize()
        y = 56
        for ln in self.view_lines[self.view_top:self.view_top + fit]:
            col = FG if not ln.startswith("![") else MID
            self.s.blit(f.render(ln, True, col), (24, y))
            y += f.get_linesize()
        y = H - 70
        self.button((12, y, 180, 58), "< LOG", self.open_log)
        self.button((W - 392, y, 180, 58), "UP", lambda: self.scroll(-fit))
        self.button((W - 192, y, 180, 58), "DOWN", lambda: self.scroll(fit))

    def scroll(self, d):
        self.view_top = max(0, min(max(0, len(self.view_lines) - 3), self.view_top + d))
        self.dirty = True

    # ----- system
    def open_system(self):
        self.mode = "system"
        self.sys_t = 0

    def refresh_sys(self):
        mic = Voice.find_mic()
        du = shutil.disk_usage("/")
        self.sysinfo = {
            "Wi-Fi": run(["iwgetid", "-r"]) or "not connected",
            "IP": (run(["hostname", "-I"]).split() or ["none"])[0],
            "Sync": "running" if run(["pgrep", "-x", "syncthing"]) else "stopped",
            "Mic": mic[1] if mic else "not plugged in",
            "Voice model": self.voice.status,
            "Storage": f"{du.free // 2**30} GB free",
            "Notes": str(len([f for f in os.listdir(NOTES) if f.endswith('.md')])) if os.path.isdir(NOTES) else "0",
            "Version": f"Field Station UI {VERSION}",
        }
        self.sys_t = time.time()

    def draw_system(self):
        if time.time() - self.sys_t > 5:
            self.refresh_sys()
        self.header("SYSTEM")
        for i, (k, v) in enumerate(self.sysinfo.items()):
            y = 58 + i * 36
            self.text(k, (30, y), 22, MID)
            self.text(v[:40], (230, y), 22)
        y = H - 74
        bw = (W - 24 - 4 * 8) // 5
        row = [("< HOME", self.go_home, None), ("THEME", self.open_theme, None), ("EXIT APP", self.exit_app, WARN),
               ("REBOOT", self.reboot, WARN), ("POWER OFF", self.poweroff, RED)]
        for i, (label, cb, col) in enumerate(row):
            self.button((12 + i * (bw + 8), y, bw, 62), label, cb, col, size=20)

    # ----- theme
    def open_theme(self):
        self.mode = "theme"
        self.dirty = True

    def set_theme(self, key=None, dark=None, outline="keep"):
        st = self.state
        if key is not None:
            st["theme"] = key
        if dark is not None:
            st["dark"] = dark
        if outline != "keep":
            st["outline"] = outline
        apply_theme(st.get("theme", "wasteland"), st.get("dark", True), st.get("outline"))
        save_state(st)
        self.thumbs = {}
        self.dirty = True

    def draw_theme(self):
        st = self.state
        cur, dark = st.get("theme", "wasteland"), st.get("dark", True)
        self.header("THEME", "dark mode" if dark else "light mode")
        tw, th, gap = 150, 92, 8
        for i, t in enumerate(THEMES):
            x = 12 + (i % 5) * (tw + gap)
            y = 54 + (i // 5) * (th + gap)
            pal = t[2] if dark else t[3]
            r = pygame.Rect(x, y, tw, th)
            pygame.draw.rect(self.s, pal[0], r, border_radius=10)
            pygame.draw.rect(self.s, pal[1], r.inflate(-16, -40).move(0, 10), border_radius=6)
            pygame.draw.rect(self.s, pal[2] if t[0] == cur else pal[4], r, 4 if t[0] == cur else 2, border_radius=10)
            f = font(15)
            for j, word in enumerate(t[1].split(" ")[:2]):
                img = f.render(word, True, pal[2])
                self.s.blit(img, (r.centerx - img.get_width() // 2, y + 8 + j * 18))
            for k, c in enumerate(pal[2:7]):
                pygame.draw.circle(self.s, c, (x + 30 + k * 22, y + th - 18), 6)
            self.buttons.append((r, lambda k=t[0]: self.set_theme(key=k)))
        y = 260
        self.text("OUTLINE", (14, y + 10), 20, MID)
        sel = tuple(st["outline"]) if st.get("outline") else None
        for i, (name, col) in enumerate(OUTLINES):
            r = pygame.Rect(130 + i * 82, y, 74, 44)
            pygame.draw.rect(self.s, PANEL, r, border_radius=8)
            if col:
                pygame.draw.rect(self.s, col, r.inflate(-14, -14), border_radius=5)
            else:
                img = font(16).render("AUTO", True, FG)
                self.s.blit(img, img.get_rect(center=r.center))
            on = (col is None and sel is None) or (col is not None and sel == col)
            pygame.draw.rect(self.s, FG if on else DIM, r, 3 if on else 1, border_radius=8)
            self.buttons.append((r, lambda c=col: self.set_theme(outline=list(c) if c else None)))
        y = 324
        self.button((12, y, 250, 62), "DARK MODE: " + ("ON" if dark else "OFF"), lambda: self.set_theme(dark=not dark),
                    active=dark, size=20)
        self.button((274, y, 250, 62), "RESET DEFAULT", lambda: self.set_theme("wasteland", True, None), size=20)
        self.text("Saved on this device.", (546, y + 20), 16, DIM)
        self.button((12, H - 74, 200, 62), "< HOME", self.go_home)
        self.button((224, H - 74, 200, 62), "SYSTEM", self.open_system)

    def exit_app(self):
        if self.ask_confirm("exit", "Tap EXIT APP again to close"):
            self.running = False

    def reboot(self):
        if self.ask_confirm("reboot", "Tap REBOOT again to restart"):
            self.power("reboot")

    def poweroff(self):
        if self.ask_confirm("off", "Tap POWER OFF again to shut down"):
            self.power("poweroff")

    def power(self, what):
        r = subprocess.run(["systemctl", what, "--no-ask-password"], capture_output=True)
        if r.returncode != 0:
            r = subprocess.run(["sudo", "-n", "systemctl", what], capture_output=True)
        if r.returncode != 0:
            self.say("Not allowed. Shut down from the phone terminal.", RED, 5)

    def go_home(self):
        self.mode = "home"
        self.dirty = True

    # ----- loop
    def handle_user(self, e):
        if e.kind == "voice":
            self.busy_text = ""
            if e.text:
                t = self.current_text()
                sep = "" if not t or t.endswith((" ", "\n")) else " "
                self.set_text(t + sep + e.text)
            if e.error:
                self.say(e.error, WARN)
        elif e.kind == "photo":
            self.busy_text = ""
            if e.path:
                self.photos.append(e.path)
                self.say("Photo attached")
                self.cam_info = "working"
            else:
                self.say(e.error, WARN, 4)
        self.dirty = True

    def handle_key(self, e):
        if e.key == pygame.K_ESCAPE:
            if self.mode == "edit":
                self.cancel_note()
            elif self.mode == "home":
                if self.ask_confirm("exit", "Press ESC again to exit"):
                    self.running = False
            else:
                self.go_home()
            return
        if self.mode != "edit":
            return
        if e.key == pygame.K_BACKSPACE:
            self.key_press("BACK")
        elif e.key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            if self.kind == "quick" and not (e.mod & pygame.KMOD_CTRL):
                self.key_press("ENTER")
            else:
                self.next_step()
        elif e.key == pygame.K_TAB:
            self.next_step()
        elif e.key == pygame.K_F1:
            self.toggle_voice()
        elif e.unicode and e.unicode.isprintable():
            self.set_text(self.current_text() + e.unicode)

    def click(self, pos):
        for r, cb in reversed(self.buttons):
            if r.collidepoint(pos):
                cb()
                self.dirty = True
                return

    def draw(self):
        self.buttons = []
        self.s.fill(BG)
        getattr(self, "draw_" + self.mode)()
        msg, until, col = self.toast
        if msg and time.time() < until:
            col = col or FG
            img = font(22).render(msg, True, BG)
            r = img.get_rect(center=(W // 2, H // 2))
            pygame.draw.rect(self.s, col, r.inflate(36, 24), border_radius=10)
            self.s.blit(img, r)
        # faint scanlines for the Pip-Boy look
        if SCAN:
            for y in range(0, H, 4):
                pygame.draw.line(self.s, (0, 0, 0), (0, y), (W, y))
        if self.screen.get_size() == (W, H):
            self.screen.blit(self.s, (0, 0))
        else:
            self.screen.blit(pygame.transform.smoothscale(self.s, self.screen.get_size()), (0, 0))
        pygame.display.flip()

    def to_local(self, pos):
        sw, sh = self.screen.get_size()
        return int(pos[0] * W / sw), int(pos[1] * H / sh)

    def loop(self):
        clock = pygame.time.Clock()
        last = 0
        while self.running:
            for e in pygame.event.get():
                if e.type == pygame.QUIT:
                    self.running = False
                elif e.type == pygame.FINGERDOWN:
                    self._ft = time.time(); self.click((int(e.x * W), int(e.y * H)))
                elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and not getattr(e, "touch", False) and time.time() - getattr(self, "_ft", 0) > 0.4:
                    self.click(self.to_local(e.pos))
                elif e.type == pygame.KEYDOWN:
                    self.handle_key(e)
                    self.dirty = True
                elif e.type == pygame.USEREVENT:
                    self.handle_user(e)
            now = time.time()
            if self.dirty or now - last > 0.5:
                self.draw()
                self.dirty = False
                last = now
            clock.tick(20)
        if self.voice.recording:
            self.voice.proc.kill()


def main():
    os.makedirs(NOTES, exist_ok=True)
    pygame.init()
    headless = os.environ.get("SDL_VIDEODRIVER") == "dummy"
    if headless:
        screen = pygame.display.set_mode((W, H))
    else:
        screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
        pygame.mouse.set_visible(False)
    pygame.display.set_caption("Field Station")
    app = App(screen)
    if "--shots" in sys.argv:          # render every screen to PNG for testing
        out = sys.argv[sys.argv.index("--shots") + 1]
        os.makedirs(out, exist_ok=True)
        steps = [("home", None), ("problem", lambda: app.open_note("problem")),
                 ("problem_kb", lambda: (app.set_text("Conveyor 3 jam sensor"), app.toggle_kb())),
                 ("quick", lambda: (app.open_note("quick"), app.set_text("Belt squeal near dock 4"))),
                 ("log", app.open_log), ("system", app.open_system), ("theme", app.open_theme),
                 ("cyber", lambda: (app.set_theme("cyber"), app.go_home())),
                 ("medic_light", lambda: (app.set_theme("medic", False), app.open_note("problem"))),
                 ("night", lambda: (app.set_theme("night", True), app.open_theme())),
                 ("reset", lambda: (app.set_theme("wasteland", True, None), app.go_home()))]
        for name, act in steps:
            if act:
                act()
            app.draw()
            pygame.image.save(app.s, os.path.join(out, name + ".png"))
            print("shot", name)
        return
    app.loop()
    pygame.quit()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
