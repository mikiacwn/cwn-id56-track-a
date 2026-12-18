## 2026-12-18 B09 เสร็จ
- เพิ่ม ai/train/prepare_data.py (Roboflow REST export หรือ --zip · ไม่แตก test/ ลงดิสก์ · data.yaml ไม่มีคีย์ test · split.json + DATA-CARD.md)
- แก้ ai/train/train.py: กัน final_eval() ของ Ultralytics เรียก on_fit_epoch_end ซ้ำ (ไม่ให้ val-log ได้แถวซ้ำ)
- py_compile ผ่าน 3 ไฟล์ · --dry-run ผ่านทั้ง 3 ไฟล์ · ทดสอบกับ zip ปลอม 255/73/36 ได้ 255/73 และไม่มีไฟล์ test บนดิสก์
