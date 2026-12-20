"""The Overnight split itself. Runs in the separate engine (its own Python with PyTorch for NVIDIA cards,
see overnight.py), never inside NiSH Player:

    python.exe overnight_run.py <engine folder> <work folder> <pid>    split <work>/song.npy
    python.exe overnight_run.py <engine folder> --check <pid>          load everything once, split nothing

Meta's DeFormer is used as it was published: their files, their model, their loader and their way of
cutting and joining the song (4 s windows, half overlapping). What is ours is the order of the sums inside a
window: the twelve stems go through one after another instead of all at once, so it fits in 4 GB, and the
card calculates with full-precision numbers (Meta's program uses 16-bit numbers on a card). Both give the
same stems apart from rounding in the last decimals.

Every finished window is kept in the work folder, so a split that was stopped (Cancel, a restart, a crash)
goes on where it was. Reports on stdout, one JSON object a line:
    {"total": n, "done": i}     {"sec": s}  (a new window took s seconds)     {"wait": "battery" | "card"}
    {"ok": [stem names]}        {"error": "..."}
Ends at once when NiSH Player does (the process <pid>).
"""
import ctypes
import json
import os
import sys
import threading
import time
import traceback
from pathlib import Path

CARD_SHARE = 0.93       # of the card's memory: an error instead of spilling into ordinary memory
PARTS = 2               # how many independent sequences go through at a time
TRIES = 10              # when other programs fill the card


def say(**ev):
    print(json.dumps(ev), flush=True)


def stop_with(pid):
    """(Waiting for stdin to close instead would hang: on Windows a pending read on a pipe blocks the
    libraries that look at stdin while they load, as PyTorch's do.)"""
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = ctypes.c_void_p
    k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
    h = k.OpenProcess(0x00100000, False, int(pid))                   # SYNCHRONIZE
    if not h:
        os._exit(3)

    def wait():
        k.WaitForSingleObject(h, 0xFFFFFFFF)
        os._exit(3)
    threading.Thread(target=wait, daemon=True).start()


def keep_awake():
    """The PC doesn't go to sleep by itself while this runs (the screen may turn off)."""
    try:
        ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
    except Exception:
        pass


def battery():
    """(plugged in, percent left)"""
    try:
        b = (ctypes.c_ubyte * 12)()
        ctypes.windll.kernel32.GetSystemPowerStatus(b)
        return b[0] != 0, b[2]
    except Exception:
        return True, 100


def parts(n, size):
    return [slice(i, min(n, i + size)) for i in range(0, n, size)]


def one_at_a_time(m, mix, size=PARTS):
    """One window, [1, 2, L] -> [stems, 2, L]: the same sums as Meta's DeFormer.forward. The sequences in
    the bottleneck don't depend on each other, so they go through a few at a time, and the decoder makes one
    stem at a time."""
    import torch
    import torch.nn.functional as F
    L = mix.shape[-1]
    spec = m._stft(F.pad(mix.to(next(m.parameters()).device), (0, m.cfg.stft_padding())))
    out = []
    with m._body_autocast(spec):
        latent, levels = m._encode(spec)
        b = m.bottleneck
        _, _, Fr, T = latent.shape
        K = b.n_slots
        h = (b.expand(latent.permute(0, 2, 3, 1)).view(1, Fr, T, K, b.width).permute(0, 3, 1, 2, 4)
             + b.embed)[0].contiguous()                                # [stem, band, time, width]
        for bl in b.blocks:
            for f in parts(Fr, size):
                x = h[:, f].permute(1, 0, 2, 3)
                x = bl.time_attn(x.reshape(x.shape[0], K * T, -1)).view(x.shape)
                h[:, f] = x.permute(1, 0, 2, 3).to(h.dtype)
            for t in parts(T, size):
                x = h[:, :, t].permute(2, 0, 1, 3)
                x = bl.freq_attn(x.reshape(x.shape[0], K * Fr, -1)).view(x.shape)
                h[:, :, t] = x.permute(1, 2, 0, 3).to(h.dtype)
            for f in parts(Fr, size):
                h[:, f] = bl.mlp(h[:, f]).to(h.dtype)
        for k in range(K):
            x = (b.contract(h[k:k + 1]) * b.affine_scale[k:k + 1] + b.affine_shift[k:k + 1]).permute(0, 3, 1, 2)
            for fuse, up, (skip, s, s_in) in zip(m.fusions, m.upsamplers, reversed(levels)):
                x = torch.cat([fuse(x[:, :, f], skip[:, :, f]) for f in parts(x.shape[2], size * 8)], dim=2)
                x = (up.slots[k] if hasattr(up, "slots") else up)(x, s, s_in)
            out.append(m._istft(x, 1)[0, 0, :, :L].float().cpu())
    return torch.stack(out)


def load(engine):
    import torch
    sys.path.insert(0, str(engine / "meta"))
    from deformer import load_model
    if not torch.cuda.is_available():
        raise RuntimeError("The graphics card can't be used. A newer NVIDIA driver may help.")
    torch.cuda.set_per_process_memory_fraction(CARD_SHARE)
    m = load_model(engine / "deformer_m.pt", "cuda")
    m._body_autocast = lambda x: torch.autocast("cuda", enabled=False)       # full-precision numbers
    return m


def split(engine, work):
    import numpy as np
    import torch
    from numpy.lib.format import open_memmap
    wav = torch.from_numpy(np.load(work / "song.npy"))             # [2, samples], 44.1 kHz
    m = load(engine)
    from deformer import Separator
    sep = Separator(m)
    total = len(sep._window_starts(max(wav.shape[-1], m.cfg.segment_samples)))
    shape = (len(m.cfg.sources), 2, m.cfg.segment_samples)
    done = 0

    def window(chunks):
        """Stands in for the model's forward: a window from before, or a new one."""
        nonlocal done
        f = work / f"window-{done:04d}.npy"
        y = None
        if f.is_file():
            try:
                y = np.load(f)
                y = y if y.shape == shape else None
            except Exception:
                y = None
        if y is None:
            t = time.monotonic()
            for n in range(TRIES):
                while True:
                    plugged, left = battery()
                    if plugged or left > 12:
                        break
                    say(wait="battery")
                    time.sleep(30)
                    t = time.monotonic()
                try:
                    r = one_at_a_time(m, chunks)
                    if not torch.isfinite(r).all():
                        raise RuntimeError("The graphics card gave unusable numbers.")
                    break
                except torch.OutOfMemoryError:
                    if n == TRIES - 1:
                        raise RuntimeError("The graphics card's memory is full. Close other programs that use it "
                                           "(games, video) and start again: it goes on where it was.") from None
                torch.cuda.empty_cache()
                say(wait="card")
                time.sleep(30)
                t = time.monotonic()
            y = r.numpy()
            tmp = f.with_suffix(".tmp")
            with open(tmp, "wb") as fh:
                np.save(fh, y)
            os.replace(tmp, f)
            say(sec=round(time.monotonic() - t, 1))
        done += 1
        say(total=total, done=done)
        return torch.from_numpy(y)[None]

    say(total=total, done=0)
    m.forward = window
    stems = sep.separate_tensor(wav)                               # Meta's own cutting and joining
    for name, stem in zip(m.cfg.sources, stems):
        out = open_memmap(work / f"stem-{name}.npy", mode="w+", dtype=np.float32, shape=(stem.shape[-1], 2))
        out[:] = stem.numpy().T
        out.flush()
        del out
    say(ok=list(m.cfg.sources))


def main(argv):
    engine = Path(argv[1])
    try:
        stop_with(argv[3])
        if argv[2] == "--check":
            say(ok=list(load(engine).cfg.sources))
            return 0
        keep_awake()
        split(engine, Path(argv[2]))
        return 0
    except Exception as e:
        traceback.print_exc()
        say(error=str(e).strip().splitlines()[0] if str(e).strip() else type(e).__name__)
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
