#!/usr/bin/env python3
"""BloodCount · ตัวป้อนงานผ่านเว็บ ระหว่างอัด gpu-load.gif / gpu-failover.gif (รันบนเครื่องเรา · stdlib)

ทำไมต้องมี: หน้า /telemetry แสดงตัวนับของ dispatcher ในเว็บ ไม่ใช่ของ loadgen · ถ้าไม่มีงานไหลผ่านเว็บ ตัวนับจะไม่ขยับ
และกลุ่ม GPU 1 จะไม่เปลี่ยนเป็น down (เว็บรู้ว่า upstream ล่มเมื่อคำขอของเว็บเองล้มเหลว)
- ล็อกอิน staff (ค่าเริ่ม staff1) แล้วส่งชุดละ --batch ภาพ (ค่าเริ่ม fixture base.jpg ไม่ใช้ชุดวัดผลลับ)
  ให้มีงานค้าง (QUEUED/PROCESSING ของหน่วยตัวเอง) ใกล้ --target เสมอ → มีคำขอค้างอยู่บนทุก upstream ตอน kill
- 429 (G6 คิวเต็ม) → รอ Retry-After (สูงสุด --max-backoff วินาที) · ไม่ส่งซ้ำรายการเดิม
- ตั้ง DISPATCHER_WORKERS=16 ใน .env (โหมด GPU) ให้เว็บมีคำขอพร้อมกันพอกระจายถึง 8 upstream

  python3 hw/app/tools/web_feeder.py --duration 120                     # ระหว่างฉาก load
  python3 hw/app/tools/web_feeder.py --duration 100 --target 64         # ระหว่างฉาก failover
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from webclient import PENDING, Web, WebError  # noqa: E402

HW = Path(__file__).resolve().parents[2]
FIXTURE = HW / "test" / "e2e" / "fixtures" / "base.jpg"


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--web", default="http://127.0.0.1:3430")
    ap.add_argument("--user", default="staff1")
    ap.add_argument("--image", type=Path, default=FIXTURE)
    ap.add_argument("--target", type=int, default=64, help="จำนวนงานค้างของหน่วยที่ต้องการรักษาไว้ (G6 รวมทุกหน่วย ≤ 200)")
    ap.add_argument("--batch", type=int, default=16, help="ภาพต่อชุด (G1 ≤ 30)")
    ap.add_argument("--duration", type=float, default=120.0, help="วินาที")
    ap.add_argument("--poll", type=float, default=1.0)
    ap.add_argument("--max-backoff", type=float, default=10.0)
    a = ap.parse_args(argv)
    if not 1 <= a.batch <= 30:
        ap.error("--batch ต้อง 1–30")
    data = a.image.read_bytes()
    ct = "image/png" if a.image.suffix.lower() == ".png" else "image/jpeg"
    w = Web(a.web).login(a.user)
    t_end = time.time() + a.duration
    sent = batches = rejected = 0
    seq = 0
    last_print = 0.0
    while time.time() < t_end:
        try:
            items = w.results()
        except WebError as e:
            if e.status == 401:
                w.login(a.user)
                continue
            raise
        pending = sum(1 for i in items if i["status"] in PENDING)
        done = sum(1 for i in items if i["status"] not in PENDING)
        if pending + a.batch <= a.target:
            files = []
            for _ in range(a.batch):
                seq += 1
                files.append((f"feed-{seq:05d}{a.image.suffix.lower()}", ct, data))
            try:
                w.submit(files)
                sent += a.batch
                batches += 1
                continue
            except WebError as e:
                if e.status == 429:
                    rejected += 1
                    ra = float(e.headers.get("Retry-After", "5") or 5)
                    time.sleep(min(ra, a.max_backoff))
                    continue
                if e.status == 401:
                    w.login(a.user)
                    continue
                raise
        if time.time() - last_print >= 5:
            last_print = time.time()
            print(f"{time.strftime('%H:%M:%S', time.gmtime())}Z pending={pending} done={done} sent={sent} "
                  f"batches={batches} 429={rejected}", flush=True)
        time.sleep(a.poll)
    print(f"[feeder] จบ · ส่ง {sent} ภาพใน {batches} ชุด · ถูก 429 {rejected} ครั้ง")
    return 0


if __name__ == "__main__":
    sys.exit(main())
