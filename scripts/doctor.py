"""Cek pemasangan Scenario Creator. Exit 0 = siap Generate; selain itu cetak apa yang harus diperbaiki.

  python scripts/doctor.py          cek cepat (file, login, satu panggilan Claude kecil)
  python scripts/doctor.py --full   ditambah Generate sungguhan dari samples/Sprint 3.pdf (mode cepat, beberapa menit, memakai kuota)
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
bad = []


def check(ok: bool, name: str, fix: str = "") -> bool:
    print(("OK    " if ok else "GAGAL ") + name + ("" if ok else f"\n      -> {fix}"))
    if not ok:
        bad.append(name)
    return ok


def env_values() -> dict:
    out = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines() if (ROOT / ".env").exists() else []:
        k, _, v = line.partition("=")
        if k.strip() and not line.lstrip().startswith("#"):
            out[k.strip()] = v.strip()
    return out


def main(full: bool) -> int:
    check(sys.version_info >= (3, 11), "Python 3.11+", "pasang Python 3.11 atau lebih baru")
    try:
        import fastapi, pydantic, openpyxl  # noqa: F401
        check(True, "Dependensi Python")
    except ImportError as e:
        check(False, "Dependensi Python", f"jalankan: pip install -r requirements.txt ({e.name})")
    env = env_values()
    check(bool(env.get("APP_PASSWORD")) and not env["APP_PASSWORD"].startswith("isi-"), ".env: APP_PASSWORD",
          "jalankan scripts/setup_env.py atau isi .env")
    check(bool(env.get("APP_SECRET")) and not env["APP_SECRET"].startswith("isi-"), ".env: APP_SECRET",
          "jalankan scripts/setup_env.py atau isi .env")
    skill = Path.home() / ".claude" / "skills" / "qa-scenario" / "SKILL.md"
    check(skill.exists(), "Skill qa-scenario terpasang", f"buat link ~/.claude/skills/qa-scenario ke folder proyek ({skill})")
    if os.name == "nt":
        import shutil
        check(bool(shutil.which("git")), "Git for Windows", "pasang: winget install -e --id Git.Git")

    try:
        from app.runner import find_claude
        claude = find_claude()
    except Exception as e:  # dependensi belum terpasang: sudah dilaporkan di atas
        claude = "claude"
        print(f"      ({e})")
    native = not claude.lower().endswith((".cmd", ".bat"))
    check(native, f"Claude Code native ({claude})", "pasang versi native, hapus versi npm, buka terminal baru")
    if native and not bad:
        try:
            r = subprocess.run([claude, "-p", "Balas hanya dengan kata: OK", "--model", "sonnet", "--no-session-persistence"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, stdin=subprocess.DEVNULL)
            check(r.returncode == 0 and "OK" in r.stdout, "Claude Code login dan bisa dipanggil",
                  f"jalankan `claude` sekali dan login. Keluaran: {(r.stdout + r.stderr).strip()[:300]}")
        except (OSError, subprocess.TimeoutExpired) as e:
            check(False, "Claude Code bisa dipanggil", repr(e))

    if full and not bad:
        from app.jobs import JobForm, JobStore
        from app.runner import run_job
        pdf = ROOT / "samples" / "Sprint 3.pdf"
        with tempfile.TemporaryDirectory() as tmp:
            store = JobStore(Path(tmp))
            form = JobForm(dev=1, test=1, title="Doctor", fast=True)
            jid = store.create(form)
            (store.dir(jid) / "1_Sprint3.pdf").write_bytes(pdf.read_bytes())
            print("Generate uji (mode cepat), tunggu beberapa menit...")
            run_job(store, jid, form)
            st = store.status(jid)
            check(st["state"] == "done" and bool(list(store.dir(jid).glob("*.xlsx"))), "Generate sampai xlsx",
                  f"{st.get('error')} | detail: {st.get('detail')}")
    print("\nSIAP dipakai." if not bad else f"\nBELUM SIAP: {len(bad)} masalah di atas.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main("--full" in sys.argv))
