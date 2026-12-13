#!/usr/bin/env python3
"""Voice accuracy spike (#17): which setup gives the most accurate voice notes on the Pi?

Step 1, record (about 5 minutes):
    python3 ~/field-station/pi/tools/voice_spike.py record
  Reads 5 test sentences to you one at a time. Both USB mics record each sentence at the same time.
  Files go to ~/voice-spike/.

Step 2, score (a few minutes, no talking needed):
    python3 ~/field-station/pi/tools/voice_spike.py score
  Transcribes every recording with every Vosk English model in ~/models/, and also tries
  "best of two" (keep the mic Vosk is more confident about) and "mixed" (both mics averaged).
  Prints a results table and saves it to ~/voice-spike/results.md, ready to paste into #17.

Word error rate (WER) = wrong, missing or extra words / words in the sentence. Lower is better.
"""
import glob
import json
import os
import re
import subprocess
import sys
import time
import wave

OUT = os.path.expanduser("~/voice-spike")
MODELS = os.path.expanduser("~/models")
SECS = 6
RATE = 16000
SENTENCES = [
    "the conveyor on dock four is jammed again",
    "photo eye sensor twelve is dirty on lane two",
    "check the belt tension near the merge",
    "my low beams are out on both sides",
    "feed the cats and clean the water fountain",
]


# ---------------------------------------------------------------- record

def find_mics():
    """Every USB capture card except the keyboard dongle's fake mic (same rule as the app)."""
    out = subprocess.run(["arecord", "-l"], capture_output=True, text=True).stdout
    return [(m.group(1), m.group(2)) for m in re.finditer(r"card (\d+): .*?\[(.*?)\]", out)
            if "Composite" not in m.group(2)]


def record():
    mics = find_mics()
    if not mics:
        sys.exit("No mic found. Plug in the USB mics.")
    labels = "AB"[:len(mics)] if len(mics) <= 2 else [chr(65 + i) for i in range(len(mics))]
    print("Mics found:")
    for lab, (card, name) in zip(labels, mics):
        print(f"  mic {lab}: card {card} ({name})")
    if len(mics) < 2:
        print("Only one mic found: best-of-two and mixed will be skipped.")
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "mics.json"), "w") as f:
        json.dump({lab: name for lab, (_, name) in zip(labels, mics)}, f)
    print(f"\nKeep both mics the same distance from your mouth. Each recording is {SECS} seconds.\n")
    for i, sentence in enumerate(SENTENCES, 1):
        input(f"[{i}/{len(SENTENCES)}] Press Enter, then say:  \"{sentence}\"")
        procs = [subprocess.Popen(["arecord", "-q", "-D", f"plughw:{card},0", "-f", "S16_LE", "-r", str(RATE),
                                   "-c", "1", "-d", str(SECS), os.path.join(OUT, f"s{i}_{lab}.wav")])
                 for lab, (card, _) in zip(labels, mics)]
        print("  recording...", end="", flush=True)
        for p in procs:
            p.wait()
        print(" done")
    print(f"\nSaved to {OUT}. Now run:  python3 {os.path.abspath(__file__)} score")


# ---------------------------------------------------------------- score

def words(text):
    return re.sub(r"[^a-z' ]+", " ", text.lower()).split()


def wer(ref, hyp):
    """Word-level edit distance divided by the reference length."""
    r, h = words(ref), words(hyp)
    d = list(range(len(h) + 1))
    for i in range(1, len(r) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(h) + 1):
            cur = min(d[j] + 1, d[j - 1] + 1, prev + (r[i - 1] != h[j - 1]))
            prev, d[j] = d[j], cur
    return d[len(h)] / max(1, len(r))


def read_pcm(path):
    with wave.open(path, "rb") as w:
        return w.readframes(w.getnframes())


def mix(a, b):
    """Average two 16-bit mono recordings sample by sample (trimmed to the shorter one)."""
    import array
    x, y = array.array("h", a), array.array("h", b)
    n = min(len(x), len(y))
    return array.array("h", ((x[i] + y[i]) // 2 for i in range(n))).tobytes()


def transcribe(model, pcm):
    """Returns (text, mean word confidence, seconds)."""
    import vosk
    t0 = time.time()
    r = vosk.KaldiRecognizer(model, RATE)
    r.SetWords(True)
    parts = []
    for i in range(0, len(pcm), 8000):
        if r.AcceptWaveform(pcm[i:i + 8000]):
            parts.append(json.loads(r.Result()))
    parts.append(json.loads(r.FinalResult()))
    text = " ".join(p.get("text", "") for p in parts).strip()
    confs = [w["conf"] for p in parts for w in p.get("result", [])]
    return text, (sum(confs) / len(confs) if confs else 0.0), time.time() - t0


def score():
    try:
        import vosk
    except ImportError:
        sys.exit("Vosk isn't installed for this Python. The app uses it, so run this with the same python3 as the app.")
    vosk.SetLogLevel(-1)
    labels = sorted({os.path.basename(p).split("_")[1][:-4] for p in glob.glob(os.path.join(OUT, "s1_*.wav"))})
    if not labels:
        sys.exit(f"No recordings in {OUT}. Run the record step first.")
    models = sorted(d for d in glob.glob(os.path.join(MODELS, "vosk-model-*en-us*")) if os.path.isdir(d))
    if not models:
        sys.exit(f"No Vosk English models in {MODELS}.")
    rows, detail = [], []
    for mdir in models:
        name = os.path.basename(mdir)
        print(f"Loading {name}...", flush=True)
        t0 = time.time()
        try:
            model = vosk.Model(mdir)
        except Exception as e:
            rows.append((name, "-", "-", "-", f"failed to load: {e.__class__.__name__}"))
            continue
        load = time.time() - t0
        res = {lab: [] for lab in labels}        # per mic: (wer, conf, secs, text)
        for i, ref in enumerate(SENTENCES, 1):
            for lab in labels:
                path = os.path.join(OUT, f"s{i}_{lab}.wav")
                if os.path.exists(path):
                    text, conf, secs = transcribe(model, read_pcm(path))
                    res[lab].append((wer(ref, text), conf, secs, text))
                    detail.append(f"| {name} | {i} | mic {lab} | {text} | {wer(ref, text):.0%} |")
        for lab in labels:
            r = res[lab]
            if r:
                rows.append((name, f"mic {lab}", sum(x[0] for x in r) / len(r), sum(x[2] for x in r) / len(r), f"load {load:.0f}s"))
        if len(labels) >= 2 and all(len(res[l]) == len(SENTENCES) for l in labels[:2]):
            a, b = labels[:2]
            best = [max(res[a][k], res[b][k], key=lambda x: x[1]) for k in range(len(SENTENCES))]
            rows.append((name, "best of two", sum(x[0] for x in best) / len(best),
                         sum(res[a][k][2] + res[b][k][2] for k in range(len(SENTENCES))) / len(SENTENCES), "both mics transcribed"))
            mixed = []
            for k, ref in enumerate(SENTENCES, 1):
                text, conf, secs = transcribe(model, mix(read_pcm(os.path.join(OUT, f"s{k}_{a}.wav")),
                                                         read_pcm(os.path.join(OUT, f"s{k}_{b}.wav"))))
                mixed.append((wer(ref, text), conf, secs, text))
                detail.append(f"| {name} | {k} | mixed | {text} | {wer(ref, text):.0%} |")
            rows.append((name, "mixed", sum(x[0] for x in mixed) / len(mixed), sum(x[2] for x in mixed) / len(mixed), ""))
        del model

    lines = ["**Voice spike results** (lower WER is better; time is per 6 s recording on this Pi)", "",
             "| Model | Setup | Avg WER | Avg time | Note |", "|---|---|---|---|---|"]
    for m, setup, w, t, note in rows:
        lines.append(f"| {m} | {setup} | {w if isinstance(w, str) else f'{w:.0%}'} | "
                     f"{t if isinstance(t, str) else f'{t:.1f}s'} | {note} |")
    lines += ["", "<details><summary>Every transcript</summary>", "", "| Model | # | Setup | Heard | WER |",
              "|---|---|---|---|---|"] + detail + ["", "</details>", "", "Test sentences:"]
    lines += [f"{i}. {s}" for i, s in enumerate(SENTENCES, 1)]
    report = "\n".join(lines) + "\n"
    with open(os.path.join(OUT, "results.md"), "w") as f:
        f.write(report)
    print("\n" + report)
    print(f"Saved to {os.path.join(OUT, 'results.md')}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if cmd == "record":
        record()
    elif cmd == "score":
        score()
    else:
        print(__doc__)
