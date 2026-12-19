"""Field Station's sounds: short chimes for taps, saves, check-offs, timers and JASPER.

Every Pi gets sound, the same way every Pi gets the app: nothing checks for a speaker first. Sounds always
play; with nothing plugged into the headphone jack, HDMI or USB, nobody hears them and nothing breaks.
The sounds are made in code (no audio files) the first time each one plays.

    snd = Sound(level="medium", taps=True)
    snd.play("saved")            # never blocks, never raises
    snd.busy()                   # True while a sound is playing, so JASPER doesn't listen to it
    snd.backend                  # "pygame", "aplay" or "none", for DEVICE INFO

Try every sound on the Pi:  python3 ~/field-station/pi/sound.py
"""
import array
import math
import os
import queue
import shutil
import subprocess
import tempfile
import threading
import time
import wave

LEVELS = {"off": 0.0, "low": 0.25, "medium": 0.5, "high": 1.0}
RATE = 22050

# name: list of (start s, frequency Hz, length s, loudness 0..1, kind). kind "bell" rings, "beep" is plain,
# "buzz" is rough (errors), "glide" slides to 2x its frequency (JASPER listening).
NOTES = {
    "tap":     [(0.00, 1760, 0.025, 0.35, "beep")],
    "start":   [(0.00, 523, 0.30, 0.6, "bell"), (0.09, 659, 0.30, 0.6, "bell"),
                (0.18, 784, 0.30, 0.6, "bell"), (0.27, 1047, 0.55, 0.7, "bell")],
    "saved":   [(0.00, 659, 0.18, 0.7, "bell"), (0.09, 880, 0.40, 0.8, "bell")],
    "done":    [(0.00, 784, 0.20, 0.7, "bell"), (0.08, 1047, 0.20, 0.7, "bell"), (0.16, 1319, 0.50, 0.8, "bell")],
    "undo":    [(0.00, 880, 0.15, 0.6, "bell"), (0.09, 659, 0.30, 0.6, "bell")],
    "delete":  [(0.00, 392, 0.15, 0.6, "bell"), (0.08, 294, 0.35, 0.6, "bell")],
    "warn":    [(0.00, 440, 0.09, 0.6, "beep"), (0.14, 440, 0.09, 0.6, "beep")],
    "error":   [(0.00, 220, 0.16, 0.6, "buzz"), (0.22, 196, 0.24, 0.6, "buzz")],
    "timer":   [(0.00, 1047, 0.35, 0.8, "bell"), (0.15, 1319, 0.35, 0.8, "bell"), (0.30, 1568, 0.60, 0.9, "bell"),
                (0.90, 1047, 0.35, 0.8, "bell"), (1.05, 1319, 0.35, 0.8, "bell"), (1.20, 1568, 0.70, 0.9, "bell")],
    "go":      [(0.00, 587, 0.10, 0.6, "beep"), (0.11, 880, 0.18, 0.7, "bell")],
    "wake":    [(0.00, 660, 0.14, 0.5, "glide")],
    "answer":  [(0.00, 988, 0.22, 0.5, "bell")],
    "nothing": [(0.00, 659, 0.12, 0.4, "bell"), (0.08, 523, 0.22, 0.4, "bell")],
}
QUIET_AFTER = 0.3    # seconds busy() stays True after a sound ends, like JASPER's own voice


def length(name):
    return max(t + d for t, _, d, _, _ in NOTES[name])


def samples(name, rate=RATE, volume=1.0):
    """The sound as 16-bit mono samples."""
    n = int((length(name) + 0.02) * rate)
    buf = [0.0] * n
    for t0, f, dur, amp, kind in NOTES[name]:
        start, count = int(t0 * rate), int(dur * rate)
        attack = max(1, int(0.004 * rate))
        for i in range(min(count, n - start)):
            t = i / rate
            if kind == "glide":
                ph = 2 * math.pi * f * (t + t * t / (2 * dur))        # f to 2f over dur
                v = math.sin(ph)
                env = math.sin(math.pi * i / count)
            elif kind == "bell":
                ph = 2 * math.pi * f * t
                v = math.sin(ph) + 0.3 * math.sin(2 * ph) + 0.12 * math.sin(3.01 * ph)
                env = math.exp(-5.0 * t / dur)
            elif kind == "buzz":
                ph = 2 * math.pi * f * t
                v = math.sin(ph) + 0.5 * math.sin(3 * ph) + 0.3 * math.sin(5 * ph)
                env = 1.0 if i < count - attack * 4 else (count - i) / (attack * 4)
            else:
                v = math.sin(2 * math.pi * f * t)
                env = 1.0 if i < count - attack else (count - i) / attack
            if i < attack:
                env *= i / attack
            buf[start + i] += v * env * amp
    peak = max(1.0, max(abs(x) for x in buf))
    scale = 0.6 * 32767 * volume / peak
    return array.array("h", (int(x * scale) for x in buf))


class Sound:
    def __init__(self, level="medium", taps=True, backend=None):
        """backend: "pygame", "aplay" or "none"; picked automatically when left out."""
        self.level = level if level in LEVELS else "medium"
        self.taps = taps
        self._until = 0.0
        self._cache = {}
        self._fmt = None
        self.backend = backend or self._pick()
        self._q = None
        if self.backend == "aplay":
            self._q = queue.Queue(maxsize=4)
            threading.Thread(target=self._aplay_worker, name="fs-sound", daemon=True).start()
        if self.backend == "pygame":       # make them all now, off the main thread, so the first tap doesn't stutter
            threading.Thread(target=self._warm, name="fs-sound-warm", daemon=True).start()

    # ----- which way out
    def _pick(self):
        try:
            import pygame
            if not pygame.mixer.get_init():
                pygame.mixer.init()
            freq, size, channels = pygame.mixer.get_init()
            if size in (-16, 16):
                self._fmt = (freq, channels)
                return "pygame"
        except Exception:
            pass
        return "aplay" if shutil.which("aplay") else "none"

    # ----- playing
    def busy(self):
        return time.time() < self._until

    def set(self, level=None, taps=None):
        if level in LEVELS:
            self.level = level
        if taps is not None:
            self.taps = bool(taps)

    def play(self, name, level=None):
        """Play one of NOTES by name. level: play at this level instead of the setting (the SETTINGS preview)."""
        level = level or self.level
        vol = LEVELS.get(level, 0.0)
        if name not in NOTES or vol <= 0 or (name == "tap" and not self.taps) or self.backend == "none":
            return
        try:
            if name != "tap":         # a tap is too short and quiet for JASPER to hear
                self._until = time.time() + length(name) + QUIET_AFTER
            if self.backend == "pygame":
                snd = self._sound(name)
                snd.set_volume(vol)
                snd.play()
            else:
                try:
                    self._q.put_nowait((name, level))
                except queue.Full:
                    pass
        except Exception:
            pass              # never take the app down for a sound

    def _warm(self):
        for name in NOTES:
            try:
                self._sound(name)
            except Exception:
                return

    def _sound(self, name):
        snd = self._cache.get(name)
        if snd is None:
            import pygame
            freq, channels = self._fmt
            mono = samples(name, freq)
            if channels > 1:
                multi = array.array("h", bytes(len(mono) * channels * 2))
                for c in range(channels):
                    multi[c::channels] = mono
                mono = multi
            snd = self._cache[name] = pygame.mixer.Sound(buffer=mono.tobytes())
        return snd

    def _wav(self, name, level):
        path = self._cache.get((name, level))
        if path and os.path.exists(path):
            return path
        folder = os.path.join(tempfile.gettempdir(), "fieldstation-sounds")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, f"{name}-{level}.wav")
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            w.writeframes(samples(name, RATE, LEVELS[level]).tobytes())
        self._cache[(name, level)] = path
        return path

    def _aplay_worker(self):
        while True:
            name, level = self._q.get()
            try:
                subprocess.run(["aplay", "-q", self._wav(name, level)], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, timeout=10)
            except Exception:
                pass


if __name__ == "__main__":
    import sys
    s = Sound(level=sys.argv[1] if len(sys.argv) > 1 else "medium")
    print("Playing through", s.backend, "at", s.level)
    for n in NOTES:
        print(" ", n)
        s.play(n)
        time.sleep(length(n) + 0.5)
