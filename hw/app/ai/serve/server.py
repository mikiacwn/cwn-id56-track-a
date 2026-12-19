"""BloodCount GPU upstream · FastAPI + micro-batching (DESIGN.md §5 · track A).

One process = one port. GPU 0 group runs ports 8101-8104 with CUDA_VISIBLE_DEVICES=0,
GPU 1 group runs ports 8201-8204 with CUDA_VISIBLE_DEVICES=1 (see start_c*.sh).

Endpoints (same contract as mock-ai):
  GET  /health      Bearer · process ready and model loaded
  POST /v1/count    Bearer · multipart field ``file`` (JPG/PNG) → counts RBC/WBC/Platelets

Micro-batching: requests go to an in-process queue; a single batch worker takes up to
MAX_BATCH images, or waits BATCH_WAIT_MS after the first one, then calls
``model.predict(batch, imgsz=IMGSZ, conf=RAW_CONF)`` exactly once for the batch.

Environment (all optional except AI_API_KEY and MODEL_PATH):
  AI_API_KEY        Bearer key checked again by every process (required)
  MODEL_PATH        YOLO11s weights (.pt) to serve (required: baseline.pt or trained best.pt)
  HOST / PORT       bind address (default 127.0.0.1 / 8101) · upstreams must stay on 127.0.0.1
  MAX_BATCH         max images per predict call (default 32 · c1 uses 1)
  BATCH_WAIT_MS     max wait after the first queued request (default 5)
  IMGSZ             inference size, same as training (default 640)
  CONF_THRESHOLD    threshold for ``answer`` chosen on validation (default 0.25)
  RAW_CONF          lowest conf kept in ``raw.boxes`` (default 0.10)
  MAX_UPLOAD_MB     request image limit → 413 (default 32, same as NGINX client_max_body_size)
  HALF              1 = FP16 on CUDA (default 1)
  WARMUP            1 = run warm-up predicts at start (default 1)
  GPU_INDEX         label in ``server`` (default: from CUDA_VISIBLE_DEVICES, else port 81xx→0 · 82xx→1)
"""

from __future__ import annotations

import argparse
import asyncio
import hmac
import logging
import os
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Any

import numpy as np
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

log = logging.getLogger("bloodcount.serve")
FAKE = os.environ.get("HW_FAKE_MODEL", "").strip() == "1"   # ซ้อมบนเครื่องเรา (ai/serve/fake_predictor.py)


# ---------------------------------------------------------------- configuration
def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name, "").strip()
    return float(raw) if raw else default


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name, "").strip()
    return int(raw) if raw else default


def _env_bool(name: str, default: bool) -> bool:
    raw = os.environ.get(name, "").strip().lower()
    if not raw:
        return default
    return raw in ("1", "true", "yes", "on")


@dataclass
class Settings:
    host: str = "127.0.0.1"
    port: int = 8101
    api_key: str = ""
    model_path: str = ""
    max_batch: int = 32
    batch_wait_ms: float = 5.0
    imgsz: int = 640
    conf_threshold: float = 0.25
    raw_conf: float = 0.10
    max_upload_bytes: int = 32 * 1024 * 1024
    half: bool = True
    warmup: bool = True
    gpu_index: str = "0"

    @property
    def server_name(self) -> str:
        return f"gpu{self.gpu_index}-{self.port}"


def _gpu_index(port: int) -> str:
    explicit = os.environ.get("GPU_INDEX", "").strip()
    if explicit:
        return explicit
    visible = os.environ.get("CUDA_VISIBLE_DEVICES", "").strip()
    if visible and "," not in visible and visible.isdigit():
        return visible
    return "1" if 8200 <= port < 8300 else "0"


def load_settings(host: str | None = None, port: int | None = None) -> Settings:
    p = port if port is not None else _env_int("PORT", 8101)
    s = Settings(
        host=host or os.environ.get("HOST", "127.0.0.1"),
        port=p,
        api_key=os.environ.get("AI_API_KEY", ""),
        model_path=os.environ.get("MODEL_PATH", ""),
        max_batch=max(1, _env_int("MAX_BATCH", 32)),
        batch_wait_ms=max(0.0, _env_float("BATCH_WAIT_MS", 5.0)),
        imgsz=_env_int("IMGSZ", 640),
        conf_threshold=_env_float("CONF_THRESHOLD", 0.25),
        raw_conf=_env_float("RAW_CONF", 0.10),
        max_upload_bytes=int(_env_float("MAX_UPLOAD_MB", 32.0) * 1024 * 1024),
        half=_env_bool("HALF", True),
        warmup=_env_bool("WARMUP", True),
        gpu_index=_gpu_index(p),
    )
    if not 0.10 <= s.conf_threshold <= 0.90:
        raise ValueError(f"CONF_THRESHOLD must be within 0.10-0.90, got {s.conf_threshold}")
    if s.conf_threshold < s.raw_conf:
        raise ValueError("CONF_THRESHOLD must be >= RAW_CONF")
    return s


# ---------------------------------------------------------------- class mapping
# Map by class *name*, never by class index (DESIGN.md §5.3).
_CANONICAL = {
    "rbc": "RBC", "redbloodcell": "RBC", "redbloodcells": "RBC",
    "wbc": "WBC", "whitebloodcell": "WBC", "whitebloodcells": "WBC",
    "platelets": "Platelets", "platelet": "Platelets", "plt": "Platelets",
}
_ANSWER_KEY = {"RBC": "rbc", "WBC": "wbc", "Platelets": "plt"}


def canonical_class(name: str) -> str | None:
    key = "".join(ch for ch in str(name).lower() if ch.isalnum())
    return _CANONICAL.get(key)


def build_answer(boxes: list[dict[str, Any]], conf_threshold: float) -> dict[str, int]:
    """Counts per class with conf >= threshold, computed from the rounded ``raw`` values
    so the Dispatcher's recomputation from ``raw`` always matches."""
    answer = {"rbc": 0, "wbc": 0, "plt": 0}
    for b in boxes:
        if b["conf"] >= conf_threshold:
            answer[_ANSWER_KEY[b["cls"]]] += 1
    return {k: min(v, 999) for k, v in answer.items()}


# ---------------------------------------------------------------- model wrapper
class Predictor:
    """Thin wrapper around an Ultralytics YOLO model. All calls run on one thread."""

    def __init__(self, settings: Settings):
        self.s = settings
        self.model = None
        self.device: Any = "cpu"
        self.half = False

    def load(self) -> None:
        if not self.s.model_path or not os.path.isfile(self.s.model_path):
            raise FileNotFoundError(f"MODEL_PATH not found: {self.s.model_path!r}")
        import torch  # imported lazily so py_compile/tests do not need the GPU stack
        from ultralytics import YOLO

        if torch.cuda.is_available():
            self.device = 0  # first visible device = the GPU chosen by CUDA_VISIBLE_DEVICES
            self.half = self.s.half
        else:
            log.warning("CUDA not available · serving on CPU")
        self.model = YOLO(self.s.model_path)
        names = getattr(self.model, "names", {}) or {}
        unknown = [n for n in (names.values() if isinstance(names, dict) else names)
                   if canonical_class(n) is None]
        if unknown:
            log.warning("model has classes outside RBC/WBC/Platelets (ignored): %s", unknown)

    def warmup(self) -> None:
        dummy = np.zeros((480, 640, 3), dtype=np.uint8)
        self.predict([dummy])
        if self.s.max_batch > 1:
            self.predict([dummy] * self.s.max_batch)

    def predict(self, images: list[np.ndarray]) -> list[list[dict[str, Any]]]:
        """Returns, per image, the boxes with conf >= RAW_CONF in original pixel coords."""
        results = self.model.predict(
            images,
            imgsz=self.s.imgsz,
            conf=self.s.raw_conf,
            device=self.device,
            half=self.half,
            batch=len(images),
            verbose=False,
        )
        out: list[list[dict[str, Any]]] = []
        for img, r in zip(images, results):
            h, w = img.shape[:2]
            names = r.names
            boxes: list[dict[str, Any]] = []
            if r.boxes is not None and len(r.boxes):
                xyxy = r.boxes.xyxy.detach().cpu().numpy()
                conf = r.boxes.conf.detach().cpu().numpy()
                cls = r.boxes.cls.detach().cpu().numpy().astype(int)
                for (x1, y1, x2, y2), c, k in zip(xyxy, conf, cls):
                    name = canonical_class(names[int(k)])
                    c4 = round(float(c), 4)
                    if name is None or c4 < self.s.raw_conf:
                        continue
                    boxes.append({
                        "cls": name,
                        "conf": c4,
                        "xyxy": [
                            int(round(min(max(float(x1), 0.0), w))),
                            int(round(min(max(float(y1), 0.0), h))),
                            int(round(min(max(float(x2), 0.0), w))),
                            int(round(min(max(float(y2), 0.0), h))),
                        ],
                    })
            boxes.sort(key=lambda b: -b["conf"])
            out.append(boxes)
        return out


# ---------------------------------------------------------------- micro-batcher
@dataclass
class _Job:
    image: np.ndarray
    future: asyncio.Future
    t_enqueue: float = field(default_factory=time.perf_counter)


class MicroBatcher:
    def __init__(self, predictor: Predictor, max_batch: int, wait_ms: float):
        self.predictor = predictor
        self.max_batch = max_batch
        self.wait_s = wait_ms / 1000.0
        self.queue: asyncio.Queue[_Job] = asyncio.Queue()
        # one thread → one predict at a time per process (one CUDA stream)
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="predict")
        self.task: asyncio.Task | None = None
        self.stats = {"requests": 0, "batches": 0, "images": 0, "max_batch_seen": 0, "errors": 0}

    def start(self) -> None:
        self.task = asyncio.get_running_loop().create_task(self._run(), name="micro-batcher")

    async def stop(self) -> None:
        if self.task:
            self.task.cancel()
            try:
                await self.task
            except asyncio.CancelledError:
                pass
        self.executor.shutdown(wait=False, cancel_futures=True)

    async def submit(self, image: np.ndarray) -> dict[str, Any]:
        fut = asyncio.get_running_loop().create_future()
        self.stats["requests"] += 1
        await self.queue.put(_Job(image=image, future=fut))
        return await fut

    async def _collect(self) -> list[_Job]:
        batch = [await self.queue.get()]
        if self.max_batch > 1:
            loop = asyncio.get_running_loop()
            deadline = loop.time() + self.wait_s
            while len(batch) < self.max_batch:
                remaining = deadline - loop.time()
                if remaining <= 0:
                    # window over: still take whatever is already queued (no extra wait)
                    while len(batch) < self.max_batch and not self.queue.empty():
                        batch.append(self.queue.get_nowait())
                    break
                try:
                    batch.append(await asyncio.wait_for(self.queue.get(), remaining))
                except asyncio.TimeoutError:
                    break
        # drop jobs whose client already went away
        return [j for j in batch if not j.future.done()]

    async def _run(self) -> None:
        loop = asyncio.get_running_loop()
        while True:
            batch = await self._collect()
            if not batch:
                continue
            t_start = time.perf_counter()
            try:
                per_image = await loop.run_in_executor(
                    self.executor, self.predictor.predict, [j.image for j in batch])
                if len(per_image) != len(batch):
                    raise RuntimeError(f"predict returned {len(per_image)} results for {len(batch)} images")
            except Exception as exc:  # inference failed → 500 for every job in the batch
                log.exception("inference failed for batch of %d", len(batch))
                self.stats["errors"] += len(batch)
                for j in batch:
                    if not j.future.done():
                        j.future.set_exception(exc)
                continue
            model_ms = (time.perf_counter() - t_start) * 1000.0
            self.stats["batches"] += 1
            self.stats["images"] += len(batch)
            self.stats["max_batch_seen"] = max(self.stats["max_batch_seen"], len(batch))
            for j, boxes in zip(batch, per_image):
                if j.future.done():
                    continue
                j.future.set_result({
                    "batch_size": len(batch),
                    "queue_ms": round((t_start - j.t_enqueue) * 1000.0, 1),
                    "model_ms": round(model_ms, 1),
                    "boxes": boxes,
                })


# ---------------------------------------------------------------- image decoding
class BadImage(ValueError):
    pass


def decode_image(data: bytes) -> np.ndarray:
    """JPG/PNG bytes → HxWx3 uint8 BGR (the layout Ultralytics expects for numpy input)."""
    if not data:
        raise BadImage("empty file")
    arr = None
    try:
        import cv2

        arr = cv2.imdecode(np.frombuffer(data, dtype=np.uint8), cv2.IMREAD_COLOR)
    except ImportError:
        pass
    if arr is None:
        try:
            import io

            from PIL import Image

            with Image.open(io.BytesIO(data)) as im:
                arr = np.ascontiguousarray(np.asarray(im.convert("RGB"))[:, :, ::-1])
        except Exception as exc:
            raise BadImage(f"cannot decode image: {exc}") from exc
    if arr is None or arr.ndim != 3 or arr.shape[0] < 1 or arr.shape[1] < 1:
        raise BadImage("cannot decode image")
    return arr


# ---------------------------------------------------------------- app
def _error(status: int, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": message})


def create_app(settings: Settings | None = None, predictor: Predictor | None = None) -> FastAPI:
    s = settings or load_settings()
    if not s.api_key:
        raise RuntimeError("AI_API_KEY is required (every upstream checks the Bearer key)")
    expected = f"Bearer {s.api_key}".encode()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        if predictor is None and FAKE:
            from fake_predictor import FakePredictor  # ซ้อมบน CPU เท่านั้น (HW_FAKE_MODEL=1)
            try:
                import torch  # noqa: WPS433
                if torch.cuda.is_available():
                    raise RuntimeError("HW_FAKE_MODEL=1 ใช้ได้เฉพาะเครื่องที่ไม่มี GPU (ซ้อม) · ห้ามใช้บนเครื่องเช่า")
            except ImportError:
                pass
            log.warning("HW_FAKE_MODEL=1 · ตัวทำนายปลอม · ห้ามใช้วัดผลจริง")
            pred = FakePredictor(s)
        else:
            pred = predictor or Predictor(s)
        if pred.model is None and predictor is None:
            await run_in_threadpool(pred.load)
        if s.warmup:
            t0 = time.perf_counter()
            await run_in_threadpool(pred.warmup)
            log.info("warm-up done in %.0f ms", (time.perf_counter() - t0) * 1000)
        batcher = MicroBatcher(pred, s.max_batch, s.batch_wait_ms)
        batcher.start()
        app.state.batcher = batcher
        app.state.ready = True
        log.info("%s ready · model=%s · MAX_BATCH=%d · wait=%.1fms · imgsz=%d · conf_threshold=%.2f",
                 s.server_name, s.model_path, s.max_batch, s.batch_wait_ms, s.imgsz, s.conf_threshold)
        try:
            yield
        finally:
            app.state.ready = False
            await batcher.stop()

    app = FastAPI(title="BloodCount GPU upstream", lifespan=lifespan,
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.state.ready = False
    app.state.settings = s

    @app.middleware("http")
    async def check_bearer(request: Request, call_next):
        got = request.headers.get("authorization", "").encode()
        if not hmac.compare_digest(got, expected):
            return _error(401, "invalid api key")
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def _bad_request(request: Request, exc: RequestValidationError):
        return _error(400, "invalid request")

    @app.get("/health")
    async def health():
        if not app.state.ready:
            return _error(503, "loading")
        b: MicroBatcher = app.state.batcher
        return {
            "status": "ok",
            "server": s.server_name,
            "model": os.path.basename(s.model_path),
            "fake": FAKE,
            "half": s.half,
            "max_batch": s.max_batch,
            "batch_wait_ms": s.batch_wait_ms,
            "imgsz": s.imgsz,
            "conf_threshold": s.conf_threshold,
            "queue": b.queue.qsize(),
            "stats": b.stats,
        }

    @app.post("/v1/count")
    async def count(request: Request):
        if not app.state.ready:
            return _error(503, "loading")
        length = request.headers.get("content-length")
        if length and length.isdigit() and int(length) > s.max_upload_bytes + 64 * 1024:
            return _error(413, "payload too large")
        try:
            form = await request.form(max_files=1, max_fields=16)
        except Exception:
            return _error(400, "invalid multipart body")
        upload = form.get("file")
        if upload is None or isinstance(upload, str):
            return _error(400, "missing multipart field 'file'")
        data = await upload.read(s.max_upload_bytes + 1)
        await upload.close()
        if len(data) > s.max_upload_bytes:
            return _error(413, "payload too large")
        try:
            image = await run_in_threadpool(decode_image, data)
        except BadImage as exc:
            return _error(400, str(exc))
        try:
            res = await app.state.batcher.submit(image)
        except Exception as exc:
            return _error(500, f"inference failed: {type(exc).__name__}")
        boxes = res["boxes"]
        return {
            "server": s.server_name,
            "model": os.path.basename(s.model_path),
            "fake": FAKE,
            "batch_size": res["batch_size"],
            "queue_ms": res["queue_ms"],
            "model_ms": res["model_ms"],
            "raw": {
                "boxes": boxes,
                "conf_threshold": s.conf_threshold,
                "imgsz": s.imgsz,
            },
            "answer": build_answer(boxes, s.conf_threshold),
        }

    return app


def main() -> None:
    ap = argparse.ArgumentParser(description="BloodCount FastAPI micro-batch upstream")
    ap.add_argument("--host", default=None, help="bind host (default HOST or 127.0.0.1)")
    ap.add_argument("--port", type=int, default=None, help="port (default PORT or 8101)")
    args = ap.parse_args()

    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO").upper(),
                        format="%(asctime)s %(levelname)s [%(name)s] %(message)s")
    s = load_settings(args.host, args.port)
    if s.host not in ("127.0.0.1", "localhost"):
        log.warning("binding to %s · upstreams should bind only 127.0.0.1 (NFR-08)", s.host)
    vis = os.environ.get("CUDA_VISIBLE_DEVICES", "")
    expect = "1" if 8200 <= s.port < 8300 else "0"
    if vis and vis != expect:
        log.warning("port %d belongs to GPU %s group but CUDA_VISIBLE_DEVICES=%s", s.port, expect, vis)

    import uvicorn

    uvicorn.run(create_app(s), host=s.host, port=s.port, workers=1,
                log_level=os.environ.get("UVICORN_LOG_LEVEL", "warning"),
                access_log=False, timeout_keep_alive=75,
                # NGINX เก็บ keepalive connection ไว้ → ถ้าไม่จำกัด uvicorn รอจนถูก kill -9 (10 วินาทีต่อพอร์ตใน stop_port)
                timeout_graceful_shutdown=3)


if __name__ == "__main__":
    main()
