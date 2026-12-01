"""Empat mode: Baca FSD, Review FSD, Cek Scenario, Generate Scenario."""
import sys
import time
from functools import partial
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.jobs import JobForm, JobStore
from app.prompt import build_prompt
from app.runner import allowed_tools, claude_args, run_job, stage_of
from app.server import create_app
from tests.test_server import docx_bytes, login

FAKE = [sys.executable, str(Path(__file__).parent / "fake_claude.py")]


def test_mode_default_and_invalid():
    assert JobForm(dev=1, test=1, title="x").mode == "generate"
    assert JobForm(mode="read").title == ""
    with pytest.raises(ValidationError):
        JobForm(mode="hapus")


def test_prompt_per_mode():
    f = ["fsd_1.md"]
    for mode, mf in (("read", "read-fsd"), ("review", "review-fsd"), ("generate", "generate")):
        p = build_prompt(JobForm(mode=mode, dev=1, test=2, title="x"), f)
        assert f"modes/{mf}.md" in p and "fsd_1.md" in p
    assert "`report.md`" in build_prompt(JobForm(mode="read"), f)
    assert "`report.md`" not in build_prompt(JobForm(mode="generate", dev=1, test=2, title="x"), f)
    p = build_prompt(JobForm(mode="check"), f)
    assert "check-scenario" in p and "auto_check.md" in p and "check_scenario.py" in p
    assert "bugs" not in build_prompt(JobForm(mode="generate", dev=1, test=2, title="x"), f)


def test_prompt_follows_available_inputs():
    f = ["fsd_1.md"]
    only = build_prompt(JobForm(mode="review"), f)
    assert "hanya FSD/PRD" in only and "semaksimal mungkin" in only and "lintas sumber" not in only
    full = build_prompt(JobForm(mode="review", swagger_urls=["https://a.x/doc"], figma_urls=["https://figma.com/design/a"]), f)
    assert "pemeriksaan lintas sumber" in full and "FSD vs Figma" in full
    part = build_prompt(JobForm(mode="review", swagger_urls=["https://a.x/doc"]), f)
    assert "Figma kosong" in part
    byfile = build_prompt(JobForm(mode="review", swagger_urls=["https://a.x/doc"], figma_files=["figma/a.png"]), f)
    assert "pemeriksaan lintas sumber" in byfile


def test_tools_per_mode():
    assert not any(t.startswith("Bash") for t in allowed_tools("read") + allowed_tools("review"))
    assert any("build_scenario.py" in t for t in allowed_tools("generate"))
    assert any("check_scenario.py" in t for t in allowed_tools("check"))
    assert not any("build_scenario.py" in t for t in allowed_tools("check"))
    a = claude_args("p", Path("."), mode="read")
    assert not any(x.startswith("Bash") for x in a)


def test_stage_report():
    ev = {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Write", "input": {"file_path": "/j/report.md"}}]}}
    assert stage_of(ev) == "Menulis laporan"


@pytest.mark.parametrize("mode", ["read", "review"])
def test_run_report_modes(tmp_path, mode):
    s = JobStore(tmp_path)
    form = JobForm(mode=mode)
    jid = s.create(form)
    (s.dir(jid) / "fsd.docx").write_bytes(docx_bytes())
    run_job(s, jid, form, FAKE)
    assert s.status(jid)["state"] == "done", s.status(jid)
    assert "# Laporan" in (s.dir(jid) / "report.md").read_text()
    assert not list(s.dir(jid).glob("*.xlsx"))


def test_report_mode_without_report_fails(tmp_path, monkeypatch):
    monkeypatch.setenv("FAKE_MODE", "nospec")
    s = JobStore(tmp_path)
    form = JobForm(mode="read")
    jid = s.create(form)
    (s.dir(jid) / "fsd.docx").write_bytes(docx_bytes())
    run_job(s, jid, form, FAKE)
    st = s.status(jid)
    assert st["state"] == "failed" and "report.md" in st["error"]


@pytest.fixture
def real(tmp_path, monkeypatch):
    monkeypatch.setenv("APP_PASSWORD", "pw")
    monkeypatch.setenv("JOBS_DIR", str(tmp_path / "jobs"))
    c = TestClient(create_app(run_job=partial(run_job, claude_cmd=FAKE)))
    login(c)
    return c


def wait_job(c, jid):
    for _ in range(300):
        j = c.get(f"/api/jobs/{jid}").json()
        if j["state"] in ("done", "failed"):
            return j
        time.sleep(0.1)
    raise AssertionError(j)


def post(c, mode, **data):
    return c.post("/api/generate", data={"mode": mode, **data}, files={"fsd": ("a.docx", docx_bytes())})


def test_server_report_mode_only_needs_fsd(real):
    r = post(real, "review")  # tanpa sprint dan judul
    assert r.status_code == 200
    j = wait_job(real, r.json()["job_id"])
    assert j["state"] == "done" and j["mode"] == "review" and "# Laporan" in j["report"] and "preview" not in j
    d = real.get(f"/api/jobs/{r.json()['job_id']}/download")
    assert d.status_code == 200 and d.text.startswith("# Laporan")
    assert "Review%20FSD" in d.headers["content-disposition"]


def test_server_generate_still_needs_sprint_and_title(real):
    assert post(real, "generate").status_code == 422
    assert post(real, "bebas").status_code == 422


def test_generate_includes_auto_check_and_check_job_reuses_it(real):
    r = post(real, "generate", dev="1", test="2", title="T")
    jid = r.json()["job_id"]
    j = wait_job(real, jid)
    assert j["state"] == "done" and "Cek Scenario" in j["cek"]
    assert real.get(f"/api/jobs/{jid}/download").content[:2] == b"PK"
    rep = real.get(f"/api/jobs/{jid}/download?kind=report")
    assert rep.status_code == 200 and "Cek Scenario" in rep.text

    c = real.post("/api/generate", data={"mode": "check", "source_job": jid})
    assert c.status_code == 200
    j2 = wait_job(real, c.json()["job_id"])
    assert j2["state"] == "done" and j2["mode"] == "check" and "# Laporan" in j2["report"]


def test_check_rejects_bad_sources(real):
    assert real.post("/api/generate", data={"mode": "check", "source_job": "abcdef012345"}).status_code == 404
    assert real.post("/api/generate", data={"mode": "check", "source_job": "../x"}).status_code == 404
    rid = post(real, "read").json()["job_id"]
    wait_job(real, rid)
    assert real.post("/api/generate", data={"mode": "check", "source_job": rid}).status_code == 422


def test_check_job_old_form_without_mode_is_generate(real, tmp_path):
    rid = post(real, "generate", dev="1", test="2", title="T").json()["job_id"]
    wait_job(real, rid)
    f = tmp_path / "jobs" / rid / "form.json"
    import json
    data = json.loads(f.read_text())
    data.pop("mode")
    f.write_text(json.dumps(data))
    assert real.get(f"/api/jobs/{rid}").json()["mode"] == "generate"
