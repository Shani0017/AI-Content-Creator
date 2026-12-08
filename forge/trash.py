"""Move generated videos (and their cover images) to the Windows Recycle Bin. Never a permanent delete.
Only files recorded in the library, and only if they really sit inside the output folder (no links or junctions)."""
import os
from pathlib import Path

from . import jobs, paths

SUPPORTED = os.name == "nt"


def _safe(rel: str, ext: str):
    """full path of an existing output file, or None if it could be anything other than a plain file inside output/"""
    if not isinstance(rel, str) or not rel.lower().endswith(ext) or os.path.isabs(rel) or ".." in Path(rel).parts:
        return None
    root = os.path.realpath(paths.OUTPUT)
    want = os.path.normpath(os.path.join(root, rel))
    real = os.path.realpath(os.path.join(paths.OUTPUT, rel))       # a symlink or junction on the way makes this differ from `want`
    if os.path.normcase(real) != os.path.normcase(want) or not os.path.isfile(want):
        return None
    return want


def _files(item) -> list:
    """the video and its cover (the cover may be left over after a published video was removed)"""
    rel = item.get("path")
    if not isinstance(rel, str) or not rel.lower().endswith(".mp4"):
        return []
    return [f for f in (_safe(rel[:-4] + ".jpg", ".jpg"), _safe(rel, ".mp4")) if f]


def _recycle(path: str) -> bool:
    import ctypes
    from ctypes import wintypes

    class Op(ctypes.Structure):
        _fields_ = [("hwnd", wintypes.HWND), ("wFunc", wintypes.UINT), ("pFrom", wintypes.LPCWSTR), ("pTo", wintypes.LPCWSTR),
                    ("fFlags", wintypes.WORD), ("fAborted", wintypes.BOOL), ("maps", ctypes.c_void_p), ("title", wintypes.LPCWSTR)]
        if ctypes.sizeof(ctypes.c_void_p) == 4:
            _pack_ = 1

    drive = os.path.splitdrive(path)[0] + "\\"
    if ctypes.windll.kernel32.GetDriveTypeW(drive) != 3:          # network / USB drives have no Recycle Bin: Windows would delete for good
        return False
    buf = ctypes.create_unicode_buffer(path + "\0")               # the API wants a double-null-terminated list
    # FO_DELETE; ALLOWUNDO | NOCONFIRMATION | SILENT | NOERRORUI | WANTNUKEWARNING (ask rather than delete for good)
    op = Op(None, 3, ctypes.cast(buf, wintypes.LPCWSTR), None, 0x40 | 0x10 | 0x4 | 0x400 | 0x4000, False, None, None)
    rc = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    return rc == 0 and not op.fAborted and not os.path.exists(path)


def info() -> dict:
    files = {f for item in jobs._library() for f in _files(item)}
    return {"supported": SUPPORTED, "busy": jobs.busy(), "count": sum(f.endswith(".mp4") for f in map(str.lower, files)),
            "bytes": sum(os.path.getsize(f) for f in files)}


def delete(only: str = None) -> dict:
    """recycle every library video, or just the one whose library path is `only`"""
    if not SUPPORTED:
        raise RuntimeError("Deleting needs the Windows Recycle Bin. Use Open folder and delete the files yourself.")
    with jobs._LOCK:                                              # no job can be added while we work
        if jobs.busy():
            raise RuntimeError("A job is still running or waiting. Delete after it finishes.")
        lib = jobs._library()
        if only is not None and not any(x.get("path") == only for x in lib):
            raise RuntimeError("That video is not in the library.")
        keep, deleted, failed = [], 0, 0
        for item in lib:
            if only is not None and item.get("path") != only:
                keep.append(item)
                continue
            files = _files(item)
            video = next((f for f in files if f.lower().endswith(".mp4")), None)
            ok = True
            for f in files[::-1]:                                 # video first: if it is in use, its cover stays too
                if not _recycle(f):
                    ok = False
                    break
            if ok and video:
                deleted += 1
            if not ok or (not video and os.path.exists(os.path.join(paths.OUTPUT, str(item.get("path"))))):
                keep.append(item)                                 # failed, or refused as unsafe: keep it listed
                failed += 1
        jobs._save_library(keep)
    return {"deleted": deleted, "failed": failed}
