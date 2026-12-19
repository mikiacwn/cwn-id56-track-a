#!/usr/bin/env python3
"""BloodCount · Fine-tune yolo11s.pt 3 คลาส (RBC · WBC · Platelets) บน bccd-ouzjz v2 · ช่วง `train` เท่านั้น

- seed 1201939752 ทุกไลบรารี · ≥ 10 epoch · ไม่ใช้ time= ของ Ultralytics (ใส่แล้วไม่หยุดตาม epochs)
  ใช้งบเวลาของเราเอง (--max-minutes · ค่าเริ่ม 45 จากเพดาน 60): หลังแต่ละ epoch ประมาณเวลาต่อ epoch
  ถ้าจำนวน epoch ที่ตั้งไว้ทำไม่ทัน "ลด epochs ให้พอดีงบ" แล้วตั้ง LR scheduler ใหม่ (วิธีเดียวกับโหมด time ของ
  Ultralytics) ทำให้ LR ลดจนจบและ close_mosaic ยังทำงานใน 10 epoch สุดท้าย · ไม่ต่ำกว่า 10 epoch
- cache=True (ภาพทั้ง 255 อยู่ใน RAM) · batch 32 · workers 8 → GPU ไม่รอ dataloader (K4 มัธยฐาน util ≥ 30%)
- baseline.pt = คัดลอก last.pt หลัง Ultralytics บันทึกไฟล์ของ "จบ epoch ที่ 3" แล้ว (callback on_model_save)
- **ไม่เลือก conf_threshold ในช่วง train** (กันช่วง train เกิน 60 นาที · K5): จบการเทรนแล้วเขียน
  weights/best.pt ชั่วคราว (best.pt ตาม fitness ของ Ultralytics) · train-config.json ที่ conf_threshold = null
  · model-card.json · curves.png แล้วจบ → ช่วง `eval` รัน ai/train/select_checkpoint.py เลือก checkpoint
  และ conf_threshold จาก Validation Set ด้วย HALF เดียวกับตอนเสิร์ฟ แล้วเขียน 3 ไฟล์นั้นใหม่
- เขียน results/train/: train-log.csv (ทุก optimizer step) · val-log.csv (ทุก epoch) · train-config.json
  · model-card.json · curves.png · data.yaml · weights/{best.pt,baseline.pt}

ตัวอย่าง:
  python ai/train/prepare_data.py                # ดาวน์โหลด train 255 / val 73 (ห้ามแตะ test) · ช่วง setup
  python ai/train/train.py --dry-run             # ตรวจค่าและแผน ไม่ต้องมี GPU/ultralytics
  python ai/train/train.py                       # ช่วง train (ค่าเริ่ม 300 epoch · batch 32 · งบ 45 นาที)
  python ai/train/select_checkpoint.py           # ช่วง eval
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import hashlib
import json
import os
import random
import shutil
import sys
import time
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(APP / "ai" / "eval"))
import eval_val as ev  # noqa: E402  (rules + metrics ชุดเดียวกับการวัดผล)

TAG = ev.TAG
SEED = ev.SEED  # 1201939752 จากสูตร nonce ของโจทย์
BASE_MODEL = "yolo11s.pt"
BASELINE_EPOCH = 3  # นับ epoch แรกเป็น 1
MIN_EPOCHS = 10


def now_iso() -> str:
    return ev.now_iso()


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def seed_everything(seed: int) -> None:
    os.environ["PYTHONHASHSEED"] = str(seed)
    random.seed(seed)
    try:
        import numpy as np
        np.random.seed(seed)
    except ImportError:
        pass
    try:
        import torch
        torch.manual_seed(seed)
        torch.cuda.manual_seed_all(seed)
    except ImportError:
        pass


class CsvLog:
    """เขียนต่อท้ายแล้ว flush ทุกบรรทัด ให้ Live Training Dashboard tail ได้ทันที"""

    def __init__(self, path: Path, header: list[str]):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.f = open(path, "w", newline="", encoding="utf-8")
        self.w = csv.writer(self.f)
        self.w.writerow(header)
        self.f.flush()

    def row(self, *vals) -> None:
        self.w.writerow(vals)
        self.f.flush()

    def close(self) -> None:
        self.f.close()


class Recorder:
    """callbacks ของ Ultralytics: ล็อกทุก step/epoch · baseline.pt จบ epoch 3 · งบเวลา · best_epoch"""

    def __init__(self, a, results: Path, weights_out: Path):
        self.a = a
        self.weights_out = weights_out
        self.t0 = time.time()
        self.step = 0
        self.best_epoch = None
        self.epochs_done = 0
        self.baseline_saved = False
        self.train_epochs_seen = 0
        self.epoch_times: list[float] = []
        self.t_epoch = None
        self.shrunk_to = None
        self.train_log = CsvLog(results / "train-log.csv",
                                ["tag", "ts_utc", "step", "epoch", "train_loss", "lr", "gpu_mem_mb"])
        self.val_log = CsvLog(results / "val-log.csv", ["tag", "ts_utc", "epoch", "step", "val_loss", "val_metric"])

    @staticmethod
    def _gpu_mem_mb() -> float:
        try:
            import torch
            return round(torch.cuda.memory_reserved() / 2**20, 1) if torch.cuda.is_available() else 0.0
        except Exception:  # noqa: BLE001
            return 0.0

    @staticmethod
    def _loss_sum(items) -> float:
        """loss รวม (box + cls + dfl) · Ultralytics 8.4 เก็บเป็น dict · รุ่นเก่าเป็น tensor"""
        if items is None:
            return float("nan")
        if isinstance(items, dict):
            return float(sum(float(v) for v in items.values()))
        return float(items.sum())

    def on_train_batch_end(self, tr) -> None:
        # nbs = batch → accumulate = 1 → 1 batch = 1 optimizer step
        self.step += 1
        loss = self._loss_sum(getattr(tr, "loss_items", None))
        lr = float(tr.optimizer.param_groups[0]["lr"])
        self.train_log.row(TAG, now_iso(), self.step, tr.epoch + 1, f"{loss:.5f}", f"{lr:.6g}", self._gpu_mem_mb())

    def on_train_epoch_end(self, tr) -> None:
        self.train_epochs_seen = tr.epoch + 1      # เรียกเฉพาะใน loop เทรน (final_eval ไม่เรียก)

    def on_model_save(self, tr) -> None:
        ep = tr.epoch + 1
        if tr.fitness is not None and tr.best_fitness == tr.fitness:
            self.best_epoch = ep  # Ultralytics เพิ่งเขียน best.pt ของ epoch นี้
        if ep == BASELINE_EPOCH and not self.baseline_saved:
            src = Path(tr.last)  # last.pt ของ epoch 3 ถูกบันทึกแล้วก่อน callback นี้
            dst = self.weights_out / "baseline.pt"
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            self.baseline_saved = True
            print(f"[baseline] คัดลอก {src} → {dst} (จบ epoch {ep})", flush=True)

    def on_fit_epoch_end(self, tr) -> None:
        ep = tr.epoch + 1
        if ep != self.train_epochs_seen or ep <= self.epochs_done:
            return  # final_eval() ของ Ultralytics เรียก callback นี้ซ้ำ (epoch + 1) หลัง validate best.pt → ไม่ล็อก
        self.epochs_done = ep
        m = tr.metrics or {}
        val_loss = sum(float(v) for k, v in m.items() if k.startswith("val/"))
        map50 = float(m.get("metrics/mAP50(B)", float("nan")))
        self.val_log.row(TAG, now_iso(), ep, self.step, f"{val_loss:.5f}", f"{map50:.5f}")
        now = time.time()
        if self.t_epoch is not None:
            self.epoch_times.append(now - self.t_epoch)
        self.t_epoch = now
        self.fit_budget(tr, ep, now)

    def fit_budget(self, tr, ep: int, now: float) -> None:
        """ลด tr.epochs ให้จบภายในงบ (เผื่อ final_eval + บันทึกไฟล์ 2 epoch) · ไม่เพิ่ม epoch เกินที่ตั้ง"""
        budget = self.a.max_minutes * 60
        elapsed = now - self.t0
        recent = self.epoch_times[-5:]
        per_epoch = (sum(recent) / len(recent)) if recent else elapsed / ep
        fit = ep + int((budget - elapsed) / max(per_epoch, 1e-3)) - 2
        if ep >= MIN_EPOCHS and elapsed + per_epoch > budget:
            print(f"[budget] หยุดหลัง epoch {ep}: ใช้ {elapsed/60:.1f} นาที จากงบ {self.a.max_minutes} นาที", flush=True)
            tr.stop = True
            return
        if ep >= 3 and fit < tr.epochs:
            new_epochs = max(MIN_EPOCHS, fit, ep + 1)
            if new_epochs < tr.epochs:
                tr.epochs = tr.args.epochs = new_epochs
                tr._setup_scheduler()                # lf อ่าน self.epochs ใหม่ (วิธีเดียวกับโหมด time ของ Ultralytics)
                tr.scheduler.last_epoch = tr.epoch
                self.shrunk_to = new_epochs
                print(f"[budget] epoch {ep}: {per_epoch:.1f} s/epoch · ใช้ไป {elapsed/60:.1f} นาที → ลด epochs เหลือ "
                      f"{new_epochs} ให้จบใน {self.a.max_minutes} นาที", flush=True)

    def attach(self, model) -> None:
        for name in ("on_train_batch_end", "on_train_epoch_end", "on_model_save", "on_fit_epoch_end"):
            model.add_callback(name, getattr(self, name))

    def close(self) -> None:
        self.train_log.close()
        self.val_log.close()


def plot_curves(results: Path) -> None:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    tl = list(csv.DictReader(open(results / "train-log.csv", encoding="utf-8")))
    vl = list(csv.DictReader(open(results / "val-log.csv", encoding="utf-8")))
    if not tl or not vl:
        return
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.5))
    ax[0].plot([int(r["step"]) for r in tl], [float(r["train_loss"]) for r in tl], lw=0.8, label="train_loss (step)")
    ax[0].plot([int(r["step"]) for r in vl], [float(r["val_loss"]) for r in vl], "o-", label="val_loss (epoch)")
    ax[0].set_xlabel("step"), ax[0].set_ylabel("loss"), ax[0].legend(), ax[0].grid(alpha=0.3)
    ax[1].plot([int(r["epoch"]) for r in vl], [float(r["val_metric"]) for r in vl], "o-", color="tab:green")
    ax[1].axvline(BASELINE_EPOCH, ls="--", color="gray", label="baseline (epoch 3)")
    ax[1].set_xlabel("epoch"), ax[1].set_ylabel("val mAP50"), ax[1].legend(), ax[1].grid(alpha=0.3)
    fig.suptitle(f"{TAG} · yolo11s · seed {SEED}")
    fig.tight_layout()
    fig.savefig(results / "curves.png", dpi=110)
    plt.close(fig)


def strip(p: Path) -> None:
    try:
        from ultralytics.utils.torch_utils import strip_optimizer
        strip_optimizer(str(p))
    except Exception as e:  # noqa: BLE001
        print(f"[warn] strip_optimizer({p}) ล้ม: {e}", file=sys.stderr)


def write_model_card(results: Path, weights_out: Path, base_model: str, train_seconds: float,
                     best_epoch) -> dict:
    files = []
    for fn in ("best.pt", "baseline.pt"):
        p = weights_out / fn
        files.append({"name": fn, "sha256": sha256_file(p), "bytes": p.stat().st_size})
    card = {"tag": TAG, "base_model": base_model, "train_seconds": train_seconds, "best_epoch": best_epoch,
            "files": files}
    (results / "model-card.json").write_text(json.dumps(card, ensure_ascii=False, indent=2))
    return card


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--data", type=Path, default=ev.DEFAULT_DATA, help="data.yaml ที่ prepare_data.py สร้าง (train+val เท่านั้น)")
    ap.add_argument("--results", type=Path, default=ev.DEFAULT_RESULTS)
    ap.add_argument("--model", default=BASE_MODEL)
    ap.add_argument("--epochs", type=int, default=300, help="เพดาน · ลดเองถ้างบเวลาไม่พอ")
    ap.add_argument("--imgsz", type=int, default=640)
    ap.add_argument("--batch", type=int, default=32)
    ap.add_argument("--lr0", type=float, default=0.01)
    ap.add_argument("--optimizer", default="SGD")
    ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--device", default="0", help="GPU 1 ใบตามแทร็ก A")
    ap.add_argument("--max-minutes", type=float, default=45.0,
                    help="งบเวลา model.train() (เพดานโจทย์ 60 นาทีนับทั้งช่วง train · เผื่อโหลด/cache/final_eval)")
    ap.add_argument("--cache", default="ram", help="ram (ค่าเริ่ม) · disk · false")
    ap.add_argument("--fraction", type=float, default=1.0, help=argparse.SUPPRESS)  # ซ้อมบน CPU เท่านั้น
    ap.add_argument("--allow-small-data", action="store_true", help=argparse.SUPPRESS)  # ซ้อมด้วยข้อมูลสังเคราะห์
    ap.add_argument("--project", type=Path, default=APP / "runs" / "train")
    ap.add_argument("--name", default="yolo11s-bccd")
    ap.add_argument("--seed", type=int, default=SEED)
    ap.add_argument("--dry-run", action="store_true", help="ตรวจค่า/ไฟล์และพิมพ์แผน ไม่เทรน")
    a = ap.parse_args()

    if a.seed != SEED:
        ap.error(f"seed ต้องเป็น {SEED} ตามสูตร nonce")
    if a.epochs < MIN_EPOCHS:
        ap.error(f"epochs ต้อง ≥ {MIN_EPOCHS}")
    if a.max_minutes > 60:
        ap.error("ช่วง train ต้องไม่เกิน 60 นาที")

    results = a.results
    weights_out = results / "weights"
    train_kwargs = dict(data=str(a.data), epochs=a.epochs, imgsz=a.imgsz, batch=a.batch, nbs=a.batch,
                        lr0=a.lr0, optimizer=a.optimizer, seed=SEED, deterministic=True, device=a.device,
                        workers=a.workers, project=str(a.project), name=a.name, exist_ok=True,
                        patience=a.epochs + 1, val=True, save=True, plots=True, amp=True, verbose=True,
                        cache=(False if a.cache in ("false", "0", "") else (True if a.cache == "ram" else a.cache)),
                        fraction=a.fraction)

    ev.self_test()
    if a.dry_run:
        print(f"[dry-run] tag={TAG} seed={SEED} base={a.model} baseline=epoch {BASELINE_EPOCH} min_epochs={MIN_EPOCHS}")
        print(f"[dry-run] YOLO('{a.model}').train(**{json.dumps(train_kwargs, ensure_ascii=False)})")
        print(f"[dry-run] ผลจะอยู่ที่ {results}/ (train-config.json · train-log.csv · val-log.csv · model-card.json "
              f"· curves.png · weights/best.pt · weights/baseline.pt)")
        if a.data.exists():
            n_tr = len(ev.split_images(a.data, "train"))
            n_va = len(ev.split_images(a.data, "val"))
            cfg = ev.load_yaml(a.data)
            print(f"[dry-run] data.yaml พบ · train={n_tr} (ต้อง 255) · val={n_va} (ต้อง 73) · "
                  f"test ใน yaml={'test' in cfg} (ต้อง False) · names={ev.class_names(cfg)}")
        else:
            print(f"[dry-run] ยังไม่มี {a.data} → รัน ai/train/prepare_data.py ก่อน")
        return 0

    cfg = ev.load_yaml(a.data)
    if cfg.get("test"):
        sys.exit("data.yaml มี test → ห้ามใช้ Test Set · รัน prepare_data.py ใหม่")
    n_tr, n_va = len(ev.split_images(a.data, "train")), len(ev.split_images(a.data, "val"))
    if (n_tr, n_va) != (255, 73) and not a.allow_small_data:
        sys.exit(f"จำนวนภาพไม่ตรงโจทย์: train={n_tr} val={n_va} (ต้อง 255/73)")

    from ultralytics import YOLO

    results.mkdir(parents=True, exist_ok=True)
    weights_out.mkdir(parents=True, exist_ok=True)
    shutil.copy2(a.data, results / "data.yaml")
    seed_everything(SEED)

    model = YOLO(a.model)
    rec = Recorder(a, results, weights_out)
    rec.attach(model)
    t_start = time.time()
    try:
        model.train(**train_kwargs)
    finally:
        rec.close()
    train_seconds = round(time.time() - t_start, 1)
    tr = model.trainer
    run_w = Path(tr.save_dir) / "weights"
    if not rec.baseline_saved:
        sys.exit("ไม่ได้บันทึก baseline.pt (จบ epoch 3) — ตรวจ callback on_model_save")
    strip(weights_out / "baseline.pt")  # best.pt/last.pt Ultralytics strip ให้แล้วตอนจบ

    # ช่วง train จบที่นี่: best.pt ชั่วคราว = best.pt ตาม fitness ของ Ultralytics
    # การเลือก checkpoint + conf_threshold ทำในช่วง eval (ai/train/select_checkpoint.py)
    if not (run_w / "best.pt").exists():
        sys.exit(f"ไม่พบ {run_w / 'best.pt'}")
    shutil.copy2(run_w / "best.pt", weights_out / "best.pt")
    config = {
        "tag": TAG,
        "base_model": a.model,
        "method": "finetune",
        "seed": SEED,
        "epochs": rec.epochs_done,
        "epochs_planned": a.epochs,
        "epochs_after_budget_fit": rec.shrunk_to,
        "batch_size": a.batch,
        "learning_rate": a.lr0,
        "image_size": a.imgsz,
        "lora_rank": None,
        "gpus": 1,
        "conf_threshold": None,
        "selected_checkpoint": None,
        "selection": "รอ ai/train/select_checkpoint.py ในช่วง eval (เลือกจาก Validation Set เท่านั้น)",
        "baseline_checkpoint": "baseline.pt",
        "baseline_epoch": BASELINE_EPOCH,
        "optimizer": a.optimizer,
        "cache": a.cache,
        "dataset": "roboflow-100/bccd-ouzjz v2 · train 255 · val 73 · ไม่ใช้ test",
        "train_seconds": train_seconds,
        "ultralytics_best_epoch": rec.best_epoch,
        "run_weights": str(run_w),
    }
    (results / "train-config.json").write_text(json.dumps(config, ensure_ascii=False, indent=2))
    write_model_card(results, weights_out, a.model, train_seconds, rec.best_epoch)
    plot_curves(results)
    print(f"[done] epochs={rec.epochs_done} train_seconds={train_seconds} ultralytics best epoch={rec.best_epoch} "
          f"· ต่อไป: echo eval > ~/hw/PHASE แล้วรัน ai/train/select_checkpoint.py")
    return 0


if __name__ == "__main__":
    sys.exit(main())
