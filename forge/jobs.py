"""One background worker runs queued jobs one at a time (rendering is heavy), with progress the UI can poll."""
import ctypes
import json
import os
import queue
import subprocess
import threading
import time
import traceback
import uuid
from pathlib import Path

from . import VERSION, ff, gens, llm, paths, reference, settings, speech

JOBS: dict = {}
_Q: "queue.Queue" = queue.Queue()
_LOCK = threading.Lock()
LIB = paths.DATA / "library.json"
QUEUE = paths.DATA / "queue.json"                       # jobs not finished yet, so a sleep / crash / restart does not lose them
INTERRUPTED: list = []                                  # jobs found unfinished at start-up (offered as "Resume remaining")
WATCH_EVERY = 30                                        # seconds between watchdog checks


def err_text(e) -> str:
    """'ValueError: message' - never empty, so the card always says what went wrong"""
    return f"{type(e).__name__}: {e}".rstrip(": ").strip()[:600]


def _persist():
    try:
        keep = [{"id": j["id"], "kind": j["kind"], "params": j["params"], "created": j["created"]} for j in list(JOBS.values())
                if j["state"] in ("queued", "running") and j["kind"] not in ("publish", "youtube", "setup", "pull")]
        QUEUE.write_text(json.dumps(keep), encoding="utf-8")
    except Exception:
        pass


def load_interrupted():
    """called once at start-up"""
    try:
        INTERRUPTED[:] = json.loads(QUEUE.read_text(encoding="utf-8"))
    except Exception:
        INTERRUPTED[:] = []


def resume_interrupted() -> int:
    items = list(INTERRUPTED)
    INTERRUPTED.clear()
    for it in items:
        submit(it["kind"], it["params"])
    return len(items)


def dismiss_interrupted():
    INTERRUPTED.clear()
    _persist()


def keep_awake(on: bool):
    """Windows: no sleep while a job runs (the screen may still turn off)"""
    if os.name != "nt":
        return
    try:
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        ctypes.windll.kernel32.SetThreadExecutionState(ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if on else 0))
        ff.log("keep-awake " + ("ON (a job started)" if on else "OFF (queue empty)"))
    except Exception:
        pass


def _watchdog():
    while True:
        time.sleep(WATCH_EVERY)
        try:
            ff.kill_stalled()
        except Exception:
            pass


def _library() -> list:
    try:
        return json.loads(LIB.read_text(encoding="utf-8"))
    except Exception:
        return []


def _save_library(items):
    LIB.write_text(json.dumps(items, indent=1), encoding="utf-8")


def poster(video: Path) -> str:
    img = video.with_suffix(".jpg")
    if not img.exists():
        subprocess.run([paths.FFMPEG, "-v", "error", "-y", "-ss", "1.5", "-i", str(video), "-frames:v", "1", "-vf", "scale=360:-1", str(img)])
    return img.name


def submit(kind: str, params: dict) -> dict:
    jid = uuid.uuid4().hex[:8]
    job = {"id": jid, "kind": kind, "params": params, "state": "queued", "progress": 0.0, "message": "Waiting in queue", "files": [], "error": "",
           "created": time.time(), "log": [], "app": VERSION}
    with _LOCK:
        JOBS[jid] = job
    _Q.put(jid)
    _persist()
    return job


def _progress(job):
    def cb(frac, msg=""):
        job["progress"] = round(max(0.0, min(1.0, float(frac))), 3)
        job["activity"] = time.time()
        if msg:
            job["message"] = msg
    cb.note = lambda s: job.setdefault("notes", []).append(s)

    def fail(label, e):
        job.setdefault("failures", []).append(f"{label}: {err_text(e)}")
        ff.log(f"job {job['kind']} {label} failed\n" + "".join(traceback.format_exception(type(e), e, e.__traceback__))[-2500:])
    cb.fail = fail
    return cb


def _run(job):
    kind, params = job["kind"], job["params"]
    cb = _progress(job)
    out_dir = paths.OUTPUT / {"balls": "Balls", "music": "Music", "math": "Math", "story": "Stories", "reference": "Reference", "rays": "Rays", "battle": "Country Battles", "piano": "Piano Balls", "interview": "Interview Questions"}.get(kind, "Other")
    if kind == "setup":
        speech.download_models(cb)
        return []
    if kind == "pull":
        llm.pull(params["model"], cb)
        return []
    if kind == "publish":
        from . import publisher
        plan = publisher.build_plan(int(params.get("per_day", 8)), int(params.get("days", 3)), params.get("start", ""))
        r = publisher.run_plan(plan, cb)
        job["message"] = f"Scheduled {r['scheduled']} videos"
        return []
    if kind == "youtube":
        from . import youtube
        r = youtube.run(params, cb)
        job["message"] = f"Scheduled {r['scheduled']} videos on YouTube"
        return []
    if kind == "reference":
        recipe = reference.analyze(params["url"], cb)
        job["recipe"] = recipe
        job["message"] = "Analysis ready - choose what to make"
        return []
    ff.check_disk()
    return gens.GENERATORS[kind](params, out_dir, cb)


def worker():
    while True:
        jid = _Q.get()
        job = JOBS.get(jid)
        if not job or job["state"] == "cancelled":
            continue
        job["state"] = "running"
        job["started"] = job["activity"] = time.time()
        keep_awake(True)
        try:
            files = _run(job)
            job["files"] = [str(f) for f in files]
            lib = _library()
            for f in files:
                f = Path(f)
                lib.insert(0, {"name": f.stem, "path": str(f.relative_to(paths.OUTPUT)).replace("\\", "/"), "poster": poster(f), "kind": job["kind"],
                               "created": time.time(), "size": f.stat().st_size})
            if files:
                _save_library(lib)
            fails = job.get("failures") or []
            job["state"] = "done"
            job["progress"] = 1.0
            if fails and not files:
                job["state"], job["message"] = "error", "Failed"
                job["error"] = f"0 made, {len(fails)} failed: {fails[0]}"
            elif fails:
                job["message"] = f"{len(files)} made, {len(fails)} failed: {fails[0]}"
            elif not job.get("recipe"):
                job["message"] = f"Finished - {len(files)} video{'s' if len(files) != 1 else ''}" if files else "Finished"
        except BaseException as e:
            job["state"] = "error"
            job["error"] = err_text(e)
            step, job["message"] = job["message"], "Failed"
            job["log"].append(traceback.format_exc()[-1200:])
            ff.log(f"job {job['kind']} failed at {job['progress']:.0%} ({step})\n{traceback.format_exc()[-3000:]}")
            if not isinstance(e, Exception):
                raise
        finally:
            job["finished"] = time.time()
            _persist()
            if _Q.empty():
                keep_awake(False)


def start():
    load_interrupted()
    threading.Thread(target=worker, daemon=True).start()
    threading.Thread(target=_watchdog, daemon=True).start()


def busy() -> bool:
    return any(j["state"] in ("queued", "running") for j in list(JOBS.values()))


def listing():
    with _LOCK:
        out = sorted((dict(j, params=None) for j in JOBS.values()), key=lambda j: -j["created"])[:30]
    now = time.time()
    for j in out:
        if j["state"] == "running":
            el = now - j.get("started", now)
            j["elapsed"] = int(el)
            j["quiet"] = int(now - max(j.get("activity", now), ff.activity()))      # seconds since anything moved
            j["eta"] = int(el * (1 - j["progress"]) / j["progress"]) if j["progress"] > 0.03 else None
    return out


def library():
    lib = [x for x in _library() if (paths.OUTPUT / x["path"]).exists()]
    return lib
