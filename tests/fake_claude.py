"""Pengganti `claude`: perilaku dari env FAKE_MODE (ok|exit1|sleep|nospec)."""
import json
import os
import shutil
import sys
import time
from pathlib import Path

mode = os.environ.get("FAKE_MODE", "ok")
ex = Path(__file__).resolve().parent.parent / "assets/examples/example_spec.json"


def ev(o):
    print(json.dumps(o), flush=True)


ev({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Skill", "input": {}}]}})
if mode == "exit1":
    print("not logged in: bob@example.com", file=sys.stderr)
    sys.exit(1)
if mode == "sleep":
    time.sleep(30)
argv = " ".join(sys.argv)
if "bagian 10 (Hardening)" in argv:  # tahap hardening: FAKE_HARDEN = ok | drop (hapus semua case) | exit1
    h = os.environ.get("FAKE_HARDEN", "ok")
    if h == "exit1":
        sys.exit(1)
    if h == "drop":
        sp = json.loads(Path("spec.json").read_text(encoding="utf-8"))
        sp["sections"] = sp["sections"][:1]
        sp["sections"][0]["cases"] = sp["sections"][0]["cases"][:1]
        Path("spec.json").write_text(json.dumps(sp), encoding="utf-8")
    Path("hardening.md").write_text("# Perubahan\n\n- ok\n", encoding="utf-8")
elif "`report.md`" in argv:  # prompt Baca/Review/Cek meminta report.md
    if mode != "nospec":
        ev({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Write", "input": {"file_path": "report.md"}}]}})
        Path("report.md").write_text("# Laporan\n\n- temuan 1\n", encoding="utf-8")
elif mode != "nospec":
    ev({"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Write", "input": {}}]}})
    shutil.copyfile(ex, "spec.json")
ev({"type": "result", "is_error": False, "result": "ok"})
