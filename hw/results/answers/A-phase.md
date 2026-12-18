# คำตอบของ AI · ระยะ A

ผลลัพธ์ของระยะ A คือเอกสาร 5 ไฟล์ใน [`docs/`](../../docs/) · ไฟล์นี้สรุปสิ่งที่ AI ตัดสินใจและตัวเลขที่ตรวจซ้ำแล้ว

| ขั้น | ไฟล์ | สรุป |
|---|---|---|
| A1 | `USER-STORIES.md` | 23 เรื่อง (Must 19 · Should 3 · Could 1) · ผู้ใช้ 3 บทบาท · อ้างบรรทัดบทสัมภาษณ์ทุกเรื่อง |
| A2 | `REQUIREMENTS.md` | FR 17 ข้อ · BR 16 ข้อ (G1–G12 · R1–R4) · NFR 10 ข้อ · ตาราง User Story → Requirement ครบทุกเรื่อง |
| A3 | `DESIGN.md` | Mermaid 4 ภาพ · API `POST /v1/count` · NGINX `least_conn` 8 upstream · Outbox/Dispatcher G3–G6 · ข้อกำหนดเว็บ 5 ส่วน |
| A4 | `TEST-DATA.md` · `BUGS-SECRET.md` | ค่าขอบ R1–R4 ครบ 19 จุด + G7 + mock · G1–G12 · บั๊ก R1 · R4 · G6 |

## ตัวเลขที่ตรวจด้วยสคริปต์

- ค่าขอบรายงาน G10 ที่จำนวนน้อยที่สุด: 51/73 → 69.9 · 7/10 → 70.0 · 47/67 → 70.1 (ปัดครึ่งขึ้นด้วย `Decimal`)
- G9 ปัดครึ่งขึ้น: 1,399/2,000 = 69.95 → 70.0
- G8 ความยาวเหตุผลเป็น code point: `abcdefghi` 9 · `abcdefghij` 10 · `ภาพไม่ชัดๆ` 10 · `abcdefghijk` 11
- G6 `Retry-After`: P + n = 201 → max(60, ⌈1/8⌉ × 60) = 60 · 209 → ⌈9/8⌉ × 60 = 120
- SEED จาก nonce `3725t0c4ftx8` = `int(sha256(nonce)[:8], 16)` = 1201939752
