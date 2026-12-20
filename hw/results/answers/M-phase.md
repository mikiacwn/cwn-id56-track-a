# คำตอบของ AI · ระยะ M (วันเช่า 2026-12-20 · instance 66892951)

ผลของระยะ M คือไฟล์ใน [`results/train/`](../train/) · ไฟล์นี้สรุปสิ่งที่ AI ทำและตัวเลขที่คำนวณซ้ำจากไฟล์ดิบแล้ว · เวลาทั้งหมดเป็น UTC · พรอมต์/คำสั่งของแต่ละขั้นอยู่ใน [`PROMPTS.md`](../../PROMPTS.md) หัวข้อ "ระยะ M · C · E"

| ขั้น | ไฟล์ | สรุป |
|---|---|---|
| M1 | `DATA-CARD.md` · `split.json` · `data.yaml` | `roboflow-100/bccd-ouzjz` รุ่น 2 · Training Set 255 ภาพ · Validation Set 73 ภาพ · ไม่ใช้ Test Set 36 ภาพ · seed 1201939752 |
| M2 | `train-config.json` · `train-log.csv` · `val-log.csv` · `curves.png` · `model-card.json` | YOLO11s fine-tune · 300 epoch · batch 32 · imgsz 640 · SGD lr 0.01 · `train_seconds` 491.8 · `baseline.pt` = จบ epoch 3 · `best.pt` = epoch 167 |
| M3 | `val_predictions.jsonl` · `val-metrics.json` · `conf-sweep.json` | วัด Validation Set 73 ภาพผ่าน NGINX :8080 ทั้ง 2 โมเดล · conf_threshold 0.1 |
| M4 | `COMPARE.md` | ตารางเทียบ · รายการที่คิดว่าตอบผิด · Overfitting |

## ตัวเลขที่คำนวณซ้ำจากไฟล์ดิบ

- ช่วง `train` ใน heartbeat: 04:53:41.133 → 05:01:43.118 (9 บรรทัด) · `train-log.csv` 2,400 แถว (300 epoch × 8 step) 04:53:52.144 → 05:01:51.880 · `val-log.csv` 300 แถว
- Validation Set (สูตรข้อ 6 ของไฟล์โจทย์ · จาก `val_predictions.jsonl`):

| ตัวชี้วัด | Baseline | โมเดลที่เทรน |
|---|---|---|
| `status_agreement` | 4.1 | 87.7 (ถูก 64 จาก 73) |
| `wape_rbc` | 421.1 | 56.2 |
| `wape_wbc` | 11.1 | 2.8 |
| `wape_plt` | 100.0 | 42.1 |
| `acc_wbc` | 90.4 | 97.3 |

- ต่าง `status_agreement` +83.6 (เกณฑ์ของโจทย์ ≥ 5.0) · โมเดลที่เทรน 87.7 (เกณฑ์ ≥ 70.0 วัดจริงบนชุดวัดผลลับโดยผู้สอน)
- ผิดสถานะ 9 ภาพ ทุกภาพเป็น "เฉลย `WARN`/`ALERT` แต่ตอบ `OK`": R3 6 ภาพ · R2 3 ภาพ · โมเดลนับ RBC รวม 1,277 กรอบ เทียบเฉลย 819 กรอบ (+458 · เฉลี่ย +6.3 ต่อภาพ)
- Overfitting: `val_loss` ต่ำสุด 2.8353 ที่ epoch 33 แล้วขึ้นเป็น 3.1585 ที่ epoch 300 · mAP50 สูงสุด 0.9281 ที่ epoch 25 เหลือ 0.8876 ที่ epoch 300 · `train_loss` ลดจาก 6.7967 (epoch 1) เหลือ 1.2222 (epoch 300)
- weights (ไม่ commit · อยู่ใน Release): `best.pt` 19,197,267 ไบต์ · `baseline.pt` 19,187,519 ไบต์ · sha256 ใน `model-card.json` ตรงกับ heartbeat

## สิ่งที่ AI บอกว่ายังไม่ดี

- `curves.png` ไม่ถูกสร้างบนเครื่องที่เช่า (ไม่มี matplotlib) · ไฟล์ที่ส่งสร้างใหม่จาก CSV ชุดเดียวกันบนเครื่องเรา จึงไม่อยู่ใน heartbeat (`DELIVERY.md` ข้อ 5)
- ตัวเลขใน `train-config.json` ช่อง `val_metrics` เป็นการวัดในโปรเซสตอนเลือก checkpoint ไม่ใช่ชุดที่ใช้รายงาน (`COMPARE.md` ข้อ 1)
