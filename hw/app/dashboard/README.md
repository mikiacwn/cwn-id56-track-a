# Live Training Dashboard (แทร็ก A · BloodCount)

หน้าเดียว 1280 × 720 มี 4 ช่องตาม README กลาง ขั้นที่ 4: หน้า Vast.ai Instances (เบลอแล้ว) · `nvidia-smi` · กราฟ train/val loss และ **val mAP50** (`val_metric` ของ `val-log.csv` ช่วง 0–1) · ความคืบหน้าการวัดผล (ชุดลับ 36 ภาพ · validation 73 ภาพ) แถบบนมีนาฬิกา UTC · nonce · sha ของ evidence · `phase`

พอร์ตมาจาก track B (`hw/app/dashboard/` ของ repository แทร็ก B) แล้วปรับคอลัมน์และจำนวนให้ตรงแทร็ก A

| ไฟล์ | รันที่ | หน้าที่ |
|---|---|---|
| `remote_agent.py` | เครื่องที่เช่า | `GET 127.0.0.1:8090/state` : `nvidia-smi` (ทุก ≤ 2 วินาที) · `results/train/train-log.csv` (แถวล่าสุดตรงตัว) · `val-log.csv` · `train-config.json` · `results/quality/*predictions.jsonl` · `results/train/val_predictions.jsonl` · `~/hw/PHASE` · sha ของ `~/evidence` |
| `server.py` | เครื่องเรา | เสิร์ฟ `index.html` + `static/vast.jpg` และส่งต่อ `/api/state` ผ่าน SSH tunnel (`--demo` = ข้อมูลปลอมไว้ดูหน้าตา) |
| `index.html` | เบราว์เซอร์ | ดึงข้อมูลทุก 2 วินาที · 1 แกน y ต่อกราฟ |
| `capture.py` | เครื่องเรา | Playwright ทุก 20 วินาที: หน้า Vast.ai + เบลอ (อีเมล · ยอดเงิน · key) → `static/vast.jpg` · หน้า dashboard → `frames/<phase>_NNNN.jpg` (JPEG q70 · 1280 px · ≤ 150 KB) · `scp` ขึ้น `~/evidence/evidence/live/timelapse/frames/` ทันที |

storage state ของ Vast.ai อยู่นอก repository (ค่าเริ่ม `~/.config/hw56a/vast_state.json` · ตั้งเองด้วย `VAST_STORAGE_STATE`) **ห้าม commit** · `frames/` และ `static/` อยู่ใน `.gitignore`

```bash
# เครื่องเรา (ครั้งเดียว)
python3 -m pip install playwright && python3 -m playwright install chromium
python3 hw/app/dashboard/capture.py --login           # login Vast.ai เอง → บันทึก storage state นอก repository

# ทดสอบบนเครื่องเรา (ไม่ต้องเช่า)
python3 hw/app/dashboard/server.py --demo &           # http://127.0.0.1:8095/
python3 hw/app/dashboard/capture.py --once --no-upload --no-vast --phase train

# วันเช่า: ดู hw/RUNBOOK.md ขั้น train (agent บนเครื่องที่เช่า · tunnel 8090 · server.py · capture.py --ssh ...)
```

ภาพจะถูกจับเฉพาะตอน `phase` เป็น `train` หรือ `eval` (ช่วงอื่นไม่จับ) · ก่อนเข้า `teardown` รวมเป็น `train.mp4` / `eval.mp4` บนเครื่องที่เช่าตาม RUNBOOK
