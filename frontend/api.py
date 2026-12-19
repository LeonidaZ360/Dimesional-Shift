from contextlib import asynccontextmanager
from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
import subprocess
import threading
import queue
import glob
import json
import time
import uuid
import re
import os

# --- CONFIGURATION ---
BASE_PROJECTS_DIR = r"C:\Users\Leonard\projects\3d-scan-test"
UPLOAD_DIR = os.path.join(BASE_PROJECTS_DIR, "uploads")
JOBS_DB_FILE = os.path.join(BASE_PROJECTS_DIR, "jobs_db.json")
COLMAP_EXE = r"C:\colmap-cuda\bin\colmap.exe"

ALLOWED_EXTENSIONS = {".mp4", ".mov"}
ALLOWED_ITERATIONS = {7000, 15000}
JOB_ID_PATTERN = re.compile(r"^[a-f0-9]{8}$")

os.makedirs(UPLOAD_DIR, exist_ok=True)

# --- THREAD-SAFE STATE & FIFO QUEUE ---
db_lock = threading.Lock()
jobs_db: dict[str, dict] = {}
queued_ids: list[str] = []
job_queue: queue.Queue[str] = queue.Queue()


def save_jobs_db() -> None:
    """Atomically persist job metadata so shared links survive server restarts."""
    tmp_path = f"{JOBS_DB_FILE}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(jobs_db, f, indent=2)
    os.replace(tmp_path, JOBS_DB_FILE)


def load_and_recover_jobs() -> None:
    """Load persisted jobs and recover any completed models already on disk."""
    with db_lock:
        if os.path.exists(JOBS_DB_FILE):
            try:
                with open(JOBS_DB_FILE, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                if isinstance(loaded, dict):
                    jobs_db.update(loaded)
            except Exception as e:
                print(f"Warning: could not read {JOBS_DB_FILE}: {e}")

        # Mark any interrupted in-flight jobs from a prior crash/restart
        for jid, info in jobs_db.items():
            if info.get("status") not in {"COMPLETED", "FAILED"}:
                info["status"] = "FAILED"
                info["progress_pct"] = 0

        # Scan project folders so older exported models also work with Share links
        if os.path.isdir(BASE_PROJECTS_DIR):
            for entry in os.listdir(BASE_PROJECTS_DIR):
                if not JOB_ID_PATTERN.match(entry):
                    continue
                exports_dir = os.path.join(BASE_PROJECTS_DIR, entry, "exports")
                ply_files = glob.glob(os.path.join(exports_dir, "*.ply"))
                if ply_files and entry not in jobs_db:
                    latest_ply = max(ply_files, key=os.path.getctime)
                    jobs_db[entry] = {
                        "job_id": entry,
                        "title": f"Model {entry}",
                        "status": "COMPLETED",
                        "progress_pct": 100,
                        "model_path": latest_ply,
                        "video_path": None,
                        "fps": 2,
                        "iterations": 7000,
                        "created_at": int(os.path.getctime(latest_ply) * 1000),
                    }

        save_jobs_db()


def sanitize_title(raw_filename: str | None) -> str:
    """Strip paths and unsafe characters for display metadata only."""
    base = os.path.basename(raw_filename or "untitled.mp4")
    cleaned = re.sub(r"[^A-Za-z0-9 ._()\-]", "", base).strip()
    return cleaned[:100] or "untitled.mp4"


def update_job(job_id: str, **fields) -> None:
    with db_lock:
        if job_id in jobs_db:
            jobs_db[job_id].update(fields)
            save_jobs_db()


def run_real_pipeline(job_id: str) -> None:
    with db_lock:
        job = jobs_db.get(job_id)
        if not job:
            return
        video_path = job["video_path"]
        fps = job["fps"]
        iterations = job["iterations"]

    base_dir = os.path.join(BASE_PROJECTS_DIR, job_id)
    frames_dir = os.path.join(base_dir, "frames")
    sparse_dir = os.path.join(base_dir, "sparse")
    processed_dir = os.path.join(base_dir, "processed")
    exports_dir = os.path.join(base_dir, "exports")
    output_dir = os.path.join(base_dir, "outputs")
    colmap_db = os.path.join(base_dir, "database.db")

    os.makedirs(frames_dir, exist_ok=True)
    os.makedirs(sparse_dir, exist_ok=True)
    os.makedirs(exports_dir, exist_ok=True)

    try:
        # 1. EXTRACT FRAMES
        update_job(job_id, status="EXTRACTING", progress_pct=10)
        subprocess.run(
            [
                "ffmpeg", "-y", "-i", video_path,
                "-vf", f"fps={fps}",
                os.path.join(frames_dir, "frame_%04d.jpg"),
            ],
            check=True,
        )

        # 2. CAMERA POSES (COLMAP + integrated GLOMAP global_mapper)
        update_job(job_id, status="POSE_ESTIMATION", progress_pct=25)
        subprocess.run(
            [
                COLMAP_EXE, "feature_extractor",
                "--database_path", colmap_db,
                "--image_path", frames_dir,
                "--ImageReader.camera_model", "SIMPLE_RADIAL",
                "--FeatureExtraction.use_gpu", "1",
            ],
            check=True,
        )

        subprocess.run(
            [
                COLMAP_EXE, "sequential_matcher",
                "--database_path", colmap_db,
            ],
            check=True,
        )

        subprocess.run(
            [
                COLMAP_EXE, "global_mapper",
                "--database_path", colmap_db,
                "--image_path", frames_dir,
                "--output_path", sparse_dir,
            ],
            check=True,
        )

        # 3. PRE-PROCESS FOR NERFSTUDIO
        update_job(job_id, status="TRAINING", progress_pct=45)
        sparse_model_path = os.path.join(sparse_dir, "0")
        subprocess.run(
            [
                "ns-process-data", "images",
                "--data", frames_dir,
                "--output-dir", processed_dir,
                "--skip-colmap",
                "--colmap-model-path", sparse_model_path,
            ],
            check=True,
        )

        # 4. TRAIN SPLATFACTO (auto-exit viewer on completion)
        update_job(job_id, progress_pct=65)
        subprocess.run(
            [
                "ns-train", "splatfacto",
                "--data", processed_dir,
                "--max-num-iterations", str(iterations),
                "--output-dir", output_dir,
                "--viewer.quit-on-train-completion", "True",
            ],
            check=True,
        )

        # 5. EXPORT GAUSSIAN SPLAT
        update_job(job_id, progress_pct=90)
        config_pattern = os.path.join(output_dir, "processed", "splatfacto", "*", "config.yml")
        config_files = glob.glob(config_pattern)
        if not config_files:
            raise RuntimeError("Training config.yml was not found.")

        latest_config = max(config_files, key=os.path.getctime)
        subprocess.run(
            [
                "ns-export", "gaussian-splat",
                "--load-config", latest_config,
                "--output-dir", exports_dir,
            ],
            check=True,
        )

        exported_ply = os.path.join(exports_dir, "splat.ply")
        if not os.path.exists(exported_ply):
            ply_files = glob.glob(os.path.join(exports_dir, "*.ply"))
            if not ply_files:
                raise RuntimeError("Exported .ply file missing.")
            exported_ply = max(ply_files, key=os.path.getctime)

        update_job(job_id, model_path=exported_ply, status="COMPLETED", progress_pct=100)

    except Exception as e:
        print(f"Pipeline error for job {job_id}: {e}")
        update_job(job_id, status="FAILED", progress_pct=0)


def queue_worker() -> None:
    """Single-threaded GPU worker ensuring jobs execute strictly one at a time."""
    while True:
        job_id = job_queue.get()
        try:
            with db_lock:
                if job_id in queued_ids:
                    queued_ids.remove(job_id)
            run_real_pipeline(job_id)
        finally:
            job_queue.task_done()


@asynccontextmanager
async def lifespan(app: FastAPI):
    load_and_recover_jobs()
    worker = threading.Thread(target=queue_worker, daemon=True)
    worker.start()
    yield


app = FastAPI(lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.post("/api/v1/jobs/upload")
async def upload_video(
    file: UploadFile = File(...),
    fps: int = Form(2),
    iterations: int = Form(7000),
):
    ext = os.path.splitext(file.filename or "")[1].lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Only .mp4 and .mov videos are supported.")
    if not (2 <= fps <= 5):
        raise HTTPException(status_code=400, detail="FPS must be between 2 and 5.")
    if iterations not in ALLOWED_ITERATIONS:
        raise HTTPException(status_code=400, detail="Invalid training iterations value.")

    job_id = uuid.uuid4().hex[:8]
    safe_title = sanitize_title(file.filename)

    # Save strictly using the server-generated UUID so user filenames never reach disk or CLI args
    save_path = os.path.abspath(os.path.join(UPLOAD_DIR, f"{job_id}{ext}"))
    with open(save_path, "wb") as buffer:
        while chunk := await file.read(1024 * 1024):
            buffer.write(chunk)

    with db_lock:
        jobs_db[job_id] = {
            "job_id": job_id,
            "title": safe_title,
            "status": "PENDING",
            "progress_pct": 0,
            "model_path": None,
            "video_path": save_path,
            "fps": fps,
            "iterations": iterations,
            "created_at": int(time.time() * 1000),
        }
        queued_ids.append(job_id)
        position = len(queued_ids)
        save_jobs_db()

    job_queue.put(job_id)
    return {"job_id": job_id, "title": safe_title, "queue_position": position}


@app.get("/api/v1/jobs/{job_id}")
def get_status(job_id: str):
    if not JOB_ID_PATTERN.match(job_id):
        raise HTTPException(status_code=400, detail="Invalid job ID.")

    with db_lock:
        job = jobs_db.get(job_id)
        if not job:
            raise HTTPException(status_code=404, detail="Job not found.")
        position = queued_ids.index(job_id) + 1 if job_id in queued_ids else 0
        return {
            "job_id": job["job_id"],
            "title": job.get("title", f"Model {job_id}"),
            "status": job["status"],
            "progress_pct": job["progress_pct"],
            "queue_position": position,
            "created_at": job.get("created_at"),
        }


@app.get("/jobs/{job_id}/result")
def get_result(job_id: str):
    if not JOB_ID_PATTERN.match(job_id):
        raise HTTPException(status_code=400, detail="Invalid job ID.")

    with db_lock:
        job = jobs_db.get(job_id)
        if not job or job["status"] != "COMPLETED":
            raise HTTPException(status_code=400, detail="Model not ready.")
        model_path = job.get("model_path")

    if not model_path or not os.path.exists(model_path):
        raise HTTPException(status_code=404, detail="Model file missing.")

    return FileResponse(model_path, media_type="application/octet-stream", filename=f"{job_id}.ply")