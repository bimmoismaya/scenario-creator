"""Mock API untuk uji visual UI: python tests/ui_mock_server.py (port 8001). Password: x"""
import json, time
from pathlib import Path
from fastapi import FastAPI, Form, HTTPException
from fastapi.responses import FileResponse, Response
import uvicorn
from fastapi.staticfiles import StaticFiles

ROOT = Path(__file__).parent.parent
spec = json.loads((ROOT / "assets/examples/example_spec.json").read_text())
try:
    from app.finalize import preview_data
    preview = preview_data(spec)
except Exception:
    preview = {"statistic": {"total": 0, "type": {}, "priority": {}, "platform": {}},
               "skenario": spec["sections"], "analisa": spec["analysis"]}

app = FastAPI()
t0 = {}

@app.get("/")
def index(): return FileResponse(ROOT / "app/static/index.html")

@app.post("/api/login")
def login(password: str = Form()):
    if password != "x": raise HTTPException(401)
    return {}

@app.post("/api/generate")
def gen(mode: str = Form("generate")):
    t0["t"] = time.time(); t0["mode"] = mode; return {"job_id": "mock"}

@app.get("/api/jobs/{jid}")
def job(jid: str):
    d = time.time() - t0.get("t", 0)
    if d < 4: return {"state": "queued", "stage": "Menunggu antrian", "queue_pos": 2, "error": None}
    if d < 8: return {"state": "running", "stage": "Analisa", "queue_pos": 0, "error": None}
    if t0.get("mode", "generate") != "generate":
        return {"state": "done", "stage": "Selesai", "queue_pos": 0, "error": None, "mode": t0["mode"],
                "report": "# Laporan\n\n## Temuan Tinggi\n\n- **Ambigu** [FSD 1.1]: batas `10` baris?\n\n| No | Temuan |\n|---|---|\n| 1 | **Tinggi** |\n"}
    return {"state": "done", "stage": "Selesai", "queue_pos": 0, "error": None, "mode": "generate", "preview": preview,
            "cek": "# Cek Scenario\n\n- Total case: 7\n"}

@app.get("/api/jobs/{jid}/download")
def dl(jid: str): return Response(b"x", media_type="application/octet-stream")

app.mount("/static", StaticFiles(directory=ROOT / "app/static"))

if __name__ == "__main__":
    uvicorn.run(app, port=8001)
