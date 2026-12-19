#!/usr/bin/env python3
"""BloodCount · C2 · วัด Baseline และโมเดลที่เทรนบนชุดวัดผลลับ (36 ภาพ) ผ่าน NGINX :8080 เท่านั้น

ตาม README กลาง "การวัดคุณภาพบนชุดวัดผลลับ" (ตัดสินแล้ว ห้ามเปลี่ยน):
  * ทุกรายการไปที่ http://127.0.0.1:8080/v1/count (NGINX ของแบบที่ 3) ตามลำดับ ORDER · 1 คำขอต่อ 1 รายการ
    · ส่งพร้อมกัน 4 คำขอ · ไม่เรียก upstream ตรง
  * 2 รอบ: baseline (เสิร์ฟ baseline.pt) → baseline_predictions.jsonl · trained (เสิร์ฟ best.pt) → predictions.jsonl
    ใช้ conf_threshold และ imgsz เดียวกันทั้ง 2 รอบ (อ่านจาก results/train/train-config.json)
  * 1 บรรทัดต่อ 1 id ของ manifest.csv ไม่ซ้ำ · รายการที่ไม่สำเร็จ (HTTP ≠ 200 · เกิน 60 วินาที · คำตอบแปลงไม่ได้)
    บันทึก error และ answer = null **ไม่ตัดทิ้ง ไม่ส่งซ้ำ** (เปิด connection ใหม่ทุกคำขอ จึงไม่มีการส่งซ้ำแฝง)

ก่อนส่งรายการลับรายการแรก สคริปต์ตรวจ (preflight) ผ่าน NGINX ว่า upstream เสิร์ฟไฟล์โมเดลที่ถูกต้อง
(baseline.pt / best.pt) ด้วย conf_threshold และ imgsz ตรงกับ train-config.json · ไม่ตรง → หยุดทันที ไม่ส่งรายการใด

ระหว่างรัน เขียนต่อท้ายไฟล์ทีละบรรทัด (Live Training Dashboard อ่านได้) แล้วเขียนใหม่เรียงตาม ORDER ตอนจบ

ใช้บนเครื่องที่เช่า (ช่วง eval):
  export HW_NONCE=... AI_API_KEY=... RESULTS_DIR=/root/hw/results
  MODEL_PATH=.../weights/baseline.pt ai/serve/start_c3.sh && python3 ai/eval/eval_hidden.py --model baseline
  MODEL_PATH=.../weights/best.pt     ai/serve/start_c3.sh && python3 ai/eval/eval_hidden.py --model trained
  python3 ai/eval/eval_hidden.py --check-only          # ตรวจจำนวน · id · schema · answer จาก raw · K7 กับ access log
  python3 ai/eval/eval_hidden.py --dry-run             # self-test บน CPU: stub NGINX ในตัว + ชุดลับปลอม ไม่ใช้เครือข่ายนอก
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import http.client
import json
import os
import re
import shutil
import sys
import tempfile
import threading
import time
import uuid
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlsplit

EVAL_DIR = Path(__file__).resolve().parent
APP = EVAL_DIR.parents[1]
sys.path.insert(0, str(EVAL_DIR))
sys.path.insert(0, str(APP / "ai" / "loadgen"))
import eval_val as ev  # noqa: E402  (กติกา R1–R4 · count_answer · ตัวชี้วัด ชุดเดียวกับ validation)
import loadgen as lg  # noqa: E402  (ORDER · manifest · iso_ms · check_nonce)

TAG = ev.TAG
MODELS = {"baseline": ("baseline.pt", "baseline_predictions.jsonl"),
          "trained": ("best.pt", "predictions.jsonl")}
HIDDEN_COUNT = 36          # โจทย์ 9 §2
CONCURRENCY = 4            # ตายตัวตาม README
TIMEOUT_S = 60.0
CLASSES = {"RBC", "WBC", "Platelets"}
KEYS = ("tag", "id", "model", "request_id", "x_upstream", "t_send", "t_recv", "status", "raw", "answer", "error")
RID_RE = re.compile(r"^[0-9a-f]{32}$")
ISO_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{3}Z$")


def results_root(cli: Path | None) -> Path:
    if cli:
        return cli.expanduser()
    env = os.environ.get("RESULTS_DIR") or os.environ.get("HW_RESULTS")
    if env:
        return Path(env).expanduser()
    root = Path("/root/hw/results")
    return root if root.is_dir() else APP / "results"


# ---------------------------------------------------------------- one request (ไม่ลองซ้ำเด็ดขาด)
def _multipart(filename: str, data: bytes, ctype: str) -> tuple[bytes, str]:
    boundary = "----hweval" + uuid.uuid4().hex
    head = (f"--{boundary}\r\nContent-Disposition: form-data; name=\"file\"; filename=\"{filename}\"\r\n"
            f"Content-Type: {ctype}\r\n\r\n").encode()
    return head + data + f"\r\n--{boundary}--\r\n".encode(), f"multipart/form-data; boundary={boundary}"


def validate_raw(raw, thr: float, imgsz: int) -> tuple[dict | None, str | None]:
    """คืน (raw ที่ตัดเหลือ 3 ช่องตาม schema, error) · ตรวจทุกกรอบ conf ≥ 0.10 · ทศนิยม 4 ตำแหน่ง · cls ถูก"""
    if not isinstance(raw, dict) or not isinstance(raw.get("boxes"), list):
        return None, "raw.boxes missing"
    try:
        if ev._thr_key(float(raw["conf_threshold"])) != ev._thr_key(thr):
            return None, f"conf_threshold {raw['conf_threshold']} != {thr}"
        if int(raw["imgsz"]) != int(imgsz):
            return None, f"imgsz {raw['imgsz']} != {imgsz}"
        boxes = []
        for b in raw["boxes"]:
            c = float(b["conf"])
            if b["cls"] not in CLASSES or not (ev.RAW_MIN_CONF <= c <= 1.0) or round(c, 4) != c:
                return None, f"bad box {b}"
            xy = [int(v) for v in b["xyxy"]]
            if len(xy) != 4:
                return None, f"bad xyxy {b}"
            boxes.append({"cls": b["cls"], "conf": c, "xyxy": xy})
    except (KeyError, TypeError, ValueError) as e:
        return None, f"raw schema: {type(e).__name__}: {e}"
    return {"boxes": boxes, "conf_threshold": float(raw["conf_threshold"]), "imgsz": int(raw["imgsz"])}, None


def send_one(url: str, api_key: str, item: lg.Item, thr: float, imgsz: int, timeout: float = TIMEOUT_S) -> dict:
    """POST 1 ครั้งบน connection ใหม่ · ไม่ว่าผลเป็นอย่างไรก็ไม่ส่งซ้ำ"""
    u = urlsplit(url)
    body, ctype = _multipart(item.filename, item.data, item.content_type)
    rec = {"request_id": None, "x_upstream": None, "status": 0, "raw": None, "answer": None, "error": None}
    t0 = time.time()
    rec["t_send"] = lg.iso_ms(t0)
    conn = http.client.HTTPConnection(u.hostname or "127.0.0.1", u.port or 80, timeout=timeout)
    try:
        conn.request("POST", u.path or "/v1/count", body=body, headers={
            "Authorization": f"Bearer {api_key}", "Content-Type": ctype, "Content-Length": str(len(body)),
            "Connection": "close", "X-Attempt": "1", "X-Item-Id": item.id})
        resp = conn.getresponse()
        rec["status"] = resp.status
        rec["request_id"] = resp.getheader("X-Request-Id")
        rec["x_upstream"] = resp.getheader("X-Upstream")
        payload = resp.read()
        t1 = time.time()
        rec["t_recv"] = lg.iso_ms(t1)
        if t1 - t0 > timeout:
            rec["status"], rec["error"] = 0, f"timeout > {timeout:.0f}s"
            return rec
        if resp.status != 200:
            rec["error"] = f"http {resp.status}"
            return rec
        try:
            data = json.loads(payload)
        except ValueError:
            rec["error"] = "response is not JSON"
            return rec
        raw, err = validate_raw(data.get("raw") if isinstance(data, dict) else None, thr, imgsz)
        if err:
            rec["raw"] = data.get("raw") if isinstance(data, dict) else None
            rec["error"] = err
            return rec
        rec["raw"] = raw
        ans = ev.count_answer(raw["boxes"], thr)
        if isinstance(data.get("answer"), dict) and data["answer"] != ans:
            rec["error"] = f"server answer {data['answer']} != recomputed {ans}"
            return rec
        rec["answer"] = ans
    except (TimeoutError, OSError, http.client.HTTPException) as e:
        rec["t_recv"] = lg.iso_ms(time.time())
        rec["status"] = 0
        rec["error"] = f"{'timeout' if 'timed out' in str(e) else 'connection'}: {type(e).__name__}: {e}"[:200]
    finally:
        conn.close()
    return rec


# ---------------------------------------------------------------- preflight ผ่าน NGINX
def preflight(url: str, api_key: str, model_file: str, thr: float, imgsz: int, tries: int = 16,
              strict: bool = True, allow_fake: bool = False) -> dict:
    """GET /health ผ่าน NGINX หลายครั้ง (least_conn กระจายไปหลาย upstream) แล้วตรวจไฟล์โมเดล/threshold/imgsz"""
    u = urlsplit(url)
    seen: dict[str, dict] = {}
    problems = []
    for _ in range(tries):
        c = http.client.HTTPConnection(u.hostname or "127.0.0.1", u.port or 80, timeout=10)
        try:
            c.request("GET", "/health", headers={"Authorization": f"Bearer {api_key}", "Connection": "close"})
            r = c.getresponse()
            body = r.read()
            up = r.getheader("X-Upstream") or "?"
            if r.status != 200:
                problems.append(f"{up}: /health HTTP {r.status}")
                continue
            h = json.loads(body)
            seen[up] = h
        except (OSError, ValueError, http.client.HTTPException) as e:
            problems.append(f"/health: {type(e).__name__}: {e}")
        finally:
            c.close()
    for up, h in seen.items():
        if "model" not in h:
            msg = f"{up}: /health ไม่บอกไฟล์โมเดล (mock?)"
            (problems if strict else []).append(msg)
            if not strict:
                print(f"  warning: {msg}", file=sys.stderr)
            continue
        if h.get("fake") and not allow_fake:
            problems.append(f"{up}: upstream เป็นตัวทำนายปลอม (HW_FAKE_MODEL=1) · ห้ามใช้วัดผลจริง")
        if h.get("model") != model_file:
            problems.append(f"{up}: เสิร์ฟ {h.get('model')} แต่รอบนี้ต้องเป็น {model_file}")
        if ev._thr_key(float(h.get("conf_threshold", -1))) != ev._thr_key(thr):
            problems.append(f"{up}: conf_threshold {h.get('conf_threshold')} != {thr}")
        if int(h.get("imgsz", -1)) != int(imgsz):
            problems.append(f"{up}: imgsz {h.get('imgsz')} != {imgsz}")
    groups = {("gpu1" if ":82" in up else "gpu0") for up in seen}
    if strict and len(groups) < 2:
        problems.append(f"preflight เห็น upstream แค่ {sorted(seen)} · ต้องเห็นทั้ง 2 กลุ่ม GPU (เปิด start_c3.sh ก่อน)")
    if problems:
        raise SystemExit("preflight ไม่ผ่าน · ยังไม่ได้ส่งรายการลับใด:\n  " + "\n  ".join(problems))
    print(f"  preflight ok · {len(seen)} upstream · model {model_file} · conf {thr} · imgsz {imgsz}")
    return seen


# ---------------------------------------------------------------- run one model
def run_model(model: str, items: list[lg.Item], url: str, api_key: str, thr: float, imgsz: int,
              out_path: Path) -> list[dict]:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    lock, done, errs, t0 = threading.Lock(), [0], [0], time.time()
    live = open(out_path, "w", encoding="utf-8")

    def job(item: lg.Item) -> dict:
        r = send_one(url, api_key, item, thr, imgsz)
        line = {"tag": TAG, "id": item.id, "model": model, "request_id": r["request_id"],
                "x_upstream": r["x_upstream"], "t_send": r["t_send"], "t_recv": r.get("t_recv"),
                "status": r["status"], "raw": r["raw"], "answer": r["answer"], "error": r["error"]}
        with lock:
            live.write(json.dumps(line, ensure_ascii=False) + "\n")
            live.flush()
            done[0] += 1
            errs[0] += line["error"] is not None
            print(f"\r  {model}: {done[0]}/{len(items)} · errors {errs[0]} · {time.time() - t0:.1f}s", end="", flush=True)
        return line

    try:
        with ThreadPoolExecutor(max_workers=CONCURRENCY) as ex:   # map ส่งตาม ORDER · ค้างพร้อมกันไม่เกิน 4
            rows = list(ex.map(job, items))
    finally:
        live.close()
        print()
    tmp = out_path.with_suffix(".jsonl.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    os.replace(tmp, out_path)
    return rows


# ---------------------------------------------------------------- check (M3a · M3b · K9 บางส่วน · K7)
def read_jsonl(p: Path) -> list[dict]:
    rows = []
    with open(p, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            if line.strip():
                rows.append(json.loads(line))
    return rows


def check_file(path: Path, model: str, ids: list[str] | None, thr: float | None = None,
               imgsz: int | None = None) -> dict:
    rows = read_jsonl(path)
    problems: list[str] = []
    cnt = Counter(r.get("id") for r in rows)
    dup = [i for i, c in cnt.items() if c > 1]
    if dup:
        problems.append(f"id ซ้ำ {dup[:5]}")
    if ids is not None:
        miss, extra = sorted(set(ids) - set(cnt)), sorted(set(cnt) - set(ids))
        if miss:
            problems.append(f"ขาด {len(miss)} id เช่น {miss[:3]}")
        if extra:
            problems.append(f"เกิน {len(extra)} id ที่ไม่อยู่ใน manifest")
    confs, mismatch = set(), 0
    for r in rows:
        if list(r.keys()) != list(KEYS):
            problems.append(f"{r.get('id')}: ช่อง {list(r.keys())} ≠ {list(KEYS)}")
            continue
        if r["tag"] != TAG or r["model"] != model:
            problems.append(f"{r['id']}: tag/model = {r['tag']}/{r['model']}")
        if not isinstance(r["status"], int):
            problems.append(f"{r['id']}: status ไม่ใช่ integer")
        for k in ("t_send", "t_recv"):
            if r[k] is not None and not ISO_RE.match(r[k]):
                problems.append(f"{r['id']}: {k} {r[k]!r} ไม่ใช่ ISO มิลลิวินาที")
        if r["request_id"] is not None and not RID_RE.match(r["request_id"]):
            problems.append(f"{r['id']}: request_id {r['request_id']!r}")
        if r["status"] == 200 and not r["request_id"]:
            problems.append(f"{r['id']}: status 200 แต่ไม่มี request_id")
        if r["answer"] is None:
            if not r["error"]:
                problems.append(f"{r['id']}: answer null แต่ไม่มี error")
            continue
        if r["error"] is not None:
            problems.append(f"{r['id']}: มีทั้ง answer และ error")
        raw = r["raw"] or {}
        t = float(raw.get("conf_threshold", -1))
        if thr is not None and ev._thr_key(t) != ev._thr_key(thr):
            problems.append(f"{r['id']}: conf_threshold {t} ≠ {thr}")
        if imgsz is not None and raw.get("imgsz") != imgsz:
            problems.append(f"{r['id']}: imgsz {raw.get('imgsz')} ≠ {imgsz}")
        if ev.count_answer(raw.get("boxes") or [], t) != r["answer"]:
            mismatch += 1
        confs.update(b["conf"] for b in raw.get("boxes") or [])
    if len(confs) <= 1 and any(r.get("answer") for r in rows):
        problems.append("conf เป็นค่าคงที่ทั้งไฟล์ (K9)")
    ups = Counter(r.get("x_upstream") for r in rows if r.get("status") == 200)
    groups = Counter("gpu1" if ":82" in (u or "") else "gpu0" for u in ups.elements())
    return {"file": str(path), "lines": len(rows), "errors": sum(1 for r in rows if r.get("error")),
            "raw_answer_mismatch": mismatch, "upstreams": dict(ups), "groups": dict(groups),
            "problems": problems[:20]}


def k7_against_log(rows_by_file: dict[str, list[dict]], log_path: Path) -> list[str]:
    """request_id ทุกตัวพบใน nginx_access.log 1:1 · x_upstream ตรง $upstream_addr · |t_recv − $msec| ≤ 2 s"""
    if not log_path.exists():
        return [f"ไม่พบ {log_path} (ข้ามการตรวจ K7)"]
    log: dict[str, list[list[str]]] = {}
    with open(log_path, encoding="utf-8", errors="replace") as f:
        for line in f:
            p = line.rstrip("\n").split("|")
            if len(p) >= 9:
                log.setdefault(p[0], []).append(p)
    out = []
    for name, rows in rows_by_file.items():
        for r in rows:
            rid = r.get("request_id")
            if not rid:
                continue
            hits = log.get(rid, [])
            if len(hits) != 1:
                out.append(f"{name} {r['id']}: request_id พบใน log {len(hits)} ครั้ง")
                continue
            p = hits[0]
            if (r.get("x_upstream") or "") != p[2]:
                out.append(f"{name} {r['id']}: x_upstream {r.get('x_upstream')!r} ≠ log {p[2]!r}")
            te = lg.parse_ms(r.get("t_recv"))
            if te is not None and abs(te / 1000 - float(p[1])) > 2.0:
                out.append(f"{name} {r['id']}: |t_recv − msec| = {abs(te / 1000 - float(p[1])):.3f}s > 2.0")
    return out


# ---------------------------------------------------------------- config · items
def load_config(results: Path, cli_thr: float | None, cli_imgsz: int | None) -> tuple[float, int]:
    cfg_p = results / "train" / "train-config.json"
    cfg = json.loads(cfg_p.read_text(encoding="utf-8")) if cfg_p.exists() else {}
    thr = cli_thr if cli_thr is not None else cfg.get("conf_threshold")
    imgsz = cli_imgsz if cli_imgsz is not None else cfg.get("image_size")
    if thr is None or imgsz is None:
        raise SystemExit(f"ไม่มี conf_threshold/image_size ใน {cfg_p} · รัน ai/train/select_checkpoint.py ก่อน")
    if cli_thr is not None and cfg.get("conf_threshold") is not None and \
            ev._thr_key(cli_thr) != ev._thr_key(float(cfg["conf_threshold"])):
        raise SystemExit(f"--conf-threshold {cli_thr} ไม่ตรง train-config.json ({cfg['conf_threshold']})")
    return float(thr), int(imgsz)


def ensure_manifest(hidden_dir: Path, qdir: Path) -> list[str]:
    src = hidden_dir / "manifest.csv"
    ids = [r["id"] for r in lg.read_manifest(src)]
    if len(ids) != HIDDEN_COUNT:
        print(f"warning: manifest มี {len(ids)} id (โจทย์ 9 กำหนด {HIDDEN_COUNT})", file=sys.stderr)
    qdir.mkdir(parents=True, exist_ok=True)
    dst = qdir / "manifest.csv"
    if not dst.exists():
        shutil.copyfile(src, dst)
    elif sorted(r["id"] for r in lg.read_manifest(dst)) != sorted(ids):
        raise SystemExit(f"{dst} มี id ไม่ตรงกับ {src} · ตรวจว่าแตก zip ของข้อ 9 ถูกไฟล์")
    return ids


# ---------------------------------------------------------------- self-test (--dry-run)
def _fake_server(port_box: list, model_file: str, thr: float, imgsz: int):
    """stub ที่ทำตัวเหมือน NGINX + upstream: ใส่ X-Request-Id/X-Upstream · เขียน access log รูปแบบ hw"""
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    import random
    log_lines: list[str] = []
    seq = [0]

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *a):
            pass

        def _send(self, code: int, obj: dict) -> None:
            seq[0] += 1
            up = f"127.0.0.1:{8101 + (seq[0] % 4) if seq[0] % 2 else 8201 + (seq[0] % 4)}"
            rid = uuid.uuid4().hex
            b = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b)))
            self.send_header("X-Request-Id", rid)
            self.send_header("X-Upstream", up)
            self.end_headers()
            self.wfile.write(b)
            log_lines.append(f"{rid}|{time.time():.3f}|{up}|0.010|0.011|{code}|{self.command}|{self.path}|{TAG}")

        def do_GET(self):
            self._send(200, {"status": "ok", "model": model_file, "conf_threshold": thr, "imgsz": imgsz})

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)
            body = self.rfile.read(n)
            if b"broken" in body[:400]:
                return self._send(500, {"error": "inference failed"})
            rnd = random.Random(hashlib.sha256(body).hexdigest())
            boxes = [{"cls": rnd.choice(["RBC"] * 8 + ["WBC", "Platelets"]), "conf": round(rnd.uniform(0.1, 0.99), 4),
                      "xyxy": [1, 2, 30, 40]} for _ in range(rnd.randint(5, 20))]
            self._send(200, {"raw": {"boxes": boxes, "conf_threshold": thr, "imgsz": imgsz},
                             "answer": ev.count_answer(boxes, thr)})

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    port_box.append(srv.server_address[1])
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, log_lines


def dry_run() -> int:
    ev.self_test()
    nonce = "abcdefghijkl"
    try:
        lg.check_nonce(nonce)
        raise AssertionError("nonce ของงานอื่นต้องถูกปฏิเสธ")
    except SystemExit:
        pass
    with tempfile.TemporaryDirectory(prefix="evalhidden-") as tmp:
        tmp = Path(tmp)
        hidden = tmp / "hidden_eval"
        hidden.mkdir()
        rows = []
        for i in range(HIDDEN_COUNT):
            iid = hashlib.sha256(f"id{i}".encode()).hexdigest()[:8]
            data = b"\xff\xd8\xff\xe0" + (b"broken" if i == 7 else b"") + os.urandom(200)
            (hidden / f"{iid}.jpg").write_bytes(data)
            rows.append((iid, hashlib.sha256(data).hexdigest()))
        with open(hidden / "manifest.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerow(["id", "sha256"])
            w.writerows(rows)
        items = lg.load_items(hidden, None, nonce)
        assert [it.id for it in items] == lg.order_ids([r[0] for r in rows], nonce)
        res = tmp / "results"
        qdir = res / "quality"
        ids = ensure_manifest(hidden, qdir)
        thr, imgsz = 0.30, 640
        files = {}
        all_log: list[str] = []
        for model, (wfile, out_name) in MODELS.items():
            port: list = []
            srv, log_lines = _fake_server(port, wfile, thr, imgsz)
            url = f"http://127.0.0.1:{port[0]}/v1/count"
            preflight(url, "k", wfile, thr, imgsz, tries=8)
            try:
                preflight(url, "k", "other.pt", thr, imgsz, tries=2)
                raise AssertionError("preflight ต้องหยุดเมื่อโมเดลไม่ตรง")
            except SystemExit:
                pass
            seen_before = len(log_lines)
            got = run_model(model, items, url, "k", thr, imgsz, qdir / out_name)
            assert len(log_lines) - seen_before == HIDDEN_COUNT, "ต้องมี 1 คำขอต่อ 1 รายการพอดี (ไม่ส่งซ้ำ)"
            assert [r["id"] for r in got] == [it.id for it in items], "ไฟล์ต้องเรียงตาม ORDER"
            bad = [r for r in got if r["error"]]
            assert len(bad) == 1 and bad[0]["answer"] is None and bad[0]["status"] == 500, bad
            rep = check_file(qdir / out_name, model, ids, thr, imgsz)
            assert not rep["problems"] and rep["raw_answer_mismatch"] == 0, rep
            files[out_name] = got
            all_log += log_lines
            srv.shutdown()
        logp = res / "serving" / "nginx_access.log"
        logp.parent.mkdir(parents=True)
        logp.write_text("\n".join(all_log) + "\n")
        assert not k7_against_log(files, logp), k7_against_log(files, logp)
        # timeout path: server ที่ไม่ตอบ → status 0 + error · ไม่ส่งซ้ำ
        import socket
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        s.listen(1)
        r = send_one(f"http://127.0.0.1:{s.getsockname()[1]}/v1/count", "k", items[0], thr, imgsz, timeout=1.0)
        assert r["status"] == 0 and r["answer"] is None and "timeout" in r["error"], r
        s.close()
    print(f"[dry-run] ORDER · preflight · 4 in flight · 1 คำขอ/รายการ · error=null answer · schema · K7 → ผ่านทั้งหมด")
    return 0


# ---------------------------------------------------------------- main
def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", choices=sorted(MODELS), action="append",
                    help="baseline หรือ trained (ใส่ครั้งละรุ่น เพราะต้องเปลี่ยนโมเดลที่เสิร์ฟระหว่างรอบ)")
    ap.add_argument("--nonce", default=os.environ.get("HW_NONCE") or os.environ.get("NONCE", ""))
    ap.add_argument("--hidden-dir", type=Path, default=Path(os.environ.get("HIDDEN_DIR", "~/hidden_eval")))
    ap.add_argument("--results", type=Path, default=None, help="ค่าเริ่ม RESULTS_DIR หรือ /root/hw/results")
    ap.add_argument("--url", default=os.environ.get("EVAL_URL", "http://127.0.0.1:8080/v1/count"))
    ap.add_argument("--api-key", default=os.environ.get("AI_API_KEY", ""))
    ap.add_argument("--conf-threshold", type=float, default=None, help="ค่าเริ่ม: จาก train-config.json")
    ap.add_argument("--imgsz", type=int, default=None, help="ค่าเริ่ม: image_size จาก train-config.json")
    ap.add_argument("--force", action="store_true", help="เขียนทับไฟล์เดิม (ใช้เฉพาะรอบที่ไม่เคยจบ)")
    ap.add_argument("--skip-preflight", action="store_true", help="ซ้อมกับ mock เท่านั้น")
    ap.add_argument("--allow-fake", action="store_true", help="ซ้อมกับ HW_FAKE_MODEL=1 เท่านั้น")
    ap.add_argument("--allow-foreign-nonce", action="store_true", help="ซ้อมด้วย nonce ปลอม")
    ap.add_argument("--check-only", action="store_true")
    ap.add_argument("--dry-run", action="store_true", help="self-test บน CPU ไม่ต้องมี NGINX/GPU")
    a = ap.parse_args(argv)
    if a.dry_run:
        return dry_run()

    results = results_root(a.results)
    qdir = results / "quality"
    models = a.model or ["baseline", "trained"]
    hidden = a.hidden_dir.expanduser()
    thr, imgsz = load_config(results, a.conf_threshold, a.imgsz)

    if not a.check_only:
        if urlsplit(a.url).hostname not in ("127.0.0.1", "localhost"):
            raise SystemExit("README: ส่งไปที่ http://127.0.0.1:8080 (NGINX) เท่านั้น")
        if not a.api_key:
            raise SystemExit("ต้องตั้ง AI_API_KEY")
        nonce = a.nonce if a.allow_foreign_nonce else lg.check_nonce(a.nonce)
        ensure_manifest(hidden, qdir)
        items = lg.load_items(hidden, None, nonce)
        for model in models:
            wfile, out_name = MODELS[model]
            out = qdir / out_name
            if out.exists() and out.stat().st_size and not a.force:
                raise SystemExit(f"{out} มีอยู่แล้ว · ห้ามส่งรายการซ้ำ (--force เฉพาะรอบที่ไม่เคยจบ)")
            print(f"{model}: {len(items)} ภาพตาม ORDER · เสิร์ฟ {wfile} · conf {thr} · imgsz {imgsz} · "
                  f"{CONCURRENCY} คำขอพร้อมกัน · {a.url}")
            if not a.skip_preflight:
                preflight(a.url, a.api_key, wfile, thr, imgsz, allow_fake=a.allow_fake)
            run_model(model, items, a.url, a.api_key, thr, imgsz, out)

    ids = None
    for src in (hidden / "manifest.csv", qdir / "manifest.csv"):
        if src.exists():
            ids = [r["id"] for r in lg.read_manifest(src)]
            break
    ok, files = True, {}
    for model in models:
        out = qdir / MODELS[model][1]
        if not out.exists():
            print(f"{out}: ยังไม่มี")
            ok = False
            continue
        rep = check_file(out, model, ids, thr, imgsz)
        files[out.name] = read_jsonl(out)
        rep["answered"] = rep["lines"] - rep["errors"]
        print(json.dumps(rep, ensure_ascii=False))
        ok = ok and not rep["problems"] and rep["raw_answer_mismatch"] == 0
    k7 = k7_against_log(files, results / "serving" / "nginx_access.log")
    for p in k7[:20]:
        print(f"  K7: {p}")
    ok = ok and not [p for p in k7 if not p.startswith("ไม่พบ")]
    print("check:", "PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
