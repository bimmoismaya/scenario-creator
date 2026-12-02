import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlparse

from app import figma_quota
from app.finalize import FinalizeError, finalize, finalize_report, write_auto_check
from app.jobs import JobForm, JobStore
from app.prompt import build_prompt
from app.sources import fsd_to_text

TIMEOUT = 3600  # dokumen besar dengan Opus bisa belasan menit; beri margin
_FIGMA_PREFIX = "mcp__claude_ai_Figma__"
_QUOTA_RE = re.compile(r"limit|quota|exceed|too many requests|\b429\b|upgrade", re.I)
_FIGMA = ["create_session", "get_metadata", "get_design_context", "get_screenshot",
          "get_variable_defs", "search_design_system"]  # use_figma/whoami sengaja tidak diizinkan
# "Write(*)" hanya berlaku di working directory (= folder job); repo tidak ditambahkan lewat --add-dir
# sehingga Claude tidak bisa menulis ke skill/skrip. Uji nyata: aturan "Write(spec.json)" ditolak semua.
# Bash: wildcard di tengah agar tanda kutip pada path skrip tidak memutus pencocokan.
# Bash hanya untuk skrip pemeriksa tiap mode; Baca dan Review FSD tanpa Bash.
# "harden" = tahap pemantapan setelah review otomatis; satu-satunya yang boleh mengedit spec.json (Edit terarah, bukan tulis ulang).
_BASH = {"generate": ["Bash(*build_scenario.py* spec.json --check)"], "check": ["Bash(*check_scenario.py* spec.json)"],
         "harden": ["Bash(*build_scenario.py* spec.json --check)"]}


def allowed_tools(mode: str = "generate") -> list[str]:
    return ["Skill", "Read", "Write(*)", *(["Edit(*)"] if mode == "harden" else []), "WebFetch", "Glob", "Grep", *_BASH.get(mode, []),
            *[f"mcp__claude_ai_Figma__{t}" for t in _FIGMA]]


# Rahasia umum di repo yang tidak boleh dibaca Claude (isinya bisa bocor ke spec/Excel).
_SECRETS = ["Read(**/.env*)", "Read(**/*.pem)", "Read(**/*.key)", "Read(**/id_rsa*)"]


def claude_args(prompt: str, job_dir: Path, repos: tuple | list = (), swagger_urls: tuple | list = (), fast: bool = False, mode: str = "generate") -> list[str]:
    # WebFetch hanya ke host Swagger yang diisi user; tanpa link, tanpa WebFetch.
    hosts = sorted({h for u in swagger_urls if (h := urlparse(u).hostname)})
    tools = [t for t in allowed_tools(mode) if t != "WebFetch"] + [f"WebFetch(domain:{h})" for h in hosts]
    # Repo dibaca langsung dari disk; Edit(...) menolak semua penulisan ke repo (deny menang atas "Write(*)").
    deny = [*_SECRETS, *[f"Edit(/{Path(r).as_posix()}/**)" for r in repos]]
    return ["-p", prompt, "--output-format", "stream-json", "--verbose",
            "--allowedTools", *tools, "--add-dir", str(Path(job_dir).resolve()),
            *[x for r in repos for x in ("--add-dir", r)],
            "--disallowedTools", *deny,
            "--model", "sonnet" if fast else os.environ.get("CLAUDE_MODEL", "opus"),
            "--permission-mode", "dontAsk", "--no-session-persistence"]


def clean(text: str, limit: int = 300) -> str:
    """Pesan aman untuk UI: tanpa email/kontrol, dipotong."""
    text = re.sub(r"[\w.+-]+@[\w-]+(\.[\w-]+)+", "[email]", str(text))
    text = re.sub(r"\s+", " ", text).strip()
    return text[:limit]


def figma_quota_hit(ev: dict, ids: set) -> bool:
    """True bila Figma menolak sebuah panggilan karena kuota. `ids` = id panggilan Figma yang sudah terlihat."""
    msg = ev.get("message")
    blocks = msg.get("content") if isinstance(msg, dict) else None
    hit = False
    for b in blocks if isinstance(blocks, list) else []:
        if not isinstance(b, dict):
            continue
        if b.get("type") == "tool_use" and str(b.get("name", "")).startswith(_FIGMA_PREFIX):
            ids.add(b.get("id"))
        elif b.get("type") == "tool_result" and b.get("tool_use_id") in ids and b.get("is_error") \
                and _QUOTA_RE.search(str(b.get("content", ""))):
            hit = True
    return hit


def stage_of(ev: dict, n: dict | None = None) -> str | None:
    """Tahap hanya dari nama tool dan awalan path; isi event tidak pernah dipakai. `n` = penghitung langkah + daftar path repo."""
    if ev.get("type") != "assistant":
        return None
    n = n if n is not None else {}
    stage = None
    for b in ev.get("message", {}).get("content", []):
        if not isinstance(b, dict):
            continue
        if b.get("type") == "text":
            stage = stage or "Menganalisa"
        elif b.get("type") == "tool_use":
            name, inp = str(b.get("name", "")), b.get("input")
            path = Path(str((inp or {}).get("file_path", "")) if isinstance(inp, dict) else "").name
            if name == "Write" and path == "report.md":
                stage = "Menulis laporan"
            elif name == "Write" and path == "hardening.md":
                stage = "Menulis ringkasan perubahan"
            elif name == "Edit":
                stage = "Memperbaiki case"
            elif name == "Write":
                n["w"] = n.get("w", 0) + 1
                stage = f"Menulis case (berkas ke-{n['w']})"
            elif name == "Bash":
                stage = "Memvalidasi spec"
            elif name == "Read" and path.startswith("fsd_"):
                stage = "Membaca FSD"
            elif name in ("Read", "Glob", "Grep"):
                where = str(inp.get("file_path") or inp.get("path") or "") if isinstance(inp, dict) else ""
                if any(where.startswith(r) for r in n.get("repos", ())):
                    n["r"] = n.get("r", 0) + 1
                    stage = f"Menelusuri kode repo ({n['r']} langkah)"
                else:
                    stage = "Membaca referensi skill"
            elif name == "WebFetch":
                stage = "Membaca Swagger"
            elif name.startswith("mcp__"):
                stage = "Membaca desain Figma"
            else:
                stage = "Memuat skill QA"
    return stage


def find_claude() -> str:
    # Installer native menaruh claude di ~/.local/bin; PATH server yang dibuka sebelum install belum memuatnya.
    local = Path.home() / ".local" / "bin" / ("claude.exe" if os.name == "nt" else "claude")
    return shutil.which("claude") or (str(local) if local.exists() else "claude")


def _case_count(spec_path: Path) -> int:
    try:
        spec = json.loads(Path(spec_path).read_text(encoding="utf-8"))
        return sum(len(sec.get("cases", [])) for sec in spec.get("sections", []))
    except (OSError, ValueError, AttributeError, TypeError):
        return 0


def _claude_pass(store: JobStore, job_id: str, d: Path, claude_cmd: list[str], form: JobForm, prompt: str, tools_mode: str,
                 timeout: int, prefix: str, clock: dict) -> tuple[str, dict] | None:
    """Satu proses Claude di folder job. None bila sukses; bila gagal (pesan, info teknis)."""
    t_pass = time.monotonic()
    with tempfile.TemporaryFile("w+") as err:
        try:
            proc = subprocess.Popen(claude_cmd + claude_args(prompt, d, list(form.git_repos), form.swagger_urls, form.fast, tools_mode), cwd=d,
                                    stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=err, text=True, encoding="utf-8", errors="replace")
        except OSError as e:
            return f"Claude Code tidak dapat dijalankan: {e.strerror or type(e).__name__}", {"os_error": repr(e)}
        timed_out = threading.Event()

        def kill():
            timed_out.set()
            proc.kill()

        timer = threading.Timer(timeout, kill)
        timer.start()
        result, steps, figma_ids = None, {"repos": list(form.git_repos)}, set()
        marks = clock["marks"]  # [detik sejak mulai, tahap] tiap tahap berganti, untuk metrics.json
        try:
            for line in proc.stdout:
                try:
                    ev = json.loads(line)
                except ValueError:
                    continue
                if not isinstance(ev, dict):
                    continue
                if figma_quota_hit(ev, figma_ids):
                    figma_quota.mark_exhausted(store.root)
                if ev.get("type") == "result":
                    result = ev
                elif (s := stage_of(ev, steps)):
                    store.set_status(job_id, stage=prefix + s)
                    if not marks or marks[-1][1] != prefix + s:
                        marks.append([round(time.monotonic() - clock["t0"]), prefix + s])
            rc = proc.wait()
        finally:
            timer.cancel()
            proc.stdout.close()
        err.seek(0)
        stderr = err.read()
    clock["passes"].append({"phase": tools_mode, "seconds": round(time.monotonic() - t_pass),
                            "cost_usd": (result or {}).get("total_cost_usd"), "usage": (result or {}).get("usage")})
    if timed_out.is_set():
        return f"Timeout: Claude Code melebihi {timeout} detik", {"timeout": timeout, "stderr": stderr}
    if rc != 0:
        return f"Claude Code keluar dengan kode {rc}: {stderr}", {"returncode": rc, "stderr": stderr}
    if result and result.get("is_error"):
        return f"Claude Code melaporkan error: {result.get('result', '')}", {"result": result.get("result"), "stderr": stderr}
    return None


def _write_metrics(d: Path, clock: dict) -> None:
    costs = [p["cost_usd"] for p in clock["passes"] if isinstance(p.get("cost_usd"), (int, float))]
    (d / "metrics.json").write_text(json.dumps({
        "seconds": round(time.monotonic() - clock["t0"]), "stages": clock["marks"],
        "cost_usd": sum(costs) if costs else None, "passes": clock["passes"]}), encoding="utf-8")


def _review_and_harden(store: JobStore, job_id: str, d: Path, claude_cmd: list[str], form: JobForm,
                       fsd_names: list[str], timeout: int, clock: dict) -> dict:
    """Setelah Generate: review otomatis, lalu pemantapan (hardening) atas temuannya. Tidak pernah menggagalkan job:
    bila review atau hardening gagal, Excel hasil Generate tetap dipakai (hardening yang gagal dipulihkan dari cadangan)."""
    pipe = {"review": "ok", "harden": "ok"}
    store.set_status(job_id, stage="Review: memeriksa skenario")
    (d / "report.md").unlink(missing_ok=True)
    (d / "hardening.md").unlink(missing_ok=True)
    err = _claude_pass(store, job_id, d, claude_cmd, form, build_prompt(form, fsd_names, "check"), "check", timeout, "Review: ", clock)
    report = d / "report.md"
    if err is None and (not report.exists() or not report.read_text(encoding="utf-8", errors="replace").strip()):
        err = ("report.md tidak ditemukan atau kosong", {})
    if err:
        return {"review": "gagal: " + clean(err[0], 200), "harden": "dilewati: tanpa review"}

    spec_path, backup = d / "spec.json", d / "spec_pre_harden.json"
    shutil.copyfile(spec_path, backup)
    before = _case_count(spec_path)
    store.set_status(job_id, stage="Hardening: memperbaiki skenario")
    reason = None
    err = _claude_pass(store, job_id, d, claude_cmd, form, build_prompt(form, fsd_names, "harden"), "harden", timeout, "Hardening: ", clock)
    if err:
        reason = err[0]
    elif _case_count(spec_path) < before * 0.9:  # pemantapan tidak boleh mengurangi cakupan secara signifikan
        reason = f"jumlah case turun dari {before} ke {_case_count(spec_path)}"
    else:
        store.set_status(job_id, stage="Hardening: membangun Excel final")
        try:
            finalize(d, form)
        except FinalizeError as e:
            reason = f"spec hasil hardening tidak valid: {e}"
    if reason:
        shutil.copyfile(backup, spec_path)
        try:
            finalize(d, form)
        except FinalizeError:
            pass  # spec cadangan sudah pernah lolos finalize; Excel sebelumnya masih ada
        (d / "hardening.md").unlink(missing_ok=True)
        pipe["harden"] = "dipulihkan ke hasil awal: " + clean(reason, 200)
    return pipe


def run_job(store: JobStore, job_id: str, form: JobForm,
            claude_cmd: list[str] | None = None, timeout: int = TIMEOUT) -> None:
    claude_cmd = claude_cmd or [find_claude()]
    d = store.dir(job_id)

    def fail(msg: str, **info) -> None:
        # detail = payload teknis untuk UI/admin: tahap saat gagal + kode keluar/stderr/hasil Claude bila ada
        detail = {"stage": store.status(job_id).get("stage"), "claude": Path(claude_cmd[0]).name,
                  **{k: clean(v, 1500) if isinstance(v, str) else v for k, v in info.items() if v not in (None, "")}}
        store.set_status(job_id, state="failed", error=clean(msg), detail=detail)

    if claude_cmd[0].lower().endswith((".cmd", ".bat")):  # prompt multi-baris rusak lewat cmd.exe
        return fail("Claude Code versi npm (.cmd) tidak didukung; pasang versi native (claude.exe) lalu restart server")
    store.set_status(job_id, state="running", stage="Membaca sumber", queue_pos=0)
    mode = form.mode
    if mode == "check":  # spec dan FSD teks disalin server dari job asal; tidak ada unggahan
        fsd_md = sorted(d.glob("fsd_*.md"), key=lambda p: int(re.sub(r"\D", "", p.stem) or 0))
        if not fsd_md or not (d / "spec.json").exists():
            return fail("Job asal tidak lengkap: spec.json atau FSD tidak ditemukan")
        try:
            write_auto_check(d)
        except FinalizeError as e:
            return fail(str(e))
    else:
        # Urut numerik menurut awalan "{i}_" dari server ("10_x" sesudah "2_x").
        num = lambda p: (int(m[1]) if (m := re.match(r"(\d+)_", p.name)) else 10**9, p.name)
        uploads = sorted((p for p in d.iterdir() if p.suffix.lower() in (".docx", ".pdf")), key=num)
        if not uploads:
            return fail("File FSD tidak ditemukan di folder job")
        try:
            for i, u in enumerate(uploads, 1):
                if not (d / f"fsd_{i}.md").exists():  # server sudah mengonversi saat upload; jangan parse ulang
                    (d / f"fsd_{i}.md").write_text(fsd_to_text(u), encoding="utf-8")
        except ValueError as e:
            return fail(str(e))
        fsd_md = [d / f"fsd_{i}.md" for i in range(1, len(uploads) + 1)]
        (d / "spec.json").unlink(missing_ok=True)
    (d / "input.json").write_text(form.model_dump_json(), encoding="utf-8")
    (d / "report.md").unlink(missing_ok=True)
    clock = {"t0": time.monotonic(), "marks": [], "passes": []}
    fsd_names = [p.name for p in fsd_md]
    failure = _claude_pass(store, job_id, d, claude_cmd, form, build_prompt(form, fsd_names), mode, timeout, "", clock)
    _write_metrics(d, clock)
    if failure:
        return fail(failure[0], **failure[1])
    store.set_status(job_id, stage="Validasi")
    try:
        finalize(d, form) if mode == "generate" else finalize_report(d)
    except FinalizeError as e:
        return fail(str(e))
    if mode == "generate":
        try:
            pipe = _review_and_harden(store, job_id, d, claude_cmd, form, fsd_names, timeout, clock)
        except Exception as e:  # tahap tambahan: apa pun yang terjadi, hasil Generate tetap dikirim
            pipe = {"review": "gagal: " + clean(f"{type(e).__name__}: {e}", 200), "harden": "dilewati"}
        (d / "pipeline.json").write_text(json.dumps(pipe, ensure_ascii=False), encoding="utf-8")
        _write_metrics(d, clock)
    store.set_status(job_id, state="done", stage="Selesai", error=None)
