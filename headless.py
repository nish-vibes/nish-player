"""Split song without the window, for other apps (Notbanken):

    NiSHPlayer.exe --split-job <folder>\\job.json

job.json:  {"source": "https://www.youtube.com/watch?v=...", "artist": "Toto", "name": "Hold the Line",
            "folder": "<song folder to write into>", "outputs": ["original", "karaoke", "stems6"]}
           outputs: "karaoke", "stems4", "stems6", "stems12" (Overnight, Beta: hours on an NVIDIA card;
           its engine has to be there, see below). The original is always kept. The suffixes, the format
           and Auto 440 come from the Split dialog's settings.
or         {"setup": "overnight"}: download the Overnight engine (about 4 GB; the other app has warned the
           user first, see overnight.py). Stages "download", "unpack", "check".
or         {"status": "overnight"}: {"type": "done", "status": {...}}, see overnight.status.

The Player has no console, so it reports in files next to job.json:
    events.ndjson   one JSON object a line: {"type": "progress", "stage": "download"|"split"|"tune"|"save",
                    "frac": 0..1} (Overnight also {"type": "waiting", "why": "battery"|"card"|null}), then
                    {"type": "done", ...} or {"type": "error", "error": ...} or {"type": "cancelled"}
    cancel          create this file to stop the job
Exit code: 0 done, 1 error, 2 cancelled.
"""
import json
import time
import traceback
from pathlib import Path

import overnight
import splitter


def main(job_path):
    job_path = Path(job_path)
    here = job_path.parent
    events = here / "events.ndjson"
    cancel = here / "cancel"

    def emit(**ev):
        with events.open("a", encoding="utf-8") as f:
            f.write(json.dumps(ev, ensure_ascii=False) + "\n")

    try:
        job = json.loads(job_path.read_text(encoding="utf-8"))
    except Exception as e:
        emit(type="error", error=f"Can't read the job: {e}")
        return 1

    def check_cancel():
        if cancel.exists():
            raise splitter.Cancelled()

    last = {}

    def stage(key, frac):
        now = time.monotonic()
        if frac in (0.0, 1.0) or now - last.get(key, 0.0) >= 0.5:
            last[key] = now
            emit(type="progress", stage=key, frac=round(float(frac), 3))

    if job.get("status") == "overnight":
        emit(type="done", status=overnight.status())
        return 0
    if job.get("setup") == "overnight":
        emit(type="start", setup="overnight")
        try:
            overnight.install(stage, cancel.exists)
        except overnight.Cancelled:
            emit(type="cancelled")
            return 2
        except Exception as e:
            emit(type="error", error=str(e) or type(e).__name__, trace=traceback.format_exc()[-3000:])
            return 1
        emit(type="done", setup="overnight")
        return 0

    want = set(job.get("outputs") or [])
    opts = splitter.load_settings()
    opts["out"] = {"original": True, "karaoke": "karaoke" in want,
                   "stems": "stems4" in want, "stems6": "stems6" in want, "stems12": "stems12" in want}
    splitter.one_stem_set(opts["out"])
    emit(type="start", outputs=sorted(want))

    def separator(audio, model, on_progress, check):
        return overnight.separate(audio, model, on_progress, check, waiting=lambda why: emit(type="waiting", why=why))

    try:
        r = splitter.run(job["source"], job.get("name") or "", opts, stage, check_cancel,
                         artist=job.get("artist") or "", into=job.get("folder") or None,
                         separator=separator if opts["out"]["stems12"] and not splitter.SEPARATOR else None)
    except splitter.Cancelled:
        emit(type="cancelled")
        return 2
    except Exception as e:
        emit(type="error", error=str(e) or type(e).__name__, trace=traceback.format_exc()[-3000:])
        return 1
    emit(type="done", folder=str(r["folder"]), files={k: str(v) for k, v in r["files"].items()},
         project=str(r["project"]) if r.get("project") else None, tuning=r.get("tuning") or "",
         quiet=r.get("quiet") or [])
    return 0
