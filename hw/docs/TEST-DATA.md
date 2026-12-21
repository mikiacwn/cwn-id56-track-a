# Test Data · BloodCount (โจทย์ 9 · แทร็ก A)

**ป้ายเครื่อง:** `hw-56a-3725t0` · **อ้างอิง:** [REQUIREMENTS.md](REQUIREMENTS.md) · [DESIGN.md](DESIGN.md)

## 1. รูปแบบชื่อไฟล์ของโหมดจำลอง (`AI_MODE=mock`)

- รูปแบบ `r<rbc>_w<wbc>_p<plt>` นำหน้าชื่อไฟล์ เช่น `r11_w1_p2.jpg` · ต่อท้ายได้ เช่น `r11_w1_p2_a.jpg` (ใช้ทำชื่อไม่ซ้ำในชุดเดียวกัน)
- ชื่อแบบอื่น = `r12_w1_p1` (T 14 → `OK`)
- มีคำว่า `poison` → mock ตอบ 500 ทุกครั้ง · มี `fail2` → 500 ในครั้งที่ 1–2 แล้วปกติในครั้งที่ 3 · ใช้คู่กับรูปแบบได้ เช่น `r11_w1_p1_fail2.jpg`
- ภาพทุกไฟล์เป็น JPG 640 × 480 สังเคราะห์ (ข้อ 5) · เนื้อภาพไม่มีผลในโหมดจำลอง
- T = `rbc` + `wbc` + `plt`

## 2. ค่าขอบของ R1–R4 · G7 · ค่าตั้งต้น (ครบทุกจุดของไฟล์โจทย์)

| Test Case | กติกา · เส้น | ไฟล์ | rbc · wbc · plt · T | สถานะที่คาด | เหตุ |
|---|---|---|---|---|---|
| TC-R1-1 | R1 · wbc = 2 ต่ำกว่าเส้น | `r11_w1_p1.jpg` | 11 · 1 · 1 · 13 | `OK` | ไม่เข้ากติกาใด |
| TC-R1-2 | R1 · wbc = 2 เท่ากับเส้น · wbc = 3 ต่ำกว่าเส้น | `r11_w2_p1.jpg` | 11 · 2 · 1 · 14 | `WARN` | R1 |
| TC-R1-3 | R1 · wbc = 2 สูงกว่าเส้น · wbc = 3 เท่ากับเส้น | `r11_w3_p1.jpg` | 11 · 3 · 1 · 15 | `ALERT` | R1 |
| TC-R1-4 | R1 · wbc = 3 สูงกว่าเส้น | `r11_w4_p1.jpg` | 11 · 4 · 1 · 16 | `ALERT` | R1 |
| TC-R2-1 | R2 · plt = 4 ต่ำกว่าเส้น | `r11_w1_p3.jpg` | 11 · 1 · 3 · 15 | `OK` | — |
| TC-R2-2 | R2 · plt = 4 เท่ากับเส้น | `r11_w1_p4.jpg` | 11 · 1 · 4 · 16 | `WARN` | R2 |
| TC-R2-3 | R2 · plt = 4 สูงกว่าเส้น | `r11_w1_p5.jpg` | 11 · 1 · 5 · 17 | `WARN` | R2 |
| TC-R3-1 | R3 · rbc = 5 ต่ำกว่าเส้น | `r4_w1_p1.jpg` | 4 · 1 · 1 · 6 | `ALERT` | R3 |
| TC-R3-2 | R3 · rbc = 5 เท่ากับเส้น | `r5_w1_p1.jpg` | 5 · 1 · 1 · 7 | `WARN` | R3 |
| TC-R3-3 | R3 · rbc = 5 สูงกว่าเส้น | `r6_w1_p1.jpg` | 6 · 1 · 1 · 8 | `WARN` | R3 |
| TC-R3-4 | R3 · rbc = 8 ต่ำกว่าเส้น | `r7_w1_p1.jpg` | 7 · 1 · 1 · 9 | `WARN` | R3 |
| TC-R3-5 | R3 · rbc = 8 เท่ากับเส้น | `r8_w1_p1.jpg` | 8 · 1 · 1 · 10 | `OK` | — |
| TC-R3-6 | R3 · rbc = 8 สูงกว่าเส้น | `r9_w1_p1.jpg` | 9 · 1 · 1 · 11 | `OK` | — |
| TC-R4-1 | R4 · T = 1 ต่ำกว่าเส้น | `r0_w0_p0.jpg` | 0 · 0 · 0 · 0 | `INVALID` | R4 |
| TC-R4-2 | R4 · T = 1 เท่ากับเส้น | `r0_w1_p0.jpg` | 0 · 1 · 0 · 1 | `ALERT` | R3 (rbc < 5) |
| TC-R4-2b | R4 · T = 1 สูงกว่าเส้น | `r0_w1_p1.jpg` | 0 · 1 · 1 · 2 | `ALERT` | R3 |
| TC-R4-3 | R4 · T = 40 ต่ำกว่าเส้น | `r37_w1_p1.jpg` | 37 · 1 · 1 · 39 | `OK` | — |
| TC-R4-4 | R4 · T = 40 เท่ากับเส้น | `r38_w1_p1.jpg` | 38 · 1 · 1 · 40 | `OK` | — |
| TC-R4-5 | R4 · T = 40 สูงกว่าเส้น | `r39_w1_p1.jpg` | 39 · 1 · 1 · 41 | `INVALID` | R4 |
| TC-PRI-1 | G7 · INVALID ชนะ ALERT | `r39_w3_p0.jpg` | 39 · 3 · 0 · 42 | `INVALID` | R4 > R1 |
| TC-PRI-2 | G7 · ALERT ชนะ WARN | `r6_w3_p1.jpg` | 6 · 3 · 1 · 10 | `ALERT` | R1 ALERT > R3 WARN |
| TC-PRI-3 | G7 · R2 คงระดับที่สูงกว่า | `r11_w3_p4.jpg` | 11 · 3 · 4 · 18 | `ALERT` | R1 ALERT > R2 WARN |
| TC-PRI-4 | G7 · WARN หลายข้อ | `r6_w2_p4.jpg` | 6 · 2 · 4 · 12 | `WARN` | R1 · R2 · R3 ล้วน WARN |
| TC-MOCK-1 | ค่าตั้งต้นของ mock | `slide.jpg` | 12 · 1 · 1 · 14 | `OK` | ชื่อไม่ตรงรูปแบบ |
| TC-MOCK-2 | ข้อความต่อท้าย | `r11_w2_p1_a.jpg` | 11 · 2 · 1 · 14 | `WARN` | อ่านเฉพาะส่วนนำหน้า |

## 3. ค่าขอบของกติกากลาง G1–G12

| Test Case | กติกา | ข้อมูล | ผลที่คาด |
|---|---|---|---|
| TC-G1-1 | G1 | ชุดปกติ 0 ไฟล์ | ปฏิเสธ `submit-error` |
| TC-G1-2 | G1 | ชุดปกติ 1 ไฟล์ `r11_w1_p1.jpg` | รับ 1 แถว |
| TC-G1-3 | G1 | ชุดปกติ 30 ไฟล์ `r11_w1_p1_01.jpg` … `_30.jpg` | รับ 30 แถว |
| TC-G1-4 | G1 | ชุดปกติ 31 ไฟล์ `_01` … `_31` | ปฏิเสธทั้งชุด 0 แถวใหม่ |
| TC-G2-1 | G2 | `r11_w1_p1_5mb-1.jpg` 5,242,879 ไบต์ | รับ |
| TC-G2-2 | G2 | `r11_w1_p1_5mb.jpg` 5,242,880 ไบต์ | รับ |
| TC-G2-3 | G2 | `r11_w1_p1_5mb+1.jpg` 5,242,881 ไบต์ + ไฟล์ปกติ 2 ไฟล์ในชุดเดียวกัน | ปฏิเสธทั้งชุด 0 แถวใหม่ |
| TC-G2-4 | G2 | `r11_w1_p1.png` (PNG จริง) | รับ |
| TC-G2-5 | G2 | `r11_w1_p1.gif` (GIF) + ไฟล์ปกติ 1 ไฟล์ | ปฏิเสธทั้งชุด |
| TC-G2-6 | G2 | `r11_w1_p1_fake.jpg` (ไฟล์ข้อความที่ตั้งนามสกุล `.jpg`) | ปฏิเสธทั้งชุด (magic bytes) |
| TC-G3-1 | G3 | ชุดด่วน 4 ไฟล์ | รับ `data-urgent="true"` |
| TC-G3-2 | G3 | ชุดด่วน 5 ไฟล์ | รับ `data-urgent="true"` |
| TC-G3-3 | G3 | ชุดด่วน 6 ไฟล์ | ปฏิเสธทั้งชุด |
| TC-G4-1 | G4 | reset → หยุด Dispatcher → ปกติ 10 (`n01`–`n10`) → ด่วน 5 (`u01`–`u05`) → ด่วน 5 (`u06`–`u10`) → เปิด | ลำดับ `data-seq`: u01–u04 · n01 · u05–u08 · n02 · u09–u10 · n03 … · ไม่มีด่วนติดกันเกิน 4 ขณะมีปกติรอ · ด่วนทุกรายการ `seq` น้อยกว่าปกติรายการที่ 3 |
| TC-G4-2 | G4 | หยุด → ด่วน 3 + ปกติ 1 → เปิด | ด่วน 3 ติดกันแล้วปกติ (ด่วนติดกัน 3 ยังหยิบด่วนต่อได้ถ้ามี) |
| TC-G4-3 | G4 | หยุด → ด่วน 5 + ด่วน 5 ไม่มีปกติ → เปิด | ด่วน 10 รายการติดกัน `seq` 1–10 |
| TC-G5-1 | G5 | `r11_w1_p1_fail2.jpg` | `OK` `data-attempts="3"` |
| TC-G5-2 | G5 | `r11_w1_p1_poison.jpg` + ปกติ 2 ไฟล์ในชุดเดียวกัน | `poison` → `ERROR` `data-attempts="3"` · อีก 2 ไฟล์ได้ผลครบ |
| TC-G5-3 | G5 | `r11_w1_p1.jpg` | `data-attempts="1"` |
| TC-G6-1 | G6 | หยุด Dispatcher → ปกติ 30 × 6 + 19 (P = 199) → ส่งปกติ 1 (P + n = 200) | รับ |
| TC-G6-2 | G6 | ต่อจาก TC-G6-1 (P = 200) → ส่งปกติ 1 (P + n = 201) | 429 `Retry-After: 60` · `submit-error` |
| TC-G6-3 | G6 | P = 199 → ส่งปกติ 1 (P + n = 200) แล้ว P = 200 → ส่งปกติ 9 (P + n = 209) | 429 `Retry-After: 120` |
| TC-G6-4 | G6 | P = 200 → ส่งชุดด่วน 5 | รับ (ด่วนไม่นับ) |
| TC-G8-1 | G8 | `reviewer1` แก้ `OK` → `WARN` เหตุผล `abcdefghi` (9) | ปฏิเสธ `override-error` |
| TC-G8-2 | G8 | เหตุผล `abcdefghij` (10) · `ภาพไม่ชัดๆ` (10 code point) | รับ · `data-original-status` คงเดิม |
| TC-G8-3 | G8 | เหตุผล `abcdefghijk` (11) | รับ |
| TC-G8-4 | G8 · G12 | `staff1` เรียก API แก้ผล | 403 |
| TC-G9-1 | G9 | วันนี้ U1 ไม่มีรายการ | `data-ok-rate="NA"` |
| TC-G9-2 | G9 | U1: OK 7 · WARN 3 · INVALID 2 · ERROR 1 | `data-ok-rate="70.0"` · `data-total="13"` (INVALID · ERROR ไม่นับในตัวหาร) |
| TC-G9-3 | G9 | ต่อจาก TC-G9-2 แก้ OK 1 รายการเป็น WARN | `60.0` (ใช้สถานะหลังแก้) |
| TC-G10-1 | G10 | U1: OK 51 · WARN 22 (51/73 = 69.86) | `69.9` `data-alert="red"` |
| TC-G10-2 | G10 | U1: OK 7 · WARN 3 | `70.0` `data-alert="none"` |
| TC-G10-3 | G10 | U1: OK 47 · WARN 20 (47/67 = 70.15) | `70.1` `data-alert="none"` |
| TC-G11-1 | G11 | ดาวน์โหลด CSV หลัง TC-G9-2 | หัว `date,unit,total,ok,warn,alert,invalid,error,ok_rate` · ตัวเลขเท่า `report-row` |
| TC-G12-1 | G12 | `staff2` เปิด `/results` หลัง `staff1` ส่ง 3 รายการ | ไม่มีแถว `data-unit="U1"` |
| TC-G12-2 | G12 | `admin1` เปิด `/submit` · เรียก API ส่งงาน | redirect `/login` หรือ 403 |
| TC-G12-3 | G12 | `staff1` เปิด `/telemetry` | redirect `/login` หรือ 403 |

ไฟล์ของ OK ใช้ `r11_w1_p1_<n>.jpg` · WARN ใช้ `r11_w2_p1_<n>.jpg` · INVALID ใช้ `r0_w0_p0_<n>.jpg` · ERROR ใช้ `r11_w1_p1_poison_<n>.jpg`

## 4. ข้อมูลของ Load Balance · Failover · GPU

| Test Case | ข้อมูล | ผลที่คาด |
|---|---|---|
| TC-LB-1 | ส่งปกติ 30 ไฟล์ `r11_w1_p1_01`–`_30` (โหมดจำลอง) | `upstream-row` 2 แถว `data-count` > 0 ทั้งคู่ · `hw/app/logs/nginx_access.log` มี upstream 2 ที่อยู่ |
| TC-FO-1 | `docker compose stop mock-ai-1` → รอ 10 วินาที → ส่ง 20 ไฟล์ | ได้สถานะสุดท้ายที่ไม่ใช่ `ERROR` ครบ 20 · `mock-ai-1` เป็น `down` |
| TC-GPU-E2E | 10 รายการแรกของ `ORDER` จากชุดวัดผลลับ (ขั้น C1) | ทุก `request_id` อยู่ใน `nginx_access.log` · มี upstream ทั้ง `81xx` และ `82xx` |
| TC-GPU-Q | ชุดวัดผลลับ 36 ภาพตาม `ORDER` · 4 คำขอพร้อมกัน · Baseline แล้วโมเดลที่เทรน | 36 บรรทัดต่อไฟล์ ครบตาม `manifest.csv` |
| TC-GPU-VAL | Validation Set 73 ภาพของ `bccd-ouzjz` รุ่น 2 (เฉลยสาธารณะ) | `val_predictions.jsonl` 73 บรรทัดต่อโมเดล มี `truth` |

## 5. การสร้างไฟล์ทดสอบ (`hw/test/e2e/helpers/files.ts` · `hw/test/e2e/fixtures/base.{jpg,png,gif}`)

> แผนระยะ A ระบุสคริปต์ Python `test/fixtures/make_fixtures.py` (Pillow) และโฟลเดอร์ `test/fixtures/` · ของที่ทำจริงในระยะ D เป็น TypeScript ในชุด Playwright ไม่มีไฟล์ `make_fixtures.py` ใน repository · หัวข้อนี้ปรับ 2026-12-21 ให้ตรงกับของจริง

- ภาพฐาน 3 ไฟล์อยู่ใน `hw/test/e2e/fixtures/`: `base.jpg` (JPG 640 × 480 · 2,023 ไบต์) · `base.png` (PNG 640 × 480 · 1,972 ไบต์) · `base.gif` (GIF 64 × 48 · 1,140 ไบต์)
- `helpers/files.ts` สร้างไฟล์อัปโหลด**ในหน่วยความจำ**ตอนรัน (ไม่เขียนลงดิสก์): `mockName()` ตั้งชื่อตามรูปแบบจำลอง `r<rbc>_w<wbc>_p<plt>[_<ข้อความต่อท้าย>]` ตามรายชื่อในข้อ 2–4 · `makeFile()` ใช้เนื้อไฟล์จากภาพฐานตามนามสกุล
- ไฟล์ขนาดพอดี (TC-G2-1 ถึง TC-G2-3): `makeFile(name, { sizeBytes })` ต่อไบต์ `0x00` ท้ายภาพฐานจนได้ 5,242,879 · 5,242,880 · 5,242,881 ไบต์พอดี (magic bytes ยังเป็น JPG · `MAX_BYTES = 5 * 1024 * 1024`)
- ชุดที่ต้องการชื่อไม่ซ้ำใช้ `many(n, prefix, …)` ได้ข้อความต่อท้าย `<prefix>01` … เช่น `r11_w1_p1_n01.jpg` … `r11_w1_p1_n30.jpg` · `fileOf.OK/WARN/ALERT/INVALID/ERROR` ใช้สร้างตัวเลขรายงานของข้อ 3
- PNG และ GIF ใช้เนื้อไฟล์จาก `base.png` · `base.gif` (เช่น TC-G2-5 ใช้ `makeFile('r11_w1_p1_gif.gif', { type: 'gif' })`) · ไฟล์ข้อความปลอมตั้งชื่อ `.jpg` ที่แผนเดิมระบุ ไม่ได้สร้างในชุด e2e · กรณีนั้นตรวจด้วยมือใน `hw/test/EXPLORATION.md` ข้อ C1-F3
- ไม่มีไฟล์ขนาด 5 MB เก็บใน repository เพราะสร้างในหน่วยความจำทุกครั้งที่รัน
