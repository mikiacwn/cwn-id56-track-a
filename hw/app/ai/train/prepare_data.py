#!/usr/bin/env python3
"""BloodCount · เตรียม Dataset bccd-ouzjz v2 (Roboflow 100) รูปแบบ YOLO · ใช้ train 255 / val 73 เท่านั้น

- ดาวน์โหลดด้วย ROBOFLOW_API_KEY (REST export ของ Roboflow ไม่ต้องลงแพ็กเกจ roboflow) หรือใช้ zip ที่โหลดไว้แล้ว (--zip)
- ตอนแตก zip ข้ามทุกไฟล์ใต้ test/ → Test Set (36 ภาพ) ไม่ถูกเขียนลงดิสก์เลย
- สร้าง data/bccd/{images,labels}/{train,val} + data.yaml (ไม่มีคีย์ test · names ตาม data.yaml ต้นฉบับ)
- เขียน results/train/split.json ({"train"|"val": [{"id","sha256"}]}) และ results/train/DATA-CARD.md
- ตรวจจำนวน train = 255 · val = 73 ไม่ตรงให้ล้ม

ตัวอย่าง:
  python ai/train/prepare_data.py --dry-run          # ตรวจค่า/แผน ไม่ดาวน์โหลด
  ROBOFLOW_API_KEY=... python ai/train/prepare_data.py
  python ai/train/prepare_data.py --zip bccd-ouzjz-2.zip
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path

APP = Path(__file__).resolve().parents[2]
TAG = os.environ.get("STUDENT_TAG", "hw-56a-3725t0")
SEED = 1201939752
WORKSPACE, PROJECT, VERSION, FMT = "roboflow-100", "bccd-ouzjz", 2, "yolov8"
EXPECT = {"train": 255, "val": 73}
SRC_SPLIT = {"train": "train", "val": "valid"}  # ชื่อโฟลเดอร์ใน zip ของ Roboflow → ชื่อของเรา
FORBIDDEN = ("test",)
IMG_EXT = {".jpg", ".jpeg", ".png", ".bmp"}
CLASS_MAP = {"rbc": "rbc", "wbc": "wbc", "platelets": "plt"}
KEYS = ("rbc", "wbc", "plt")
DEFAULT_OUT = Path(os.environ.get("BCCD_ROOT", APP / "data" / "bccd"))
DEFAULT_RESULTS = Path(os.environ.get("RESULTS_DIR", APP / "results")) / "train"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def export_url(api_key: str) -> str:
    q = urllib.parse.urlencode({"api_key": api_key})
    meta_url = f"https://api.roboflow.com/{WORKSPACE}/{PROJECT}/{VERSION}/{FMT}?{q}"
    with urllib.request.urlopen(meta_url, timeout=60) as r:
        meta = json.load(r)
    link = (meta.get("export") or {}).get("link")
    if not link:
        raise RuntimeError(f"Roboflow ไม่คืนลิงก์ export (คีย์ของคำตอบ: {sorted(meta)})")
    return link


def download(link: str, dst: Path) -> None:
    with urllib.request.urlopen(link, timeout=300) as r, open(dst, "wb") as f:
        shutil.copyfileobj(r, f)


def _split_of(member: str) -> str | None:
    """คืนชื่อ split ของไฟล์ใน zip (รองรับ zip ที่มีโฟลเดอร์ครอบอีกชั้น)"""
    parts = [p for p in Path(member).parts if p not in ("", ".")]
    for p in parts[:2]:
        if p in FORBIDDEN or p in SRC_SPLIT.values():
            return p
    return None


def extract_without_test(zip_path: Path, raw: Path) -> Path:
    """แตก zip เฉพาะ train/ valid/ และ data.yaml · ไม่เขียนไฟล์ test/ ลงดิสก์ · คืนโฟลเดอร์ราก"""
    skipped = 0
    yaml_member = None
    with zipfile.ZipFile(zip_path) as z:
        for m in z.infolist():
            name = m.filename
            if m.is_dir() or name.startswith("/") or ".." in Path(name).parts:
                continue
            sp = _split_of(name)
            if sp in FORBIDDEN:
                skipped += 1
                continue
            if Path(name).name == "data.yaml" and (yaml_member is None or len(name) < len(yaml_member)):
                yaml_member = name
            if sp is None and Path(name).name != "data.yaml":
                continue
            z.extract(m, raw)
    if yaml_member is None:
        raise RuntimeError("ไม่พบ data.yaml ใน zip")
    print(f"[extract] ข้ามไฟล์ของ Test Set {skipped} ไฟล์ (ไม่เขียนลงดิสก์)", flush=True)
    return (raw / yaml_member).parent


def class_names(cfg: dict) -> dict[int, str]:
    names = cfg["names"]
    if isinstance(names, dict):
        return {int(k): str(v) for k, v in names.items()}
    return {i: str(n) for i, n in enumerate(names)}


def label_for(img: Path) -> Path:
    return img.parent.parent / "labels" / (img.stem + ".txt")


def count_labels(lbl: Path, names: dict[int, str]) -> dict:
    out = {k: 0 for k in KEYS}
    if lbl.exists():
        for line in lbl.read_text().splitlines():
            tok = line.split()
            if not tok:
                continue
            cid = int(float(tok[0]))
            if cid not in names:
                raise RuntimeError(f"{lbl}: เลขคลาส {cid} ไม่อยู่ใน names {names}")
            key = CLASS_MAP.get(names[cid].strip().lower())
            if key:
                out[key] += 1
    return out


def build(src_root: Path, out: Path, results: Path) -> dict:
    import yaml

    cfg = yaml.safe_load((src_root / "data.yaml").read_text(encoding="utf-8"))
    names = class_names(cfg)
    lower = sorted(n.strip().lower() for n in names.values())
    if lower != sorted(CLASS_MAP):
        print(f"[warn] ชื่อคลาส {names} ไม่ตรง RBC/WBC/Platelets · จะนับตามชื่อคลาสเท่านั้น", file=sys.stderr)

    if out.exists():
        shutil.rmtree(out)
    split, stats = {}, {}
    for ours, theirs in SRC_SPLIT.items():
        sdir = src_root / theirs / "images"
        imgs = sorted(p for p in sdir.iterdir() if p.suffix.lower() in IMG_EXT)
        if len(imgs) != EXPECT[ours]:
            raise SystemExit(f"{ours}: พบ {len(imgs)} ภาพ (โจทย์กำหนด {EXPECT[ours]})")
        (out / "images" / ours).mkdir(parents=True)
        (out / "labels" / ours).mkdir(parents=True)
        rows, per_img = [], []
        for img in imgs:
            lbl = label_for(img)
            shutil.copy2(img, out / "images" / ours / img.name)
            if lbl.exists():
                shutil.copy2(lbl, out / "labels" / ours / lbl.name)
            else:
                (out / "labels" / ours / (img.stem + ".txt")).write_text("")
            rows.append({"id": img.stem, "sha256": sha256_file(img)})
            per_img.append(count_labels(lbl, names))
        if len({r["sha256"] for r in rows}) != len(rows):
            print(f"[warn] {ours}: มีภาพซ้ำกัน (sha256 เดียวกัน)", file=sys.stderr)
        split[ours] = rows
        stats[ours] = {
            "images": len(imgs),
            "empty_label": sum(1 for c in per_img if not any(c.values())),
            **{k: {"boxes": sum(c[k] for c in per_img),
                   "mean": round(sum(c[k] for c in per_img) / len(per_img), 2),
                   "max": max(c[k] for c in per_img)} for k in KEYS},
        }
        print(f"[split] {ours}: {len(imgs)} ภาพ · " + " · ".join(
            f"{k}={stats[ours][k]['boxes']}" for k in KEYS), flush=True)

    overlap = {r["sha256"] for r in split["train"]} & {r["sha256"] for r in split["val"]}
    if overlap:
        print(f"[warn] train กับ val มีภาพซ้ำกัน {len(overlap)} ภาพ", file=sys.stderr)

    data_yaml = {"path": str(out.resolve()), "train": "images/train", "val": "images/val",
                 "nc": len(names), "names": names}  # ไม่มีคีย์ test โดยตั้งใจ
    (out / "data.yaml").write_text(yaml.safe_dump(data_yaml, allow_unicode=True, sort_keys=False), encoding="utf-8")

    results.mkdir(parents=True, exist_ok=True)
    (results / "split.json").write_text(json.dumps({"tag": TAG, "seed": SEED, **split}, ensure_ascii=False, indent=1))
    write_card(results / "DATA-CARD.md", names, stats)
    return stats


def write_card(path: Path, names: dict[int, str], stats: dict) -> None:
    lines = [
        f"# DATA-CARD · {TAG}",
        "",
        f"- Dataset: `{WORKSPACE}/{PROJECT}` รุ่น {VERSION} (Roboflow Universe · CC BY 4.0) · export `{FMT}`",
        "- ใช้ Training Set 255 ภาพ และ Validation Set 73 ภาพ ทั้งหมด · **ไม่ใช้ Test Set (36 ภาพ)** "
        "และไม่ได้แตกไฟล์ test ลงดิสก์",
        f"- seed {SEED} (ไม่มีการสุ่มแบ่ง ใช้ split ตามต้นฉบับ)",
        "- ชื่อคลาสใน data.yaml: " + " · ".join(f"{i} = `{n}`" for i, n in sorted(names.items())),
        "",
        "| split | ภาพ | ภาพไม่มีกรอบ | RBC กรอบ (เฉลี่ย/มากสุด) | WBC กรอบ (เฉลี่ย/มากสุด) | Platelets กรอบ (เฉลี่ย/มากสุด) |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for sp, s in stats.items():
        cells = [f"{s[k]['boxes']} ({s[k]['mean']}/{s[k]['max']})" for k in KEYS]
        lines.append(f"| {sp} | {s['images']} | {s['empty_label']} | " + " | ".join(cells) + " |")
    tot = sum(s["images"] for s in stats.values())
    lines += ["", f"รวม {tot} ภาพ (train {stats['train']['images']} + val {stats['val']['images']})", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="โฟลเดอร์ Dataset ที่ train.py ใช้")
    ap.add_argument("--results", type=Path, default=DEFAULT_RESULTS)
    ap.add_argument("--zip", type=Path, default=None, help="zip รูปแบบ YOLO ที่ดาวน์โหลดจาก Roboflow ไว้แล้ว")
    ap.add_argument("--keep-zip", action="store_true", help="เก็บ zip ที่ดาวน์โหลดไว้ข้าง --out")
    ap.add_argument("--dry-run", action="store_true", help="แสดงแผนและตรวจของที่มีอยู่ ไม่ดาวน์โหลด")
    a = ap.parse_args()

    key = os.environ.get("ROBOFLOW_API_KEY", "").strip()
    if a.dry_run:
        print(f"[dry-run] source={WORKSPACE}/{PROJECT} v{VERSION} format={FMT} "
              f"zip={a.zip or '(ดาวน์โหลด)'} ROBOFLOW_API_KEY={'มี' if key else 'ไม่มี'}")
        print(f"[dry-run] ใช้ split {dict(SRC_SPLIT)} · ข้าม {FORBIDDEN} · ต้องได้ {EXPECT}")
        print(f"[dry-run] เขียน {a.out}/data.yaml · {a.results}/split.json · {a.results}/DATA-CARD.md")
        dy = a.out / "data.yaml"
        if dy.exists():
            import yaml
            cfg = yaml.safe_load(dy.read_text(encoding="utf-8"))
            n = {sp: sum(1 for p in (a.out / "images" / sp).iterdir() if p.suffix.lower() in IMG_EXT)
                 for sp in EXPECT}
            print(f"[dry-run] พบ Dataset เดิม: {n} test ใน yaml={'test' in cfg} names={cfg.get('names')}")
        return 0

    with tempfile.TemporaryDirectory(prefix="bccd-") as tmp:
        tmp = Path(tmp)
        zp = a.zip
        if zp is None:
            if not key:
                sys.exit("ไม่มี ROBOFLOW_API_KEY (หรือใช้ --zip)")
            zp = tmp / f"{PROJECT}-{VERSION}.zip"
            print(f"[download] {WORKSPACE}/{PROJECT} v{VERSION} ({FMT})", flush=True)
            download(export_url(key), zp)
            if a.keep_zip:
                a.out.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(zp, a.out.parent / zp.name)
        src_root = extract_without_test(zp, tmp / "raw")
        build(src_root, a.out, a.results)

    print(f"[done] {a.out}/data.yaml · {a.results}/split.json · {a.results}/DATA-CARD.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
