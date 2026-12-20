#!/usr/bin/env python3
"""BloodCount · วิดีโอย้อนตรวจ vast_backcheck.mp4 (README กลาง ขั้นที่ 7 ข้อ 4 · รันบนเครื่องเรา ภายใน 60 นาทีหลังลบเครื่อง)

วิดีโอต่อเนื่อง 1 ไฟล์ ≤ 60 วินาที (Playwright · storage state ของตัวเอง):
  หน้า Billing ของ Vast.ai (เห็นรายการของ instance ป้ายเครื่อง hw-56a-3725t0: เวลาเริ่ม เวลาจบ ยอด) → หน้า Instances ที่ว่าง
- มุมขวาบนมีนาฬิกา UTC (เดินทุก 200 ms) · tag · nonce
- เบลอ: อีเมล · ยอดเงินคงเหลือ (ข้อความที่มีคำ balance/credit) · ข้อความยาวคล้าย key · เลขท้ายบัตร (ทั้งแถว) · ช่อง password
  ยอดของรายการ instance ในหน้า Billing ไม่เบลอ (ต้องเห็นตามโจทย์) · หน้าถูกปิดทึบจนการเบลอรอบแรกเสร็จ
  และเบลอซ้ำทุกครั้งที่ DOM เปลี่ยน (MutationObserver)
- แปลงเป็น MP4 H.264 1280 × 720 (crf 28 · ถ้าเกิน 10 MB ใช้ crf 32)

  python3 hw/app/dashboard/vast_backcheck.py --nonce $HW_NONCE                        # วันจริง
  python3 hw/app/dashboard/vast_backcheck.py --self-test                               # ซ้อมกับหน้าจำลองในเครื่อง
storage state: VAST_STORAGE_STATE (ค่าเริ่ม ~/.config/hw56a/vast_state.json · ห้าม commit) · สร้างด้วย capture.py --login
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
TAG = os.environ.get("STUDENT_TAG", "hw-56a-3725t0")
BILLING_URL = "https://cloud.vast.ai/billing/"
INSTANCES_URL = "https://cloud.vast.ai/instances/"
VIEW = {"width": 1280, "height": 720}
FFMPEG = os.environ.get("FFMPEG") or ("/opt/homebrew/bin/ffmpeg" if Path("/opt/homebrew/bin/ffmpeg").exists() else "ffmpeg")
MAX_BYTES = 10 * 1024 * 1024

INIT_JS = r"""
(cfg) => {
  const email = /[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}/i;
  const key = /\b[A-Za-z0-9_-]{32,}\b/;
  const money = /\$\s?\d[\d,]*(\.\d+)?/;
  const balanceWord = /(balance|credit|available)/i;
  const card = /((visa|mastercard|amex|discover|card)\b.{0,24}(\.{2,}|\*{2,}|x{2,})\s?\d{4}|(\.{3}|\*{4})\s?\d{4}\b)/i;   // บัตร ...1234 → เบลอทั้งแถว
  const css = `.hw-blur,[data-testid*="email" i],[class*="email" i],[class*="balance" i],[class*="credit" i],
    [class*="api-key" i],[class*="apikey" i],[class*="account-menu" i],input[type="password"]{filter:blur(8px)!important}
    #hw-overlay{position:fixed;top:6px;right:8px;z-index:2147483647;background:rgba(0,0,0,.78);color:#fff;
    font:600 14px/1.35 ui-monospace,Menlo,monospace;padding:6px 10px;border-radius:6px;pointer-events:none;text-align:right}
    #hw-cover{position:fixed;inset:0;background:#111;z-index:2147483646}`;
  function blur() {
    let n = 0;
    const w = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
    while (w.nextNode()) {
      const t = w.currentNode.nodeValue || ""; const e = w.currentNode.parentElement;
      if (!t.trim() || !e || e.closest("#hw-overlay")) continue;
      const ctx = ((e.parentElement && e.parentElement.textContent) || t).slice(0, 200);
      if (card.test(t)) {
        const row = e.closest("tr,[role=row]") || e;
        if (!row.classList.contains("hw-blur")) { row.classList.add("hw-blur"); n++; }
        continue;
      }
      if (email.test(t) || key.test(t) || (money.test(ctx) && balanceWord.test(ctx) && (money.test(t) || balanceWord.test(t)))) {
        if (!e.classList.contains("hw-blur")) { e.classList.add("hw-blur"); n++; }
      }
    }
    document.querySelectorAll("input").forEach(i => { if (email.test(i.value) || key.test(i.value)) i.classList.add("hw-blur"); });
    return n;
  }
  function setup() {
    if (document.getElementById("hw-overlay")) return;
    const st = document.createElement("style"); st.textContent = css; document.head.appendChild(st);
    const cover = document.createElement("div"); cover.id = "hw-cover"; document.body.appendChild(cover);
    const ov = document.createElement("div"); ov.id = "hw-overlay"; document.body.appendChild(ov);
    const tick = () => { ov.textContent = ""; const d = new Date().toISOString().replace("T", " ").slice(0, 19) + " UTC";
      ov.append(d, document.createElement("br"), `${cfg.tag} · nonce ${cfg.nonce}`); };
    tick(); setInterval(tick, 200);
    blur();
    new MutationObserver(() => blur()).observe(document.body, {subtree: true, childList: true, characterData: true});
    setTimeout(() => { blur(); cover.remove(); }, 400);
  }
  if (document.body) setup(); else document.addEventListener("DOMContentLoaded", setup);
}
"""

SELFTEST_BILLING = """<!doctype html><html><body style="font:16px sans-serif;padding:40px">
<div class="account-menu">student@example.com</div><h1>Billing</h1><p>Balance: $123.45 credit</p>
<table border=1 cellpadding=6><tr><th>Instance</th><th>Label</th><th>Start</th><th>End</th><th>Charge</th></tr>
<tr><td>12345678</td><td>hw-56a-3725t0</td><td>2026-12-20 02:00</td><td>2026-12-20 06:10</td><td>$1.62</td></tr></table>
<p>API key: abcdefghijklmnopqrstuvwxyz0123456789ABCDEF</p></body></html>"""
SELFTEST_INSTANCES = """<!doctype html><html><body style="font:16px sans-serif;padding:40px">
<div class="account-menu">student@example.com</div><h1>Instances</h1><p>No instances</p></body></html>"""


def to_mp4(webm: Path, out: Path, skip: float, max_s: float) -> tuple[float, int]:
    for crf in (28, 32, 35):
        subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", f"{skip:.2f}", "-t", f"{max_s:.2f}", "-i", str(webm),
                        "-vf", "scale=1280:720", "-c:v", "libx264", "-crf", str(crf), "-preset", "slow",
                        "-pix_fmt", "yuv420p", "-movflags", "+faststart", str(out)], check=True)
        if out.stat().st_size <= MAX_BYTES:
            break
    dur = float(subprocess.run([FFMPEG.replace("ffmpeg", "ffprobe"), "-v", "error", "-show_entries", "format=duration",
                                "-of", "csv=p=0", str(out)], capture_output=True, text=True, check=True).stdout)
    return dur, out.stat().st_size


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--nonce", default=os.environ.get("HW_NONCE") or os.environ.get("NONCE"))
    ap.add_argument("--storage-state", default=os.environ.get("VAST_STORAGE_STATE", "~/.config/hw56a/vast_state.json"))
    ap.add_argument("--billing-url", default=BILLING_URL)
    ap.add_argument("--instances-url", default=INSTANCES_URL)
    ap.add_argument("--billing-seconds", type=float, default=30.0)
    ap.add_argument("--instances-seconds", type=float, default=18.0)
    ap.add_argument("--find", default=TAG, help="ข้อความที่ต้องเลื่อนให้เห็นในหน้า Billing (ป้ายเครื่องหรือ instance id)")
    ap.add_argument("--out", type=Path, default=HERE / "out" / "vast_backcheck.mp4")
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--self-test", action="store_true", help="ใช้หน้าจำลองในเครื่อง ไม่ต้องมี storage state")
    a = ap.parse_args(argv)

    tmp = Path(tempfile.mkdtemp(prefix="vast-backcheck-"))
    try:
        state = None
        if a.self_test:
            (tmp / "billing.html").write_text(SELFTEST_BILLING)
            (tmp / "instances.html").write_text(SELFTEST_INSTANCES)
            a.billing_url, a.instances_url = (tmp / "billing.html").as_uri(), (tmp / "instances.html").as_uri()
            a.nonce = a.nonce or "selftest0000"
            a.billing_seconds, a.instances_seconds = 5.0, 4.0
            a.out = tmp / "selftest.mp4" if a.out == HERE / "out" / "vast_backcheck.mp4" else a.out
        else:
            state = Path(a.storage_state).expanduser()
            if not state.exists():
                sys.exit(f"ไม่พบ {state} · รัน capture.py --login ก่อน")
            if not a.nonce:
                ap.error("ต้องมี --nonce หรือ HW_NONCE")
        if a.billing_seconds + a.instances_seconds > 58:
            ap.error("รวมต้อง ≤ 58 วินาที (วิดีโอ ≤ 60 วินาที)")
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch(headless=not a.headed)
            ctx = b.new_context(viewport=VIEW, record_video_dir=str(tmp), record_video_size=VIEW,
                                storage_state=str(state) if state else None)
            ctx.add_init_script(f"({INIT_JS})({{tag: {TAG!r}, nonce: {a.nonce!r}}})")
            page = ctx.new_page()
            import time
            t_rec = time.time()
            page.goto(a.billing_url, wait_until="domcontentloaded")
            try:
                page.wait_for_load_state("networkidle", timeout=10000)
            except Exception:
                pass
            t_shown = time.time()
            try:
                page.get_by_text(a.find).first.scroll_into_view_if_needed(timeout=5000)
                print(f"[backcheck] พบ {a.find!r} ในหน้า Billing")
            except Exception:
                print(f"[backcheck] ⚠ ไม่พบ {a.find!r} ในหน้า Billing (ตรวจวิดีโอด้วยตา · อาจต้องเลือกช่วงวันที่)")
            page.wait_for_timeout(int(a.billing_seconds * 1000))
            page.goto(a.instances_url, wait_until="domcontentloaded")
            try:
                page.wait_for_load_state("networkidle", timeout=10000)
            except Exception:
                pass
            page.wait_for_timeout(int(a.instances_seconds * 1000))
            n_blur = page.evaluate("document.querySelectorAll('.hw-blur').length")
            video = page.video
            ctx.close()
            webm = Path(video.path())
            b.close()
        a.out.parent.mkdir(parents=True, exist_ok=True)
        skip = max(0.0, t_shown - t_rec - 0.2)
        dur, size = to_mp4(webm, a.out, skip, 59.5)
        print(f"[backcheck] {a.out} · {dur:.1f} s · {size / 1024:.0f} KB · หน้า Instances เบลอ {n_blur} จุด")
        if a.self_test:
            frame = tmp / "frame.png"
            subprocess.run([FFMPEG, "-v", "error", "-y", "-ss", "2", "-i", str(a.out), "-frames:v", "1", str(frame)], check=True)
            keep = HERE / "out" / "selftest_frame.png"
            keep.parent.mkdir(exist_ok=True)
            shutil.copy2(frame, keep)
            ok = dur <= 60 and size <= MAX_BYTES
            print(f"[self-test] {'ผ่าน' if ok else 'ไม่ผ่าน'} · ดูภาพตัวอย่าง {keep}")
            return 0 if ok else 1
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
