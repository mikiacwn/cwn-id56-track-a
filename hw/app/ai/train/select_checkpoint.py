#!/usr/bin/env python3
"""BloodCount · เลือก checkpoint และ conf_threshold จาก Validation Set เท่านั้น · รันในช่วง `eval` (ไม่กินเวลา train)

- ตัวเลือก: best.pt (fitness ของ Ultralytics) และ last.pt จากโฟลเดอร์ run ของ train.py (`run_weights` ใน train-config.json)
- ทำนาย Validation Set 73 ภาพด้วย imgsz และ HALF เดียวกับตอนเสิร์ฟ (ai/serve/server.py ค่าเริ่ม HALF=1)
  เก็บทุกกรอบ conf ≥ 0.10 แล้วไล่ conf_threshold 0.10–0.90 ทีละ 0.01 คิด status_agreement (กติกา R1–R4 + G7)
- เลือกคู่ (checkpoint, conf_threshold) ที่ status_agreement สูงสุด · เสมอ → WAPE รวมต่ำสุด → ใกล้ 0.25 → best.pt ก่อน
- เขียนใหม่: weights/best.pt (checkpoint ที่เลือก) · train-config.json (conf_threshold · selected_checkpoint)
  · model-card.json (sha256 ของ best.pt/baseline.pt) · conf-sweep.json
- ห้ามแตะ Test Set และชุดวัดผลลับ: อ่านเฉพาะ split val ของ data.yaml (eval_val.split_images ปฏิเสธ test)

  python3 ai/train/select_checkpoint.py                  # บนเครื่องที่เช่า หลัง echo eval > ~/hw/PHASE
  python3 ai/train/select_checkpoint.py --dry-run        # ตรวจไฟล์ที่ต้องใช้ ไม่โหลดโมเดล
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(APP / "ai" / "eval"))
sys.path.insert(0, str(APP / "ai" / "train"))
import eval_val as ev  # noqa: E402

PREFER = 0.25


def pick(sweeps: dict[str, dict]) -> tuple[str, dict]:
    """ข้ามทุก checkpoint × threshold: status_agreement สูงสุด → WAPE รวมต่ำ → ใกล้ 0.25 → ลำดับตัวเลือก"""
    rank = {name: i for i, name in enumerate(sweeps)}
    best = None
    for name, sw in sweeps.items():
        for r in sw["sweep"]:
            w = sum(r[f"wape_{k}"] or 0.0 for k in ev.KEYS)
            key = (-(r["status_agreement"] or 0.0), round(w, 6), abs(r["conf_threshold"] - PREFER), rank[name])
            if best is None or key < best[0]:
                best = (key, name, r)
    return best[1], best[2]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=ev.DEFAULT_DATA)
    ap.add_argument("--results", type=Path, default=ev.DEFAULT_RESULTS)
    ap.add_argument("--run-weights", type=Path, default=None, help="ค่าเริ่ม run_weights ใน train-config.json")
    ap.add_argument("--device", default="0")
    ap.add_argument("--half", type=int, default=1, help="ต้องตรงกับ HALF ของ server.py (ค่าเริ่ม 1)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)

    cfg_p = a.results / "train-config.json"
    if not cfg_p.exists():
        sys.exit(f"ไม่พบ {cfg_p} · รัน train.py ก่อน")
    cfg = json.loads(cfg_p.read_text(encoding="utf-8"))
    run_w = a.run_weights or Path(cfg.get("run_weights", ""))
    cands = {k: run_w / k for k in ("best.pt", "last.pt") if (run_w / k).exists()}
    wdir = a.results / "weights"
    if a.dry_run:
        print(f"[dry-run] config ok · imgsz={cfg.get('image_size')} · ตัวเลือก {list(cands)} จาก {run_w} · "
              f"baseline {(wdir / 'baseline.pt').exists()} · data {a.data.exists()} · half={a.half}")
        return 0
    if not cands:
        sys.exit(f"ไม่พบ best.pt/last.pt ใน {run_w}")
    if not (wdir / "baseline.pt").exists():
        sys.exit(f"ไม่พบ {wdir / 'baseline.pt'}")
    imgsz = int(cfg["image_size"])
    imgs, truths = ev.load_truths(a.data)
    print(f"[select] Validation Set {len(imgs)} ภาพ · imgsz {imgsz} · half={bool(a.half)} · ตัวเลือก {list(cands)}")
    sweeps = {}
    for name, path in cands.items():
        preds = ev.predict_local(path, imgs, imgsz, a.device, half=bool(a.half))
        rows = ev.sweep_conf(preds, truths)
        top = ev.pick_best(rows)
        sweeps[name] = {"path": str(path), "best": top, "sweep": rows}
        print(f"[select] {name}: conf={top['conf_threshold']:.2f} status_agreement={top['status_agreement']}", flush=True)
    sel_name, sel = pick(sweeps)
    thr = sel["conf_threshold"]

    bpred = ev.predict_local(wdir / "baseline.pt", imgs, imgsz, a.device, half=bool(a.half))
    base_m = ev.compute_metrics([(ev.count_answer(bpred[p.stem], thr), truths[p.stem]) for p in imgs])

    shutil.copy2(cands[sel_name], wdir / "best.pt")
    best_epoch = cfg.get("ultralytics_best_epoch") if sel_name == "best.pt" else cfg.get("epochs")
    cfg.update({
        "conf_threshold": thr,
        "selected_checkpoint": "best.pt",
        "selected_from": f"{sel_name} (epoch {best_epoch})",
        "selection": "status_agreement บน Validation Set 73 ภาพ (กติกา R1–R4 + G7) · ไล่ conf 0.10–0.90 ทีละ 0.01 "
                     "· ทำนายด้วย half เดียวกับตอนเสิร์ฟ",
        "selection_half": bool(a.half),
        "val_metrics": {"trained": {k: v for k, v in sel.items() if k != "conf_threshold"}, "baseline": base_m},
    })
    cfg_p.write_text(json.dumps(cfg, ensure_ascii=False, indent=2))
    (a.results / "conf-sweep.json").write_text(json.dumps(sweeps, ensure_ascii=False, indent=1))
    import train as tr                                   # write_model_card (sha256 ของ asset ใน Release)
    card = tr.write_model_card(a.results, wdir, cfg["base_model"], cfg["train_seconds"], best_epoch)
    print(f"[select] เลือก {sel_name} · conf_threshold={thr} · val status_agreement trained={sel['status_agreement']} "
          f"baseline={base_m['status_agreement']} · model-card: " +
          ", ".join(f"{f['name']} {f['sha256'][:12]}" for f in card["files"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
