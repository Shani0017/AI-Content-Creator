"""ffmpeg calls that explain themselves: stderr is kept, failures are written to ffmpeg_error.log in the app folder."""
import ctypes
import os
import shutil
import subprocess
import tempfile
import time

from . import ROOT, VERSION, paths

LOG = ROOT / "ffmpeg_error.log"
MIN_FREE_MB = 1000


class FFmpegError(RuntimeError):
    pass


class Stalled(FFmpegError):
    """the watchdog killed ffmpeg because no frame went through for too long"""


STALL_MINUTES = 5
PIPES: set = set()                                # ffmpeg frame pipes open right now (the watchdog looks at these)


def kill_stalled(minutes=None):
    """kill every open frame pipe that has had no frame for `minutes`; returns how many were killed"""
    limit = (STALL_MINUTES if minutes is None else minutes) * 60
    n = 0
    for p in list(PIPES):
        if time.time() - p.last > limit and p.p.poll() is None:
            p.stalled = True
            log(f"watchdog: no frame for {limit / 60:g} min, killing ffmpeg (pid {p.p.pid})")
            try:
                p.p.kill()
            except OSError:
                pass
            n += 1
    return n


def activity():
    """time of the latest frame written by any open pipe (0 = none open)"""
    return max((p.last for p in list(PIPES)), default=0)


def _free_mb(path):
    return shutil.disk_usage(path).free // 2**20


def _ram_mb():
    if os.name != "nt":
        return -1

    class M(ctypes.Structure):
        _fields_ = [("len", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(n, ctypes.c_ulonglong) for n in ("total", "avail", "a", "b", "c", "d", "e")]
    m = M(len=ctypes.sizeof(M))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
    return m.avail // 2**20


def log(text):
    try:
        if LOG.exists() and LOG.stat().st_size > 1_000_000:
            LOG.unlink()
        with open(LOG, "a", encoding="utf-8", errors="replace") as f:
            f.write(f"\n==== {time.strftime('%Y-%m-%d %H:%M:%S')}  v{VERSION}  free disk {_free_mb(ROOT)} MB  free RAM {_ram_mb()} MB  "
                    f"cpus {os.cpu_count()}\nffmpeg: {paths.FFMPEG}\n{text}\n")
    except Exception:
        pass


def check_disk():
    free = _free_mb(paths.OUTPUT)
    if free < MIN_FREE_MB:
        raise RuntimeError(f"Not enough disk space: only {free} MB free on the drive with the app ({ROOT.anchor}). Free at least {MIN_FREE_MB} MB and try again.")


def error(cmd, code, stderr):
    """log everything, return a short readable exception"""
    log(f"exit code {code}\ncommand: {subprocess.list2cmdline(map(str, cmd))}\n{stderr[-4000:] or '(ffmpeg printed nothing)'}")
    tail = " | ".join(x.strip() for x in stderr.strip().splitlines()[-3:])[-350:]
    return FFmpegError(f"ffmpeg stopped (exit code {code}): {tail or 'no message, it may have been closed by antivirus or low memory'}. "
                       f"Details: {LOG}")


def run(cmd, **kw):
    """subprocess.run for ffmpeg with one retry"""
    for attempt in (1, 2):
        try:
            r = subprocess.run(cmd, capture_output=True, **kw)
            code, err = r.returncode, r.stderr.decode("utf-8", "replace")
        except OSError as e:
            code, err = None, f"could not start ffmpeg: {e}"
        if code == 0:
            return
        e = error(cmd, code, err)
    raise e


def h264(crf, safe=False):
    """encoder options; safe = second attempt with little memory, or Windows' own encoder if this ffmpeg has no libx264"""
    if not safe:
        return ["-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf)]
    try:
        if b"libx264" not in subprocess.run([paths.FFMPEG, "-hide_banner", "-encoders"], capture_output=True).stdout:
            return ["-c:v", "h264_mf", "-b:v", "8M"]
    except OSError:
        pass
    return ["-c:v", "libx264", "-preset", "superfast", "-crf", str(crf), "-threads", "2"]


class Pipe:
    """raw rgb frames -> ffmpeg. stderr goes to a temp file, so it can never block the pipe."""

    def __init__(self, cmd, **kw):
        self.cmd = cmd
        self.last, self.stalled = time.time(), False
        self.err = tempfile.TemporaryFile()
        try:
            self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=self.err, **kw)
        except OSError as e:
            raise error(cmd, None, f"could not start ffmpeg: {e}")
        PIPES.add(self)

    def write(self, data):
        try:
            self.p.stdin.write(data)
            self.last = time.time()
        except OSError:                       # Broken pipe: ffmpeg has already quit, its own message says why
            stalled = self.stalled
            try:
                self.close()
            finally:
                if stalled:
                    raise Stalled(f"stalled: no video frame for {STALL_MINUTES} minutes, ffmpeg was stopped")
            raise error(self.cmd, self.p.returncode, "ffmpeg closed its input early")

    def close(self):
        PIPES.discard(self)
        try:
            self.p.stdin.close()
        except OSError:
            pass
        code = self.p.wait()
        if self.err.closed:
            return
        self.err.seek(0)
        text = self.err.read().decode("utf-8", "replace")
        self.err.close()
        if code:
            raise error(self.cmd, code, text)
