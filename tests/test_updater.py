import subprocess
from pathlib import Path

import pytest

from app import updater


def git(cwd, *a):
    subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *a], cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def repos(tmp_path):
    up = tmp_path / "up"
    up.mkdir()
    git(up, "init", "-b", "main")
    (up / "a.txt").write_text("1")
    git(up, "add", "."); git(up, "commit", "-m", "awal")
    clone = tmp_path / "app"
    subprocess.run(["git", "clone", str(up), str(clone)], check=True, capture_output=True)
    return up, clone


def push_change(up, name="b.txt", msg="baru"):
    (up / name).write_text("x")
    git(up, "add", "."); git(up, "commit", "-m", msg)


def test_status_up_to_date_then_behind(repos):
    up, clone = repos
    assert updater.status(clone)["behind"] == 0
    push_change(up, msg="fitur baru")
    st = updater.status(clone)
    assert st["behind"] == 1 and "fitur baru" in st["changes"][0] and not st["dirty"]


def test_apply_updates_and_restarts(repos):
    up, clone = repos
    push_change(up)
    called = []
    r = updater.apply(clone, restart=lambda: called.append(1))
    assert r["updated"] and r["behind"] == 0 and (clone / "b.txt").exists()
    import time; time.sleep(1.5)
    assert called == [1]
    r2 = updater.apply(clone, restart=lambda: called.append(2))
    assert r2["updated"] is False


def test_apply_refuses_when_busy_or_dirty(repos):
    up, clone = repos
    push_change(up)
    with pytest.raises(updater.UpdateError, match="job"):
        updater.apply(clone, busy=lambda: True)
    (clone / "a.txt").write_text("diubah")
    with pytest.raises(updater.UpdateError, match="lokal"):
        updater.apply(clone)
    assert not (clone / "b.txt").exists()


def test_not_a_repo(tmp_path):
    with pytest.raises(updater.UpdateError, match="bukan repo"):
        updater.status(tmp_path)


def test_endpoints_need_login_and_report(repos, tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app.server import create_app
    up, clone = repos
    push_change(up)
    monkeypatch.setenv("APP_PASSWORD", "pw"); monkeypatch.setenv("JOBS_DIR", str(tmp_path / "jobs"))
    c = TestClient(create_app(run_job=lambda *a: None, restart=lambda: None, repo_root=clone))
    assert c.get("/api/update").status_code == 401 and c.post("/api/update").status_code == 401
    c.post("/api/login", data={"password": "pw"})
    j = c.get("/api/update").json()
    assert j["behind"] == 1 and j["boot"]
    r = c.post("/api/update").json()
    assert r["updated"] and r["boot"] == j["boot"]
