# คำตอบของ AI · ระยะ E (ปิดงาน 2026-12-20 · instance 66892951)

เวลาเป็น UTC · ไฟล์ปิดงานอยู่ใน branch `evidence-live` โฟลเดอร์ `evidence/live/` · ค่าเช่าอยู่ใน [`results/cost.md`](../cost.md)

| ขั้น | ไฟล์ | สรุป |
|---|---|---|
| E1 | `vast_instance_end.json` · `instances_empty.txt` · `vast_backcheck.mp4` · `vast_billing.csv` · `results/cost.md` | heartbeat สุดท้าย (`teardown`) 05:50:55 → ลบเครื่อง 05:51:46 → `instances_empty.txt` 06:13:14 → อัดวิดีโอย้อนตรวจ 06:14:48–06:15:40 (23 นาทีหลังลบเครื่อง) → export Billing CSV 07:14:09 |
| E2 | — | `check_results.py` บนเครื่องที่เช่า: PASS 21 · WARN 0 · FAIL 0 (บันทึกใน commit `6e8bc64`) · ไฟล์ใน `results/` คัดลอกโดยไม่แก้ sha256 ตรง heartbeat ล่าสุด · ข้อที่ยังไม่ผ่านอยู่ใน `DELIVERY.md` ข้อ 5 |
| E3 | `DELIVERY.md` | สรุปผู้บริหาร · ตาราง User Story → Requirement → Test Case → ผล · ผลคุณภาพ · ผล Serving · สิ่งที่ยังไม่ผ่าน · ข้อสรุปตาม Exit Criteria |

## ตัวเลขที่ตรวจซ้ำ

- heartbeat 567 บรรทัด 04:49:31 → 05:50:55 · ช่วง `setup` 5 · `train` 9 · `eval` 32 · `serve` 2 · `load` 445 · `failover` 53 · `teardown` 21 บรรทัด
- ค่าเช่ารวม 0.555 USD = ผลรวม 4 แถวของ instance `66892951` ใน `vast_billing.csv` (0.441 + 0.103 + 0.006 + 0.005)
- ล็อกดิบที่เกิน 50 MB commit เป็น `.gz` (`loadgen_raw.jsonl` · `nginx_access.log`) · sha256 ใน heartbeat เป็นของไฟล์ก่อนบีบอัด

## สิ่งที่ AI บอกว่ายังไม่ดี

- หน้า Billing ในวิดีโอแสดงวันที่และยอดต่อ instance id ไม่แสดงเวลาและป้ายเครื่อง (`DELIVERY.md` ข้อ 5)
- timelapse ช่วง `train` มีภาพที่เข้า heartbeat ช้ากว่า 60 วินาที 3 ภาพ และ 22 ภาพแรกไม่มีหน้า Vast.ai (`DELIVERY.md` ข้อ 5)
