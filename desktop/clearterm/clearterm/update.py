"""Updating ClearTerm.exe from the panel's Update button.

The download page (the GitHub release "clearterm") has ClearTerm.exe and ClearTerm-version.json, which says
which build that exe is, its size and its SHA-256 fingerprint. ClearTerm compares that fingerprint with its own
exe's: if they differ, there's a newer one.

A running exe can't overwrite itself on Windows, so updating goes:
  1. download the new exe next to the old one as ClearTerm-update.exe, and check its size and fingerprint
     (anything wrong and it's deleted: the old ClearTerm is never touched);
  2. start ClearTerm-update.exe --finish-update "path\\to\\ClearTerm.exe", then close;
  3. the new copy waits until the old one has closed, copies itself over it (via a temporary file, so a
     half-written ClearTerm.exe can never be left), starts ClearTerm.exe --updated and closes;
  4. ClearTerm.exe deletes ClearTerm-update.exe once it can.
Only the two small files above are asked for, from GitHub. Nothing about the terminal is sent.
"""
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request

RELEASE = "https://github.com/detailedfoil/Toolbox/releases/download/clearterm/"
INFO_URL = RELEASE + "ClearTerm-version.json"
EXE_URL = RELEASE + "ClearTerm.exe"
NEW_NAME = "ClearTerm-update.exe"
TIMEOUT = 15
AGENT = "ClearTerm-updater"

try:
    from .build_info import BUILD   # written by the Windows build (the commit it was built from)
except Exception:  # pragma: no cover - only missing when run from the source
    BUILD = "dev"


class UpdateError(Exception):
    """Something went wrong; the message is written for the person using ClearTerm."""


def own_exe():
    """The path of ClearTerm.exe, or None when running from the Python source (nothing to update)."""
    if getattr(sys, "frozen", False):
        return os.path.abspath(sys.executable)
    return None


def file_sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def friendly(err):
    """Turn an exception into a sentence for the panel."""
    if isinstance(err, UpdateError):
        return str(err)
    if isinstance(err, urllib.error.HTTPError):
        if err.code == 404:
            return "The download page doesn't have version details yet. Try again after the next build."
        if err.code in (407,):
            return "The work network's proxy asked for a password, so ClearTerm couldn't check. Nothing changed."
        return "GitHub answered with an error (%d). Try again later. Nothing changed." % err.code
    if isinstance(err, (urllib.error.URLError, TimeoutError, ConnectionError, OSError)) and \
            not isinstance(err, PermissionError):
        reason = getattr(err, "reason", err)
        if "CERTIFICATE" in str(reason).upper():
            return ("The work network changed GitHub's security certificate, so ClearTerm won't trust the "
                    "download. Nothing changed.")
        return ("Couldn't reach GitHub (no internet, or the work network blocks it). "
                "ClearTerm hasn't changed.")
    if isinstance(err, PermissionError):
        return ("Windows won't let ClearTerm write to its own folder. Move ClearTerm.exe to your Desktop "
                "or Documents and try again. Nothing changed.")
    return "The update didn't work (%s). Nothing changed." % err


def _open(url, timeout=TIMEOUT):
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Cache-Control": "no-cache"})
    return urllib.request.urlopen(req, timeout=timeout)


def fetch_info(url=INFO_URL, timeout=TIMEOUT):
    with _open(url, timeout) as r:
        info = json.loads(r.read(64 * 1024).decode("utf-8"))
    for k in ("sha256", "size"):
        if k not in info:
            raise UpdateError("The version details on the download page are incomplete. Nothing changed.")
    return info


def describe(info):
    """'2.3.0 (build 1a2b3c4, 10 Dec 2026)' for the panel."""
    bits = []
    if info.get("build"):
        bits.append("build " + str(info["build"])[:7])
    if info.get("date"):
        bits.append(str(info["date"]))
    v = str(info.get("version") or "")
    return (v + (" (%s)" % ", ".join(bits) if bits else "")).strip() or "a newer build"


def check(exe, url=INFO_URL, timeout=TIMEOUT):
    """Ask the download page what the newest build is. Returns (newer, info); raises on trouble."""
    info = fetch_info(url, timeout)
    if exe is None:
        return False, info
    return file_sha256(exe).lower() != str(info["sha256"]).lower(), info


def download(info, exe, url=EXE_URL, progress=None, timeout=TIMEOUT):
    """Download the new exe next to EXE and check it. Returns its path. The old exe is never touched."""
    folder = os.path.dirname(os.path.abspath(exe))
    dest = os.path.join(folder, NEW_NAME)
    part = dest + ".part"
    want_size = int(info["size"])
    try:
        h = hashlib.sha256()
        got = 0
        with _open(url, timeout) as r, open(part, "wb") as f:
            while True:
                block = r.read(256 * 1024)
                if not block:
                    break
                if got == 0 and not block.startswith(b"MZ"):
                    raise UpdateError("What came back wasn't a Windows program (the work network may have "
                                      "blocked it). Nothing changed.")
                f.write(block)
                h.update(block)
                got += len(block)
                if progress:
                    progress(min(got / float(want_size or 1), 1.0))
        if got != want_size or h.hexdigest().lower() != str(info["sha256"]).lower():
            raise UpdateError("The download didn't match the one on the download page (it may have changed "
                              "while downloading). Try again in a minute. Nothing changed.")
        os.replace(part, dest)
        return dest
    except BaseException:
        for p in (part,):
            try:
                os.remove(p)
            except OSError:
                pass
        raise


def _no_window():
    return getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "DETACHED_PROCESS", 0)


def start_swap(new, exe, args=(), popen=subprocess.Popen):
    """Start the downloaded copy, which replaces EXE once this one has closed and then starts it again."""
    popen([new, "--finish-update", exe] + list(args), close_fds=True, creationflags=_no_window()
          if sys.platform == "win32" else 0)


def finish_update(target, args=(), me=None, wait=90.0, popen=subprocess.Popen, sleep=time.sleep):
    """Run by the downloaded copy: copy itself over TARGET when it can, then start TARGET.

    Returns True when TARGET was replaced. If it couldn't be (still in use after WAIT seconds, or no
    permission) the old TARGET is started as it was, with --update-failed."""
    me = me or os.path.abspath(sys.executable)
    swap = target + ".swap"
    done = False
    try:
        shutil.copyfile(me, swap)
        end = time.monotonic() + wait
        while True:
            try:
                os.replace(swap, target)   # fails while the old ClearTerm is still closing
                done = True
                break
            except PermissionError:
                if time.monotonic() > end:
                    break
                sleep(0.5)
    except OSError:
        done = False
    finally:
        if not done:
            try:
                os.remove(swap)
            except OSError:
                pass
    popen([target, "--updated" if done else "--update-failed"] + list(args), close_fds=True,
          creationflags=_no_window() if sys.platform == "win32" else 0)
    return done


def cleanup(exe, tries=60, sleep=time.sleep):
    """Delete ClearTerm-update.exe (and any leftovers) beside EXE once nothing is using it."""
    folder = os.path.dirname(os.path.abspath(exe))
    left = [os.path.join(folder, n) for n in (NEW_NAME, NEW_NAME + ".part", os.path.basename(exe) + ".swap")]
    for _ in range(tries):
        left = [p for p in left if os.path.exists(p)]
        for p in list(left):
            try:
                os.remove(p)
                left.remove(p)
            except OSError:
                pass
        if not left:
            return True
        sleep(1.0)
    return False
