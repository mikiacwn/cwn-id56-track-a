#!/usr/bin/env python3
"""BloodCount · Serving benchmark (track A · HOMEWORK-README "การวัด Serving" · C3).

Closed-loop load generator. It runs on the rented machine and always sends to NGINX
at ``http://127.0.0.1:8080/v1/count``, so every request gets a ``request_id`` in the log.

Protocol (fixed by the homework):
  * users N = 1, 2, 4, 8, 16, 32, 48, 64, 96, 128, 192, 256, in this order
  * each level: warm-up 10 s (not counted) + measure 60 s · think time 0 s
  * user ``u`` sends its j-th request with ``ORDER[(u + j) % len(ORDER)]``
  * timeout 60 s per request · error = HTTP not 200 · timeout · connection failure
  * level passes when p95(latency_ms) <= SLO (500 ms) and error rate < 1 %
  * stop after 2 levels in a row fail the SLO, or after all levels
  * counted requests = ``t_start`` in [level_start + 10 s, level_start + 70 s)
  * nearest-rank percentile ``xs[ceil(q * len(xs)) - 1]`` over counted successful requests

Every request (warm-up and errors included) is appended as one line to
``results/serving/loadgen_raw.jsonl``. ``summary.json`` is then recomputed from that raw
file only (the same rule ``hw_checker`` uses, first ``run`` of every level).

Usage (on the GPU machine, after ``ai/serve/start_cN.sh``):
  export AI_API_KEY=... HW_NONCE=...           # nonce of track A from the sheet
  python3 ai/loadgen/loadgen.py --config c1 --hidden-dir ~/hidden_eval
  python3 ai/loadgen/loadgen.py --config c2 --hidden-dir ~/hidden_eval
  python3 ai/loadgen/loadgen.py --config c3 --hidden-dir ~/hidden_eval
  python3 ai/loadgen/loadgen.py --summarize-only   # recompute summary.json from the raw file

The module is importable: ``failover.py`` and the dashboard reuse ``load_items``,
``UserClient``, ``RawWriter``, ``iso_ms`` and ``summarize``. Standard library only.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import http.client
import json
import math
import os
import socket
import sys
import threading
import time
import uuid
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import urlsplit

APP = Path(__file__).resolve().parents[2]
TAG = os.environ.get("STUDENT_TAG", "hw-56a-3725t0")
DEFAULT_URL = "http://127.0.0.1:8080/v1/count"
LEVELS = (1, 2, 4, 8, 16, 32, 48, 64, 96, 128, 192, 256)
WARMUP_S = 10.0
MEASURE_S = 60.0
TIMEOUT_S = 60.0
SLO_P95_MS = 500          # PROBLEM.md §8 · p95 latency_ms <= 500 ms
SLO_ERROR_PCT = 1         # error rate < 1 %
STOP_AFTER_FAILS = 2
CONFIGS = ("c1", "c2", "c3", "failover")
IMG_EXT = (".jpg", ".jpeg", ".png", ".bmp")
_CT = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".bmp": "image/bmp"}


def results_dir() -> Path:
    env = os.environ.get("HW_RESULTS") or os.environ.get("RESULTS_DIR")
    if env:
        return Path(env).expanduser()
    root = Path("/root/hw/results")
    return root if root.is_dir() else APP / "results"


# ---------------------------------------------------------------- time helpers
def iso_ms(t: float) -> str:
    """Epoch seconds → ``2026-12-20T08:15:30.123Z`` (milliseconds truncated)."""
    ms = int(t * 1000)
    dt = datetime.fromtimestamp(ms // 1000, tz=timezone.utc)
    return dt.strftime("%Y-%m-%dT%H:%M:%S") + f".{ms % 1000:03d}Z"


def parse_ms(s: str | None) -> int | None:
    """ISO 8601 UTC string → integer epoch milliseconds (exact, no float rounding)."""
    if not s:
        return None
    s = s.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    dt = datetime.fromisoformat(s)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return int(dt.timestamp()) * 1000 + dt.microsecond // 1000


# ---------------------------------------------------------------- items · ORDER
@dataclass(frozen=True)
class Item:
    id: str
    filename: str
    content_type: str
    data: bytes


SEED = 1201939752          # = int(sha256(NONCE)[:8], 16) ของแทร็ก A ข้อ 9
NONCE_RE = r"^[a-z0-9]{12}$"


def check_nonce(nonce: str, tag: str = TAG, seed: int = SEED) -> str:
    """กัน nonce ผิดข้อ: ต้องเป็น a-z0-9 12 ตัว · sha256(nonce)[:8] = SEED · 6 ตัวแรก = ท้ายป้ายเครื่อง"""
    import re
    nonce = (nonce or "").strip()
    if not re.match(NONCE_RE, nonce):
        raise SystemExit("NONCE ต้องเป็น a-z0-9 12 ตัว (ตั้ง HW_NONCE หรือ --nonce)")
    got = int(hashlib.sha256(nonce.encode()).hexdigest()[:8], 16)
    if got != seed:
        raise SystemExit(f"NONCE นี้ให้ SEED {got} ไม่ใช่ {seed} ของข้อนี้")
    if tag.rsplit("-", 1)[-1] != nonce[:6]:
        raise SystemExit(f"NONCE[:6] {nonce[:6]!r} ไม่ตรงป้ายเครื่อง {tag!r}")
    return nonce


def order_ids(ids: Iterable[str], nonce: str) -> list[str]:
    """HOMEWORK-README "ค่าที่ได้จาก nonce": ORDER = sorted by sha256(f"{NONCE}:{id}")."""
    return sorted(ids, key=lambda i: hashlib.sha256(f"{nonce}:{i}".encode()).hexdigest())


def read_manifest(path: Path) -> list[dict[str, str]]:
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = [{k.strip(): (v or "").strip() for k, v in r.items() if k} for r in csv.DictReader(f)]
    if not rows or "id" not in rows[0]:
        raise SystemExit(f"{path}: manifest needs an 'id' column")
    return rows


def _find_image(hidden_dir: Path, item_id: str) -> Path:
    for ext in IMG_EXT + tuple(e.upper() for e in IMG_EXT):
        p = hidden_dir / f"{item_id}{ext}"
        if p.is_file():
            return p
    hits = [p for p in hidden_dir.glob(f"{item_id}.*") if p.suffix.lower() in IMG_EXT]
    if len(hits) == 1:
        return hits[0]
    raise SystemExit(f"image for id {item_id!r} not found in {hidden_dir}")


def load_items(hidden_dir: Path, manifest: Path | None, nonce: str, verify: bool = True) -> list[Item]:
    """Reads every image of ``hidden_eval/`` into memory, in ``ORDER``."""
    hidden_dir = hidden_dir.expanduser()
    manifest = (manifest or hidden_dir / "manifest.csv").expanduser()
    rows = read_manifest(manifest)
    by_id = {r["id"]: r for r in rows}
    if len(by_id) != len(rows):
        raise SystemExit(f"{manifest}: duplicate id")
    items: list[Item] = []
    for item_id in order_ids(by_id, nonce):
        p = _find_image(hidden_dir, item_id)
        data = p.read_bytes()
        want = by_id[item_id].get("sha256", "").lower()
        if verify and want and hashlib.sha256(data).hexdigest() != want:
            raise SystemExit(f"sha256 mismatch for {p} (manifest {want})")
        items.append(Item(item_id, p.name, _CT.get(p.suffix.lower(), "application/octet-stream"), data))
    if not items:
        raise SystemExit("no items")
    return items


# ---------------------------------------------------------------- raw writer
class RawWriter:
    """Thread-safe append of one JSON line per request · flushed per line (file is live)."""

    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self._f = open(path, "a", encoding="utf-8")
        self._lock = threading.Lock()

    def write(self, rec: dict[str, Any]) -> None:
        line = json.dumps(rec, ensure_ascii=False, separators=(", ", ": "))
        with self._lock:
            self._f.write(line + "\n")
            self._f.flush()

    def close(self) -> None:
        with self._lock:
            self._f.close()


def read_raw(path: Path) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if not path.is_file():
        return out
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                print(f"warning: {path}:{n} is not JSON, skipped", file=sys.stderr)
    return out


def next_run(raw: list[dict[str, Any]], config: str, n: int) -> int:
    runs = [int(r.get("run") or 0) for r in raw if r.get("config") == config and r.get("n") == n]
    return max(runs, default=0) + 1


# ---------------------------------------------------------------- HTTP client
class UserClient:
    """One simulated user = one keep-alive HTTP connection to NGINX."""

    def __init__(self, url: str, api_key: str, timeout: float = TIMEOUT_S):
        u = urlsplit(url)
        if u.scheme != "http":
            raise ValueError("only http:// is supported (NGINX on 127.0.0.1:8080)")
        self.host = u.hostname or "127.0.0.1"
        self.port = u.port or 80
        self.path = u.path or "/v1/count"
        self.api_key = api_key
        self.timeout = timeout
        self.conn: http.client.HTTPConnection | None = None

    def close(self) -> None:
        if self.conn is not None:
            try:
                self.conn.close()
            except Exception:
                pass
            self.conn = None

    @staticmethod
    def _multipart(item: Item) -> tuple[bytes, str]:
        boundary = "----hwloadgen" + uuid.uuid4().hex
        head = (f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="file"; filename="{item.filename}"\r\n'
                f"Content-Type: {item.content_type}\r\n\r\n").encode()
        tail = f"\r\n--{boundary}--\r\n".encode()
        return head + item.data + tail, f"multipart/form-data; boundary={boundary}"

    def send(self, item: Item) -> dict[str, Any]:
        """One request. Returns the timing/status fields of one raw line plus ``body``."""
        body, ctype = self._multipart(item)
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": ctype,
                   "Content-Length": str(len(body)), "Connection": "keep-alive"}
        res: dict[str, Any] = {"request_id": None, "x_upstream": None, "status": 0,
                               "error": None, "body": None, "t_first": None, "t_end": None}
        t_start = time.time()
        res["t_start"] = t_start
        reused = self.conn is not None
        for attempt in (0, 1):
            try:
                if self.conn is None:
                    self.conn = http.client.HTTPConnection(self.host, self.port, timeout=self.timeout)
                self.conn.request("POST", self.path, body=body, headers=headers)
                resp = self.conn.getresponse()  # returns once status line + headers arrived
                res["t_first"] = time.time()
                res["status"] = resp.status
                res["request_id"] = resp.getheader("X-Request-Id")
                res["x_upstream"] = resp.getheader("X-Upstream")
                res["body"] = resp.read()
                res["t_end"] = time.time()
                if resp.will_close:
                    self.close()
                break
            except (http.client.RemoteDisconnected, BrokenPipeError, ConnectionResetError) as exc:
                # a stale keep-alive socket closed by NGINX before it read the request:
                # NGINX never saw it, so reconnect once with the same t_start.
                self.close()
                if attempt == 0 and reused and res["t_first"] is None:
                    reused = False
                    continue
                res["error"] = f"connection: {type(exc).__name__}"
                break
            except (socket.timeout, TimeoutError):
                self.close()
                res["error"] = "timeout"
                break
            except (OSError, http.client.HTTPException) as exc:
                self.close()
                res["error"] = f"connection: {type(exc).__name__}: {exc}"[:200]
                break
        if res["error"] is None:
            if res["t_end"] is not None and res["t_end"] - t_start > self.timeout:
                res["error"] = "timeout"
            elif res["status"] != 200:
                res["error"] = f"http {res['status']}"
        if res["error"] == "timeout":
            res["status"] = 0
            self.close()
        return res


def make_record(config: str, n: int, run: int, user: int, item: Item, level_start: float,
                r: dict[str, Any], tag: str = TAG) -> dict[str, Any]:
    """One line of ``loadgen_raw.jsonl`` (HOMEWORK-README "รูปแบบของไฟล์ผล")."""
    return {
        "tag": tag,
        "config": config,
        "n": n,
        "run": run,
        "user": user,
        "item_id": item.id,
        "level_start": iso_ms(level_start),
        "t_start": iso_ms(r["t_start"]),
        "t_first": iso_ms(r["t_first"]) if r.get("t_first") else None,
        "t_end": iso_ms(r["t_end"]) if r.get("t_end") else None,
        "request_id": r.get("request_id"),
        "x_upstream": r.get("x_upstream"),
        "status": int(r.get("status") or 0),
        "error": r.get("error"),
    }


# ---------------------------------------------------------------- one level
class Progress:
    """Live counters for the console and the dashboard (``--status-file``)."""

    def __init__(self, path: Path | None):
        self.path = path
        self.lock = threading.Lock()
        self.state: dict[str, Any] = {}

    def update(self, **kw: Any) -> None:
        with self.lock:
            self.state.update(kw)
            self.state["updated_utc"] = iso_ms(time.time())
            if self.path:
                tmp = self.path.with_suffix(self.path.suffix + ".tmp")
                tmp.write_text(json.dumps(self.state), encoding="utf-8")
                os.replace(tmp, self.path)


def run_level(config: str, n: int, run: int, items: list[Item], url: str, api_key: str,
              writer: RawWriter, warmup_s: float = WARMUP_S, measure_s: float = MEASURE_S,
              timeout_s: float = TIMEOUT_S, tag: str = TAG,
              progress: Progress | None = None) -> float:
    """Runs N closed-loop users until level_start + warm-up + measure. Returns level_start."""
    level_start = time.time()
    stop_at = level_start + warmup_s + measure_s
    counters = {"sent": 0, "errors": 0}
    lock = threading.Lock()
    start_gate = threading.Event()

    def user_loop(u: int) -> None:
        client = UserClient(url, api_key, timeout_s)
        j = 0
        start_gate.wait()
        try:
            while time.time() < stop_at:
                item = items[(u + j) % len(items)]
                r = client.send(item)
                writer.write(make_record(config, n, run, u, item, level_start, r, tag))
                with lock:
                    counters["sent"] += 1
                    counters["errors"] += r["error"] is not None
                j += 1
        finally:
            client.close()

    threads = [threading.Thread(target=user_loop, args=(u,), name=f"user-{u}", daemon=True)
               for u in range(n)]
    for t in threads:
        t.start()
    level_start = time.time()          # all user threads exist · the clock starts now
    stop_at = level_start + warmup_s + measure_s
    start_gate.set()
    while any(t.is_alive() for t in threads):
        time.sleep(1.0)
        el = time.time() - level_start
        with lock:
            sent, errs = counters["sent"], counters["errors"]
        phase = "warmup" if el < warmup_s else ("measure" if el < warmup_s + measure_s else "drain")
        print(f"\r  {config} N={n:<3} run={run} {phase:<7} {el:5.1f}s sent={sent} errors={errs}",
              end="", flush=True)
        if progress:
            progress.update(config=config, n=n, run=run, phase=phase, elapsed_s=round(el, 1),
                            sent=sent, errors=errs)
    print()
    return level_start


# ---------------------------------------------------------------- statistics
def percentile(xs: list[int], q: float) -> int | None:
    """Nearest-rank: sorted xs → xs[ceil(q * len(xs)) - 1]."""
    if not xs:
        return None
    s = sorted(xs)
    return s[max(0, math.ceil(q * len(s)) - 1)]


def is_error(r: dict[str, Any]) -> bool:
    return r.get("error") is not None or r.get("status") != 200 or not r.get("t_end")


def level_stats(rows: list[dict[str, Any]], warmup_s: float = WARMUP_S, measure_s: float = MEASURE_S,
                slo_p95_ms: int = SLO_P95_MS) -> dict[str, Any]:
    """Stats of one (config, n, run) from its raw lines, exactly as hw_checker defines them."""
    level_start = min(parse_ms(r["level_start"]) for r in rows)
    lo, hi = level_start + int(warmup_s * 1000), level_start + int(measure_s * 1000) + int(warmup_s * 1000)
    counted = [r for r in rows if lo <= parse_ms(r["t_start"]) < hi]
    errors = sum(1 for r in counted if is_error(r))
    lat = [parse_ms(r["t_end"]) - parse_ms(r["t_start"]) for r in counted if not is_error(r)]
    requests = len(counted)
    p95 = percentile(lat, 0.95)
    err_pct = round(errors * 100.0 / requests, 4) if requests else 100.0
    ok = requests > 0 and p95 is not None and p95 <= slo_p95_ms and errors * 100 < SLO_ERROR_PCT * requests
    return {
        "n": rows[0]["n"],
        "run": rows[0]["run"],
        "requests": requests,
        "errors": errors,
        "error_rate_pct": err_pct,
        "throughput_rps": round(len(lat) / measure_s, 4),
        "p95_ms": p95,
        "pass": bool(ok),
    }


def summarize_config(raw: list[dict[str, Any]], config: str, **kw: Any) -> dict[str, Any] | None:
    groups: dict[tuple[int, int], list[dict[str, Any]]] = {}
    for r in raw:
        if r.get("config") == config:
            groups.setdefault((int(r["n"]), int(r["run"])), []).append(r)
    if not groups:
        return None
    levels = [level_stats(groups[k], **kw) for k in sorted(groups, key=lambda k: (k[0], k[1]))]
    first = {}
    for lv in levels:                       # hw_checker uses the first run of every level
        first.setdefault(lv["n"], lv)
    capacity = max((lv["n"] for lv in first.values() if lv["pass"]), default=0)
    return {"capacity": capacity, "levels": levels}


def summarize(raw_path: Path, summary_path: Path, configs: Iterable[str] = ("c1", "c2", "c3"),
              slo_p95_ms: int = SLO_P95_MS, warmup_s: float = WARMUP_S,
              measure_s: float = MEASURE_S) -> dict[str, Any]:
    """Recomputes c1/c2/c3 of ``summary.json`` from the raw file; keeps other keys (failover)."""
    raw = read_raw(raw_path)
    summary: dict[str, Any] = {}
    if summary_path.is_file():
        try:
            summary = json.loads(summary_path.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            summary = {}
    summary["tag"] = TAG
    summary["slo"] = {"p95_latency_ms": slo_p95_ms, "error_rate_pct_lt": SLO_ERROR_PCT}
    for cfg in configs:
        s = summarize_config(raw, cfg, slo_p95_ms=slo_p95_ms, warmup_s=warmup_s, measure_s=measure_s)
        if s is not None:
            summary[cfg] = s
    summary_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = summary_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, summary_path)
    return summary


# ---------------------------------------------------------------- main
def check_nginx(url: str, api_key: str) -> None:
    """Fails early when NGINX :8080 is not up (``/lb/health`` from nginx/gpu/*.conf)."""
    u = urlsplit(url)
    try:
        c = http.client.HTTPConnection(u.hostname or "127.0.0.1", u.port or 80, timeout=5)
        c.request("GET", "/lb/health", headers={"Authorization": f"Bearer {api_key}"})
        r = c.getresponse()
        r.read()
        c.close()
    except OSError as exc:
        raise SystemExit(f"NGINX at {u.netloc} is not reachable: {exc}")
    if r.status >= 500:
        raise SystemExit(f"NGINX /lb/health answered {r.status}")


def main(argv: list[str] | None = None) -> int:
    rd = results_dir()
    ap = argparse.ArgumentParser(description="BloodCount closed-loop load generator (track A · C3)")
    ap.add_argument("--config", choices=("c1", "c2", "c3"), help="serving setup now behind NGINX")
    ap.add_argument("--hidden-dir", type=Path, default=Path(os.environ.get("HIDDEN_DIR", "~/hidden_eval")),
                    help="hidden_eval/ folder with the images (default HIDDEN_DIR or ~/hidden_eval)")
    ap.add_argument("--manifest", type=Path, default=None, help="manifest.csv (default <hidden-dir>/manifest.csv)")
    ap.add_argument("--nonce", default=os.environ.get("HW_NONCE", ""), help="track A nonce (default HW_NONCE)")
    ap.add_argument("--url", default=os.environ.get("LOADGEN_URL", DEFAULT_URL))
    ap.add_argument("--api-key", default=os.environ.get("AI_API_KEY", ""))
    ap.add_argument("--levels", default=",".join(map(str, LEVELS)), help="comma list of N (default protocol)")
    ap.add_argument("--warmup", type=float, default=WARMUP_S)
    ap.add_argument("--measure", type=float, default=MEASURE_S)
    ap.add_argument("--timeout", type=float, default=TIMEOUT_S)
    ap.add_argument("--slo-p95-ms", type=int, default=SLO_P95_MS)
    ap.add_argument("--pause", type=float, default=2.0, help="seconds between levels (default 2)")
    ap.add_argument("--raw", type=Path, default=rd / "serving" / "loadgen_raw.jsonl")
    ap.add_argument("--summary", type=Path, default=rd / "serving" / "summary.json")
    ap.add_argument("--status-file", type=Path, default=None, help="live JSON progress for the dashboard")
    ap.add_argument("--no-verify", action="store_true", help="skip the sha256 check against manifest.csv")
    ap.add_argument("--no-stop-rule", action="store_true", help="run every level (debug only)")
    ap.add_argument("--summarize-only", action="store_true", help="only recompute summary.json from --raw")
    ap.add_argument("--allow-foreign-nonce", action="store_true",
                    help="ซ้อมด้วย nonce ปลอม (ห้ามใช้บนเครื่องที่เช่า)")
    a = ap.parse_args(argv)

    if a.summarize_only:
        s = summarize(a.raw, a.summary, slo_p95_ms=a.slo_p95_ms, warmup_s=a.warmup, measure_s=a.measure)
        print(json.dumps({k: (v["capacity"] if isinstance(v, dict) and "capacity" in v else v)
                          for k, v in s.items()}, ensure_ascii=False))
        return 0
    if not a.config:
        ap.error("--config is required (c1 · c2 · c3)")
    if not a.nonce:
        ap.error("--nonce or HW_NONCE is required (ORDER comes from the nonce)")
    if not a.allow_foreign_nonce:
        check_nonce(a.nonce)
    if not a.api_key:
        ap.error("--api-key or AI_API_KEY is required")
    if urlsplit(a.url).hostname not in ("127.0.0.1", "localhost"):
        print("warning: the protocol requires http://127.0.0.1:8080", file=sys.stderr)
    levels = [int(x) for x in a.levels.split(",") if x.strip()]

    items = load_items(a.hidden_dir, a.manifest, a.nonce, verify=not a.no_verify)
    print(f"{TAG} · {a.config} · {len(items)} items in ORDER · levels {levels} · "
          f"warm-up {a.warmup:g}s + measure {a.measure:g}s · SLO p95 <= {a.slo_p95_ms} ms, error < 1%")
    check_nginx(a.url, a.api_key)

    raw_before = read_raw(a.raw)
    writer = RawWriter(a.raw)
    progress = Progress(a.status_file)
    fails_in_row = 0
    try:
        for n in levels:
            run = next_run(raw_before, a.config, n)
            run_level(a.config, n, run, items, a.url, a.api_key, writer, a.warmup, a.measure,
                      a.timeout, progress=progress)
            raw_now = [r for r in read_raw(a.raw)
                       if r.get("config") == a.config and r.get("n") == n and r.get("run") == run]
            st = level_stats(raw_now, a.warmup, a.measure, a.slo_p95_ms) if raw_now else None
            if st is None:
                st = {"n": n, "run": run, "requests": 0, "errors": 0, "error_rate_pct": 100.0,
                      "throughput_rps": 0.0, "p95_ms": None, "pass": False}
            print(f"  → N={n} run={run} requests={st['requests']} p95={st['p95_ms']} ms "
                  f"error={st['error_rate_pct']}% rps={st['throughput_rps']} "
                  f"{'PASS' if st['pass'] else 'FAIL'}")
            progress.update(config=a.config, n=n, run=run, phase="done", last_level=st)
            fails_in_row = 0 if st["pass"] else fails_in_row + 1
            if fails_in_row >= STOP_AFTER_FAILS and not a.no_stop_rule:
                print(f"  stop rule: {STOP_AFTER_FAILS} levels in a row failed the SLO")
                break
            if a.pause > 0 and n != levels[-1]:
                time.sleep(a.pause)
    except KeyboardInterrupt:
        print("\ninterrupted · the raw lines written so far are kept", file=sys.stderr)
    finally:
        writer.close()

    s = summarize(a.raw, a.summary, slo_p95_ms=a.slo_p95_ms, warmup_s=a.warmup, measure_s=a.measure)
    print(f"{a.config} capacity = {s.get(a.config, {}).get('capacity', 0)} · summary → {a.summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
