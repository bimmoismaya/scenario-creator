import hmac
import json
import os
import secrets
import shutil
import threading
import time
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, Response, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from itsdangerous import BadSignature, URLSafeTimedSerializer
from pydantic import ValidationError

from app import figma_quota, updater
from app.figma_files import save_figma_files
from app.finalize import preview_data
from app.jobs import MODE_LABEL, MODES, JobForm, JobStore, Queue
from app.sources import fsd_to_text, git_browse, git_dir, git_roots, safe_name

MAX_UPLOAD = 20 * 1024 * 1024
MAX_FIGMA_UPLOAD = 50 * 1024 * 1024  # arsip desain lebih besar dari FSD
MAX_ITEMS = 10  # per sumber
STATIC = Path(__file__).parent / "static"
SESSION_AGE = 7 * 86400


def create_app(run_job=None, restart=updater.restart_process, repo_root: Path = updater.ROOT) -> FastAPI:
    password = os.environ.get("APP_PASSWORD", "")
    if not password:
        raise RuntimeError("APP_PASSWORD wajib diisi")
    signer = URLSafeTimedSerializer(os.environ.get("APP_SECRET") or secrets.token_hex(32))
    if run_job is None:
        from app.runner import run_job
    store = JobStore(Path(os.environ.get("JOBS_DIR", "jobs")))
    queue = Queue(store)
    fails: dict[str, list[float]] = {}  # shortcut: in-memory per process, fine for one worker
    app = FastAPI()
    boot_id = secrets.token_hex(4)  # berubah tiap proses start; UI memakainya untuk tahu server sudah restart

    store.purge()

    def _purge_loop():
        while True:
            time.sleep(3600)
            store.purge()

    threading.Thread(target=_purge_loop, daemon=True).start()

    def auth(request: Request):
        try:
            signer.loads(request.cookies.get("session", ""), max_age=SESSION_AGE)
        except BadSignature:
            raise HTTPException(401)

    def read_text(p: Path) -> str:
        return p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""

    def job_mode(d: Path) -> str:
        try:
            return JobForm.model_validate_json((d / "form.json").read_text(encoding="utf-8")).mode
        except (OSError, ValueError):
            return "generate"

    def job_dir(job_id: str) -> Path:
        try:
            d = store.dir(job_id)
        except ValueError:
            raise HTTPException(404)
        if not (d / "status.json").exists():
            raise HTTPException(404)
        return d

    @app.post("/api/login")
    def login(request: Request, response: Response, password_in: str = Form(alias="password")):
        ip = request.client.host if request.client else "?"
        now = time.time()
        recent = [t for t in fails.get(ip, []) if now - t < 300]
        if len(recent) >= 3:
            raise HTTPException(429)
        if not hmac.compare_digest(password_in.encode(), password.encode()):
            recent.append(now)
            fails[ip] = recent
            raise HTTPException(429 if len(recent) >= 3 else 401)
        fails.pop(ip, None)
        response.set_cookie("session", signer.dumps("ok"), httponly=True, samesite="lax", max_age=SESSION_AGE)
        return {"ok": True}

    def start_check(src_id: str, fast: bool) -> dict:
        """Cek Scenario atas job Generate yang sudah ada: salin spec dan FSD teks ke job baru."""
        src = job_dir(src_id)
        if not (src / "spec.json").exists() or not list(src.glob("fsd_*.md")):
            raise HTTPException(422, "Job asal tidak punya hasil Generate (spec.json) yang bisa dicek")
        old = JobForm.model_validate_json((src / "form.json").read_text(encoding="utf-8"))
        if old.mode != "generate":
            raise HTTPException(422, "Cek Scenario hanya untuk hasil Generate Scenario")
        form = JobForm(mode="check", source_job=src_id, dev=old.dev, test=old.test, title=old.title,
                       environment=old.environment, fast=fast)
        job_id = store.create(form)
        d = store.dir(job_id)
        for f in [src / "spec.json", *src.glob("fsd_*.md")]:
            shutil.copyfile(f, d / f.name)
        queue.submit(job_id, lambda: run_job(store, job_id, form))
        return {"job_id": job_id}

    @app.post("/api/generate")
    async def generate(request: Request, mode: str = Form("generate"), source_job: str = Form(""), dev: str = Form(""), test: str = Form(""), title: str = Form(""),
                       environment: str = Form("Staging"), scope_note: str = Form(""),
                       swagger_url: list[str] = Form([]), figma_url: list[str] = Form([]),
                       git_path: list[str] = Form([]), roles: str = Form(""), fast: str = Form(""),
                       fsd: list[UploadFile] = File([]), figma_file: list[UploadFile] = File([])):
        auth(request)
        clean_list = lambda xs: [x.strip() for x in xs if x.strip()]
        swagger_url, figma_url = map(clean_list, (swagger_url, figma_url))
        git_path = clean_list(git_path)
        if mode not in MODES:
            raise HTTPException(422, "Mode tidak dikenal")
        if mode == "check":
            return await run_in_threadpool(start_check, source_job.strip(), fast == "1")
        if not fsd or max(len(fsd), len(swagger_url), len(figma_url), len(git_path), len(figma_file)) > MAX_ITEMS:
            raise HTTPException(422, f"Maksimal {MAX_ITEMS} isian per sumber, minimal satu FSD")
        if figma_url and figma_quota.status(store.root)["exhausted"]:
            raise HTTPException(422, "Kuota Figma MCP bulan ini sudah habis. Gunakan Upload file Figma, atau coba lagi bulan depan.")
        try:
            if mode == "generate" and not (title.strip() and dev and test):
                raise ValueError("title")
            form = JobForm(mode=mode, dev=dev or 0, test=test or 0, title=title.strip(), environment=environment or "Staging",
                           scope_note=scope_note, swagger_urls=swagger_url, figma_urls=figma_url,
                           roles=roles, fast=fast == "1")
        except ValidationError:
            raise HTTPException(422, "Isian tidak lengkap")
        except ValueError as e:
            raise HTTPException(422, str(e) if str(e) != "title" else "Isian tidak lengkap")
        uploads = []
        for f in fsd:
            name = safe_name(f.filename or "")
            if Path(name).suffix.lower() not in (".docx", ".pdf"):
                raise HTTPException(422, "Format file harus .docx atau .pdf")
            data = await f.read(MAX_UPLOAD + 1)
            if len(data) > MAX_UPLOAD:
                raise HTTPException(413)
            uploads.append((name, data))
        figma_uploads = []
        for f in figma_file:
            data = await f.read(MAX_FIGMA_UPLOAD + 1)
            if len(data) > MAX_FIGMA_UPLOAD:
                raise HTTPException(413)
            figma_uploads.append((safe_name(f.filename or ""), data))
        try:
            repos = {str(d): d.name for d in map(git_dir, git_path)}
        except ValueError as e:
            raise HTTPException(422, str(e))
        # Edit(repo) menolak penulisan; bila folder job ada di dalam repo, hasil Claude ikut terblokir.
        if any(store.root.resolve().is_relative_to(r) for r in repos):
            raise HTTPException(422, "Repo ini berisi folder hasil (JOBS_DIR). Pilih repo lain atau pindahkan JOBS_DIR ke luar repo.")
        form.git_repos = repos
        job_id = store.create(form)
        d = store.dir(job_id)
        def save_all():
            for i, (name, data) in enumerate(uploads, 1):
                (d / f"{i}_{name}").write_bytes(data)
                (d / f"fsd_{i}.md").write_text(fsd_to_text(d / f"{i}_{name}"), encoding="utf-8")
            if figma_uploads:
                form.figma_files = save_figma_files(figma_uploads, d / "figma")
                (d / "form.json").write_text(form.model_dump_json(), encoding="utf-8")

        try:
            await run_in_threadpool(save_all)
        except ValueError as e:
            shutil.rmtree(d, ignore_errors=True)
            raise HTTPException(422, str(e))
        queue.submit(job_id, lambda: run_job(store, job_id, form))
        return {"job_id": job_id}

    @app.get("/api/update")
    async def update_status(request: Request):
        auth(request)
        try:
            return {**await run_in_threadpool(updater.status, repo_root), "busy": queue.busy(), "boot": boot_id}
        except updater.UpdateError as e:
            raise HTTPException(422, str(e))

    @app.post("/api/update")
    async def update_apply(request: Request):
        auth(request)
        try:
            return {**await run_in_threadpool(updater.apply, repo_root, restart, queue.busy), "boot": boot_id}
        except updater.UpdateError as e:
            raise HTTPException(409, str(e))

    @app.get("/api/figma/quota")
    def figma_quota_status(request: Request):
        auth(request)
        return figma_quota.status(store.root)

    @app.get("/api/git/dirs")
    def git_dirs(request: Request, path: str = ""):
        auth(request)
        try:
            base = git_browse(path) if path else None
            roots = git_roots()
            kids = roots if base is None else sorted(c for c in base.iterdir() if c.is_dir())
            # symlink yang menunjuk keluar GIT_ROOTS tidak ditampilkan
            dirs = [{"name": str(k) if base is None else k.name, "path": str(k.resolve()), "repo": (k / ".git").exists()}
                    for k in kids if any(k.resolve().is_relative_to(r) for r in roots)]
        except (ValueError, OSError) as e:
            raise HTTPException(422, str(e))
        parent = "" if base is None or base in roots else str(base.parent)
        return {"path": str(base or ""), "parent": parent, "repo": bool(base and (base / ".git").exists()), "dirs": dirs}

    @app.get("/api/jobs/{job_id}")
    def status(job_id: str, request: Request):
        auth(request)
        d = job_dir(job_id)
        st = store.status(job_id)
        out = {k: st.get(k) for k in ("state", "stage", "queue_pos", "error", "detail")}
        mode = job_mode(d)
        out["mode"], out["mode_label"] = mode, MODE_LABEL[mode]
        if st.get("state") == "done":
            if mode == "generate":
                out["preview"] = preview_data(json.loads((d / "spec.json").read_text(encoding="utf-8")))
                out["cek"] = read_text(d / "auto_check.md")
                out["review"] = read_text(d / "report.md")
                out["hardening"] = read_text(d / "hardening.md")
                try:
                    out["pipeline"] = json.loads((d / "pipeline.json").read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    out["pipeline"] = {}
            else:
                out["report"] = read_text(d / "report.md")
        return out

    @app.get("/api/jobs/{job_id}/download")
    def download(job_id: str, request: Request, kind: str = ""):
        """Generate: xlsx (kind=report: laporan cek otomatis). Mode lain: laporan Markdown."""
        auth(request)
        d = job_dir(job_id)
        mode = job_mode(d)
        if mode == "generate" and kind != "report":
            files = sorted(d.glob("*.xlsx"))
            if not files:
                raise HTTPException(404)
            return FileResponse(files[0], filename=files[0].name)
        src = d / ("auto_check.md" if mode == "generate" else "report.md")
        if not src.exists():
            raise HTTPException(404)
        return FileResponse(src, filename=f"{MODE_LABEL[mode] if mode != 'generate' else 'Cek Scenario'} {job_id}.md",
                            media_type="text/markdown")

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    app.mount("/static", StaticFiles(directory=STATIC))
    return app
