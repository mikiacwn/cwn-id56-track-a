#!/usr/bin/env python3
"""BloodCount · วัดผลบน Validation Set (73 ภาพของ bccd-ouzjz v2) ทั้ง Baseline และโมเดลที่เทรน

- กติกาสถานะ R1–R4 + G7 เขียนให้ผลตรงกับ web/lib/rules.ts (DESIGN.md 4.1 · BUG_MODE=0)
- ตัวชี้วัดตาม PROBLEM.md หัวข้อ 6: status_agreement · wape_rbc/wbc/plt · acc_wbc (ทศนิยม 1 ตำแหน่ง)
- เขียน results/train/val_predictions.jsonl ตาม schema กลาง (มีช่อง truth) 73 บรรทัดต่อโมเดล
- ไฟล์นี้เป็นไลบรารีให้ ai/train/train.py ใช้เลือก conf_threshold ด้วย (ฟังก์ชันชุดเดียวกัน)

ตัวอย่าง:
- ค่าเริ่ม --mode http: ส่งภาพ validation ผ่าน NGINX :8080 ทีละ 1 คำขอ (4 พร้อมกัน) แบบเดียวกับชุดวัดผลลับ
  → request_id / x_upstream / status มาจาก header จริง · ต้องเสิร์ฟโมเดลของรอบนั้นอยู่ (preflight ตรวจให้)
  รันทีละรุ่นได้: บรรทัดของรุ่นอื่นในไฟล์เดิมถูกเก็บไว้
- --mode local (สำรอง ไม่ผ่าน NGINX): request_id · x_upstream · status เป็น null (ไม่สร้างค่าปลอม)

ตัวอย่าง:
  python ai/eval/eval_val.py --dry-run                      # ทดสอบกติกา/สูตรกับตารางค่าขอบ ไม่ต้องมี GPU
  MODEL_PATH=.../baseline.pt ai/serve/start_c3.sh && python ai/eval/eval_val.py --models baseline
  MODEL_PATH=.../best.pt     ai/serve/start_c3.sh && python ai/eval/eval_val.py --models trained
  python ai/eval/eval_val.py --mode local                   # สำรอง: โหลด baseline.pt + best.pt ด้วย Ultralytics
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import datetime as dt
import json
import os
import sys
import uuid
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

TAG = os.environ.get("STUDENT_TAG", "hw-56a-3725t0")
SEED = 1201939752
APP = Path(__file__).resolve().parents[2]
DEFAULT_RESULTS = Path(os.environ.get("RESULTS_DIR", APP / "results")) / "train"
DEFAULT_DATA = Path(os.environ.get("BCCD_ROOT", APP / "data" / "bccd")) / "data.yaml"
RAW_MIN_CONF = 0.10  # raw.boxes มีทุกกรอบที่ conf >= 0.10
CLASS_MAP = {"rbc": "rbc", "wbc": "wbc", "platelets": "plt"}  # ยึดชื่อคลาส ไม่ยึดเลขคลาส
KEYS = ("rbc", "wbc", "plt")
IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp"}

# ---------------------------------------------------------------- rules (= web/lib/rules.ts)
RANK = {"OK": 0, "WARN": 1, "ALERT": 2, "INVALID": 3}


def evaluate_status(rbc: int, wbc: int, plt: int) -> str:
    T = rbc + wbc + plt
    hits = ["OK"]
    if T == 0 or T > 40:  # R4
        hits.append("INVALID")
    if wbc >= 3:  # R1
        hits.append("ALERT")
    elif wbc == 2:
        hits.append("WARN")
    if plt >= 4:  # R2 (อย่างน้อย WARN)
        hits.append("WARN")
    if rbc < 5:  # R3
        hits.append("ALERT")
    elif rbc <= 7:
        hits.append("WARN")
    return max(hits, key=lambda s: RANK[s])  # G7: INVALID > ALERT > WARN > OK


def status_of(answer: dict | None) -> str | None:
    if answer is None:
        return None
    return evaluate_status(int(answer["rbc"]), int(answer["wbc"]), int(answer["plt"]))


# ---------------------------------------------------------------- metrics (PROBLEM.md §6)
def r1(x: float | None) -> float | None:
    if x is None:
        return None
    return float(Decimal(repr(x)).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def compute_metrics(pairs: list[tuple[dict | None, dict]]) -> dict:
    """pairs = [(answer หรือ None, truth)] · answer เป็น None = สถานะไม่ตรง และใช้จำนวน 0 ทุกคลาส"""
    n = len(pairs)
    if n == 0:
        return {"n": 0}
    agree = acc = 0
    err = {k: 0 for k in KEYS}
    tot = {k: 0 for k in KEYS}
    for ans, truth in pairs:
        a = ans if ans is not None else {k: 0 for k in KEYS}
        if ans is not None and status_of(ans) == status_of(truth):
            agree += 1
        if a["wbc"] == truth["wbc"]:
            acc += 1
        for k in KEYS:
            err[k] += abs(int(a[k]) - int(truth[k]))
            tot[k] += int(truth[k])
    out = {"n": n, "status_agreement": r1(agree / n * 100)}
    for k in KEYS:
        out[f"wape_{k}"] = r1(err[k] / tot[k] * 100) if tot[k] else None
    out["acc_wbc"] = r1(acc / n * 100)
    return out


def _thr_key(thr: float) -> int:
    return int(round(thr * 100))  # เทียบด้วยจำนวนเต็ม (0.25 → 25) กันเลขทศนิยมคลาดเคลื่อน


def count_answer(boxes: list[dict], conf_threshold: float) -> dict:
    """answer = จำนวนกรอบที่ conf (ปัด 4 ตำแหน่งแบบเดียวกับ raw) >= conf_threshold แยกคลาส"""
    thr4 = _thr_key(conf_threshold) * 100  # หน่วย 1e-4
    out = {k: 0 for k in KEYS}
    for b in boxes:
        key = CLASS_MAP.get(str(b["cls"]).strip().lower())
        if key is None:
            continue
        if int(round(float(b["conf"]) * 10000)) >= thr4:
            out[key] = min(out[key] + 1, 999)
    return out


def sweep_conf(preds: dict[str, list[dict]], truths: dict[str, dict],
               lo: float = 0.10, hi: float = 0.90, step: float = 0.01) -> list[dict]:
    """คิด status_agreement ทุกค่า threshold (เฉพาะ validation) คืนรายการเรียงตาม threshold"""
    rows = []
    for t in range(_thr_key(lo), _thr_key(hi) + 1, max(1, _thr_key(step))):
        thr = t / 100
        m = compute_metrics([(count_answer(preds[i], thr), truths[i]) for i in sorted(truths)])
        rows.append({"conf_threshold": thr, **m})
    return rows


def pick_best(rows: list[dict], prefer: float = 0.25) -> dict:
    """เลือก status_agreement สูงสุด · เสมอ → WAPE รวมต่ำสุด → ใกล้ prefer"""
    def key(r):
        w = sum(r[f"wape_{k}"] or 0.0 for k in KEYS)
        return (-(r["status_agreement"] or 0.0), w, abs(r["conf_threshold"] - prefer))
    return min(rows, key=key)


# ---------------------------------------------------------------- dataset helpers
def load_yaml(path: Path) -> dict:
    import yaml  # PyYAML (ติดมากับ ultralytics)
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def class_names(cfg: dict) -> dict[int, str]:
    names = cfg["names"]
    if isinstance(names, dict):
        return {int(k): str(v) for k, v in names.items()}
    return {i: str(n) for i, n in enumerate(names)}


def split_images(data_yaml: Path, split: str) -> list[Path]:
    """split = 'train' หรือ 'val' เท่านั้น (ห้ามใช้ test)"""
    if split not in ("train", "val"):
        raise ValueError("ใช้ได้เฉพาะ train / val · ห้ามแตะ Test Set")
    cfg = load_yaml(data_yaml)
    root = Path(cfg.get("path") or data_yaml.parent)
    if not root.is_absolute():
        root = (data_yaml.parent / root).resolve()
    d = Path(cfg[split])
    d = d if d.is_absolute() else root / d
    return sorted(p for p in d.iterdir() if p.suffix.lower() in IMG_EXT)


def label_path(img: Path) -> Path:
    parts = list(img.parts)
    idx = len(parts) - 1 - parts[::-1].index("images")
    parts[idx] = "labels"
    return Path(*parts).with_suffix(".txt")


def truth_counts(img: Path, names: dict[int, str]) -> dict:
    out = {k: 0 for k in KEYS}
    lp = label_path(img)
    if lp.exists():
        for line in lp.read_text().splitlines():
            tok = line.split()
            if not tok:
                continue
            key = CLASS_MAP.get(names.get(int(float(tok[0])), "").strip().lower())
            if key:
                out[key] += 1
    return out


def load_truths(data_yaml: Path) -> tuple[list[Path], dict[str, dict]]:
    names = class_names(load_yaml(data_yaml))
    unknown = [n for n in names.values() if n.strip().lower() not in CLASS_MAP]
    if unknown:
        print(f"[warn] คลาสที่ไม่ใช่ RBC/WBC/Platelets จะไม่ถูกนับ: {unknown}", file=sys.stderr)
    imgs = split_images(data_yaml, "val")
    return imgs, {p.stem: truth_counts(p, names) for p in imgs}


# ---------------------------------------------------------------- inference
def boxes_from_result(res, min_conf: float = RAW_MIN_CONF) -> list[dict]:
    names = res.names
    out = []
    b = res.boxes
    if b is None:
        return out
    for xyxy, conf, cls in zip(b.xyxy.tolist(), b.conf.tolist(), b.cls.tolist()):
        c = round(float(conf), 4)
        if c < min_conf:
            continue
        out.append({"cls": names[int(cls)], "conf": c, "xyxy": [int(round(v)) for v in xyxy]})
    return out


def predict_local(weights: Path, images: list[Path], imgsz: int, device: str = "0",
                  batch: int = 16, half: bool = False) -> dict[str, list[dict]]:
    """half ต้องตรงกับ HALF ของ ai/serve/server.py (ค่าเริ่ม 1) เมื่อใช้เลือก conf_threshold"""
    from ultralytics import YOLO
    model = YOLO(str(weights))
    try:
        import torch
        half = bool(half and torch.cuda.is_available() and str(device) != "cpu")
    except ImportError:
        half = False
    preds: dict[str, list[dict]] = {}
    for i in range(0, len(images), batch):
        chunk = images[i:i + batch]
        results = model.predict([str(p) for p in chunk], imgsz=imgsz, conf=RAW_MIN_CONF, iou=0.7,
                                max_det=300, device=device, half=half, verbose=False)
        for p, res in zip(chunk, results):
            preds[p.stem] = boxes_from_result(res)
    return preds


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


# ---------------------------------------------------------------- self-test (--dry-run)
EDGE_CASES = [  # (rbc, wbc, plt, expected) จาก PROBLEM.md §5 และ §9
    (11, 1, 1, "OK"), (11, 2, 1, "WARN"), (11, 3, 1, "ALERT"), (11, 4, 1, "ALERT"),
    (11, 1, 3, "OK"), (11, 1, 4, "WARN"), (11, 1, 5, "WARN"),
    (4, 1, 1, "ALERT"), (5, 1, 1, "WARN"), (6, 1, 1, "WARN"), (7, 1, 1, "WARN"), (8, 1, 1, "OK"), (9, 1, 1, "OK"),
    (0, 0, 0, "INVALID"), (0, 1, 0, "ALERT"), (0, 1, 1, "ALERT"),
    (37, 1, 1, "OK"), (38, 1, 1, "OK"), (39, 1, 1, "INVALID"),
    (39, 3, 0, "INVALID"), (6, 3, 1, "ALERT"), (12, 1, 1, "OK"),
]


def self_test() -> None:
    bad = [(c, evaluate_status(*c[:3])) for c in EDGE_CASES if evaluate_status(*c[:3]) != c[3]]
    assert not bad, f"rules ไม่ตรงตารางค่าขอบ: {bad}"
    t = lambda r, w, p: {"rbc": r, "wbc": w, "plt": p}  # noqa: E731
    m = compute_metrics([(t(11, 1, 1), t(12, 1, 1)), (t(8, 1, 0), t(9, 2, 0)),
                         (t(7, 1, 3), t(6, 1, 4)), (t(15, 1, 4), t(15, 1, 2))])
    exp = {"status_agreement": 50.0, "wape_rbc": 7.1, "wape_wbc": 20.0, "wape_plt": 42.9, "acc_wbc": 75.0}
    assert all(m[k] == v for k, v in exp.items()), f"สูตรไม่ตรงตัวอย่างคำนวณด้วยมือ: {m}"
    assert compute_metrics([(None, t(0, 0, 0))])["status_agreement"] == 0.0  # null = ไม่ตรงเสมอ
    boxes = [{"cls": "RBC", "conf": 0.25}, {"cls": "RBC", "conf": 0.2499}, {"cls": "WBC", "conf": 0.9},
             {"cls": "Platelets", "conf": 0.5}]
    assert count_answer(boxes, 0.25) == {"rbc": 1, "wbc": 1, "plt": 1}
    print(f"[self-test] rules {len(EDGE_CASES)} ค่าขอบ ผ่าน · ตัวอย่างคำนวณ {m} ผ่าน")


# ---------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=DEFAULT_DATA)
    ap.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    ap.add_argument("--config", type=Path, default=None, help="train-config.json (ค่าเริ่ม <results>/train-config.json)")
    ap.add_argument("--weights-dir", type=Path, default=None, help="โฟลเดอร์ baseline.pt/best.pt (ค่าเริ่ม <results>/weights)")
    ap.add_argument("--models", default="baseline,trained")
    ap.add_argument("--mode", choices=("local", "http"), default="http")
    ap.add_argument("--half", type=int, default=int(os.environ.get("HALF", "1")), help="local: 1 = FP16 เหมือนตอนเสิร์ฟ")
    ap.add_argument("--allow-fake", action="store_true", help="ซ้อมกับ HW_FAKE_MODEL=1 เท่านั้น")
    ap.add_argument("--skip-preflight", action="store_true", help="ซ้อมกับ mock เท่านั้น")
    ap.add_argument("--url", default="http://127.0.0.1:8080/v1/count")
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--device", default="0")
    ap.add_argument("--out", type=Path, default=None, help="ค่าเริ่ม <results>/val_predictions.jsonl")
    ap.add_argument("--dry-run", action="store_true", help="ทดสอบกติกา/สูตร และแสดงแผน ไม่รันโมเดล")
    a = ap.parse_args()

    cfg_path = a.config or a.results / "train-config.json"
    wdir = a.weights_dir or a.results / "weights"
    out = a.out or a.results / "val_predictions.jsonl"
    models = [m.strip() for m in a.models.split(",") if m.strip()]
    wfile = {"baseline": "baseline.pt", "trained": "best.pt"}

    self_test()
    if a.dry_run:
        print(f"[dry-run] data={a.data} (exists={a.data.exists()}) config={cfg_path} (exists={cfg_path.exists()})")
        print(f"[dry-run] mode={a.mode} models={models} weights={[str(wdir / wfile[m]) for m in models]} out={out}")
        if a.data.exists():
            imgs, truths = load_truths(a.data)
            print(f"[dry-run] validation {len(imgs)} ภาพ (ต้องเป็น 73)")
        return 0

    cfg = json.loads(cfg_path.read_text())
    thr, imgsz = float(cfg["conf_threshold"]), int(cfg["image_size"])
    imgs, truths = load_truths(a.data)
    if len(imgs) != 73:
        print(f"[warn] validation มี {len(imgs)} ภาพ (โจทย์กำหนด 73)", file=sys.stderr)

    summary = {"tag": TAG, "conf_threshold": thr, "imgsz": imgsz, "n": len(imgs), "mode": a.mode, "models": {}}
    out.parent.mkdir(parents=True, exist_ok=True)
    keep = []                                       # บรรทัดของรุ่นที่ไม่ได้รันรอบนี้ (รันทีละรุ่นได้)
    if out.exists():
        for line in out.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                if r.get("model") not in models:
                    keep.append(r)
    new_lines = []
    for model in models:
        if a.mode == "local":
            t0 = now_iso()
            preds = predict_local(wdir / wfile[model], imgs, imgsz, a.device, half=bool(a.half))
            t1 = now_iso()
            # ไม่ผ่าน NGINX → ไม่มี request_id / x_upstream / HTTP status จริง จึงเป็น null (ไม่สร้างค่าปลอม)
            recs = {p.stem: {"request_id": None, "x_upstream": None, "t_send": t0, "t_recv": t1,
                             "status": None, "raw": {"boxes": preds[p.stem], "conf_threshold": thr, "imgsz": imgsz},
                             "answer": count_answer(preds[p.stem], thr), "error": None} for p in imgs}
        else:
            import eval_hidden as eh                # import ตอนใช้ (eval_hidden import ไฟล์นี้)
            import loadgen as lg
            key = os.environ.get("AI_API_KEY", "")
            if not a.skip_preflight:
                eh.preflight(a.url, key, wfile[model], thr, imgsz, allow_fake=a.allow_fake)
            items = [lg.Item(p.stem, p.name, "image/png" if p.suffix.lower() == ".png" else "image/jpeg",
                             p.read_bytes()) for p in imgs]
            with cf.ThreadPoolExecutor(a.concurrency) as ex:
                futs = {it.id: ex.submit(eh.send_one, a.url, key, it, thr, imgsz) for it in items}
                recs = {k: v.result() for k, v in futs.items()}
        pairs = []
        for p in imgs:
            r = recs[p.stem]
            line = {"tag": TAG, "id": p.stem, "model": model, "request_id": r["request_id"],
                    "x_upstream": r["x_upstream"], "t_send": r["t_send"], "t_recv": r.get("t_recv"),
                    "status": r["status"], "raw": r["raw"], "answer": r["answer"],
                    "truth": truths[p.stem], "error": r["error"]}
            new_lines.append(line)
            pairs.append((r["answer"], truths[p.stem]))
        summary["models"][model] = compute_metrics(pairs)
        print(f"[{model}] {summary['models'][model]}")
    order = {"baseline": 0, "trained": 1}
    allrows = sorted(keep + new_lines, key=lambda r: (order.get(r["model"], 9), r["id"]))
    tmp = out.with_suffix(".jsonl.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        for r in allrows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    os.replace(tmp, out)
    for model in {r["model"] for r in keep}:        # สรุปของรุ่นเดิมจากไฟล์ (คำนวณซ้ำจาก answer/truth)
        summary["models"][model] = compute_metrics([(r["answer"], r["truth"]) for r in keep if r["model"] == model])
    if {"baseline", "trained"} <= summary["models"].keys():
        summary["delta_status_agreement"] = r1(summary["models"]["trained"]["status_agreement"]
                                               - summary["models"]["baseline"]["status_agreement"])
        print(f"[delta] trained − baseline = {summary['delta_status_agreement']} (เกณฑ์ ≥ 5.0)")
    # val-metrics.json อยู่นอก results/ ได้ แต่เก็บข้าง val_predictions เพื่อให้ COMPARE.md อ้างได้ (คำนวณซ้ำได้จากไฟล์ดิบ)
    (out.parent / "val-metrics.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
