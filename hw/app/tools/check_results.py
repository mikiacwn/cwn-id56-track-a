#!/usr/bin/env python3
"""BloodCount · ตรวจไฟล์ผลแบบออฟไลน์ก่อนส่ง (เขียนใหม่ตามนิยามใน README กลาง · ไม่ import โค้ดที่สร้างไฟล์ผล)

ตรวจ (stdlib · รันได้ทั้งบนเครื่องที่เช่าและบนเครื่องเรา):
  files  predictions.jsonl / baseline_predictions.jsonl ครบตาม manifest.csv · ไม่ซ้ำ · key ตามลำดับ · tag
  K7     ทุก request_id (predictions · baseline · loadgen_raw · E2E.md) พบใน nginx_access.log 1 : 1
         · x_upstream = $upstream_addr · |เวลาจบฝั่งผู้เรียก − $msec| ≤ 2.0 วินาที
         · (ถ้าให้ --rejected-log) request_id ที่ไปอยู่ใน nginx_rejected.log แทน → FAIL
  K8     $upstream_addr ทุกบรรทัดเป็น 127.0.0.1:8101–8104 / 8201–8204 · กลุ่ม GPU ละ ≥ 20% ใน eval และ c3
  K9     answer คำนวณซ้ำจาก raw ได้ตรง · null ⇔ error · conf ไม่คงที่ · conf_threshold/imgsz เดียวกัน 2 รุ่น
  K10    คำนวณ requests · errors · error_rate_pct · throughput_rps · p95_ms · capacity · failover ใหม่จาก
         loadgen_raw.jsonl เทียบ summary.json (≤ 1% · capacity และจำนวน error ต้องเท่ากันพอดี)
  K11    failover_timeline.json: หยุดที่วินาที 30 ± 2 · stopped_upstreams = 82xx · เปิดกลับหลังวินาที 90
         · nginx_error.log มีบรรทัดของ 127.0.0.1:82xx ภายใน 10 (+1) วินาทีหลัง stop_utc
  misc   model-card.json sha256 ตรงไฟล์ weights (ถ้ามี) · หาข้อความคล้ายความลับใน results/

  python3 hw/app/tools/check_results.py --results /root/hw/results            # บนเครื่องที่เช่า (ก่อน teardown)
  python3 hw/app/tools/check_results.py --results hw/results --rejected-log /root/hw/logs/nginx_rejected.log
  python3 hw/app/tools/check_results.py --self-test
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import math
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path

TAG = "hw-56a-3725t0"
PORTS = {f"127.0.0.1:{p}": ("GPU0" if p < 8200 else "GPU1") for p in (8101, 8102, 8103, 8104, 8201, 8202, 8203, 8204)}
PRED_KEYS = ["tag", "id", "model", "request_id", "x_upstream", "t_send", "t_recv", "status", "raw", "answer", "error"]
CLS = {"rbc": "rbc", "wbc": "wbc", "platelets": "plt"}
WARMUP_MS, MEASURE_MS, SLO_P95, SLO_ERR = 10_000, 60_000, 500, 1


class Report:
    def __init__(self):
        self.rows: list[tuple[str, str, str]] = []

    def add(self, code: str, level: str, msg: str):
        self.rows.append((code, level, msg))

    def ok(self, code, msg):
        self.add(code, "PASS", msg)

    def fail(self, code, msg):
        self.add(code, "FAIL", msg)

    def warn(self, code, msg):
        self.add(code, "WARN", msg)

    @property
    def failed(self) -> bool:
        return any(lv == "FAIL" for _, lv, _ in self.rows)

    def print(self):
        for code, lv, msg in self.rows:
            print(f"[{lv}] {code:6s} {msg}")
        n = Counter(lv for _, lv, _ in self.rows)
        print(f"สรุป: PASS {n['PASS']} · WARN {n['WARN']} · FAIL {n['FAIL']}")


# ---------------------------------------------------------------- helpers
def ms(s) -> int | None:
    if not s:
        return None
    s = str(s).replace("Z", "+00:00")
    return int(round(dt.datetime.fromisoformat(s).timestamp() * 1000))


def jsonl(p: Path) -> list[dict]:
    if not p.exists():
        return []
    return [json.loads(ln) for ln in p.read_text(encoding="utf-8").splitlines() if ln.strip()]


def access_log(p: Path) -> list[dict]:
    out = []
    if not p.exists():
        return out
    for ln in p.read_text(encoding="utf-8", errors="replace").splitlines():
        f = ln.split("|")
        if len(f) < 9:
            continue
        out.append({"rid": f[0], "msec": float(f[1]), "up": f[2], "status": f[5], "uri": f[7], "tag": f[8]})
    return out


def addrs(up: str | None) -> list[str]:
    """$upstream_addr ของ NGINX ใช้ ", " ระหว่างการลองซ้ำ และ " : " ระหว่าง upstream group"""
    return [a.strip() for a in re.split(r"[,]| : ", up or "") if a.strip() and a.strip() != "-"]


def final_group(up: str | None) -> str | None:
    a = addrs(up)
    return PORTS.get(a[-1]) if a else None


def pctl(xs: list[int], q: float) -> int | None:
    if not xs:
        return None
    s = sorted(xs)
    return s[math.ceil(q * len(s)) - 1]


def count(boxes: list[dict], thr: float) -> dict:
    t = int(round(float(thr) * 10000))
    out = {"rbc": 0, "wbc": 0, "plt": 0}
    for b in boxes:
        k = CLS.get(str(b.get("cls", "")).strip().lower())
        if k and int(round(float(b["conf"]) * 10000)) >= t:
            out[k] = min(out[k] + 1, 999)
    return out


def is_err(r: dict) -> bool:
    return r.get("error") is not None or r.get("status") != 200 or not r.get("t_end")


def close(a, b, rel=0.01) -> bool:
    if a is None or b is None:
        return a is None and b is None
    return abs(a - b) <= rel * max(abs(b), 1e-9) + 1e-9


# ---------------------------------------------------------------- checks
def check_predictions(res: Path, rep: Report) -> dict[str, list[dict]]:
    man = res / "quality" / "manifest.csv"
    ids = None
    if man.exists():
        ids = [ln.split(",")[0].strip() for ln in man.read_text().splitlines()[1:] if ln.strip()]
    else:
        rep.fail("files", f"ไม่พบ {man}")
    out, thr_seen, imgsz_seen = {}, set(), set()
    for model, fn in (("baseline", "baseline_predictions.jsonl"), ("trained", "predictions.jsonl")):
        p = res / "quality" / fn
        rows = jsonl(p)
        out[model] = rows
        if not rows:
            rep.fail("files", f"ไม่พบหรือว่าง: {p}")
            continue
        c = Counter(r.get("id") for r in rows)
        probs = []
        if ids is not None and (set(c) != set(ids) or len(rows) != len(ids)):
            probs.append(f"id ไม่ตรง manifest (ขาด {len(set(ids) - set(c))} · เกิน {len(set(c) - set(ids))} · "
                         f"บรรทัด {len(rows)}/{len(ids)})")
        if any(v > 1 for v in c.values()):
            probs.append("id ซ้ำ")
        bad_keys = sum(1 for r in rows if list(r) != PRED_KEYS)
        if bad_keys:
            probs.append(f"{bad_keys} บรรทัด key ไม่ตรงลำดับ {PRED_KEYS}")
        if any(r.get("tag") != TAG or r.get("model") != model for r in rows):
            probs.append("tag/model ไม่ตรง")
        rep.fail("files", f"{fn}: " + " · ".join(probs)) if probs else rep.ok("files", f"{fn}: {len(rows)} บรรทัดครบตาม manifest")
        # K9
        mism, nullbad, confs = [], 0, set()
        for r in rows:
            raw = r.get("raw")
            if r.get("answer") is None:
                if r.get("error") is None:
                    nullbad += 1
                continue
            if r.get("error") is not None or not isinstance(raw, dict):
                nullbad += 1
                continue
            thr_seen.add(raw.get("conf_threshold"))
            imgsz_seen.add(raw.get("imgsz"))
            for b in raw.get("boxes", []):
                confs.add(b.get("conf"))
            if count(raw.get("boxes", []), raw["conf_threshold"]) != r["answer"]:
                mism.append(r["id"])
        if mism or nullbad:
            rep.fail("K9", f"{fn}: answer ไม่ตรง raw {mism[:5]} · null/error ไม่สอดคล้อง {nullbad}")
        else:
            rep.ok("K9", f"{fn}: answer คำนวณซ้ำจาก raw ตรงทุกบรรทัด")
        if len(confs) <= 1:
            rep.fail("K9", f"{fn}: conf คงที่หรือไม่มีกรอบ")
        errs = sum(1 for r in rows if r.get("error") is not None)
        if errs:
            rep.warn("K9", f"{fn}: มี error {errs} บรรทัด (นับเป็นผิดสถานะ)")
    if len(thr_seen) > 1 or len(imgsz_seen) > 1:
        rep.fail("K9", f"conf_threshold/imgsz ไม่เหมือนกันระหว่าง 2 รุ่น: {thr_seen} {imgsz_seen}")
    elif thr_seen:
        rep.ok("K9", f"2 รุ่นใช้ conf_threshold {thr_seen.pop()} · imgsz {imgsz_seen.pop()} เดียวกัน")
    return out


def e2e_ids(p: Path) -> list[str]:
    if not p.exists():
        return []
    return re.findall(r"\|\s*`([0-9a-f]{32})`", p.read_text(encoding="utf-8"))


def check_k7_k8(res: Path, preds: dict, raw: list[dict], rep: Report, rejected: Path | None):
    log = access_log(res / "serving" / "nginx_access.log")
    if not log:
        rep.fail("K7", "ไม่พบหรือว่าง: serving/nginx_access.log")
        return
    by = {}
    dup_log = 0
    for e in log:
        if e["rid"] in by:
            dup_log += 1
        by[e["rid"]] = e
    if dup_log:
        rep.fail("K7", f"request_id ซ้ำใน nginx_access.log {dup_log} บรรทัด")
    sources = [("baseline", r, r.get("t_recv")) for r in preds.get("baseline", [])] + \
              [("trained", r, r.get("t_recv")) for r in preds.get("trained", [])] + \
              [("loadgen", r, r.get("t_end")) for r in raw]
    used = Counter()
    missing, up_bad, late = [], [], []
    for src, r, t_end in sources:
        rid = r.get("request_id")
        if not rid:
            continue
        used[rid] += 1
        e = by.get(rid)
        if e is None:
            missing.append(f"{src}:{rid[:8]}")
            continue
        if (r.get("x_upstream") or "") != e["up"]:
            up_bad.append(f"{src}:{rid[:8]} {r.get('x_upstream')}≠{e['up']}")
        te = ms(t_end)
        if te is not None and abs(te - e["msec"] * 1000) > 2000:
            late.append(f"{src}:{rid[:8]} {abs(te - e['msec'] * 1000) / 1000:.2f}s")
    e2e = e2e_ids(res / "deploy" / "E2E.md")
    for rid in e2e:
        used[rid] += 1
        if rid not in by:
            missing.append(f"E2E:{rid[:8]}")
    reused = [k[:8] for k, v in used.items() if v > 1]
    n_ids = sum(used.values())
    if missing:
        msg = f"request_id ไม่พบใน nginx_access.log {len(missing)} รายการ เช่น {missing[:4]}"
        if rejected and rejected.exists():
            rej = {e["rid"] for e in access_log(rejected)}
            only_rej = [m for m in missing if any(r.startswith(m.split(':')[1]) for r in rej)]
            if only_rej:
                msg += f" · {len(only_rej)} รายการอยู่ใน nginx_rejected.log (NGINX ตอบเองโดยไม่ถึง upstream)"
        rep.fail("K7", msg)
    else:
        rep.ok("K7", f"request_id {n_ids} รายการ (eval · loadgen · E2E {len(e2e)}) พบใน nginx_access.log ครบ")
    if reused:
        rep.fail("K7", f"request_id ถูกใช้ซ้ำข้ามไฟล์ {reused[:5]} (ต้อง 1 : 1)")
    if up_bad:
        rep.fail("K7", f"x_upstream ≠ $upstream_addr {len(up_bad)} รายการ เช่น {up_bad[:3]}")
    else:
        rep.ok("K7", "x_upstream ตรง $upstream_addr ทุกรายการ")
    if late:
        rep.fail("K7", f"|เวลาจบ − $msec| > 2 s {len(late)} รายการ เช่น {late[:3]}")
    else:
        rep.ok("K7", "|เวลาจบฝั่งผู้เรียก − $msec| ≤ 2.0 s ทุกรายการ")
    if len(e2e) not in (0, 10):
        rep.fail("C1a", f"E2E.md มี request_id {len(e2e)} รายการ (ต้อง 10)")
    elif e2e:
        groups = {final_group(by[r]["up"]) for r in e2e if r in by}
        (rep.ok if groups == {"GPU0", "GPU1"} else rep.fail)("C1a", f"E2E.md 10 รายการ · กลุ่ม {sorted(g for g in groups if g)}")
    else:
        rep.warn("C1a", "ยังไม่มี deploy/E2E.md")
    # K8
    ext = [e["up"] for e in log if any(a not in PORTS for a in addrs(e["up"]))]
    (rep.fail if ext else rep.ok)("K8", f"$upstream_addr นอกตาราง 2 แทร็ก {len(ext)} บรรทัด {ext[:3]}" if ext
                                  else f"$upstream_addr ทุกบรรทัด ({len(log)}) เป็น 127.0.0.1 พอร์ตตามตาราง")
    if any(e["tag"] != TAG for e in log):
        rep.fail("K2", "มีบรรทัดใน nginx_access.log ที่ tag ไม่ใช่ " + TAG)
    for name, rows in (("eval", preds.get("baseline", []) + preds.get("trained", [])),
                       ("c3", [r for r in raw if r.get("config") == "c3"])):
        g = Counter(final_group(r.get("x_upstream")) for r in rows if r.get("x_upstream"))
        tot = sum(g.values())
        if not tot:
            rep.warn("K8", f"{name}: ไม่มีข้อมูล")
            continue
        share = {k: round(100 * g.get(k, 0) / tot, 1) for k in ("GPU0", "GPU1")}
        (rep.ok if min(share.values()) >= 20 else rep.fail)("K8", f"{name}: สัดส่วนกลุ่ม GPU {share} (ต้อง ≥ 20%)")


def level(rows: list[dict]) -> dict:
    ls = min(ms(r["level_start"]) for r in rows)
    lo, hi = ls + WARMUP_MS, ls + WARMUP_MS + MEASURE_MS
    c = [r for r in rows if lo <= ms(r["t_start"]) < hi]
    e = sum(1 for r in c if is_err(r))
    lat = [ms(r["t_end"]) - ms(r["t_start"]) for r in c if not is_err(r)]
    p95 = pctl(lat, 0.95)
    return {"n": int(rows[0]["n"]), "run": int(rows[0]["run"]), "requests": len(c), "errors": e,
            "error_rate_pct": (100.0 * e / len(c)) if c else 100.0, "throughput_rps": len(lat) / 60.0,
            "p95_ms": p95, "pass": bool(c and p95 is not None and p95 <= SLO_P95 and e * 100 < SLO_ERR * len(c))}


def failover(rows: list[dict], tl: dict) -> dict | None:
    f = [r for r in rows if r.get("config") == "failover"]
    if not f:
        return None
    run = min(int(r["run"]) for r in f)
    f = [r for r in f if int(r["run"]) == run]
    t0, stop = ms(tl.get("t0_utc")), ms(tl.get("stop_utc"))
    err = {"0_30": 0, "30_40": 0, "40_90": 0}
    for r in f:
        ts, te = ms(r["t_start"]), ms(r.get("t_end"))
        rel = ts - t0
        if not 0 <= rel < 90_000:
            continue
        if rel < 30_000:
            w = "30_40" if (stop is not None and ts <= stop and (te is None or te > stop)) else "0_30"
        elif rel < 40_000:
            w = "30_40"
        else:
            w = "40_90"
        err[w] += int(is_err(r))
    return {"n_users": int(f[0]["n"]), **{f"errors_{k}": v for k, v in err.items()}, "pass": err["40_90"] == 0}


def check_k10(res: Path, raw: list[dict], rep: Report):
    sp = res / "serving" / "summary.json"
    if not sp.exists() or not raw:
        rep.fail("K10", "ไม่พบ summary.json หรือ loadgen_raw.jsonl")
        return
    summ = json.loads(sp.read_text())
    for cfg in ("c1", "c2", "c3"):
        groups = {}
        for r in raw:
            if r.get("config") == cfg:
                groups.setdefault((int(r["n"]), int(r["run"])), []).append(r)
        if not groups:
            rep.fail("K10", f"{cfg}: ไม่มีข้อมูลดิบ")
            continue
        mine = [level(v) for _, v in sorted(groups.items())]
        first = {}
        for lv in mine:
            first.setdefault(lv["n"], lv)
        cap = max((lv["n"] for lv in first.values() if lv["pass"]), default=0)
        rep_cfg = summ.get(cfg) or {}
        probs = []
        if rep_cfg.get("capacity") != cap:
            probs.append(f"capacity {rep_cfg.get('capacity')} ≠ {cap}")
        theirs = {(int(lv["n"]), int(lv["run"])): lv for lv in rep_cfg.get("levels", [])}
        for lv in mine:
            t = theirs.get((lv["n"], lv["run"]))
            if t is None:
                probs.append(f"n={lv['n']} run={lv['run']} ไม่อยู่ใน summary")
                continue
            if t.get("requests") != lv["requests"] or t.get("errors", lv["errors"]) != lv["errors"]:
                probs.append(f"n={lv['n']}: requests/errors {t.get('requests')}/{t.get('errors')} ≠ {lv['requests']}/{lv['errors']}")
            for k in ("error_rate_pct", "throughput_rps", "p95_ms"):
                if not close(t.get(k), lv[k]):
                    probs.append(f"n={lv['n']}: {k} {t.get(k)} ≠ {lv[k]}")
            if bool(t.get("pass")) != lv["pass"]:
                probs.append(f"n={lv['n']}: pass {t.get('pass')} ≠ {lv['pass']}")
        (rep.fail if probs else rep.ok)("K10", f"{cfg}: " + ("; ".join(probs[:4]) if probs else
                                         f"capacity {cap} · {len(mine)} ขั้น ตรง summary.json"))
    tlp = res / "serving" / "failover_timeline.json"
    if tlp.exists():
        fo = failover(raw, json.loads(tlp.read_text()))
        theirs = summ.get("failover") or {}
        if fo is None:
            rep.fail("K10", "failover: ไม่มีข้อมูลดิบ config=failover")
        else:
            diff = [k for k in fo if theirs.get(k) != fo[k]]
            (rep.fail if diff else rep.ok)("K10", f"failover: {'ต่างที่ ' + str({k: (theirs.get(k), fo[k]) for k in diff}) if diff else str(fo)}")


def check_k11(res: Path, rep: Report, tz_offset_h: float):
    tlp = res / "serving" / "failover_timeline.json"
    if not tlp.exists():
        rep.fail("K11", "ไม่พบ serving/failover_timeline.json")
        return
    tl = json.loads(tlp.read_text())
    t0, stop, rs = ms(tl.get("t0_utc")), ms(tl.get("stop_utc")), ms(tl.get("restart_utc"))
    probs = []
    for k in ("tag", "t0_utc", "stop_utc", "restart_utc", "stopped_upstreams", "n_users"):
        if k not in tl:
            probs.append(f"ขาด {k}")
    if t0 is None or stop is None:
        rep.fail("K11", "ไม่มี t0_utc/stop_utc")
        return
    off = (stop - t0) / 1000
    if not 28 <= off <= 32:
        probs.append(f"หยุดที่วินาที {off:.2f} (ต้อง 30 ± 2)")
    if rs is not None and rs < t0 + 90_000:
        probs.append(f"เปิดกลับที่วินาที {(rs - t0) / 1000:.1f} (< 90)")
    su = tl.get("stopped_upstreams") or []
    if not su or any(PORTS.get(a) != "GPU1" for a in su):
        probs.append(f"stopped_upstreams {su}")
    (rep.fail if probs else rep.ok)("K11", "timeline: " + ("; ".join(probs) if probs else
                                    f"หยุดที่วินาที {off:.2f} · {len(su)} upstream ของกลุ่ม GPU 1"))
    elog = res / "serving" / "nginx_error.log"
    hits = []
    if elog.exists():
        for ln in elog.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r"(\d{4}/\d\d/\d\d \d\d:\d\d:\d\d) \[(\w+)\]", ln)
            if not m or not re.search(r"127\.0\.0\.1:82\d\d", ln):
                continue
            t = dt.datetime.strptime(m.group(1), "%Y/%m/%d %H:%M:%S").replace(tzinfo=dt.timezone.utc)
            t_ms = int((t.timestamp() - tz_offset_h * 3600) * 1000)
            if stop - 1000 <= t_ms <= stop + 11_000:
                hits.append(ln[:120])
    (rep.ok if hits else rep.fail)("K11", f"nginx_error.log: {len(hits)} บรรทัดของ 82xx ภายใน 10 (+1) s หลังหยุด"
                                   + (f" เช่น {hits[0]}" if hits else ""))


def check_misc(res: Path, rep: Report):
    mc = res / "train" / "model-card.json"
    if mc.exists():
        card = json.loads(mc.read_text())
        for f in card.get("files", []):
            w = res / "train" / "weights" / f["name"]
            if w.exists():
                h = hashlib.sha256(w.read_bytes()).hexdigest()
                (rep.ok if h == f["sha256"] else rep.fail)("K5", f"model-card {f['name']} sha256 {'ตรง' if h == f['sha256'] else 'ไม่ตรง'}ไฟล์")
        tc = res / "train" / "train-config.json"
        if tc.exists() and json.loads(tc.read_text()).get("conf_threshold") is None:
            rep.fail("M3", "train-config.json ยังไม่มี conf_threshold (รัน select_checkpoint.py)")
    pat = re.compile(r"(Bearer\s+[A-Za-z0-9._-]{12,}|AI_API_KEY\s*=\s*\S{8,}|-----BEGIN [A-Z ]*PRIVATE KEY|"
                     r"\"(jupyter_token|ssh_key|extra_env|onstart)\"\s*:\s*\"(?!<removed>)[^\"]+\")")
    leaks = []
    for p in res.rglob("*"):
        if p.is_file() and p.suffix in (".json", ".jsonl", ".md", ".log", ".conf", ".csv", ".txt") and p.stat().st_size < 50_000_000:
            if pat.search(p.read_text(encoding="utf-8", errors="replace")):
                leaks.append(str(p.relative_to(res)))
    (rep.fail if leaks else rep.ok)("secret", f"พบข้อความคล้ายความลับใน {leaks}" if leaks else "ไม่พบข้อความคล้ายความลับใน results/")


def run(res: Path, rejected: Path | None, tz: float) -> Report:
    rep = Report()
    preds = check_predictions(res, rep)
    raw = jsonl(res / "serving" / "loadgen_raw.jsonl")
    check_k7_k8(res, preds, raw, rep, rejected)
    check_k10(res, raw, rep)
    check_k11(res, rep, tz)
    check_misc(res, rep)
    return rep


# ---------------------------------------------------------------- self-test (ข้อมูลสังเคราะห์)
def iso(t_ms: int) -> str:
    return dt.datetime.fromtimestamp(t_ms / 1000, dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{t_ms % 1000:03d}Z"


def synth(root: Path) -> None:
    import random
    rnd = random.Random(7)
    (root / "quality").mkdir(parents=True)
    (root / "serving").mkdir()
    (root / "deploy").mkdir()
    ids = [f"{i:08x}" for i in range(36)]
    (root / "quality" / "manifest.csv").write_text("id,sha256\n" + "".join(f"{i},{'0' * 64}\n" for i in ids))
    log, base = [], 1_800_000_000_000
    ports = list(PORTS)
    rid_n = [0]

    def req(t_end_ms, up=None):
        rid_n[0] += 1
        rid = f"{rid_n[0]:032x}"
        up = up or ports[rid_n[0] % 8]
        log.append(f"{rid}|{t_end_ms / 1000:.3f}|{up}|0.010|0.012|200|POST|/v1/count|{TAG}")
        return rid, up

    for model, fn in (("baseline", "baseline_predictions.jsonl"), ("trained", "predictions.jsonl")):
        lines = []
        for i in ids:
            t = base + rnd.randint(0, 9000)
            rid, up = req(t + 15)
            boxes = [{"cls": rnd.choice(["RBC", "WBC", "Platelets"]), "conf": round(rnd.uniform(0.1, 0.99), 4),
                      "xyxy": [1, 2, 3, 4]} for _ in range(rnd.randint(3, 15))]
            r = {"tag": TAG, "id": i, "model": model, "request_id": rid, "x_upstream": up, "t_send": iso(t),
                 "t_recv": iso(t + 15), "status": 200, "raw": {"boxes": boxes, "conf_threshold": 0.4, "imgsz": 640},
                 "answer": count(boxes, 0.4), "error": None}
            lines.append(json.dumps(r))
        (root / "quality" / fn).write_text("\n".join(lines) + "\n")
    raw = []
    t = base + 100_000
    for cfg in ("c1", "c2", "c3"):
        for n in (1, 2, 4):
            ls = t
            for k in range(n * 40):
                ts = ls + rnd.randint(0, 72_000)
                lat = rnd.randint(20, 300) * (3 if (cfg == "c1" and n == 4) else 1)
                rid, up = req(ts + lat, ports[k % (8 if cfg == "c3" else 1)])
                raw.append({"tag": TAG, "config": cfg, "n": n, "run": 1, "user": k % n, "item_id": ids[k % 36],
                            "level_start": iso(ls), "t_start": iso(ts), "t_first": iso(ts + lat - 1),
                            "t_end": iso(ts + lat), "request_id": rid, "x_upstream": up, "status": 200, "error": None})
            t += 75_000
    t0 = t + 5000
    stop = t0 + 30_100
    for k in range(200):
        ts = t0 + rnd.randint(0, 89_000)
        lat = rnd.randint(20, 200)
        up = ports[k % 8]
        err = None
        if PORTS[up] == "GPU1" and ts <= stop < ts + lat + 5000 and k % 3 == 0:
            lat += 5000
        if stop <= ts < stop + 10_000 and PORTS[up] == "GPU1" and k % 2:
            err, rid, upx = "HTTP 502", None, None
            raw.append({"tag": TAG, "config": "failover", "n": 4, "run": 1, "user": k % 4, "item_id": ids[k % 36],
                        "level_start": iso(t0), "t_start": iso(ts), "t_first": None, "t_end": iso(ts + lat),
                        "request_id": rid, "x_upstream": upx, "status": 502, "error": err})
            continue
        if PORTS[up] == "GPU1" and ts > stop:
            up = ports[k % 4]
        rid, up = req(ts + lat, up)
        raw.append({"tag": TAG, "config": "failover", "n": 4, "run": 1, "user": k % 4, "item_id": ids[k % 36],
                    "level_start": iso(t0), "t_start": iso(ts), "t_first": iso(ts + lat - 1), "t_end": iso(ts + lat),
                    "request_id": rid, "x_upstream": up, "status": 200, "error": None})
    e2e = []
    for k in range(10):
        rid, up = req(t0 + 200_000 + k, ports[k % 8])
        e2e.append(f"| {k + 1} | `x` | x.jpg | OK | `{rid}` ✓ | `{up}` | {PORTS[up]} | 1 / 1 / 1 |")
    (root / "deploy" / "E2E.md").write_text("# E2E\n\n" + "\n".join(e2e) + "\n")
    (root / "serving" / "loadgen_raw.jsonl").write_text("".join(json.dumps(r) + "\n" for r in raw))
    (root / "serving" / "nginx_access.log").write_text("\n".join(log) + "\n")
    st = dt.datetime.fromtimestamp((stop + 2000) / 1000, dt.timezone.utc).strftime("%Y/%m/%d %H:%M:%S")
    (root / "serving" / "nginx_error.log").write_text(
        f'{st} [error] 11#11: *9 connect() failed (111: Connection refused) while connecting to upstream, '
        f'client: 127.0.0.1, server: , request: "POST /v1/count HTTP/1.1", upstream: "http://127.0.0.1:8201/v1/count"\n')
    tl = {"tag": TAG, "t0_utc": iso(t0), "stop_utc": iso(stop), "restart_utc": iso(t0 + 90_500),
          "stopped_upstreams": [f"127.0.0.1:{p}" for p in (8201, 8202, 8203, 8204)], "n_users": 4}
    (root / "serving" / "failover_timeline.json").write_text(json.dumps(tl))
    # summary.json แบบที่ loadgen.py/failover.py เขียน (ปัดทศนิยมเหมือนกัน)
    summ = {"tag": TAG, "slo": {"p95_latency_ms": SLO_P95, "error_rate_pct_lt": SLO_ERR}}
    for cfg in ("c1", "c2", "c3"):
        lv = [level([r for r in raw if r["config"] == cfg and r["n"] == n]) for n in (1, 2, 4)]
        for x in lv:
            x["error_rate_pct"] = round(x["error_rate_pct"], 4)
            x["throughput_rps"] = round(x["throughput_rps"], 4)
        summ[cfg] = {"capacity": max((x["n"] for x in lv if x["pass"]), default=0), "levels": lv}
    summ["failover"] = failover(raw, tl)
    (root / "serving" / "summary.json").write_text(json.dumps(summ))


def self_test() -> int:
    with tempfile.TemporaryDirectory() as d:
        root = Path(d) / "results"
        synth(root)
        rep = run(root, None, 0)
        if rep.failed:
            rep.print()
            raise AssertionError("ข้อมูลสังเคราะห์ที่ถูกต้องต้องผ่านทุกข้อ")
        fo = json.loads((root / "serving" / "summary.json").read_text())["failover"]
        assert fo["errors_30_40"] > 0 and fo["errors_40_90"] == 0, fo
        cases = []

        def mutate(name, fn, code):
            cases.append((name, fn, code))

        def drop_log_line(r):
            p = r / "serving" / "nginx_access.log"
            lines = p.read_text().splitlines()
            p.write_text("\n".join(lines[1:]) + "\n")

        def bad_summary(r):
            p = r / "serving" / "summary.json"
            s = json.loads(p.read_text())
            s["c3"]["levels"][0]["p95_ms"] = int(s["c3"]["levels"][0]["p95_ms"] * 1.05) + 1
            p.write_text(json.dumps(s))

        def bad_cap(r):
            p = r / "serving" / "summary.json"
            s = json.loads(p.read_text())
            s["c2"]["capacity"] += 1
            p.write_text(json.dumps(s))

        def bad_answer(r):
            p = r / "quality" / "predictions.jsonl"
            rows = jsonl(p)
            rows[0]["answer"]["rbc"] += 1
            p.write_text("".join(json.dumps(x) + "\n" for x in rows))

        def missing_line(r):
            p = r / "quality" / "baseline_predictions.jsonl"
            p.write_text("".join(ln + "\n" for ln in p.read_text().splitlines()[:-1]))

        def external(r):
            p = r / "serving" / "nginx_access.log"
            p.write_text(p.read_text().replace("127.0.0.1:8101", "10.0.0.5:8101", 1))

        def late_stop(r):
            p = r / "serving" / "failover_timeline.json"
            t = json.loads(p.read_text())
            t["stop_utc"] = iso(ms(t["t0_utc"]) + 33_000)
            p.write_text(json.dumps(t))

        def no_errlog(r):
            (r / "serving" / "nginx_error.log").write_text("")

        def slow(r):
            p = r / "quality" / "predictions.jsonl"
            rows = jsonl(p)
            rows[1]["t_recv"] = iso(ms(rows[1]["t_recv"]) + 2500)
            p.write_text("".join(json.dumps(x) + "\n" for x in rows))

        def leak(r):
            (r / "serving" / "nginx.conf").write_text('map $http_authorization $ok { "Bearer abcdefghijklmnop123" 1; }')

        def fo_err(r):
            p = r / "serving" / "summary.json"
            s = json.loads(p.read_text())
            s["failover"]["errors_30_40"] -= 1
            p.write_text(json.dumps(s))

        for name, fn, code in (("log line missing", drop_log_line, "K7"), ("p95 off 5%", bad_summary, "K10"),
                               ("capacity +1", bad_cap, "K10"), ("answer≠raw", bad_answer, "K9"),
                               ("missing id", missing_line, "files"), ("external host", external, "K8"),
                               ("stop at 33 s", late_stop, "K11"), ("no error log", no_errlog, "K11"),
                               ("t_recv +2.5 s", slow, "K7"), ("key in conf", leak, "secret"),
                               ("failover errors", fo_err, "K10")):
            import shutil
            r2 = Path(d) / f"m_{name.replace(' ', '_')}"
            shutil.copytree(root, r2)
            fn(r2)
            rr = run(r2, None, 0)
            got = {c for c, lv, _ in rr.rows if lv == "FAIL"}
            assert code in got, f"{name}: ต้อง FAIL ที่ {code} ได้ {got}"
            print(f"[self-test] {name:16s} → FAIL {sorted(got)} ✓")
    print("[self-test] check_results ผ่าน (ข้อมูลถูกผ่านทุกข้อ · ข้อมูลเสีย 11 แบบถูกจับได้)")
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--results", type=Path, default=Path("/root/hw/results"))
    ap.add_argument("--rejected-log", type=Path, default=None)
    ap.add_argument("--error-log-tz-offset", type=float, default=0.0, help="ชั่วโมงของเวลาใน nginx_error.log เทียบ UTC")
    ap.add_argument("--self-test", action="store_true")
    a = ap.parse_args(argv)
    if a.self_test:
        return self_test()
    rep = run(a.results, a.rejected_log, a.error_log_tz_offset)
    rep.print()
    return 1 if rep.failed else 0


if __name__ == "__main__":
    sys.exit(main())
