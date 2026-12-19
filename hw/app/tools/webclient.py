"""BloodCount · ตัวเรียกเว็บ (stdlib เท่านั้น) ใช้ร่วมกันโดย web_feeder.py และ make_e2e.py

ใช้ API เดียวกับหน้าเว็บ: POST /api/login (cookie bc_session) · POST /api/submit (multipart · ทุก field ที่เป็นไฟล์
+ field urgent) · GET /api/results · POST /api/test/reset (ต้อง ENABLE_TEST_API=1 + X-Test-Key)
รหัสผ่านและ test key เป็นค่าสาธารณะของโหมดจำลองตาม README กลาง ไม่ใช่ความลับ
"""
from __future__ import annotations

import http.cookiejar
import json
import os
import urllib.error
import urllib.request
import uuid

BASE = os.environ.get("WEB_URL", "http://127.0.0.1:3430")
PASSWORD = os.environ.get("HW_PASSWORD", "Hw-test-pass")
TEST_KEY = os.environ.get("TEST_KEY", "hw-test-key")
FINAL = ("OK", "WARN", "ALERT", "INVALID", "ERROR")
PENDING = ("QUEUED", "PROCESSING")


class WebError(RuntimeError):
    def __init__(self, status: int, body: dict | str, headers=None):
        super().__init__(f"HTTP {status}: {body}")
        self.status, self.body, self.headers = status, body, headers or {}


class Web:
    def __init__(self, base: str = BASE, timeout: float = 30.0):
        self.base = base.rstrip("/")
        self.timeout = timeout
        self.jar = http.cookiejar.CookieJar()
        self.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.jar))

    def _req(self, method: str, path: str, data: bytes | None = None, headers: dict | None = None):
        req = urllib.request.Request(self.base + path, data=data, method=method, headers=headers or {})
        try:
            with self.op.open(req, timeout=self.timeout) as r:
                body = r.read()
                return r.status, dict(r.headers), body
        except urllib.error.HTTPError as e:
            body = e.read()
            try:
                parsed = json.loads(body)
            except ValueError:
                parsed = body.decode("utf-8", "replace")[:300]
            raise WebError(e.code, parsed, dict(e.headers)) from None

    def login(self, user: str, password: str = PASSWORD) -> "Web":
        self._req("POST", "/api/login", json.dumps({"username": user, "password": password}).encode(),
                  {"Content-Type": "application/json"})
        if not any(c.name == "bc_session" for c in self.jar):
            raise RuntimeError(f"login {user}: ไม่ได้ cookie bc_session")
        return self

    def submit(self, files: list[tuple[str, str, bytes]], urgent: bool = False) -> dict:
        """files = [(filename, content_type, data)] · คืน JSON ของ /api/submit (201)"""
        b = uuid.uuid4().hex
        parts = []
        for i, (name, ct, data) in enumerate(files):
            parts.append(f'--{b}\r\nContent-Disposition: form-data; name="files"; filename="{name}"\r\n'
                         f"Content-Type: {ct}\r\n\r\n".encode() + data + b"\r\n")
        parts.append(f'--{b}\r\nContent-Disposition: form-data; name="urgent"\r\n\r\n'
                     f'{"true" if urgent else "false"}\r\n'.encode())
        parts.append(f"--{b}--\r\n".encode())
        _, _, body = self._req("POST", "/api/submit", b"".join(parts),
                               {"Content-Type": f"multipart/form-data; boundary={b}"})
        return json.loads(body)

    def results(self) -> list[dict]:
        _, _, body = self._req("GET", "/api/results")
        return json.loads(body)["items"]

    def reset(self, test_key: str = TEST_KEY) -> dict:
        _, _, body = self._req("POST", "/api/test/reset", b"{}",
                               {"Content-Type": "application/json", "X-Test-Key": test_key})
        return json.loads(body or b"{}")
