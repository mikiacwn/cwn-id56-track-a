#!/usr/bin/env python3
"""BloodCount · เติมตัวเลขลงรายงานจากไฟล์ผลดิบ (แม่แบบอยู่ที่ hw/templates/ · ไม่อยู่ใน results/)

  python3 hw/app/tools/fill_reports.py compare     # → hw/results/train/COMPARE.md
  python3 hw/app/tools/fill_reports.py serving     # → hw/results/serving/SERVING.md
  python3 hw/app/tools/fill_reports.py cost --billing ~/hw56a_out/vast_billing.csv --instance-id 12345678
  python3 hw/app/tools/fill_reports.py delivery    # → hw/DELIVERY.md (โครง + ตัวเลข · ส่วนอื่นเขียนเอง)
  python3 hw/app/tools/fill_reports.py all --results hw/results

- ไม่เขียนทับไฟล์ที่มีอยู่ (เช่นไฟล์ที่คัดลอกกลับจากเครื่องที่เช่า) ถ้าไม่ใส่ --force
- ส่วนที่ต้องเขียนเองหลังดูภาพ/กราฟ ถูกทิ้งไว้เป็น <!-- เขียนเอง ... -->
- COMPARE.md: ค่าบน validation คำนวณซ้ำจาก val_predictions.jsonl (สูตรข้อ 6 ของไฟล์โจทย์ผ่าน eval_val.compute_metrics)
  และผู้สมัคร M4b จากเกณฑ์อัตโนมัติ (ต้องเปิดภาพดูเองก่อนเก็บไว้)
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
HW = HERE.parents[1]
TEMPLATES = HW / "templates"
sys.path.insert(0, str(HW / "app" / "ai" / "eval"))
import eval_val as ev  # noqa: E402  (สูตรตัวชี้วัด + สถานะ R1–R4/G7 ตัวเดียวกับที่ใช้วัด)

TAG = "hw-56a-3725t0"
METRICS = ("status_agreement", "wape_rbc", "wape_wbc", "wape_plt", "acc_wbc")
LOWER_IS_BETTER = {"wape_rbc", "wape_wbc", "wape_plt"}


def render(name: str, values: dict) -> str:
    text = (TEMPLATES / name).read_text(encoding="utf-8")
    for k, v in values.items():
        text = text.replace("{{" + k + "}}", "—" if v is None else str(v))
    left = re.findall(r"\{\{(\w+)\}\}", text)
    if left:
        raise SystemExit(f"{name}: ยังไม่ได้เติม {sorted(set(left))}")
    return text


def write(out: Path, text: str, force: bool) -> None:
    if out.exists() and not force:
        raise SystemExit(f"{out} มีอยู่แล้ว · ใส่ --force ถ้าต้องการเขียนทับ")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(text, encoding="utf-8")
    print(f"เขียน {out}")


def jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []


def fmt(v) -> str:
    return "—" if v is None else (f"{v:.1f}" if isinstance(v, float) else str(v))


# ---------------------------------------------------------------- compare
def suspects(rows: list[dict], limit: int = 10) -> list[tuple[str, dict, str, str]]:
    """เกณฑ์อัตโนมัติ (ไม่มีเฉลย): ค่าที่ไม่ค่อยพบใน train/val ของ bccd (WBC ปกติ 1 · plt ≤ 5 · T ≤ 40)"""
    out = []
    for r in rows:
        a = r.get("answer")
        if not a:
            out.append((r["id"], {}, "—", "ไม่มีคำตอบ (error)"))
            continue
        why = []
        T = a["rbc"] + a["wbc"] + a["plt"]
        if a["wbc"] == 0:
            why.append("wbc = 0 (ภาพ bccd เกือบทุกภาพมี WBC 1 เซลล์)")
        if a["wbc"] >= 3:
            why.append(f"wbc = {a['wbc']} (validation สูงสุด 2)")
        if a["plt"] >= 4:
            why.append(f"plt = {a['plt']} (นับซ้ำ/สับสนกับเศษ RBC?)")
        if T > 40:
            why.append(f"T = {T} > 40 (R4)")
        if a["rbc"] < 5:
            why.append(f"rbc = {a['rbc']} ต่ำผิดปกติ")
        if why:
            out.append((r["id"], a, ev.evaluate_status(a["rbc"], a["wbc"], a["plt"]), " · ".join(why)))
    return out[:limit]


def cmd_compare(res: Path, force: bool) -> None:
    cfg = json.loads((res / "train" / "train-config.json").read_text())
    val = jsonl(res / "train" / "val_predictions.jsonl")
    if not val:
        raise SystemExit("ไม่พบ results/train/val_predictions.jsonl (รัน eval_val.py)")
    m = {}
    for model in ("baseline", "trained"):
        rows = [r for r in val if r["model"] == model]
        m[model] = ev.compute_metrics([(r["answer"], r["truth"]) for r in rows])
    vt = []
    for k in METRICS:
        b, t = m["baseline"].get(k), m["trained"].get(k)
        d = None if b is None or t is None else round(t - b, 1)
        better = d is not None and ((d < 0) if k in LOWER_IS_BETTER else (d > 0))
        vt.append(f"| `{k}` | {fmt(b)} | {fmt(t)} | {'+' if d and d > 0 else ''}{fmt(d)}{' ✓' if better else ''} |")
    q = {mdl: jsonl(res / "quality" / fn) for mdl, fn in (("baseline", "baseline_predictions.jsonl"),
                                                          ("trained", "predictions.jsonl"))}
    ht = []
    stat = {mdl: Counter(ev.evaluate_status(**r["answer"]) if r.get("answer") else "ERROR" for r in rows)
            for mdl, rows in q.items()}
    for mdl, fn in (("baseline", "baseline_predictions.jsonl"), ("trained", "predictions.jsonl")):
        rows = q[mdl]
        g = Counter("GPU0" if ":81" in (r.get("x_upstream") or "") else "GPU1" for r in rows if r.get("x_upstream"))
        ht.append(f"| `{fn}` | {len(rows)} | {sum(1 for r in rows if r.get('error'))} | {g['GPU0']} / {g['GPU1']} |")
    statuses = sorted(set(stat["baseline"]) | set(stat["trained"]))
    st_rows = [f"| {s} | {stat['baseline'][s]} | {stat['trained'][s]} |" for s in statuses]
    sus = suspects(q["trained"])
    sus_rows = [f"| `{i}` | {a.get('rbc', '—')} / {a.get('wbc', '—')} / {a.get('plt', '—')} | {s} | {w} | "
                f"<!-- เขียนเอง --> |" for i, a, s, w in sus] or ["| — | — | — | ไม่มีผู้สมัครจากเกณฑ์ · เลือกเองจากภาพ | — |"]
    # train/val log
    tl = list(csv.DictReader(open(res / "train" / "train-log.csv", encoding="utf-8")))
    vl = list(csv.DictReader(open(res / "train" / "val-log.csv", encoding="utf-8")))
    per_ep = {}
    for r in tl:
        per_ep.setdefault(int(float(r["epoch"])), []).append(float(r["train_loss"]))
    tavg = {e: sum(v) / len(v) for e, v in per_ep.items()}
    vbest = max(vl, key=lambda r: float(r["val_metric"]))
    vmin = min(vl, key=lambda r: float(r["val_loss"]))
    first, last = vl[0], vl[-1]
    fit = []
    for label, key, f in (("train_loss (เฉลี่ย epoch)", None, lambda r: tavg.get(int(r["epoch"]))),
                          ("val_loss", "val_loss", None), ("val mAP50", "val_metric", None)):
        vals = [f(r) if f else float(r[key]) for r in (first, vbest, last)]
        fit.append(f"| {label} | " + " | ".join(f"{v:.4f}" if v is not None else "—" for v in vals) + " |")
    fit.insert(0, f"| epoch | {first['epoch']} | {vbest['epoch']} | {last['epoch']} |")
    values = {
        "tag": TAG, "val_n": m["trained"].get("n"), "conf": cfg.get("conf_threshold"), "imgsz": cfg.get("image_size"),
        "val_table": "\n".join(vt), "selected_from": cfg.get("selected_from", cfg.get("selected_checkpoint")),
        "selection": cfg.get("selection", "—"), "hidden_n": len(q["trained"]), "hidden_table": "\n".join(ht),
        "status_table": "\n".join(st_rows), "suspects": "\n".join(sus_rows), "fit_table": "\n".join(fit),
        "tl_first": f"{tavg.get(min(tavg), 0):.4f}", "tl_last": f"{tavg.get(max(tavg), 0):.4f}",
        "vl_min": f"{float(vmin['val_loss']):.4f}", "vl_min_ep": vmin["epoch"], "vl_last": f"{float(last['val_loss']):.4f}",
    }
    write(res / "train" / "COMPARE.md", render("COMPARE.md.tmpl", values), force)


# ---------------------------------------------------------------- serving
def cmd_serving(res: Path, force: bool, c2_max_batch: str, c3_max_batch: str, wait_ms: str) -> dict:
    s = json.loads((res / "serving" / "summary.json").read_text())
    cap = {c: (s.get(c) or {}).get("capacity") for c in ("c1", "c2", "c3")}
    ratio = lambda a, b: f"{a / b:.2f}" if a is not None and b else "—"  # noqa: E731
    rows = []
    for c in ("c1", "c2", "c3"):
        seen = set()
        for lv in (s.get(c) or {}).get("levels", []):
            if lv["n"] in seen:
                continue
            seen.add(lv["n"])
            rows.append(f"| {c} | {lv['n']} | {lv['requests']} | {lv['error_rate_pct']} | {lv['throughput_rps']} | "
                        f"{lv['p95_ms']} | {'✓' if lv['pass'] else '✗'} |")
    c3 = [lv for lv in (s.get("c3") or {}).get("levels", []) if lv["run"] == 1]
    passed = [lv for lv in c3 if lv["n"] == cap["c3"]]
    nxt = [lv for lv in c3 if cap["c3"] is not None and lv["n"] > cap["c3"]]
    fo = s.get("failover") or {}
    tl = json.loads((res / "serving" / "failover_timeline.json").read_text()) if (res / "serving" / "failover_timeline.json").exists() else {}
    off = None
    if tl.get("t0_utc") and tl.get("stop_utc"):
        p = lambda x: dt.datetime.fromisoformat(x.replace("Z", "+00:00"))  # noqa: E731
        off = f"{(p(tl['stop_utc']) - p(tl['t0_utc'])).total_seconds():.1f}"
    values = {
        "tag": TAG, "slo_p95": (s.get("slo") or {}).get("p95_latency_ms", 500), "slo_err": (s.get("slo") or {}).get("error_rate_pct_lt", 1),
        "cap_c1": cap["c1"], "cap_c2": cap["c2"], "cap_c3": cap["c3"], "c2_max_batch": c2_max_batch,
        "c3_max_batch": c3_max_batch, "batch_wait": wait_ms, "r21": ratio(cap["c2"], cap["c1"]), "r32": ratio(cap["c3"], cap["c2"]),
        "levels_table": "\n".join(rows), "fo_n": fo.get("n_users"), "fo_e1": fo.get("errors_0_30"), "fo_e2": fo.get("errors_30_40"),
        "fo_e3": fo.get("errors_40_90"), "fo_pass": "ผ่าน" if fo.get("pass") else "ไม่ผ่าน", "fo_stop": tl.get("stop_utc"),
        "fo_off": off, "fo_restart": tl.get("restart_utc"), "fo_ups": ", ".join(tl.get("stopped_upstreams", [])),
        "c3_p95_pass": passed[0]["p95_ms"] if passed else None, "c3_next_n": nxt[0]["n"] if nxt else None,
        "c3_p95_next": nxt[0]["p95_ms"] if nxt else None, "c3_err_next": nxt[0]["error_rate_pct"] if nxt else None,
        "c3_tput_max": max((lv["throughput_rps"] for lv in c3), default=None),
    }
    if force is not None:
        write(res / "serving" / "SERVING.md", render("SERVING.md.tmpl", values), force)
    return values


# ---------------------------------------------------------------- cost
def money(x: str) -> float | None:
    m = re.search(r"-?\d+(\.\d+)?", (x or "").replace(",", ""))
    return float(m.group()) if m else None


def cmd_cost(res: Path, force: bool, billing: Path, instance_id: str, overrides: dict) -> float:
    rows = list(csv.DictReader(open(billing, encoding="utf-8-sig")))
    mine = [r for r in rows if instance_id and instance_id in json.dumps(r)] or [r for r in rows if TAG in json.dumps(r)]
    if not mine:
        raise SystemExit(f"ไม่พบแถวของ instance {instance_id or TAG} ใน {billing} · คอลัมน์: {list(rows[0]) if rows else []}")

    def col(r, *keys):
        """คอลัมน์แรกที่ชื่อมีคำใน keys · ไล่ตามลำดับความสำคัญของ keys (เช่น total ก่อน cost)"""
        for x in keys:
            for k in r:
                if x in k.lower():
                    return r[k]
        return None
    out, grand = [], 0.0
    for r in mine:
        gpu = overrides.get("gpu") or money(col(r, "gpu", "compute") or "")
        disk = overrides.get("disk") or money(col(r, "disk", "storage") or "")
        net = overrides.get("net") or money(col(r, "bandwidth", "transfer", "net") or "")
        total = overrides.get("total") or money(col(r, "total", "amount", "cost", "charge") or "")
        if total is None:
            total = sum(v for v in (gpu, disk, net) if v is not None)
        grand += total
        out.append(f"| {instance_id or col(r, 'instance', 'id')} | {TAG} | {overrides.get('gpu_name') or col(r, 'gpu_name', 'machine') or 'RTX 3090 × 2'} | "
                   f"{overrides.get('dph') or col(r, 'rate', 'dph', 'price') or '—'} | {overrides.get('start') or col(r, 'start', 'begin') or '—'} | "
                   f"{overrides.get('end') or col(r, 'end', 'stop') or '—'} | {fmt4(gpu)} | {fmt4(disk)} | {fmt4(net)} | **{fmt4(total)}** |")
    values = {"tag": TAG, "rows": "\n".join(out), "grand_total": fmt4(grand),
              "billing_exported": overrides.get("exported") or dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ"),
              "failed_rows": overrides.get("failed") or "ไม่มี"}
    if force is not None:
        write(res / "cost.md", render("cost.md.tmpl", values), force)
    return grand


def fmt4(v) -> str:
    return "—" if v is None else f"{v:.4f}"


# ---------------------------------------------------------------- delivery
def cmd_delivery(res: Path, force: bool) -> None:
    val = jsonl(res / "train" / "val_predictions.jsonl")
    qrows = []
    for model_set, label in ((val, "validation"),):
        mm = {mdl: ev.compute_metrics([(r["answer"], r["truth"]) for r in model_set if r["model"] == mdl])
              for mdl in ("baseline", "trained")}
        for k in METRICS:
            qrows.append(f"| {label} | `{k}` | {fmt(mm['baseline'].get(k))} | {fmt(mm['trained'].get(k))} |")
    qrows.append("| ชุดวัดผลลับ | `status_agreement` | (ผู้สอนคำนวณจากเฉลยลับ) | (ผู้สอนคำนวณจากเฉลยลับ) |")
    sv = cmd_serving(res, None, "", "", "") if (res / "serving" / "summary.json").exists() else {}
    cost_total = "—"
    cm = res / "cost.md"
    if cm.exists():
        m = re.search(r"ยอดรวมทั้งหมด: \*\*([\d.]+)", cm.read_text(encoding="utf-8"))
        cost_total = m.group(1) if m else "—"
    values = {"tag": TAG, "quality_rows": "\n".join(qrows), "cap_c1": sv.get("cap_c1"), "cap_c2": sv.get("cap_c2"),
              "cap_c3": sv.get("cap_c3"), "fo_e3": sv.get("fo_e3"), "fo_pass": sv.get("fo_pass"), "cost_total": cost_total}
    write(HW / "DELIVERY.md" if res.resolve() == (HW / "results").resolve() else res / "DELIVERY.md",
          render("DELIVERY.md.tmpl", values), force)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("what", choices=("compare", "serving", "cost", "delivery", "all"))
    ap.add_argument("--results", type=Path, default=HW / "results")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--c2-max-batch", default="32")
    ap.add_argument("--c3-max-batch", default="32")
    ap.add_argument("--batch-wait-ms", default="5")
    ap.add_argument("--billing", type=Path)
    ap.add_argument("--instance-id", default="")
    for k in ("gpu", "disk", "net", "total"):
        ap.add_argument(f"--{k}", type=float, help=f"แทนค่า {k} จาก CSV (USD)")
    for k in ("gpu-name", "dph", "start", "end", "exported", "failed"):
        ap.add_argument(f"--{k}")
    a = ap.parse_args(argv)
    res = a.results
    todo = ("compare", "serving", "cost", "delivery") if a.what == "all" else (a.what,)
    for w in todo:
        if w == "compare":
            cmd_compare(res, a.force)
        elif w == "serving":
            cmd_serving(res, a.force, a.c2_max_batch, a.c3_max_batch, a.batch_wait_ms)
        elif w == "cost":
            if not a.billing:
                if a.what == "all":
                    print("ข้าม cost (ไม่มี --billing)")
                    continue
                ap.error("cost ต้องมี --billing")
            ov = {k: getattr(a, k.replace("-", "_")) for k in ("gpu", "disk", "net", "total", "gpu_name", "dph", "start",
                                                                "end", "exported", "failed") if getattr(a, k.replace("-", "_"), None) is not None}
            cmd_cost(res, a.force, a.billing, a.instance_id, ov)
        else:
            cmd_delivery(res, a.force)
    return 0


if __name__ == "__main__":
    sys.exit(main())
