"""Glue between the Android app (Jasper.java) and the JASPER engine.

The engine itself comes from the JASPER repo and is added to the app when it's built.
If it's missing (a local build without it), every answer says so and the rest of the app works.
"""
import datetime
import json

try:
    import jasper
except Exception:
    jasper = None


def version():
    return jasper.__version__ if jasper else ""


class _Store:
    """Wraps the Java store so the engine only ever sees Python strings."""

    def __init__(self, j):
        self.j = j

    def names(self):
        return [str(n) for n in (self.j.names() or [])]

    def read(self, path):
        t = self.j.read(path)
        return "" if t is None else str(t)

    def write(self, name, text):
        return bool(self.j.write(name, text))


def handle(text, store, offset_ms, log_path):
    text = "" if text is None else str(text)
    if jasper is None:
        return json.dumps({"action": "none", "reply": "JASPER isn't in this build of the app.", "data": {},
                           "heard": text, "ok": False, "version": ""})
    off = datetime.timedelta(milliseconds=int(offset_ms))

    def now():
        # The phone's local time, passed in, so it matches the phone's clock and time zone
        return (datetime.datetime.now(datetime.timezone.utc) + off).replace(tzinfo=None, microsecond=0)

    r = jasper.Engine(_Store(store), log_path=str(log_path), now=now).handle_text(text)
    return json.dumps({"action": r.action, "reply": r.reply, "data": r.data, "heard": r.heard, "ok": r.ok,
                       "version": jasper.__version__}, default=str)
