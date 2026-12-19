#!/usr/bin/env python3
"""BloodCount · C4 · ทดสอบ Failover บนแบบที่ 3 (README กลาง "การวัด Serving" → Failover · แทร็ก A)

  * ผู้ใช้ N_f = max(1, ⌊ความจุของ c3 × 0.5⌋) (อ่านจาก summary.json หรือ --n)
  * 90 วินาที ไม่มี warm-up · วินาทีที่ 0 = เวลาเริ่มยิง · closed-loop think time 0 แบบเดียวกับ loadgen.py
    (ผู้ใช้ u ครั้งที่ j ส่ง ORDER[(u + j) % len(ORDER)] · timeout 60 วินาที · ยิงไปที่ NGINX :8080 เท่านั้น)
  * วินาทีที่ 30 (คลาดได้ ±2): `kill -9` process ทั้งหมดของกลุ่ม GPU 1 (พอร์ต 8201–8204) **พร้อมกันในครั้งเดียว**
    (ไม่ใช้ stop.sh เพราะ stop.sh หยุดทีละพอร์ตและรอได้พอร์ตละ 10 วินาที → หลุดช่วง ±2 วินาที / K11)
    หา pid จาก pid file ของ common.sh + /proc (process ที่ฟังพอร์ต 82xx และ server.py --port 82xx) รวม process ลูก
    · ไม่เปิดกลับจนครบ 90 วินาที แล้วเปิดกลับด้วย common.sh (ข้ามได้ด้วย --no-restart)
  * การนับ: error ของคำขอที่ t_start อยู่ใน [0, 30) · [30, 40) · [40, 90) · คำขอที่เริ่มก่อนวินาทีที่ 30
    แต่ยังไม่จบตอนหยุด upstream นับเป็นช่วง [30, 40) · ผ่านเมื่อ error ของ [40, 90) = 0

เขียนลง $RESULTS_DIR/serving/:
  loadgen_raw.jsonl        บรรทัด config "failover" (ต่อท้าย · run = 1, 2, … · hw_checker ใช้ run แรก)
  failover_timeline.json   tag · t0_utc · stop_utc · restart_utc · stopped_upstreams · n_users (+ killed_pids · stop_offset_s)
  summary.json             "failover": n_users · errors_0_30 · errors_30_40 · errors_40_90 · pass (+ requests_*)

  python3 ai/loadgen/failover.py --hidden-dir ~/hidden_eval                  # N_f จาก summary.json
  python3 ai/loadgen/failover.py --hidden-dir ~/hidden_eval --start-at 2026-12-20T09:30:00Z
  python3 ai/loadgen/failover.py --summarize                                 # คำนวณ "failover" ใหม่จากไฟล์ดิบ
  python3 ai/loadgen/failover.py --self-test                                 # กติกานับช่วง + การหา pid
"""
from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import loadgen as lg  # noqa: E402

DURATION_S = 90.0
STOP_AT_S = 30.0
STOP_TOLERANCE_S = 2.0
GPU1_PORTS = (8201, 8202, 8203, 8204)
SERVE_DIR = lg.APP / "ai" / "serve"


# ---------------------------------------------------------------- หา process ของกลุ่ม GPU 1 (Linux /proc)
def _ppid_map() -> dict[int, int]:
    out = {}
    for d in Path("/proc").iterdir() if Path("/proc").is_dir() else []:
        if d.name.isdigit():
            try:
                out[int(d.name)] = int((d / "stat").read_text().rsplit(")", 1)[1].split()[1])
            except (OSError, ValueError, IndexError):
                pass
    return out


def _cmdline(pid: int) -> str:
    try:
        return (Path("/proc") / str(pid) / "cmdline").read_bytes().replace(b"\0", b" ").decode("utf-8", "replace")
    except OSError:
        return ""


def _listen_inodes(ports: set[int]) -> set[str]:
    """inode ของ socket ที่ LISTEN อยู่บนพอร์ตเหล่านี้ (/proc/net/tcp และ tcp6)"""
    inodes = set()
    for f in ("/proc/net/tcp", "/proc/net/tcp6"):
        try:
            lines = Path(f).read_text().splitlines()[1:]
        except OSError:
            continue
        for ln in lines:
            p = ln.split()
            if len(p) > 9 and p[3] == "0A" and int(p[1].rsplit(":", 1)[1], 16) in ports:
                inodes.add(p[9])
    return inodes


def _pids_with_inodes(inodes: set[str]) -> set[int]:
    pids = set()
    if not inodes:
        return pids
    for d in Path("/proc").iterdir():
        if not d.name.isdigit():
            continue
        try:
            for fd in (d / "fd").iterdir():
                try:
                    t = os.readlink(fd)
                except OSError:
                    continue
                if t.startswith("socket:[") and t[8:-1] in inodes:
                    pids.add(int(d.name))
                    break
        except OSError:
            continue
    return pids


def gpu1_pids(ports=GPU1_PORTS, run_dir: Path | None = None) -> list[int]:
    """pid file ของ common.sh + process ที่ฟังพอร์ต + cmdline 'server.py --port 82xx' และลูกทั้งหมด"""
    ports = set(ports)
    roots: set[int] = set()
    if run_dir is not None:
        for p in ports:
            f = run_dir / f"{p}.pid"
            try:
                roots.add(int(f.read_text().strip()))
            except (OSError, ValueError):
                pass
    ppids = _ppid_map()
    me = os.getpid()
    pat = re.compile(r"server\.py\b.*--port[ =](\d+)")
    for pid in ppids:
        m = pat.search(_cmdline(pid))
        if m and int(m.group(1)) in ports:
            roots.add(pid)
    roots |= _pids_with_inodes(_listen_inodes(ports))
    roots = {p for p in roots if p in ppids and p != me}
    children: dict[int, list[int]] = {}
    for pid, pp in ppids.items():
        children.setdefault(pp, []).append(pid)
    out, stack = set(), list(roots)
    while stack:
        p = stack.pop()
        if p in out or p == me:
            continue
        out.add(p)
        stack.extend(children.get(p, []))
    return sorted(out)


def kill_all(pids: list[int]) -> list[int]:
    """SIGKILL ทุก pid ติดกันในลูปเดียว (ไม่รอระหว่างพอร์ต) · คืน pid ที่ส่งสัญญาณสำเร็จ"""
    sent = []
    for p in pids:
        try:
            os.kill(p, signal.SIGKILL)
            sent.append(p)
        except ProcessLookupError:
            pass
        except PermissionError as e:
            print(f"kill {p}: {e}", file=sys.stderr)
    return sent


def wait_dead(pids: list[int], timeout: float = 3.0) -> list[int]:
    deadline = time.time() + timeout
    alive = list(pids)
    while alive and time.time() < deadline:
        alive = [p for p in alive if Path(f"/proc/{p}").exists() and "zombie" not in _state(p)]
        if alive:
            time.sleep(0.05)
    return alive


def _state(pid: int) -> str:
    try:
        return (Path("/proc") / str(pid) / "status").read_text().split("State:", 1)[1].split("\n", 1)[0].lower()
    except (OSError, IndexError):
        return "zombie"


def restart_gpu1(ports=GPU1_PORTS) -> bool:
    """เปิดพอร์ต GPU 1 กลับด้วย common.sh (ค่า MAX_BATCH/รอ ms เดียวกับ start_c3.sh) · ไม่รอ health"""
    if not (os.environ.get("AI_API_KEY") and os.environ.get("MODEL_PATH")):
        print("  ข้ามการเปิดกลับ: ไม่มี AI_API_KEY/MODEL_PATH ใน env", file=sys.stderr)
        return False
    mb, wait = os.environ.get("C3_MAX_BATCH", "32"), os.environ.get("BATCH_WAIT_MS", "5")
    cmd = (f'source "{SERVE_DIR / "common.sh"}" && require_env && '
           + " && ".join(f"start_upstream {p} {mb} {wait}" for p in ports))
    subprocess.Popen(["bash", "-c", cmd], start_new_session=True,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return True


# ---------------------------------------------------------------- การนับ (ใช้ทั้งตอนรันและ --summarize)
def failover_summary(rows: list[dict], timeline: dict) -> dict:
    mine = [r for r in rows if r.get("config") == "failover"]
    if not mine:
        return {}
    first_run = min(int(r["run"]) for r in mine)
    mine = [r for r in mine if int(r["run"]) == first_run]
    t0 = lg.parse_ms(timeline.get("t0_utc")) or min(lg.parse_ms(r["level_start"]) for r in mine)
    stop = lg.parse_ms(timeline.get("stop_utc"))
    keys = ("0_30", "30_40", "40_90")
    err = dict.fromkeys(keys, 0)
    req = dict.fromkeys(keys, 0)
    for r in mine:
        ts = lg.parse_ms(r["t_start"])
        te = lg.parse_ms(r.get("t_end"))
        rel = ts - t0
        if rel < 0 or rel >= DURATION_S * 1000:
            continue
        if rel < 30_000:
            in_flight = stop is not None and ts <= stop and (te is None or te > stop)
            w = "30_40" if in_flight else "0_30"
        elif rel < 40_000:
            w = "30_40"
        else:
            w = "40_90"
        req[w] += 1
        err[w] += lg.is_error(r)
    out = {"n_users": int(mine[0]["n"]), "run": first_run}
    out.update({f"errors_{k}": err[k] for k in keys})
    out.update({f"requests_{k}": req[k] for k in keys})
    out["pass"] = err["40_90"] == 0
    return out


def write_failover(out_dir: Path, timeline: dict | None = None) -> dict:
    tl_path = out_dir / "failover_timeline.json"
    if timeline is None:
        timeline = json.loads(tl_path.read_text(encoding="utf-8"))
    fo = failover_summary(lg.read_raw(out_dir / "loadgen_raw.jsonl"), timeline)
    sp = out_dir / "summary.json"
    summ = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {"tag": lg.TAG}
    summ["failover"] = fo
    tmp = sp.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(summ, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(tmp, sp)
    return fo


def n_from_capacity(out_dir: Path) -> int:
    sp = out_dir / "summary.json"
    if not sp.exists():
        raise SystemExit(f"ไม่พบ {sp} · รัน loadgen.py --config c3 ก่อน หรือใส่ --n")
    cap = (json.loads(sp.read_text(encoding="utf-8")).get("c3") or {}).get("capacity")
    if cap is None:
        raise SystemExit("summary.json ยังไม่มีความจุของ c3 · ใส่ --n")
    return max(1, int(cap * 0.5))


def error_log_lines(path: Path, offset: int, ports=GPU1_PORTS) -> list[str]:
    if not path.exists():
        return []
    with open(path, "rb") as f:
        f.seek(offset)
        text = f.read().decode("utf-8", "replace")
    return [ln for ln in text.splitlines() if any(f":{p}" in ln for p in ports)]


# ---------------------------------------------------------------- run
def run(a) -> dict:
    items = lg.load_items(a.hidden_dir, a.manifest, a.nonce, verify=not a.no_verify)
    raw_path = a.out_dir / "loadgen_raw.jsonl"
    run_no = lg.next_run(lg.read_raw(raw_path), "failover", a.n)
    before = gpu1_pids(a.ports, a.run_dir)
    print(f"[failover] {lg.TAG} · N_f={a.n} · run {run_no} · {a.duration:.0f}s · kill {list(a.ports)} ที่วินาที "
          f"{a.stop_at:.0f} · พบ process กลุ่ม GPU 1 ตอนนี้ {len(before)} ตัว {before}", flush=True)
    if not before and not a.allow_no_pids:
        raise SystemExit("ไม่พบ process ของกลุ่ม GPU 1 · เปิด start_c3.sh ก่อน (หรือ --allow-no-pids เพื่อซ้อม)")
    lg.check_nginx(a.url, a.api_key)
    if a.start_at:
        wait = lg.parse_ms(a.start_at) / 1000 - time.time()
        if wait < 0:
            raise SystemExit(f"--start-at {a.start_at} ผ่านไปแล้ว")
        print(f"  รอ {wait:.1f}s จนถึง {a.start_at} (ให้สคริปต์ GIF จับวินาทีที่ 25–45 ได้ตรง)", flush=True)
        time.sleep(wait)

    writer = lg.RawWriter(raw_path)
    err_log = a.out_dir / "nginx_error.log"
    err_off = err_log.stat().st_size if err_log.exists() else 0
    t0 = time.time()
    stop_at, end_at = t0 + a.stop_at, t0 + a.duration
    timeline = {"tag": lg.TAG, "t0_utc": lg.iso_ms(t0), "stop_utc": None, "restart_utc": None,
                "stopped_upstreams": [f"127.0.0.1:{p}" for p in a.ports], "n_users": a.n, "run": run_no}
    if a.status_file:
        a.status_file.write_text(json.dumps({"t0_utc": timeline["t0_utc"], "n_users": a.n}), encoding="utf-8")
    counts = {"sent": 0, "errors": 0}
    lock = threading.Lock()
    gate = threading.Event()

    def user_loop(u: int) -> None:
        client = lg.UserClient(a.url, a.api_key, a.timeout)
        j = 0
        gate.wait()
        try:
            while time.time() < end_at:
                item = items[(u + j) % len(items)]
                r = client.send(item)
                writer.write(lg.make_record("failover", a.n, run_no, u, item, t0, r))
                with lock:
                    counts["sent"] += 1
                    counts["errors"] += r["error"] is not None
                j += 1
        finally:
            client.close()

    def stopper() -> None:
        time.sleep(max(0.0, stop_at - time.time()))
        pids = gpu1_pids(a.ports, a.run_dir)
        t_stop = time.time()
        sent = kill_all(pids)                       # ทุก pid ในลูปเดียว ไม่มีการรอระหว่างพอร์ต
        timeline["stop_utc"] = lg.iso_ms(t_stop)
        timeline["stop_offset_s"] = round(t_stop - t0, 3)
        timeline["killed_pids"] = sent
        alive = wait_dead(sent)
        timeline["still_alive_after_3s"] = alive
        print(f"\n  t={t_stop - t0:5.2f}s kill -9 {sent} · ยังไม่ตาย {alive}", flush=True)

    threads = [threading.Thread(target=user_loop, args=(u,), daemon=True) for u in range(a.n)]
    for t in threads:
        t.start()
    st = threading.Thread(target=stopper, daemon=True)
    # t0 ถูกตั้งก่อนสร้าง thread แล้ว: เปิดประตูทันทีเพื่อให้คำขอแรกเริ่มที่ ~0 s
    gate.set()
    st.start()
    try:
        while any(t.is_alive() for t in threads):
            time.sleep(1.0)
            with lock:
                s, e = counts["sent"], counts["errors"]
            print(f"\r  t={time.time() - t0:5.1f}s sent={s} errors={e}", end="", flush=True)
    finally:
        st.join(timeout=5)
        writer.close()
        print()
    wait = end_at - time.time()
    if wait > 0:
        time.sleep(wait)                          # ไม่เปิดกลับก่อนวินาทีที่ 90
    if not a.no_restart and restart_gpu1(a.ports):
        timeline["restart_utc"] = lg.iso_ms(time.time())
        print(f"  เปิดกลุ่ม GPU 1 กลับ {timeline['restart_utc']} (common.sh start_upstream · log ใน SERVE_RUN_DIR)")
    off = timeline.get("stop_offset_s")
    if off is None or abs(off - a.stop_at) > STOP_TOLERANCE_S:
        print(f"  ⚠ เวลาหยุด {off}s หลุดช่วง {a.stop_at:.0f}±{STOP_TOLERANCE_S:.0f}s (K11)", file=sys.stderr)
    (a.out_dir / "failover_timeline.json").write_text(json.dumps(timeline, indent=2) + "\n", encoding="utf-8")
    fo = write_failover(a.out_dir, timeline)
    lines = error_log_lines(err_log, err_off, a.ports)
    print(f"[failover] {json.dumps(fo, ensure_ascii=False)}")
    print(f"[failover] nginx_error.log บรรทัดของพอร์ต GPU 1 หลังเริ่ม: {len(lines)}"
          + (f" · บรรทัดแรก: {lines[0][:180]}" if lines else " ⚠ ไม่พบ (ตรวจ error_log ใน nginx.conf)"))
    return fo


# ---------------------------------------------------------------- self-test
def self_test() -> int:
    base = 1797755700.0
    tl = {"t0_utc": lg.iso_ms(base), "stop_utc": lg.iso_ms(base + 30.2)}

    def mk(ts, te, err=None, run=1):
        return {"config": "failover", "n": 8, "run": run, "level_start": lg.iso_ms(base),
                "status": 0 if err else 200, "t_start": lg.iso_ms(base + ts),
                "t_end": lg.iso_ms(base + te) if te is not None else None, "error": err}
    rows = [mk(1, 3), mk(29, 29.9), mk(25, 31, "http 502"),          # ค้างตอนหยุด → [30, 40)
            mk(28, 40), mk(29.5, None, "timeout"),                     # ค้าง (ไม่มี t_end) → [30, 40)
            mk(31, 32, "connection: x"), mk(39.9, 41), mk(41, 45), mk(89.9, 95), mk(90.0, 91, "x"),
            mk(50, 55, "http 502", run=2),                              # run 2 ไม่นับ
            {**mk(5, 6), "config": "c3"}]                               # config อื่นไม่นับ
    fo = failover_summary(rows, tl)
    assert (fo["requests_0_30"], fo["requests_30_40"], fo["requests_40_90"]) == (2, 5, 2), fo
    assert (fo["errors_0_30"], fo["errors_30_40"], fo["errors_40_90"]) == (0, 3, 0) and fo["pass"], fo
    assert fo["n_users"] == 8 and fo["run"] == 1
    rows.append(mk(60, 61, "http 502"))
    assert failover_summary(rows, tl)["pass"] is False
    assert os.getpid() not in gpu1_pids((65001,), Path("/nonexistent"))
    if Path("/proc").is_dir():
        # process จริงที่ฟังพอร์ตว่าง → ต้องถูกพบและ kill ได้ในครั้งเดียว
        import socket
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
        s.close()
        child = subprocess.Popen([sys.executable, "-c", f"import socket,time;s=socket.socket();"
                                  f"s.bind(('127.0.0.1',{port}));s.listen();time.sleep(60)"])
        time.sleep(0.5)
        found = gpu1_pids((port,), None)
        assert child.pid in found, (child.pid, found)
        kill_all(found)
        child.wait(timeout=3)
        assert child.returncode == -signal.SIGKILL
        print(f"[self-test] พบ process ที่ฟังพอร์ต {port} จาก /proc และ kill -9 สำเร็จ")
    else:
        print("[self-test] ไม่มี /proc (ไม่ใช่ Linux) · ข้ามการทดสอบหา pid จริง")
    print("[self-test] การนับ 3 ช่วง · กติกาคำขอค้างตอนหยุด · run แรกเท่านั้น → ผ่านทั้งหมด")
    return 0


def parse_args(argv=None):
    rd = lg.results_dir()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n", type=int, default=None, help="จำนวนผู้ใช้ (ค่าเริ่ม max(1, ⌊ความจุ c3 × 0.5⌋))")
    ap.add_argument("--hidden-dir", type=Path, default=Path(os.environ.get("HIDDEN_DIR", "~/hidden_eval")))
    ap.add_argument("--manifest", type=Path, default=None)
    ap.add_argument("--nonce", default=os.environ.get("HW_NONCE", ""))
    ap.add_argument("--url", default=os.environ.get("LOADGEN_URL", lg.DEFAULT_URL))
    ap.add_argument("--api-key", default=os.environ.get("AI_API_KEY", ""))
    ap.add_argument("--out-dir", type=Path, default=rd / "serving")
    ap.add_argument("--run-dir", type=Path, default=Path(os.environ.get("SERVE_RUN_DIR", "/root/hw/run/serve")),
                    help="โฟลเดอร์ pid file ของ common.sh")
    ap.add_argument("--ports", default=",".join(map(str, GPU1_PORTS)))
    ap.add_argument("--start-at", default=None, help="เวลา UTC ที่เริ่มยิง เช่น 2026-12-20T09:30:00Z")
    ap.add_argument("--status-file", type=Path, default=None, help="เขียน t0 ให้ dashboard/สคริปต์ GIF อ่าน")
    ap.add_argument("--no-restart", action="store_true")
    ap.add_argument("--no-verify", action="store_true")
    ap.add_argument("--allow-no-pids", action="store_true", help="ซ้อมโดยไม่มี upstream ของ GPU 1")
    ap.add_argument("--allow-foreign-nonce", action="store_true", help="ซ้อมด้วย nonce ปลอม")
    ap.add_argument("--duration", type=float, default=DURATION_S, help=argparse.SUPPRESS)
    ap.add_argument("--stop-at", type=float, default=STOP_AT_S, help=argparse.SUPPRESS)
    ap.add_argument("--timeout", type=float, default=lg.TIMEOUT_S, help=argparse.SUPPRESS)
    ap.add_argument("--summarize", action="store_true")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    a.ports = tuple(int(p) for p in a.ports.split(",") if p.strip())
    return a


def main(argv=None) -> int:
    a = parse_args(argv)
    if a.self_test:
        return self_test()
    if a.summarize:
        print(json.dumps(write_failover(a.out_dir), indent=2, ensure_ascii=False))
        return 0
    if not a.api_key:
        raise SystemExit("ต้องตั้ง AI_API_KEY")
    if not a.allow_foreign_nonce:
        lg.check_nonce(a.nonce)
    a.n = a.n or n_from_capacity(a.out_dir)
    fo = run(a)
    return 0 if fo.get("pass") else 1


if __name__ == "__main__":
    sys.exit(main())
