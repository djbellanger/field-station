"""Field Station as an app connected to the JASPER hub (JASPER's docs/HUB.md, stage 2).

Field Station owns the notes: it offers JASPER its abilities (save a note or a problem, list and close loops,
today's schedule, SPIN's micro tasks) and does them when JASPER asks. JASPER owns the mic and the speaker:
Hey Jasper runs in the JASPER hub service, and Field Station shows what the hub hears and answers.

Needs JASPER 0.11 or newer in ~/jasper. Older JASPER: run.py keeps using it the old way.
"""
import os
import subprocess
import sys
import threading
import time

APP_ID = "field-station"
MIC_APP = "hub-mic"          # the hub's own Hey Jasper
SHOWN = {"status", "wake", "heard", "thinking", "nothing", "answer"}


def supported(jasper_dir):
    """True when the JASPER in jasper_dir can be the hub with Hey Jasper (0.11+)."""
    try:
        from jasper.node import Node
        return hasattr(Node, "listen") and os.path.exists(os.path.join(jasper_dir, "jasper", "app.py"))
    except Exception:
        return False


class HubLink:
    def __init__(self, notes, post, jasper_dir, version=""):
        """notes: the FieldNotes folder. post(kind, **data): Field Station's event poster."""
        from jasper.app import App, notes_abilities
        from jasper.client import Client
        self.post, self.jasper_dir = post, jasper_dir
        self.client = Client(app=APP_ID, device="pi", timeout=2)
        self.holds = set()          # why Field Station wants the mic: "off" (Hey Jasper off), "voice-note"
        self.status = "starting JASPER hub"
        self.connected = False
        self._alive = True
        abilities = notes_abilities(notes)
        for name in ("notes.create", "problems.create", "loops.close"):
            abilities[name] = self._then_refresh(abilities[name])
        self.app = App(APP_ID, "Field Station", abilities, device="pi", version=version,
                       on_connect=self._send_holds)

    def _then_refresh(self, fn):
        def run(details):
            out = fn(details)
            self.post("jasper", what="changed", data={})     # the home screen's loop count and NOTE LOG
            return out
        return run

    # ----- start
    def start(self):
        self.app.start(connect=False)           # the events loop connects, so it knows when the hub restarts
        threading.Thread(target=self._run, name="jasper-hub", daemon=True).start()
        return self

    def stop(self):
        self._alive = False
        self.app.stop()

    def _hub(self):
        info = self.client.info()
        return info if info and info.get("node", {}).get("role") == "hub" else None

    def _start_hub(self):
        """JASPER runs on its own, at every boot: install it as a service. Without systemd, run it here."""
        cmd = [sys.executable, "-m", "jasper"]
        try:
            r = subprocess.run(cmd + ["service", "install", "--hub", "--listen"], cwd=self.jasper_dir,
                               capture_output=True, text=True, timeout=60)
            if r.returncode == 0:
                return "service"
        except (OSError, subprocess.TimeoutExpired):
            pass
        log = os.path.expanduser("~/.local/share/jasper/hub.log")
        os.makedirs(os.path.dirname(log), exist_ok=True)
        with open(log, "a") as f:
            subprocess.Popen(cmd + ["serve", "--hub", "--listen"], cwd=self.jasper_dir, stdout=f, stderr=f,
                             start_new_session=True)
        return "process"

    def _run(self):
        tried = 0.0
        while self._alive:
            info = self._hub()
            if not info:
                if time.time() - tried > 60:            # at most once a minute
                    tried = time.time()
                    self._status("starting JASPER hub")
                    how = self._start_hub()
                    self._status("starting JASPER hub" + (" (service)" if how == "service" else ""))
                time.sleep(2)
                continue
            self.connected = self.app.connect()         # also sends the mic holds again
            lis = info.get("listener") or {}
            self._status(lis.get("status") or ("Hey Jasper off" if "off" in self.holds else "hub connected"))
            for ev in self.client.events(timeout=40):
                if not self._alive:
                    return
                self._event(ev)
            self.connected = False
            self._status("JASPER hub not answering")
            time.sleep(2)

    def _event(self, ev):
        kind, data = ev.get("kind"), ev.get("data") or {}
        if kind == "apps" and data.get("disconnected") == APP_ID:
            self.connected = self.app.connect()
        if kind in SHOWN and data.get("from") == MIC_APP:
            if kind == "status":
                self.status = data.get("text", "")
            self.post("jasper", what=kind, data=data)

    def _status(self, text):
        self.status = text
        self.post("jasper", what="status", data={"text": text})

    # ----- the mic
    def hold(self, why, on, wait=False):
        """Ask the hub to let go of the mic (on) or take it back. Each reason counts on its own. wait: return
        once the hub has let go (up to about a second), for something about to record."""
        (self.holds.add if on else self.holds.discard)(why)
        if wait:
            self._hold(why, on)
        else:
            threading.Thread(target=self._hold, args=(why, on), daemon=True).start()

    def _hold(self, why, on):
        self.client._call("POST", "/v1/mic", {"hold": on, "app": f"{APP_ID}:{why}"})

    def _send_holds(self):
        for why in ("off", "voice-note"):
            self._hold(why, why in self.holds)
