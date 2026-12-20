"""Overnight (overnight.py) with stand-ins: the separate download (its own little web server), the engine's
process, and the 12 stems through the whole split.

Run:  python tests/test_overnight.py   (needs ffmpeg on PATH; no graphics card, no torch, no internet)
"""
import hashlib
import http.server
import io
import json
import os
import re
import sys
import tempfile
import threading
import zipfile
from pathlib import Path

import numpy as np

TMP = Path(tempfile.mkdtemp(prefix="nish-night-"))
os.environ["NISH_OVERNIGHT_DIR"] = str(TMP / "overnight")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import engine  # noqa: E402
import headless  # noqa: E402
import overnight  # noqa: E402
import project  # noqa: E402
import splitter  # noqa: E402

ok = lambda m: print("ok:", m)
FILES, ASKED, CUT = {}, [], {}


class Web(http.server.BaseHTTPRequestHandler):
    """Serves FILES with ranges; CUT[name] = n: the connection ends after n bytes, once."""

    def do_GET(self):
        name = self.path.lstrip("/")
        data, start = FILES[name], 0
        r = re.match(r"bytes=(\d+)-", self.headers.get("Range") or "")
        if r:
            start = int(r[1])
        ASKED.append((name, start))
        self.send_response(206 if r else 200)
        self.send_header("Content-Length", str(len(data) - start))
        self.end_headers()
        self.wfile.write(data[start:CUT.pop(name, None)])

    def log_message(self, *a):
        pass


def zipped(files):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for n, d in files.items():
            z.writestr(n, d)
    return b.getvalue()


# The engine's process without an engine: writes windows and stems like overnight_run.py
FAKE = """
import json, sys, os, time
from pathlib import Path
import numpy as np
work = Path(sys.argv[2])
say = lambda **e: print(json.dumps(e), flush=True)
if sys.argv[2] == "--check": say(ok=[]); sys.exit(0)
wav = np.load(work / "song.npy")
total = int(os.environ["FAKE_TOTAL"])
for i in range(total):
    f = work / f"window-{i:04d}.npy"
    if not f.is_file():
        np.save(f, np.zeros(1)); say(sec=2.5)
        with open(os.environ["FAKE_LOG"], "a") as g: g.write(f"{i} ")
    if i == 1: say(wait="card")
    say(total=total, done=i + 1)
    time.sleep(0.05)
    if os.environ.get("FAKE_STOP") == str(i): os._exit(9)
if os.environ.get("FAKE_ERROR"): say(error="The card said no."); sys.exit(1)
gain = {"vocals": 0.5, "drums": 0.2, "wind": 0.1, "strings": 0.05}
names = "drums bass vocals piano ac_guitar e_guitar wind pitched_perc keys sitar sfx strings".split()
for n in names: np.save(work / f"stem-{n}.npy", (wav.T * gain.get(n, 0.0001)).astype(np.float32))
say(ok=names)
"""


def download():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Web)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    FILES.update({
        "py.zip": zipped({"python.exe": b"x", "python311.zip": b"x", "python311._pth": b"python311.zip\n.\n"}),
        "torch.whl": zipped({"torch/__init__.py": b"", "torch/lib/torch.dll": b"d" * 5000,
                             "torch/lib/big.lib": b"l" * 5000, "torch/include/a.h": b"h"}),
        "meta.py": b"# Meta's\n", "model.pt": os.urandom(300000)})
    part = lambda name, web, kind: (name, f"http://127.0.0.1:{srv.server_port}/{web}", len(FILES[web]),
                                    hashlib.sha256(FILES[web]).hexdigest(), kind)
    real = overnight.PARTS
    assert len({p[0] for p in real}) == len(real) and all(re.fullmatch(r"[0-9a-f]{64}", p[3]) for p in real)
    assert all(p[1].startswith("https://") for p in real) and 4.0e9 < overnight.size() < 4.2e9
    overnight.PARTS = [part("py.zip", "py.zip", "python"), part("deformer/model/a.py", "meta.py", "meta"),
                       part("model.pt", "model.pt", "model"), part("torch.whl", "torch.whl", "wheel")]
    overnight.DISK = 1e6

    overnight._card = {}
    assert "NVIDIA" in overnight.problem()
    try:
        overnight.install()
        raise AssertionError("installed without a card")
    except RuntimeError as e:
        assert "NVIDIA" in str(e)
    overnight._card = {"name": "GTX 1050", "mb": 2048, "driver": "573.44"}
    assert "has 2 GB" in overnight.problem()
    overnight._card = {"name": "RTX 2050", "mb": 4096, "driver": "472.12"}
    assert "driver" in overnight.problem()
    overnight._card = {"name": "RTX 2050", "mb": 4096, "driver": "573.44"}
    assert overnight.problem() is None and not ASKED
    ok("only offered with an NVIDIA card of 4 GB and a driver that runs it; nothing is downloaded otherwise")

    stop = []
    try:                                  # stopped in the middle of the model
        CUT["model.pt"] = 100000
        overnight.install(lambda s, f: stop.append(1) if f > 0.2 else None, lambda: bool(stop))
        raise AssertionError("not cancelled")
    except overnight.Cancelled:
        pass
    assert not overnight.installed() and 100000 <= overnight.have() < overnight.size()
    steps = []
    overnight.install(lambda s, f: steps.append((s, round(f, 2))), check=lambda folder: None)
    assert overnight.installed() and ("model.pt", 100000) in ASKED, ASKED
    assert [k for k in dict(steps)] == ["download", "unpack", "check"] and steps[-1] == ("check", 1.0)
    d = overnight.engine_dir()
    assert (d / "deformer_m.pt").read_bytes() == FILES["model.pt"]
    assert (d / "meta/deformer/model/a.py").read_bytes() == FILES["meta.py"]
    assert (d / "site-packages/torch/lib/torch.dll").is_file()
    assert not (d / "site-packages/torch/lib/big.lib").exists() and not (d / "site-packages/torch/include").exists()
    assert (d / "python311._pth").read_text().split() == ["python311.zip", ".", "site-packages"]
    assert not (overnight.root() / "download").exists()
    n = len(ASKED)
    overnight.install()
    assert len(ASKED) == n
    ok("the download goes on where it was stopped, is checked and unpacked without what isn't needed")

    overnight.remove()
    assert not overnight.installed()
    good = overnight.PARTS
    overnight.PARTS = good[:2] + [good[2][:3] + ("0" * 64, "model")] + good[3:]
    try:
        overnight.install(check=lambda folder: None)
        raise AssertionError("a damaged file was accepted")
    except RuntimeError as e:
        assert "damaged" in str(e)
    overnight.PARTS = good

    def bad_check(folder):
        raise RuntimeError("doesn't start")
    try:
        overnight.install(check=bad_check)
        raise AssertionError("an engine that doesn't start was installed")
    except RuntimeError as e:
        assert "doesn't start" in str(e)
    assert not overnight.installed() and overnight.have() == overnight.size()      # nothing to fetch again
    n = len(ASKED)
    overnight.install(check=lambda folder: None)
    assert overnight.installed() and len(ASKED) == n
    ok("a damaged file is refused; an engine that doesn't start isn't installed, and its files are kept")
    srv.shutdown()


def estimates():
    s = overnight.windows
    assert [s(n * 44100) for n in (1, 4, 5, 6, 60)] == [1, 1, 2, 2, 29]
    assert s(233 * 44100) == 116 and overnight.words(overnight.estimate(233)) == "about 5 h"
    assert overnight.words(40 * 60) == "about 40 min" and overnight.words(90) == "a few minutes"
    ok("a song of 3:53 is 116 windows: about 5 h until this PC's own pace is known")


def splitting():
    fake = TMP / "fake.py"
    fake.write_text(FAKE, encoding="utf-8")
    overnight._command = lambda folder, what: [sys.executable, str(fake), str(folder), str(what)]
    log = TMP / "fake.log"
    rng = np.random.default_rng(1)
    song = (rng.normal(size=(44100 * 8, 2)) * 0.1).astype(np.float32)
    os.environ.update(FAKE_TOTAL=str(overnight.windows(len(song))), FAKE_LOG=str(log), FAKE_STOP="1")
    none = lambda *a: None
    try:
        overnight.separate(song, "deformer_m", none, none)
        raise AssertionError("a crash went unseen")
    except RuntimeError as e:
        assert "goes on where it was" in str(e), e
    del os.environ["FAKE_STOP"]
    seen, why = [], []
    r = overnight.separate(song, "deformer_m", seen.append, none, why.append)
    assert sorted(r) == sorted(splitter.TWELVE) and np.allclose(r["vocals"], song * 0.5)
    assert log.read_text().split() == ["0", "1", "2"] and seen[-1] == 1.0, (log.read_text(), seen)
    assert why == ["card", None] and not list((overnight.root() / "work").iterdir())
    assert json.loads((overnight.root() / "speed.json").read_text())["window"] == 2.5
    assert overnight.status()["window"] == 2.5 and overnight.status()["installed"]
    assert overnight.estimate(233) == 116 * 2.5
    (overnight.root() / "speed.json").unlink()
    ok("a split that crashed goes on with the windows it has; this PC's pace is remembered")

    calls = []

    def cancel():
        calls.append(1)
        if len(calls) > 2:
            raise splitter.Cancelled()
    try:
        overnight.separate(song, "deformer_m", none, cancel)
        raise AssertionError("not cancelled")
    except splitter.Cancelled:
        pass
    with overnight._Lock("run.lock", "x"):
        try:
            overnight.separate(song, "deformer_m", none, none)
            raise AssertionError("two at a time")
        except RuntimeError as e:
            assert "Another Overnight" in str(e)
    os.environ["FAKE_ERROR"] = "1"
    try:
        overnight.separate(song, "deformer_m", none, none)
        raise AssertionError("the error was lost")
    except RuntimeError as e:
        assert str(e) == "The card said no."
    del os.environ["FAKE_ERROR"]
    ok("Cancel stops it, only one runs at a time, and the engine's errors are shown")

    # the whole job, as Notbanken runs it
    src = TMP / "Night Song.wav"
    engine._encode(song, src, "WAV")
    real = splitter.load_settings
    o = splitter.default_settings()
    o.update(fmt="WAV", out_root=str(TMP / "library"))
    o["tune"] = {"original": False, "karaoke": False, "stems": False}
    splitter.load_settings = lambda: o
    folder = TMP / "library" / "Band" / "Night Song"
    job = TMP / "job" / "job.json"
    job.parent.mkdir()
    job.write_text(json.dumps({"source": str(src), "artist": "Band", "name": "Night Song", "folder": str(folder),
                               "outputs": ["original", "karaoke", "stems12", "stems6"]}), encoding="utf-8")
    assert headless.main(job) == 0, (job.parent / "events.ndjson").read_text()
    splitter.load_settings = real
    ev = [json.loads(x) for x in (job.parent / "events.ndjson").read_text(encoding="utf-8").splitlines()]
    done = ev[-1]
    stems = sorted(p.name for p in (folder / "Separated Stems - Night Song").iterdir())
    assert len(stems) == 12 and "Night Song Brass & Woodwinds.wav" in stems and "Night Song Vocals.wav" in stems, stems
    assert done["type"] == "done" and {"type": "waiting", "why": "card"} in ev
    assert "Sitar" in done["quiet"] and "Piano" in done["quiet"] and "Strings" not in done["quiet"], done["quiet"]
    names = [t["name"] for t in project.load(done["project"])[0]["tracks"]]
    assert names == ["Vocals", "Drums", "Strings", "Brass & Woodwinds"], names
    k = engine.decode(folder / "Night Song KARAOKE.mp3")
    n = min(len(k), len(song))
    rms = lambda x: float(np.sqrt((x ** 2).mean()))
    assert abs(rms(k[:n]) / rms(song * 0.5) - 1) < 0.1, "karaoke = the song without its vocals"
    ok("12 stems, karaoke (the song minus the vocals) and a project without the nearly silent stems")


def remembering():
    folder = TMP / "library" / "Band" / "Night Song"
    src = str(TMP / "Night Song.wav")
    assert overnight.unfinished() == {}
    overnight.remember(src, "Night Song", "Band", folder, {"fmt": "WAV"})
    overnight.note_progress(0.34)
    overnight.remember(src, "Night Song", "Band", folder, {"fmt": "WAV"})        # gone on with: keeps its place
    assert overnight.unfinished()["frac"] == 0.34 and overnight.unfinished()["name"] == "Night Song"
    overnight.remember(src + ".gone", "Night Song", "Band", folder, {})
    assert overnight.unfinished() == {}
    overnight.forget(windows_too=True)
    ok("a split in the Player's window is remembered until it is done")

    o = splitter.default_settings()
    o["out"].update(stems=True, stems6=True, stems12=True)
    out, _ = splitter.effective(o, True)
    assert [k for k in splitter.STEM_SETS if out[k]] == ["stems12"] and splitter.model_for(o, True) == "deformer_m"
    o["out"].update(stems12=False)
    assert splitter.model_for(o, True) == "htdemucs_6s" and splitter.workspace_keys(o, True) == splitter.SIX
    assert sorted(overnight.STEMS) == sorted(splitter.TWELVE)
    assert all(k in splitter.LABELS and k in o["suffixes"] for k in splitter.TWELVE)
    ok("4, 6 and 12 stems exclude each other")


if __name__ == "__main__":
    download()
    estimates()
    splitting()
    remembering()
    print("ALL OVERNIGHT TESTS PASSED")
