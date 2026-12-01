"""Update aplikasi dari remote Git: cek, tarik (fast-forward saja), pasang dependensi bila berubah, restart."""
import os
import subprocess
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_lock = threading.Lock()


class UpdateError(Exception):
    pass


def _git(root: Path, *args: str, timeout: int = 60) -> str:
    try:
        r = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, stdin=subprocess.DEVNULL,
                           env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GIT_SSH_COMMAND": os.environ.get("GIT_SSH_COMMAND", "ssh -o BatchMode=yes")})
    except FileNotFoundError:
        raise UpdateError("git tidak terpasang di server")
    except subprocess.TimeoutExpired:
        raise UpdateError("git terlalu lama merespons (timeout)")
    if r.returncode != 0:
        raise UpdateError((r.stderr or r.stdout).strip()[:300] or f"git {args[0]} gagal")
    return r.stdout.strip()


def status(root: Path = ROOT, fetch: bool = True) -> dict:
    """Versi terpasang dan jumlah perubahan baru di remote."""
    if not (root / ".git").exists():
        raise UpdateError("Folder aplikasi bukan repo Git; update otomatis tidak tersedia")
    if fetch:
        _git(root, "fetch", "--quiet")
    commit, date, subject = _git(root, "log", "-1", "--format=%h%x1f%cs%x1f%s").split("\x1f")
    out = {"commit": commit, "date": date, "subject": subject, "branch": _git(root, "rev-parse", "--abbrev-ref", "HEAD"),
           "behind": 0, "changes": [], "dirty": bool(_git(root, "status", "--porcelain", "--untracked-files=no"))}
    try:
        _git(root, "rev-parse", "--abbrev-ref", "@{u}")
    except UpdateError:
        out["no_upstream"] = True
        return out
    out["behind"] = int(_git(root, "rev-list", "--count", "HEAD..@{u}") or 0)
    if out["behind"]:
        out["changes"] = _git(root, "log", "--format=%h %s", "-n", "15", "HEAD..@{u}").splitlines()
    return out


def apply(root: Path = ROOT, restart=None, busy=lambda: False) -> dict:
    """Tarik perubahan, pasang dependensi bila requirements.txt berubah, lalu jadwalkan restart."""
    if not _lock.acquire(blocking=False):
        raise UpdateError("Update sedang berjalan")
    try:
        if busy():
            raise UpdateError("Masih ada job berjalan atau antre. Tunggu selesai, lalu update lagi.")
        st = status(root)
        if st.get("no_upstream"):
            raise UpdateError("Branch ini belum punya upstream di remote")
        if st["dirty"]:
            raise UpdateError("Ada perubahan lokal di server yang belum di-commit; update dibatalkan agar tidak menimpanya")
        if not st["behind"]:
            return {**st, "updated": False}
        before = _git(root, "rev-parse", "HEAD")
        _git(root, "merge", "--ff-only", "@{u}")
        changed = _git(root, "diff", "--name-only", before, "HEAD").splitlines()
        if "requirements.txt" in changed:
            try:
                subprocess.run([sys.executable, "-m", "pip", "install", "-r", "requirements.txt", "--quiet"], cwd=root,
                               capture_output=True, text=True, timeout=600, check=True)
            except (subprocess.SubprocessError, OSError) as e:
                _git(root, "reset", "--hard", before)  # kembali ke versi yang berjalan
                raise UpdateError(f"Pemasangan dependensi gagal, update dibatalkan: {str(getattr(e, 'stderr', e))[-200:]}")
        new = status(root, fetch=False)
        if restart:
            threading.Timer(1.0, restart).start()  # beri waktu respons terkirim
        return {**new, "updated": True, "restarting": bool(restart), "from": before[:7]}
    finally:
        _lock.release()


def restart_process() -> None:
    """Ganti proses dengan salinan baru (perintah dan environment sama)."""
    os.execv(sys.executable, [sys.executable, *sys.argv])
