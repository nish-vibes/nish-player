"""Overnight (Beta): a split into 12 stems with Meta's DeFormer, on an NVIDIA graphics card, in hours.

The engine is a download of its own (about 4 GB), never part of NiSH Player or its updates: it is fetched
when the user asks for it, after the warning in the Split dialog (split_ui) or in Notbanken, straight from the
makers (python.org, PyTorch, PyPI, Meta's repository and Hugging Face), each file checked against the size
and sha256 below. In %LOCALAPPDATA%\\NiSH Player\\overnight:

    engine\\      Python, PyTorch for NVIDIA cards, Meta's files as published (meta\\) and the model
    download\\    what has come so far (a download that was stopped goes on from there)
    work\\<id>\\   a split that is running or was stopped: its finished windows (overnight_run.py)
    job.json     the split that was started in the Player and isn't finished
    speed.json   how long one window takes on this PC

DeFormer is (c) Meta, CC BY-NC 4.0: non-commercial use only.
"""
import contextlib
import ctypes
import hashlib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

import numpy as np

import engine

VERSION = 1                    # of the engine's contents; another number = download it again
STEMS = ["drums", "bass", "vocals", "piano", "ac_guitar", "e_guitar", "wind", "pitched_perc", "keys",
         "sitar", "sfx", "strings"]                              # DeFormer's own names and order
WINDOW, HOP = 176400, 88200    # samples: 4 s, half overlapping
SECONDS = 155                  # for one window on an RTX 2050 with 4 GB, until this PC's own time is known
WINDOW_BYTES = len(STEMS) * 2 * WINDOW * 4
CARD_MB = 4000                 # "4 GB" cards report 4096
DRIVER = 528                   # the oldest NVIDIA driver that runs CUDA 12
DISK = 5.4e9                   # what the engine takes when installed
KEEP_DAYS = 30                 # for splits that were stopped and never finished

_PY = "https://files.pythonhosted.org/packages/"
_META = "https://raw.githubusercontent.com/facebookresearch/DeFormer/5adac7a7b51dab825457565a207fcfaae3d838cd/"
# (file, where it comes from, size, sha256, what to do with it)
PARTS = [
    ("python-3.11.9-embed-amd64.zip", "https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip",
     11249023, "009d6bf7e3b2ddca3d784fa09f90fe54336d5b60f0e0f305c37f400bf83cfd3b", "python"),
    ("numpy.whl", _PY + "c5/31/7fc6239c12bce7e931463251cca4426c465e1876ba3cc785402ef4dd8f4e/"
     "numpy-2.4.6-cp311-cp311-win_amd64.whl",
     12608406, "1e254a00cdf42b1e4d5b3d68d33af63268d41340d8885df2ab6470f2e1500147", "wheel"),
    ("typing_extensions.whl", _PY + "49/d3/b8441a820a491ddfc024b0b0cf0393375b75ea13866d9c66727e54c2fc80/"
     "typing_extensions-4.16.0-py3-none-any.whl",
     45571, "481caa481374e813c1b176ada14e97f1f67a4539ce9cfeb3f350d78d6370c2e8", "wheel"),
    ("sympy.whl", _PY + "a2/09/77d55d46fd61b4a135c444fc97158ef34a095e5681d0a6c10b75bf356191/"
     "sympy-1.14.0-py3-none-any.whl",
     6299353, "e091cc3e99d2141a0ba2847328f5479b05d94a6635cb96148ccb3f34671bd8f5", "wheel"),
    ("mpmath.whl", _PY + "43/e3/7d92a15f894aa0c9c4b49b8ee9ac9850d6e63b03c9c32c0367a13ae62209/"
     "mpmath-1.3.0-py3-none-any.whl",
     536198, "a0b2b9fe80bbcd81a6647ff13108738cfb482d481d826cc0e02f5b35e5c88d2c", "wheel"),
    ("networkx.whl", _PY + "9e/c9/b2622292ea83fbb4ec318f5b9ab867d0a28ab43c5717bb85b0a5f6b3b0a4/"
     "networkx-3.6.1-py3-none-any.whl",
     2068504, "d47fbf302e7d9cbbb9e2555a0d267983d2aa476bac30e90dfbe5669bd57f3762", "wheel"),
    ("jinja2.whl", _PY + "62/a1/3d680cbfd5f4b8f15abc1d571870c5fc3e594bb582bc3b64ea099db13e56/"
     "jinja2-3.1.6-py3-none-any.whl",
     134899, "85ece4451f492d0c13c5dd7c13a64681a86afae63a5f347908daf103ce6d2f67", "wheel"),
    ("markupsafe.whl", _PY + "91/89/f2b509f7bf79352e40117824c1070dbeafd4df67031d3fa98165a3134228/"
     "markupsafe-3.0.4-cp311-cp311-win_amd64.whl",
     14328, "fdb4ca07ab75ffadab4a8b135ad59cdbb3156b99310f3d565370da74a15d6bd3", "wheel"),
    ("filelock.whl", _PY + "98/67/9a25620cfe8714d1cbc824dfa137726f51c3f96907d03481d59dc4b9a826/"
     "filelock-4.7.0-py3-none-any.whl",
     250968, "4683ff145006a0a568ae9ebcacedab5b7c36974ff1852beb8d24eb543b68769b", "wheel"),
    ("fsspec.whl", _PY + "6c/c0/a98505f18594f1bce828bb159cec0fcf9860562f1a2c85913409fc8f3d9e/"
     "fsspec-2026.9.0-py3-none-any.whl",
     221738, "8dd6e646e99ea382bd85f97a45e6b526a442d79423a7dc673f1e2756d05fcb5f", "wheel"),
    ("LICENSE", _META + "LICENSE",
     19337, "1b0556efdc7e72b17b706c041002c6cdc1e0aa257f5e5676ea0f887b2f0854ec", "meta"),
    ("deformer/__init__.py", _META + "deformer/__init__.py",
     1129, "554f0d9e1a6dd15b04e5e0d35779d46bae0ba8852b0b430e9a8b032079a14863", "meta"),
    ("deformer/inference.py", _META + "deformer/inference.py",
     7398, "1839de9bf862427d175b2c88853d9eaaec8729d169bf59d17fafb17dbee784d1", "meta"),
    ("deformer/model/__init__.py", _META + "deformer/model/__init__.py",
     433, "e24ae6a9c90508aa5645617413bc29964c8ddbd36c34aec653598fdfff3b3b26", "meta"),
    ("deformer/model/blocks.py", _META + "deformer/model/blocks.py",
     7480, "c54d0f99d6a840efecd2193df3fcd00cae3a908691a28bf823534f978f160288", "meta"),
    ("deformer/model/deformer.py", _META + "deformer/model/deformer.py",
     10968, "e4e575d8d096bbd3f0b94f3a649c2fb51c6a4da7a58e7f9dac36cec4bde25bf6", "meta"),
    ("deformer/model/layers.py", _META + "deformer/model/layers.py",
     6567, "d99000a01507137754b5301ccdd1581714fd31c1e869dd679d1b3e042498423b", "meta"),
    ("deformer/model/sparse.py", _META + "deformer/model/sparse.py",
     6788, "bc08abcebc98ff9f89b0967b67b85df05e4bcb627c4a32a97317a367ebac715f", "meta"),
    ("deformer_m.pt", "https://huggingface.co/facebook/DeFormer/resolve/5e8783ca563f997dc697bc10c0241a1e42d63ee7/"
     "deformer_m.pt",
     610106807, "71e7349625f591af13ecfb2a6dee3411f80609be7066bb278826ef0952d6f7ae", "model"),
    ("torch.whl", "https://download.pytorch.org/whl/cu128/torch-2.8.0%2Bcu128-cp311-cp311-win_amd64.whl",
     3461420395, "34c55443aafd31046a7963b63d30bc3b628ee4a704f826796c865fdfd05bb596", "wheel"),
]
# only needed for building programs with PyTorch, not for running it (3 GB)
NOT_NEEDED = re.compile(r"^(torch/(include|share|test)/|functorch/|.*\.lib$)")


class Cancelled(Exception):
    pass


# ---------- where things are, and what is there ----------

def root():
    return Path(os.environ.get("NISH_OVERNIGHT_DIR") or engine.DATA_DIR / "overnight")


def engine_dir():
    return root() / "engine"


def _read(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


def installed():
    return _read(engine_dir() / "engine.json").get("version") == VERSION


def size():
    """Bytes to download in all."""
    return sum(p[2] for p in PARTS)


def have():
    """Bytes that have come already (a stopped download goes on from there)."""
    n = 0
    for name, _, total, _, _ in PARTS:
        f = root() / "download" / name
        for g in (f, f.with_name(f.name + ".part")):
            if g.is_file():
                n += min(total, g.stat().st_size)
                break
    return n


_card = None


def card():
    """{"name", "mb", "driver"} of the NVIDIA card with the most memory, or None."""
    global _card
    if _card is None:
        _card = {}
        exe = shutil.which("nvidia-smi") or os.path.join(os.environ.get("SystemRoot", r"C:\Windows"),
                                                         "System32", "nvidia-smi.exe")
        try:
            r = subprocess.run([exe, "--query-gpu=name,memory.total,driver_version",
                                "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=20,
                               stdin=subprocess.DEVNULL, creationflags=_flags())
            rows = [[c.strip() for c in ln.split(",")] for ln in r.stdout.splitlines() if ln.count(",") == 2]
            cards = [{"name": a.replace("NVIDIA ", ""), "mb": int(b), "driver": c} for a, b, c in rows if b.isdigit()]
            if cards:
                _card = max(cards, key=lambda c: c["mb"])
        except (OSError, subprocess.SubprocessError):
            pass
    return _card or None


def problem():
    """Why Overnight can't run on this PC, in words for the user; None when it can."""
    c = card()
    if not c:
        return "Overnight needs an NVIDIA graphics card with 4 GB of memory. This PC doesn't have one."
    if c["mb"] < CARD_MB:
        return (f"Overnight needs a graphics card with 4 GB of memory. This PC's {c['name']} has "
                f"{c['mb'] / 1024:.0f} GB.")
    if int((re.findall(r"\d+", c["driver"]) or ["0"])[0]) < DRIVER:
        return f"Overnight needs a newer NVIDIA driver (this PC has {c['driver']}, {DRIVER} or newer is needed)."
    return None


def status():
    """What another app needs for the choice and its warning (headless.py)."""
    c = card() or {}
    return {"installed": installed(), "problem": None if installed() else problem(), "card": c.get("name"),
            "card_gb": round(c.get("mb", 0) / 1024), "size": size(), "left": size() - have(), "disk": DISK,
            "window": estimate(1)}


def _flags(low=False):
    if os.name != "nt":
        return 0
    return subprocess.CREATE_NO_WINDOW | (subprocess.BELOW_NORMAL_PRIORITY_CLASS if low else 0)


# ---------- how long it takes ----------

def windows(samples):
    n = max(0, samples - WINDOW)
    return n // HOP + 1 + (1 if n % HOP else 0)


def estimate(seconds):
    """Seconds a song of this length takes on this PC (as measured on it, else on an RTX 2050)."""
    per = _read(root() / "speed.json").get("window")
    return windows(int(seconds * engine.SR)) * (per if isinstance(per, (int, float)) and per > 0 else SECONDS)


def words(seconds):
    """'about 5 h', 'about 40 min'"""
    m = seconds / 60
    if m < 55:
        return f"about {max(5, round(m / 5) * 5)} min" if m >= 2.5 else "a few minutes"
    return f"about {max(1, round(m / 60))} h"


# ---------- one at a time, in both apps ----------

class _Lock:
    """Held by one program at a time (Windows lets go of it when that program ends, also in a crash)."""

    def __init__(self, name, text):
        self.path, self.text, self.f = root() / name, text, None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.f = open(self.path, "a+b")
        try:
            if os.name == "nt":
                import msvcrt
                self.f.seek(0)
                msvcrt.locking(self.f.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.f.close()
            raise RuntimeError(self.text) from None
        return self

    def __exit__(self, *a):
        self.f.close()


# ---------- the download ----------

def _sha(path, cancelled):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(1 << 22)
            if not chunk:
                return h.hexdigest()
            h.update(chunk)
            if cancelled():
                raise Cancelled()


def _open(url, start):
    import updater
    headers = dict(updater.UA)
    if start:
        headers["Range"] = f"bytes={start}-"
    return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60, context=updater._ctx())


def _fetch(part, came, cancelled):
    """One file into download\\; goes on from what is there, and tries again when the network drops."""
    name, url, total, sha, _ = part
    dst = root() / "download" / name
    if dst.is_file() and dst.stat().st_size == total:
        came(total)
        return dst
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".part")
    tries = 0
    while True:
        start = tmp.stat().st_size if tmp.is_file() else 0
        if start > total:
            tmp.unlink()
            start = 0
        try:
            if start < total:
                with _open(url, start) as r:
                    if start and r.status != 206:              # this server sends it all again
                        start = 0
                    with open(tmp, "ab" if start else "wb") as f:
                        while True:
                            if cancelled():
                                raise Cancelled()
                            chunk = r.read(1 << 20)
                            if not chunk:
                                break
                            f.write(chunk)
                            start += len(chunk)
                            tries = 0
                            came(min(start, total))
            if tmp.stat().st_size >= total:
                break
            raise OSError("the connection ended early")
        except OSError as e:
            tries += 1
            if tries > 6:
                raise RuntimeError(f"The download stopped ({e}). Try again: it goes on where it was.") from None
            for _ in range(min(60, 2 ** tries) * 5):
                if cancelled():
                    raise Cancelled() from None
                time.sleep(0.2)
    if _sha(tmp, cancelled) != sha:
        tmp.unlink()
        raise RuntimeError(f"{Path(name).name} was damaged on the way. Try again.")
    os.replace(tmp, dst)
    return dst


def _unpack(src, dest, cancelled, came=lambda n: None):
    dest.mkdir(parents=True, exist_ok=True)
    base = dest.resolve()
    with zipfile.ZipFile(src) as z:
        for i in z.infolist():
            if NOT_NEEDED.match(i.filename) or i.is_dir():
                continue
            if not (dest / i.filename).resolve().is_relative_to(base):
                raise RuntimeError("The download contains an unexpected file path.")
            if cancelled():
                raise Cancelled()
            z.extract(i, dest)
            came(i.file_size)


def install(progress=lambda step, frac: None, cancelled=lambda: False, check=None):
    """Download (or go on downloading), check and unpack the engine. progress('download'|'unpack'|'check', 0..1)."""
    if installed():
        return
    p = problem()
    if p:
        raise RuntimeError(p)
    with _Lock("setup.lock", "The Overnight engine is being downloaded already."):
        new = engine_dir()                            # engine.json comes last: without it, it isn't installed
        model = root() / "download" / next(p[0] for p in PARTS if p[4] == "model")
        if (new / "deformer_m.pt").is_file():         # closed while unpacking: the model is downloaded already
            model.parent.mkdir(parents=True, exist_ok=True)
            os.replace(new / "deformer_m.pt", model)
        shutil.rmtree(new, ignore_errors=True)
        free = shutil.disk_usage(root()).free
        need = size() - have() + DISK
        if free < need:
            raise RuntimeError(f"Not enough room on the disk: {need / 1e9:.0f} GB is needed while installing, "
                               f"{free / 1e9:.0f} GB is free.")
        files, before = [], 0
        for part in PARTS:
            files.append((part, _fetch(part, lambda n, b=before: progress("download", (b + n) / size()), cancelled)))
            before += part[2]
        progress("download", 1.0)
        came = 0

        def unpacked(n):
            nonlocal came
            came += n
            progress("unpack", min(1.0, came / (DISK - model.stat().st_size if model.is_file() else DISK)))

        try:
            progress("unpack", 0.0)
            for (name, _, _, _, kind), f in files:
                if kind == "python":
                    _unpack(f, new, cancelled, unpacked)
                elif kind == "wheel":
                    _unpack(f, new / "site-packages", cancelled, unpacked)
                elif kind == "meta":
                    (new / "meta" / name).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(f, new / "meta" / name)
            for f in new.glob("python*._pth"):        # this Python only looks in its own folders
                f.write_text(f"{f.stem}.zip\n.\nsite-packages\n", encoding="ascii")
            runtime = engine.BASE_DIR / "msvcp140.dll"  # PyTorch needs it; most PCs have it in Windows too
            if runtime.is_file():
                shutil.copyfile(runtime, new / runtime.name)
            os.replace(model, new / "deformer_m.pt")
            progress("check", 0.0)
            if check:
                check(new)
            else:
                _check(new, cancelled)
        except BaseException:
            if (new / "deformer_m.pt").is_file():     # keep what was downloaded for the next try
                os.replace(new / "deformer_m.pt", model)
            shutil.rmtree(new, ignore_errors=True)
            raise
        _write(new / "engine.json", {"version": VERSION})
        shutil.rmtree(root() / "download", ignore_errors=True)
        progress("check", 1.0)


def _check(folder, cancelled=lambda: False):
    """The engine starts, sees the card and loads the model (nothing is split)."""
    end = time.monotonic() + 600

    def stop():
        if cancelled():
            raise Cancelled()
        if time.monotonic() > end:
            raise RuntimeError("The engine didn't start on this PC. Try again.")
    for _ in _talk(folder, "--check", stop):
        pass


def remove():
    """Take the engine away again (it can be downloaded again)."""
    with _Lock("run.lock", "An Overnight split is running."):
        shutil.rmtree(engine_dir(), ignore_errors=True)
        shutil.rmtree(root() / "download", ignore_errors=True)


# ---------- a split ----------

def _command(folder, what):
    runner = Path(__file__).resolve().with_name("overnight_run.py")
    return [str(Path(folder) / "python.exe"), str(runner), str(folder), str(what), str(os.getpid())]


@contextlib.contextmanager
def _own_libraries():
    """The packed app makes Windows look for libraries in its own folder first, and programs it starts
    inherit that; the engine must find its own."""
    packed = os.name == "nt" and getattr(sys, "frozen", False)
    if packed:
        ctypes.windll.kernel32.SetDllDirectoryW(None)
    try:
        yield
    finally:
        if packed:
            ctypes.windll.kernel32.SetDllDirectoryW(str(sys._MEIPASS))


def _talk(folder, what, check_cancel):
    """Runs overnight_run.py in the engine's own Python and gives its reports one by one; raises its error.
    Stopping (check_cancel raises, or this program ends) stops it too."""
    log = root() / "log.txt"
    log.parent.mkdir(parents=True, exist_ok=True)
    with open(log, "wb") as err, _own_libraries():
        p = subprocess.Popen(_command(folder, what), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=err,
                             cwd=str(root()), creationflags=_flags(low=True))
    lines = queue.Queue()

    def read():
        for ln in p.stdout:
            lines.put(ln)
        lines.put(None)

    threading.Thread(target=read, daemon=True).start()
    ok = False
    try:
        while True:
            check_cancel()
            try:
                ln = lines.get(timeout=0.5)
            except queue.Empty:
                continue
            if ln is None:
                break
            try:
                ev = json.loads(ln)
            except ValueError:
                continue
            if ev.get("error"):
                raise RuntimeError(ev["error"])
            ok = ok or "ok" in ev
            yield ev
        if not ok:
            raise RuntimeError(f"The Overnight engine stopped without finishing (code {p.wait()}). "
                               f"Start again: it goes on where it was. Details are in {log}.")
    finally:
        if p.poll() is None:
            p.kill()
        p.wait()


def separate(audio, model, on_progress, check_cancel, waiting=lambda why: None):
    """audio (frames, 2) float32 at 44.1 kHz -> {stem: (frames, 2)}, like splitter.demucs_separate, in hours.
    The same audio goes on where an earlier try stopped. waiting('battery' | 'card' | None): why nothing moves."""
    if not installed():
        raise RuntimeError("The Overnight engine isn't installed. Choose Overnight in Split song to download it.")
    p = problem()
    if p:
        raise RuntimeError(p)
    audio = np.ascontiguousarray(audio, dtype=np.float32)
    key = hashlib.sha256(audio.tobytes() + b"%d" % VERSION).hexdigest()[:16]
    with _Lock("run.lock", "Another Overnight split is running. Start this one when it's done."):
        _tidy(key)
        work = root() / "work" / key
        work.mkdir(parents=True, exist_ok=True)
        left = windows(len(audio)) - len(list(work.glob("window-*.npy")))
        need = left * WINDOW_BYTES + len(STEMS) * audio.nbytes + 1e9
        free = shutil.disk_usage(work).free
        if free < need:
            raise RuntimeError(f"Not enough room on the disk: {need / 1e9:.0f} GB is needed while splitting, "
                               f"{free / 1e9:.0f} GB is free.")
        np.save(work / "song.npy", audio.T)
        times, why = [], None
        for ev in _talk(engine_dir(), work, check_cancel):
            if "sec" in ev:
                times.append(ev["sec"])
                _write(root() / "speed.json", {"window": sorted(times)[len(times) // 2]})
            if ev.get("wait") != why:
                why = ev.get("wait")
                waiting(why)
            if "done" in ev:
                on_progress(ev["done"] / ev["total"])
        stems = {k: np.load(work / f"stem-{k}.npy") for k in STEMS}
        shutil.rmtree(work, ignore_errors=True)
        return stems


def _tidy(keep=None):
    """Windows of splits nobody came back to."""
    for d in (root() / "work").glob("*"):
        try:
            if d.name != keep and time.time() - d.stat().st_mtime > KEEP_DAYS * 86400:
                shutil.rmtree(d, ignore_errors=True)
        except OSError:
            pass


# ---------- the split that isn't finished (in the Player's window) ----------

def remember(source, name, artist, folder, opts):
    _write(root() / "job.json", {"source": str(source), "name": name, "artist": artist, "folder": str(folder),
                                 "opts": opts, "frac": unfinished().get("frac", 0) if
                                 unfinished().get("folder") == str(folder) else 0})


def note_progress(frac):
    j = unfinished()
    if j and frac - j.get("frac", 0) >= 0.005:
        _write(root() / "job.json", dict(j, frac=round(frac, 3)))


def unfinished():
    """The remembered split ({} when there is none, or its song folder or source file is gone)."""
    j = _read(root() / "job.json")
    if not j or not Path(j.get("folder") or "").is_dir():
        return {}
    if not re.match(r"^https?://", j["source"], re.I) and not os.path.isfile(j["source"]):
        return {}
    return j


def forget(windows_too=False):
    (root() / "job.json").unlink(missing_ok=True)
    if windows_too:
        shutil.rmtree(root() / "work", ignore_errors=True)
