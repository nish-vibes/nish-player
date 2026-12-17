"""Split song without the window, for other apps (Notbanken):

    NiSHPlayer.exe --split-job <folder>\\job.json

job.json:  {"source": "https://www.youtube.com/watch?v=...", "artist": "Toto", "name": "Hold the Line",
            "folder": "<song folder to write into>", "outputs": ["original", "karaoke", "stems6"]}
           outputs: "karaoke", "stems4", "stems6" (the original is always kept). The suffixes, the format
           and Auto 440 come from the Split dialog's settings.

The Player has no console, so it reports in files next to job.json:
    events.ndjson   one JSON object a line: {"type": "progress", "stage": "download"|"split"|"tune"|"save",
                    "frac": 0..1}, then {"type": "done", ...} or {"type": "error", "error": ...} or
                    {"type": "cancelled"}
    cancel          create this file to stop the job
Exit code: 0 done, 1 error, 2 cancelled.
"""
import json
import time
import traceback
from pathlib import Path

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

    want = set(job.get("outputs") or [])
    opts = splitter.load_settings()
    opts["out"] = {"original": True, "karaoke": "karaoke" in want,
                   "stems": "stems4" in want and "stems6" not in want, "stems6": "stems6" in want}
    emit(type="start", outputs=sorted(want))
    try:
        r = splitter.run(job["source"], job.get("name") or "", opts, stage, check_cancel,
                         artist=job.get("artist") or "", into=job.get("folder") or None)
    except splitter.Cancelled:
        emit(type="cancelled")
        return 2
    except Exception as e:
        emit(type="error", error=str(e) or type(e).__name__, trace=traceback.format_exc()[-3000:])
        return 1
    emit(type="done", folder=str(r["folder"]), files={k: str(v) for k, v in r["files"].items()},
         project=str(r["project"]) if r.get("project") else None, tuning=r.get("tuning") or "")
    return 0
