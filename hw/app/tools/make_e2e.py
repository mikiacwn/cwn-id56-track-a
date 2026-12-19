#!/usr/bin/env python3
"""BloodCount · ขั้น C1 → results/deploy/E2E.md (รันบนเครื่องเรา · stdlib)

10 รายการแรกของ ORDER (sha256(f"{NONCE}:{id}")) ถูกส่ง "ผ่านเว็บ" (เว็บโหมด GPU → tunnel 18080 → NGINX :8080 ที่เช่า)
แล้วเก็บ request_id · x_upstream (upstream ที่ตอบ) · สถานะ จาก /api/results ของเว็บ ลง E2E.md

  # แบบที่ 1 (แนะนำ): ฉาก gpu-e2e.gif ส่ง 10 ไฟล์ผ่านหน้า /submit เอง แล้วสคริปต์นี้แค่เก็บผล
  python3 hw/app/tools/make_e2e.py --hidden-dir ~/hidden_eval_local
  # แบบที่ 2: ส่งผ่าน API ของเว็บเองเลย (ไม่มี GIF)
  python3 hw/app/tools/make_e2e.py --hidden-dir ~/hidden_eval_local --submit
  # ตรวจ K7 กับ nginx_access.log ที่ดึงมา แล้ว scp E2E.md ขึ้นเครื่องที่เช่า (ให้ recorder บันทึก sha ในช่วง serve)
  python3 hw/app/tools/make_e2e.py ... --access-log /tmp/nginx_access.log --scp root@<host> --ssh-port <port>

ต้องมี: NONCE (env HW_NONCE) · ภาพ 10 ไฟล์แรกของ ORDER บนเครื่องเรา (--hidden-dir) · เว็บ :3430 ในโหมด GPU
"""
from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
APP = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(APP / "ai" / "loadgen"))
import loadgen as lg  # noqa: E402
from webclient import FINAL, Web  # noqa: E402

GROUP = {"81": "GPU0", "82": "GPU1"}


def group_of(addr: str | None) -> str | None:
    m = re.search(r":(\d{4})$", addr or "")
    return GROUP.get(m.group(1)[:2]) if m else None


def parse_access(path: Path) -> dict[str, list[str]]:
    out = {}
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        f = line.split("|")
        if len(f) >= 9:
            out[f[0]] = f
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--web", default="http://127.0.0.1:3430")
    ap.add_argument("--user", default="staff1")
    ap.add_argument("--hidden-dir", type=Path, default=Path(os.environ.get("HIDDEN_DIR", "~/hidden_eval")))
    ap.add_argument("--nonce", default=os.environ.get("HW_NONCE") or os.environ.get("NONCE"))
    ap.add_argument("--allow-foreign-nonce", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("--n", type=int, default=10)
    ap.add_argument("--submit", action="store_true", help="ส่ง 10 รายการผ่าน API ของเว็บเอง (ค่าเริ่ม: เก็บผลที่ส่งไว้แล้ว)")
    ap.add_argument("--wait", type=float, default=180.0, help="รอสถานะสุดท้ายนานสุด (วินาที)")
    ap.add_argument("--access-log", type=Path, help="nginx_access.log (สำเนา) ไว้ตรวจ request_id 1:1")
    ap.add_argument("--out", type=Path, default=lg.results_dir() / "deploy" / "E2E.md")
    ap.add_argument("--instance-id", default=os.environ.get("VAST_INSTANCE_ID", ""))
    ap.add_argument("--scp", help="user@host ของเครื่องที่เช่า → ~/hw/results/deploy/E2E.md")
    ap.add_argument("--ssh-port", default=os.environ.get("RENTED_SSH_PORT", "22"))
    ap.add_argument("--remote-path", default="~/hw/results/deploy/E2E.md")
    a = ap.parse_args(argv)
    if not a.nonce:
        ap.error("ต้องมี --nonce หรือ env HW_NONCE")
    if not a.allow_foreign_nonce:
        lg.check_nonce(a.nonce)
    items = lg.load_items(a.hidden_dir, None, a.nonce)[: a.n]
    names = [it.filename for it in items]

    w = Web(a.web).login(a.user)
    t_submit = None
    if a.submit:
        t_submit = dt.datetime.now(dt.timezone.utc)
        r = w.submit([(it.filename, it.content_type, it.data) for it in items])
        print(f"[e2e] ส่ง {r['size']} รายการ batch {r['batch_id']}")
    deadline = time.time() + a.wait
    while True:
        rows = w.results()                       # ใหม่สุดก่อน (created_at DESC)
        latest = {}
        for r in rows:
            if r["filename"] in names and r["filename"] not in latest:
                latest[r["filename"]] = r
        missing = [n for n in names if n not in latest]
        pending = [n for n in names if n in latest and latest[n]["status"] not in FINAL]
        if not missing and not pending:
            break
        if time.time() > deadline:
            sys.exit(f"[e2e] หมดเวลา: ไม่พบ {missing} · ยังไม่จบ {pending}")
        time.sleep(1.0)

    access = parse_access(a.access_log) if a.access_log else None
    lines, groups, problems = [], set(), []
    for k, it in enumerate(items, 1):
        r = latest[it.filename]
        g = group_of(r.get("upstream"))
        if g:
            groups.add(g)
        mark = ""
        if access is not None:
            f = access.get(r.get("request_id") or "")
            if not f:
                mark = " ✗ ไม่พบใน log"
                problems.append(f"{it.id}: request_id ไม่พบใน nginx_access.log")
            elif f[2].split(",")[-1].strip() != (r.get("upstream") or ""):
                mark = f" ✗ log={f[2]}"
                problems.append(f"{it.id}: upstream ใน log ไม่ตรง")
            else:
                mark = " ✓"
        lines.append(f"| {k} | `{it.id}` | {it.filename} | {r['status']} | `{r.get('request_id') or '—'}`{mark} | "
                     f"`{r.get('upstream') or '—'}` | {g or '—'} | {r.get('rbc')} / {r.get('wbc')} / {r.get('plt')} |")
    if groups != {"GPU0", "GPU1"}:
        problems.append(f"upstream มีแค่กลุ่ม {sorted(groups)} (ต้องมีทั้ง GPU0 และ GPU1)")

    now = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    md = [f"# E2E · เว็บโหมด GPU → NGINX → ระบบแบบที่ 3 ({lg.TAG})", "",
          f"- เวลาเก็บผล (UTC): {now}" + (f" · ส่งผ่าน API เมื่อ {t_submit:%Y-%m-%dT%H:%M:%SZ}" if t_submit else
                                          " · ส่งผ่านหน้า /submit ในฉาก `evidence/gif/gpu-e2e.gif`"),
          f"- instance id ของ Vast.ai: {a.instance_id or '(ไม่ได้ระบุ)'}",
          f"- เส้นทาง: เว็บ :3430 (AI_MODE=gpu) → SSH tunnel 127.0.0.1:18080 → NGINX :8080 → upstream 8101–8104 / 8201–8204",
          f"- รายการ: {a.n} รายการแรกของ ORDER = sort(id, key=sha256(f\"{{NONCE}}:{{id}}\")) · ผู้ส่ง {a.user}",
          "- `request_id` = header X-Request-Id ที่ NGINX ใส่ (= ช่องแรกของ nginx_access.log) · `x_upstream` = upstream ที่ตอบ",
          "", "| # | id | ไฟล์ | สถานะ | request_id | x_upstream | กลุ่ม | rbc / wbc / plt |",
          "|---|---|---|---|---|---|---|---|", *lines, "",
          f"กลุ่ม GPU ที่ตอบ: {', '.join(sorted(groups)) or '—'}" +
          ("" if access is None else f" · ตรวจกับ nginx_access.log: {'ผ่านทุกบรรทัด' if not problems else 'มีปัญหา'}"), ""]
    if problems:
        md += ["ปัญหาที่พบ:", *[f"- {p}" for p in problems], ""]
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))
    print(f"[e2e] เขียน {a.out}")
    if a.scp:
        subprocess.run(["scp", "-q", "-P", str(a.ssh_port), str(a.out), f"{a.scp}:{a.remote_path}"], check=True)
        print(f"[e2e] scp → {a.scp}:{a.remote_path}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
