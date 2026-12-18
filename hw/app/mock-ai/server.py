"""Mock AI upstream (DESIGN §5, §7 ส่วนที่ 3) — stdlib only. Result comes from the uploaded filename r<rbc>_w<wbc>_p<plt>."""
import json, os, re, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", "8101"))
DELAY = int(os.environ.get("MOCK_DELAY_MS", "200")) / 1000.0
NAME = os.environ.get("HOSTNAME", "mock") + "-" + str(PORT)
FN_RE = re.compile(r"r(\d+)_w(\d+)_p(\d+)")


def parse_filename(multipart: bytes) -> str:
    m = re.search(rb'filename="([^"]*)"', multipart[:4096])
    return m.group(1).decode("utf-8", "replace") if m else ""


def counts_for(name: str):
    m = FN_RE.search(name)
    return tuple(int(x) for x in m.groups()) if m else (12, 1, 1)


def boxes(rbc, wbc, plt):
    out = []
    for cls, n in (("RBC", rbc), ("WBC", wbc), ("Platelets", plt)):
        for i in range(n):
            x = 10 + (i * 23) % 560
            y = 10 + (i * 37) % 420
            out.append({"cls": cls, "conf": 0.9, "xyxy": [x, y, x + 40, y + 40]})
    return out


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *a):
        pass

    def _send(self, code, obj):
        b = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path in ("/health", "/lb/health"):
            return self._send(200, {"status": "ok", "server": NAME})
        self._send(404, {"error": "not found"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(n) if n else b""
        if self.path != "/v1/count":
            return self._send(404, {"error": "not found"})
        name = parse_filename(body)
        if not name:
            return self._send(400, {"error": "no file"})
        time.sleep(DELAY)
        attempt = int(self.headers.get("X-Attempt") or 1)
        low = name.lower()
        if "poison" in low or ("fail2" in low and attempt < 3):
            return self._send(500, {"error": "mock failure", "file": name})
        r, w, p = counts_for(name)
        self._send(200, {
            "server": NAME, "batch_size": 1, "queue_ms": 0.0, "model_ms": DELAY * 1000,
            "raw": {"boxes": boxes(r, w, p), "conf_threshold": 0.25, "imgsz": 640},
            "answer": {"rbc": r, "wbc": w, "plt": p},
        })


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
