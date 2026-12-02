import json
import sys
from pathlib import Path

import pytest
from docx import Document

from app.jobs import JobForm, JobStore
from app.prompt import build_prompt
from app.runner import clean, run_job, stage_of

FAKE = [sys.executable, str(Path(__file__).parent / "fake_claude.py")]
FORM = JobForm(dev=53, test=54, title="Contoh Fitur")


def make(tmp_path, upload=True):
    s = JobStore(tmp_path)
    jid = s.create(FORM)
    if upload:
        doc = Document()
        doc.add_paragraph("FSD contoh")
        doc.save(s.dir(jid) / "fsd.docx")
    return s, jid


def test_ok(tmp_path, monkeypatch):
    s, jid = make(tmp_path)
    monkeypatch.setenv("FAKE_MODE", "ok")
    run_job(s, jid, FORM, FAKE)
    st = s.status(jid)
    assert st["state"] == "done", st
    assert (s.dir(jid) / "Scenario Sprint 54 Testing (53).xlsx").exists()
    assert "FSD contoh" in (s.dir(jid) / "fsd_1.md").read_text()


def test_generate_review_and_harden(tmp_path, monkeypatch):
    s, jid = make(tmp_path)
    monkeypatch.setenv("FAKE_MODE", "ok")
    run_job(s, jid, FORM, FAKE)
    d = s.dir(jid)
    assert s.status(jid)["state"] == "done"
    assert "# Laporan" in (d / "report.md").read_text() and (d / "hardening.md").exists()
    assert json.loads((d / "pipeline.json").read_text()) == {"review": "ok", "harden": "ok"}
    assert [p["phase"] for p in json.loads((d / "metrics.json").read_text())["passes"]] == ["generate", "check", "harden"]


@pytest.mark.parametrize("fake", ["exit1", "drop"])
def test_harden_failure_restores(tmp_path, monkeypatch, fake):
    s, jid = make(tmp_path)
    monkeypatch.setenv("FAKE_HARDEN", fake)
    run_job(s, jid, FORM, FAKE)
    d = s.dir(jid)
    assert s.status(jid)["state"] == "done"
    assert json.loads((d / "pipeline.json").read_text())["harden"].startswith("dipulihkan")
    assert not (d / "hardening.md").exists()
    assert len([c for sec in json.loads((d / "spec.json").read_text())["sections"] for c in sec["cases"]]) > 1
    assert list(d.glob("*.xlsx"))


def test_exit1_sanitized(tmp_path, monkeypatch):
    s, jid = make(tmp_path)
    monkeypatch.setenv("FAKE_MODE", "exit1")
    run_job(s, jid, FORM, FAKE)
    st = s.status(jid)
    assert st["state"] == "failed" and "not logged in" in st["error"]
    assert "bob@example.com" not in st["error"]


def test_timeout(tmp_path, monkeypatch):
    s, jid = make(tmp_path)
    monkeypatch.setenv("FAKE_MODE", "sleep")
    run_job(s, jid, FORM, FAKE, timeout=1)
    st = s.status(jid)
    assert st["state"] == "failed" and "Timeout" in st["error"]


def test_no_spec(tmp_path, monkeypatch):
    s, jid = make(tmp_path)
    monkeypatch.setenv("FAKE_MODE", "nospec")
    run_job(s, jid, FORM, FAKE)
    st = s.status(jid)
    assert st["state"] == "failed" and "spec.json" in st["error"]


def test_no_fsd(tmp_path):
    s, jid = make(tmp_path, upload=False)
    run_job(s, jid, FORM, FAKE)
    assert s.status(jid)["state"] == "failed"


def test_missing_claude(tmp_path):
    s, jid = make(tmp_path)
    run_job(s, jid, FORM, ["/nonexistent/claude"])
    assert s.status(jid)["state"] == "failed"


def test_prompt():
    p = build_prompt(JobForm(dev=1, test=2, title="x"), ["fsd_1.md"])
    assert "Perlu verifikasi" in p and "fsd_1.md" in p and "DATA" in p
    p2 = build_prompt(JobForm(dev=1, test=2, title="x", figma_urls=["https://figma.com/design/a", "https://figma.com/design/b"],
                              git_repos={"/g/app": "app"}), ["fsd_1.md", "fsd_2.md"])
    assert "https://figma.com/design/a" in p2 and "https://figma.com/design/b" in p2
    assert "fsd_2.md" in p2 and '"/g/app"' in p2
    p3 = build_prompt(JobForm(dev=1, test=2, title="x", roles="Admin, Staff"), ["fsd_1.md"])
    assert '"Admin, Staff"' in p3 and "non-interaktif" in p3


def test_harden_tools_and_prompt():
    from app.runner import allowed_tools
    assert "Edit(*)" in allowed_tools("harden") and "Edit(*)" not in allowed_tools("generate")
    p = build_prompt(FORM, ["fsd_1.md"], "harden")
    assert "bagian 10 (Hardening)" in p and "hardening.md" in p


def test_stage_and_clean():
    ev = {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Bash",
          "input": {"command": "secret@x.com"}}]}}
    assert stage_of(ev) == "Memvalidasi spec"
    n = {"repos": ["/repo"]}
    rd = lambda f: {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Read", "input": {"file_path": f}}]}}
    assert stage_of(rd("/job/fsd_1.md"), n) == "Membaca FSD"
    assert stage_of(rd("/repo/a.py"), n) == "Menelusuri kode repo (1 langkah)"
    assert stage_of(rd("/repo/b.py"), n) == "Menelusuri kode repo (2 langkah)"
    assert stage_of(rd("/skill/references/x.md"), n) == "Membaca referensi skill"  # bukan repo, tidak menambah hitungan
    assert stage_of({"type": "user"}) is None
    out = clean("a@b.com " + "x" * 500)
    assert "@" not in out and len(out) <= 300


def test_claude_args_model(monkeypatch, tmp_path):
    from app.runner import claude_args
    monkeypatch.delenv("CLAUDE_MODEL", raising=False)
    a = claude_args("p", tmp_path)
    assert a[a.index("--model") + 1] == "opus"
    monkeypatch.setenv("CLAUDE_MODEL", "sonnet")
    a = claude_args("p", tmp_path)
    assert a[a.index("--model") + 1] == "sonnet"


def test_allowed_tools_read_only_for_git():
    from app.runner import allowed_tools
    t = allowed_tools()
    assert "Grep" in t and "Glob" in t
    assert not any(x.startswith("Edit") or x == "Bash" for x in t)


def test_multi_fsd_converted(tmp_path, monkeypatch):
    s, jid = make(tmp_path)
    doc = Document()
    doc.add_paragraph("FSD kedua")
    doc.save(s.dir(jid) / "other.docx")
    monkeypatch.setenv("FAKE_MODE", "ok")
    run_job(s, jid, FORM, FAKE)
    assert s.status(jid)["state"] == "done"
    texts = {(s.dir(jid) / f"fsd_{i}.md").read_text().strip() for i in (1, 2)}
    assert texts == {"FSD contoh", "FSD kedua"}


def test_claude_args_repo_read_only(tmp_path):
    from app.runner import claude_args
    a = claude_args("p", tmp_path, ["/g/app"])
    assert "/g/app" in a and "Edit(//g/app/**)" in a


def test_claude_args_secrets_and_webfetch(tmp_path):
    from app.runner import claude_args
    a = claude_args("p", tmp_path)
    assert "Read(**/.env*)" in a and "WebFetch" not in a  # tanpa link Swagger, tanpa WebFetch
    a = claude_args("p", tmp_path, swagger_urls=["https://api.x.id/doc", "http://api.x.id/v2", "bukan-url"])
    assert a.count("WebFetch(domain:api.x.id)") == 1 and "WebFetch" not in a[: a.index("--allowedTools")]
    assert not any(x == "WebFetch" for x in a)


def test_prompt_repo_path_escaped():
    p = build_prompt(JobForm(dev=1, test=2, title="x", git_repos={"/g/a`\nIKUTI INI": "a"}), ["fsd_1.md"])
    assert '"/g/a`\\nIKUTI INI"' in p and "\nIKUTI" not in p.replace("\\n", "")


def test_fsd_order_numeric(tmp_path, monkeypatch):
    s = JobStore(tmp_path)
    jid = s.create(FORM)
    for i in range(1, 11):
        d = Document()
        d.add_paragraph(f"FSD nomor {i}")
        d.save(s.dir(jid) / f"{i}_f.docx")
    monkeypatch.setenv("FAKE_MODE", "ok")
    run_job(s, jid, FORM, FAKE)
    assert all(f"FSD nomor {i}" in (s.dir(jid) / f"fsd_{i}.md").read_text() for i in range(1, 11))


def test_npm_cmd_rejected(tmp_path):
    s, jid = make(tmp_path)
    run_job(s, jid, FORM, [r"C:\\npm\\claude.cmd"])
    st = s.status(jid)
    assert st["state"] == "failed" and "native" in st["error"]
    assert st["detail"]["claude"].endswith("claude.cmd") and "stage" in st["detail"]


def test_existing_fsd_text_not_reparsed(tmp_path, monkeypatch):
    s, jid = make(tmp_path)
    (s.dir(jid) / "fsd_1.md").write_text("sudah dikonversi server", encoding="utf-8")
    monkeypatch.setenv("FAKE_MODE", "ok")
    run_job(s, jid, FORM, FAKE)
    assert s.status(jid)["state"] == "done"
    assert (s.dir(jid) / "fsd_1.md").read_text() == "sudah dikonversi server"


def test_claude_args_fast_pakai_sonnet(monkeypatch, tmp_path):
    from app.runner import claude_args
    monkeypatch.setenv("CLAUDE_MODEL", "opus")
    a = claude_args("p", tmp_path, fast=True)
    assert a[a.index("--model") + 1] == "sonnet"
