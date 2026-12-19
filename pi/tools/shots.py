#!/usr/bin/env python3
"""Render every Pi screen to PNG, headless, with sample notes. Used by CI (#7).

    python3 pi/tools/shots.py OUTDIR

Uses a throwaway FieldNotes folder (never your real one) and no network.
Exits with an error if any screen fails to draw.
"""
import os
import sys
import tempfile
import time
import traceback

OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "shots")
HOME = tempfile.mkdtemp(prefix="fs-shots-")
os.environ["HOME"] = HOME                    # field_station builds ~/FieldNotes from HOME at import
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import pygame          # noqa: E402
import run             # noqa: E402  (imports field_station as fs and adds the v2 screens)

fs = run.fs

NOTES = {
    "2026-12-12_0900_car-low-beams.md": (
        "# Car low beams\nNoticed: 2026-12-12 09:00\nWho: me\nWhat: Low beams out on both sides\n"
        "Started: last week\nWhere: driveway\nWhy: can't drive at night\nFix idea: new bulbs\nFix done: \nTags: car\n"),
    "2026-12-13_0730_dock-4-belt.md": (
        "# Dock 4 belt squeal\nNoticed: 2026-12-13 07:30\nWho: dock team\nWhat: Belt squeals under load\n"
        "Started: this morning\nWhere: dock 4 conveyor\nWhy: noise, maybe bearing\nFix idea: check tension\n"
        "Fix done: \nTags: conveyor, sensor\n\nPhotos:\n![](photos/belt.jpg)\n"),
    "2026-12-11_1400_sensor.md": (
        "# Sensor 12 dirty\nNoticed: 2026-12-11 14:00\nWho: \nWhat: Photo eye blocked\nStarted: \nWhere: lane 2\n"
        "Why: false jams\nFix idea: clean lens\nFix done: done 2026-12-11 14:20\nTags: sensor\n"),
    "2026-12-10_0700_milk.md": "# Buy milk\nNoticed: 2026-12-10 07:00\n\nBuy milk and cat food on the way home\n",
}


WIFI = {"error": None, "radio": True, "ip": "192.168.43.57", "nets": [
    {"ssid": "Pixel hotspot", "signal": 82, "security": "WPA2", "saved": "preconfigured", "active": True},
    {"ssid": "Home", "signal": 64, "security": "WPA2 WPA3", "saved": "Home", "active": False},
    {"ssid": "Dock 4 guest", "signal": 41, "security": "", "saved": None, "active": False},
    {"ssid": "NETGEAR-5G-a-very-long-network-name-here", "signal": 22, "security": "WPA2", "saved": None,
     "active": False},
    {"ssid": "Cabin", "signal": None, "security": "", "saved": "Cabin", "active": False},
    {"ssid": "Neighbor", "signal": 12, "security": "WPA2", "saved": None, "active": False}]}

BT = {"error": None, "power": True, "name": "fieldstation", "output": "JBL Go 2", "pipewire": True, "devs": [
    {"mac": "00:42:79:AA:BB:CC", "name": "JBL Go 2", "kind": "SPEAKER", "paired": True, "connected": True,
     "trusted": True, "audio": True},
    {"mac": "DC:2C:26:11:22:33", "name": "Logitech K380 Multi-Device Keyboard", "kind": "KEYBOARD", "paired": True,
     "connected": False, "trusted": True, "audio": False},
    {"mac": "AC:80:0A:44:55:66", "name": "WH-1000XM4", "kind": "HEADPHONES", "paired": False, "connected": False,
     "trusted": False, "audio": True},
    {"mac": "5C:F3:70:77:88:99", "name": "Pixel 8", "kind": "PHONE", "paired": False, "connected": False,
     "trusted": False, "audio": False}]}


def setup():
    os.makedirs(fs.NOTES, exist_ok=True)
    for name, text in NOTES.items():
        with open(os.path.join(fs.NOTES, name), "w") as f:
            f.write(text)
    for name in run.DEFAULTS:
        run.setting(name)                   # writes the default settings files
    run.probe = lambda host, port: (host != "10.9.9.9", 12)   # no network in CI
    run.wifi_state = lambda rescan=False: WIFI                # no nmcli in CI
    run.bt.state = lambda scan=False: BT                      # no Bluetooth in CI
    run.bt.summary = lambda: "JBL Go 2 connected"


def main():
    setup()
    pygame.init()
    screen = pygame.display.set_mode((fs.W, fs.H))
    app = run.App2(screen)
    open_loop = "2026-12-13_0730_dock-4-belt.md"

    def spin_running():
        app.open_spin()
        app.spin_start()
        app.spin["t0"] = time.time() - 125

    def spin_ended():
        app.open_spin()
        app.spin_start()
        app.spin["t0"] = time.time() - app.spin["secs"] - 0.1

    def custom_layout():
        order = ["spin", "today", "loops", "quick", "problem", "voice", "pad", "log", "system"]
        run.save_layout(app.state, order, {"voice", "pad"}, {"spin": (255, 120, 200), "today": (90, 170, 255)})

    def status_ready():
        app.open_status()
        app.stat = {n: run.probe(h, p) for n, h, p in run.status_checks()}
        app.stat_t = time.time()

    def blue(state=None, dev=None, code=None):
        run.bt.state = lambda scan=False: state or BT
        app.bt, app.bt_busy, app.bt_code, app.bt_job = None, "", None, False
        app.open_system()
        app.open_bt()
        for _ in range(100):
            for e in pygame.event.get():
                if e.type == pygame.USEREVENT and getattr(e, "kind", "") == "bt":
                    app.handle_user(e)
            if not getattr(app, "bt_quiet", False):
                break
            time.sleep(0.02)
        if dev is not None:
            app.bt_tap(BT["devs"][dev])
        if code:
            app.bt_busy, app.bt_code = "Pairing with Logitech K380...", code

    def settle():
        """Let a Wi-Fi job finish and hand its result to the app, as the main loop would."""
        for _ in range(100):
            for e in pygame.event.get():
                if e.type == pygame.USEREVENT and getattr(e, "kind", "") == "wifi":
                    app.handle_user(e)
            if not getattr(app, "wifi_job", False) and not getattr(app, "wifi_quiet", False):
                return
            time.sleep(0.02)

    def wifi(state=None):
        run.wifi_state = lambda rescan=False: state or WIFI
        app.wifi = None
        app.open_wifi()
        settle()

    def wifi_pw(show=False):
        wifi()
        app.wifi_tap(WIFI["nets"][3])
        app.set_text("hunter2isnotit")
        if show:
            app.wform_show()

    VERSIONS = [
        {"branch": "feature/jasper-hub", "name": "jasper hub", "date": "2026-12-19",
         "what": "Pi: Field Station connects to the JASPER hub. JASPER owns the mic and speaker and talks out loud"},
        {"branch": "feature/big-tiles", "name": "big tiles", "date": "2026-12-18", "what": "Bigger home tiles"}]

    def versions(current, found, error=None):
        app.versions_busy = False
        app.versions = {"error": error, "current": current, "list": found}
        app.upd_branch = current
        app.open_system()
        app.open_update()

    steps = [
        ("home", app.go_home),
        ("problem", lambda: app.open_note("problem")),
        ("problem_kb", lambda: (app.set_text("Conveyor 3 jam sensor"), app.toggle_kb())),
        ("quick", lambda: (app.open_note("quick"), app.set_text("Belt squeal near dock 4"))),
        ("log", app.open_log),
        ("view", lambda: app.open_view(open_loop)),
        ("loops", app.open_loops),
        ("loop_detail", lambda: app.open_loop_detail(open_loop)),
        ("pad", app.open_pad),
        ("spin", lambda: (setattr(app, "spin", None), app.open_spin())),
        ("spin_running", spin_running),
        ("today", app.open_today),
        ("status", status_ready),
        ("system", lambda: (app.refresh_sys(), app.open_system())),
        ("info", lambda: (app.open_system(), app.open_info())),
        ("system_back_from_wifi", lambda: (app.open_system(), app.open_wifi(), settle(), app.go_back())),
        ("wifi", wifi),
        ("wifi_page2", lambda: app.wifi_turn(1, 2)),
        ("wifi_connected", lambda: (wifi(), app.wifi_tap(WIFI["nets"][0]))),
        ("wifi_saved", lambda: (app.open_wifi(), app.wifi_tap(WIFI["nets"][4]))),
        ("wifi_password", wifi_pw),
        ("wifi_password_shown", lambda: wifi_pw(True)),
        ("wifi_hidden", lambda: (wifi(), app.open_wform(None, hidden=True), app.set_text("Barn"))),
        ("wifi_off", lambda: wifi(dict(WIFI, radio=False, nets=[], ip=""))),
        ("wifi_empty", lambda: wifi(dict(WIFI, nets=[], ip=""))),
        ("wifi_no_nm", lambda: wifi({"error": "nonm", "radio": False, "nets": [], "ip": ""})),
        ("bt", blue),
        ("bt_speaker", lambda: blue(dev=0)),
        ("bt_keyboard", lambda: blue(dev=1)),
        ("bt_code", lambda: blue(code="482913")),
        ("bt_no_pipewire", lambda: blue(dict(BT, pipewire=False, output=""))),
        ("bt_speaker_no_pipewire", lambda: blue(dict(BT, pipewire=False, output=""), dev=0)),
        ("bt_sudo_password", lambda: (blue(dict(BT, pipewire=False, output=""), dev=0), app.open_sudo_form(),
                                      app.set_text("hunter2"))),
        ("bt_off", lambda: blue(dict(BT, power=False, devs=[]))),
        ("bt_empty", lambda: blue(dict(BT, devs=[]))),
        ("bt_none", lambda: blue({"error": "noctl", "power": False, "devs": [], "name": ""})),
        ("theme", app.open_theme),
        ("wheel", lambda: app.open_wheel(2, fs.FG, "theme")),
        ("cyber_home", lambda: (app.set_theme("cyber"), app.go_home())),
        ("medic_light_problem", lambda: (app.set_theme("medic", False), app.open_note("problem"))),
        ("night_loops", lambda: (app.set_theme("night", True), app.open_loops())),
        ("reset_home", lambda: (app.set_theme("wasteland", True, None), app.go_home())),
        ("settings", lambda: (app.open_system(), app.open_settings())),
        ("settings_sound_off", lambda: (app.set_sound("off", False), app.open_system(), app.open_settings())),
        ("settings_sound_back", lambda: (app.set_sound("medium", True), app.open_settings())),
        ("layout", lambda: (app.open_system(), app.open_layout())),
        ("layout_custom", lambda: (custom_layout(), app.open_system(), app.open_layout())),
        ("home_custom", app.go_home),
        ("wheel_tile", lambda: app.open_wheel("tile:spin", (255, 120, 200), "layout")),
        ("home_three", lambda: (run.save_layout(app.state, run.TILE_IDS, {"problem", "voice", "pad", "loops",
                                                                         "today", "log"}, {}),
                                app.go_home())),
        ("home_reset", lambda: (app.state.pop("layout", None), app.go_home())),
        ("spin_ended_flash", spin_ended),
        ("update", lambda: versions("main", VERSIONS)),
        ("update_on_test", lambda: versions("feature/jasper-hub", VERSIONS)),
        ("update_none", lambda: versions("main", [])),
        ("update_offline", lambda: versions("main", [], "No internet. Check Wi-Fi.")),
        ("system_on_test", lambda: (versions("feature/jasper-hub", VERSIONS), app.open_system())),
        ("update_back", lambda: versions("main", VERSIONS)),
    ]
    def add_jasper():
        # a stand-in JASPER in ~/jasper (HOME is a temp folder here), loaded the same way the app does at start
        pkg = os.path.join(run.JASPER_DIR, "jasper")
        os.makedirs(pkg, exist_ok=True)
        with open(os.path.join(pkg, "__init__.py"), "w") as f:
            f.write("__version__ = '0.1.0'\n\nclass Engine:\n    def __init__(self, notes_dir):\n"
                    "        self.notes_dir = notes_dir\n")
        app.jasper_mod = run.load_jasper()
        app.jasper = app.jasper_mod.Engine(notes_dir=fs.NOTES)
        app.sys_t = 0
        app.spin = None

    steps += [
        ("jasper_home", lambda: (add_jasper(), app.go_home())),
        ("jasper_settings", lambda: (app.open_system(), app.open_settings())),
        ("jasper_system", app.open_system),
    ]
    # every screen again at text size L (nothing should spill out of its button), then S
    big = ["home", "problem", "problem_kb", "quick", "log", "view", "loops", "loop_detail", "pad",
           "spin_running", "today", "status", "system", "info", "wifi", "bt", "bt_speaker", "wifi_connected", "wifi_password", "theme",
           "settings", "layout", "update"]
    by_name = dict(steps)
    steps.append(("large_set", lambda: (setattr(app, "spin", None), app.set_pref("text_size", "L"), app.open_settings())))
    steps += [("large_" + n, by_name[n]) for n in big]
    steps.append(("small_home", lambda: (app.set_pref("text_size", "S"), app.go_home())))
    steps.append(("medium_home", lambda: (app.set_pref("text_size", "M"), app.go_home())))
    def sounds():
        # every sound builds and plays without error (SDL_AUDIODRIVER=dummy here: played to no one, like a Pi
        # with no speaker), and a host with no sound output at all is quiet, not broken
        for name in run.sound.NOTES:
            assert len(run.sound.samples(name)) > 0, name
            app.snd.play(name)
        run.sound.Sound(backend="none").play("saved")
        app.refresh_sys()
        app.open_system()
        app.open_info()

    steps.append(("info_sound", sounds))
    os.makedirs(OUT, exist_ok=True)
    failed = []
    for name, act in steps:
        try:
            app.keyboard = False             # problem_kb turns it back on with toggle_kb()
            act()
            app.draw()
            pygame.image.save(app.s, os.path.join(OUT, name + ".png"))
            print("ok  ", name)
        except Exception:
            failed.append(name)
            print("FAIL", name)
            traceback.print_exc()
    pygame.quit()
    print(f"{len(steps) - len(failed)} of {len(steps)} screens rendered to {OUT}")
    if failed:
        print("Failed:", ", ".join(failed))
        sys.exit(1)


if __name__ == "__main__":
    main()
