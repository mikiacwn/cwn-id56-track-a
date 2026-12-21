```text
แบบทดสอบจบการศึกษา Teaching CWN

ชื่อ-นามสกุล: มิกิ อาษาวงค์
รหัสพนักงาน: 33680
เลขผู้สอบ: 56
repository นี้: แทร็ก A ข้อ 9 BloodCount

แทร็ก A: ข้อ 9 BloodCount
github.com/mikiacwn/cwn-id56-track-a

แทร็ก B: ข้อ 8 ReceiptRush
github.com/mikiacwn/cwn-id56-track-b
```

## เปิดโหมดจำลอง

```bash
cd hw/app
cp .env.example .env
docker compose up -d --build
```

เอกสารทั้งหมดอยู่ใน [`hw/`](hw/) · ป้ายเครื่อง `hw-56a-3725t0`

## ผลวันเช่า GPU (20 ธ.ค. 2026 · instance `66892951` · 2× RTX 3090)

| เรื่อง | ผล | ไฟล์ |
|---|---|---|
| คุณภาพ (Validation 73 ภาพ) | `status_agreement` Baseline 4.1 → โมเดลที่เทรน **87.7** (+83.6) · `acc_wbc` 97.3 | [COMPARE.md](hw/results/train/COMPARE.md) · [curves.png](hw/evidence/train/curves.png) |
| ชุดวัดผลลับ 36 ภาพ | ตอบครบ 36/36 ทั้ง 2 รุ่น · error 0 · ผ่าน NGINX ทั้ง 2 กลุ่ม GPU (17 / 19) | [predictions.jsonl](hw/results/quality/predictions.jsonl) · [baseline_predictions.jsonl](hw/results/quality/baseline_predictions.jsonl) |
| ความจุ c1 / c2 / c3 | **32 / 64 / 256** ผู้ใช้ (p95 ≤ 500 ms · error 0%) · c3 สูงสุด 915 req/s | [SERVING.md](hw/results/serving/SERVING.md) · [summary.json](hw/results/serving/summary.json) |
| Failover (128 ผู้ใช้ · kill -9 GPU1 ที่วินาที 30.5) | error 0 / 0 / 0 ทั้ง 3 ช่วง | [failover_timeline.json](hw/results/serving/failover_timeline.json) · [gpu-failover.gif](hw/evidence/gif/gpu-failover.gif) |
| E2E เว็บโหมด GPU | 10/10 รายการ · `request_id` ตรง `nginx_access.log` · GPU0 + GPU1 | [E2E.md](hw/results/deploy/E2E.md) · [gpu-e2e.gif](hw/evidence/gif/gpu-e2e.gif) · [gpu-load.gif](hw/evidence/gif/gpu-load.gif) |
| เทรน | YOLO11s · 300 epoch ใน 8.2 นาที (ช่วง `train` 9 นาที) · `best.pt` epoch 167 · conf 0.10 | [train-config.json](hw/results/train/train-config.json) · [model-card.json](hw/results/train/model-card.json) |
| หลักฐานสด | heartbeat 567 บรรทัด · timelapse train 26 + eval 8 ภาพ · `vast_instance_start/end.json` | branch [`evidence-live`](https://github.com/mikiacwn/cwn-id56-track-a/tree/evidence-live) |
| ส่งมอบ | ส่งมอบได้ตาม Exit Criteria · ข้อจำกัดเรื่องการนับ RBC | [DELIVERY.md](hw/DELIVERY.md) · [cost.md](hw/results/cost.md) |

ล็อกดิบที่เกิน 50 MB (`loadgen_raw.jsonl` · `nginx_access.log`) อยู่ในรูป `.gz` (`gzip -k` · sha256 ใน heartbeat เป็นของไฟล์ก่อนบีบอัด) · weights อยู่ใน Release `hw-final`

> `submission.json` → `hw_final_commit` คือ commit สุดท้ายที่มีเนื้อหางาน (`a9e057a`) · commit ที่ติด tag `hw-final` อยู่ถัดจากนั้น 1 commit และเพิ่มเฉพาะค่านี้ เพราะ commit บันทึกรหัสของตัวเองไม่ได้ · รหัส commit ของ tag `hw-final` ส่งทาง Google Form
