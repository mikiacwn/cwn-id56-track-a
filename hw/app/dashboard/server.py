#!/usr/bin/env python3
"""Live Training Dashboard · เว็บเซิร์ฟเวอร์บน "เครื่องเรา" (stdlib เท่านั้น · พอร์ตจาก track B ปรับให้แทร็ก A)

  GET /            index.html (1280 × 720)
  GET /vast.jpg    latest blurred Vast.ai Instances screenshot written by capture.py (static/vast.jpg)
  GET /api/state   proxy to the rented machine's remote_agent.py through the SSH tunnel (REMOTE_STATE_URL)

  ssh -N -L 8090:127.0.0.1:8090 -p <port> root@<host> &
  python3 dashboard/server.py            # http://127.0.0.1:8095/
  python3 dashboard/server.py --demo     # fake data, no tunnel (layout check)
"""
from __future__ import annotations

import argparse
import json
import math
import os
import time
import urllib.request
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
STATIC = HERE / "static"
REMOTE = os.environ.get("REMOTE_STATE_URL", "http://127.0.0.1:8090/state")
DEMO = False


def demo_state() -> dict:
    """ข้อมูลปลอมรูปแบบเดียวกับ remote_agent.py (ใช้ตรวจหน้าตา · ไม่ใช่ผลจริง)"""
    t = time.time()
    spe = 8                                                    # 255 ภาพ ÷ batch 32 → 8 step ต่อ epoch
    steps = int((t % 900) / 0.5) + 30
    train = [{"step": s, "epoch": s // spe + 1, "loss": 2.4 * math.exp(-s / 500) + 0.9 + 0.08 * math.sin(s / 3)}
             for s in range(1, steps)]
    val = [{"epoch": e, "step": e * spe, "val_loss": 1.6 * math.exp(-e / 60) + 1.0,
            "val_metric": min(0.93, 0.35 + 0.6 * (1 - math.exp(-e / 25)))} for e in range(1, steps // spe + 1)]
    last = train[-1]
    done = int(t / 2) % 37
    return {"utc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "tag": "hw-56a-3725t0",
            "nonce": "demo", "phase": "train", "evidence_sha": "abc1234",
            "gpus": [{"index": i, "name": "NVIDIA GeForce RTX 3090", "util": (78 + 15 * math.sin(t / 7)) if i == 0 else 0.0,
                      "mem_used": 9100.0 if i == 0 else 3.0, "mem_total": 24576.0, "power": 310.0 if i == 0 else 22.0,
                      "temp": 63.0 if i == 0 else 31.0} for i in (0, 1)],
            "train": train, "val": val,
            "last_train": {"ts_utc": "", "step": str(last["step"]), "epoch": str(last["epoch"]),
                           "train_loss": f"{last['loss']:.5f}", "lr": "0.0083", "gpu_mem_mb": "9100.0"},
            "config": {"epochs_planned": 300, "epochs_after_budget_fit": None, "conf_threshold": None},
            "eval": {"total": 36, "val_total": 73, "files": {
                "baseline": {"done": 36, "errors": 0, "upstreams": {"127.0.0.1:8101": 9, "127.0.0.1:8102": 9,
                                                                    "127.0.0.1:8201": 9, "127.0.0.1:8202": 9}, "exists": True},
                "trained": {"done": done, "errors": 0, "upstreams": {"127.0.0.1:8103": done // 2,
                                                                     "127.0.0.1:8203": done - done // 2}, "exists": True},
                "val_baseline": {"done": 73, "errors": 0, "upstreams": {}, "exists": True},
                "val_trained": {"done": 73, "errors": 0, "upstreams": {}, "exists": True}}},
            "serving": {}}


class H(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            self._send(200, (HERE / "index.html").read_bytes(), "text/html; charset=utf-8")
        elif path == "/vast.jpg":
            p = STATIC / "vast.jpg"
            if p.exists():
                self._send(200, p.read_bytes(), "image/jpeg")
            else:
                self._send(404, b"", "image/jpeg")
        elif path == "/api/state":
            if DEMO:
                self._send(200, json.dumps(demo_state()).encode(), "application/json")
                return
            try:
                with urllib.request.urlopen(REMOTE, timeout=4) as r:
                    self._send(200, r.read(), "application/json")
            except Exception as e:  # tunnel down: the page shows it instead of stale numbers
                self._send(502, json.dumps({"error": f"tunnel: {e}"}).encode(), "application/json")
        else:
            self._send(404, b"not found", "text/plain")

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8095)
    ap.add_argument("--demo", action="store_true")
    a = ap.parse_args()
    DEMO = a.demo
    STATIC.mkdir(exist_ok=True)
    print(f"dashboard on http://127.0.0.1:{a.port}/ · state from {'demo data' if DEMO else REMOTE}")
    ThreadingHTTPServer(("127.0.0.1", a.port), H).serve_forever()
