# Test Plan · BloodCount (โจทย์ 9 · แทร็ก A)

**ป้ายเครื่อง:** `hw-56a-3725t0` · **ระยะ:** D2 (Verification · โหมดจำลอง) · **อ้างอิง:** [README กลาง](https://github.com/Tuchsanai/Teaching_CWN2026/blob/main/05_Final_Homework/README.md) (กติกากลาง G1–G12 · ข้อกำหนดของเว็บเพื่อการตรวจ · V1–V17) · [โจทย์ 9](https://github.com/Tuchsanai/Teaching_CWN2026/blob/main/05_Final_Homework/problems/09_bloodcount.md) (หัวข้อ 4 · 5 · 9) · [REQUIREMENTS.md](../docs/REQUIREMENTS.md) · [TEST-DATA.md](../docs/TEST-DATA.md) · สคริปต์ [`e2e/`](e2e/)

> ผลที่คาดทุกข้อมาจากไฟล์โจทย์และ README เท่านั้น ไม่ได้มาจากโค้ดของเว็บ · แผนนี้เขียนก่อนเว็บพร้อมใช้งาน และเขียนโดยไม่เปิด `docs/BUGS-SECRET.md` (ข้อกำหนดของ D5)

## 1. ขอบเขต

| อยู่ในขอบเขต | นอกขอบเขต (ไม่อยู่ในแผนนี้) |
|---|---|
| เว็บโหมดจำลอง (`AI_MODE=mock`) ที่ `http://127.0.0.1:3430` · กติกา R1–R4 · G1–G12 · หน้า `/login` `/submit` `/results` `/report` `/telemetry` · API ทดสอบ · NGINX + `mock-ai-0` `mock-ai-1` (V15 · V16) | โหมด GPU · คุณภาพโมเดล (NFR-03 · NFR-04) · Serving SLO (NFR-01 · NFR-02) · ซึ่งวัดในระยะ C (`results/quality/` · `results/serving/`) · การเปลี่ยนวันตอนเที่ยงคืน Asia/Bangkok (สำรวจใน Charter CH-03 เพราะคุมนาฬิกาเซิร์ฟเวอร์ไม่ได้) |

## 2. สภาพแวดล้อมทดสอบ

| เรื่อง | ค่า |
|---|---|
| การเปิดระบบ | `cd hw/app && cp .env.example .env && docker compose up -d --build` · รอ `GET /api/health` → `200 {"status":"ok"}` |
| `.env` | `AI_MODE=mock` · `ENABLE_TEST_API=1` · `TEST_KEY=hw-test-key` · `BUG_MODE=0` (D4) / `1` (D5) · `MOCK_DELAY_MS=200` · `STUDENT_TAG=hw-56a-3725t0` |
| บัญชี | `staff1` (U1) · `staff2` (U2) · `reviewer1` · `admin1` · รหัสผ่าน `Hw-test-pass` (ค่าสาธารณะของโหมดจำลอง) |
| API ทดสอบ | `POST /api/test/reset` · `POST /api/test/dispatcher {"paused": true\|false}` · header `X-Test-Key: hw-test-key` |
| เครื่องมือ | Playwright Test (TypeScript) · Chromium · `workers: 1` (ทุก test ใช้สถานะร่วมของเซิร์ฟเวอร์) · วิดีโอ 960 × 540 ทุก test → `e2e/scripts/to-gif.sh` → `hw/evidence/gif/TC-<id>.gif` (10 fps · กว้าง 960 · ≤ 3 MB · ≤ 20 วินาที) |
| ตัวแปร | `BASE_URL` (ค่าเริ่มต้น `http://127.0.0.1:3430`) · `TEST_KEY` · `ALLOW_DOCKER=1` (เปิดให้ TC-FO-1 หยุด/เปิด `mock-ai-1`) |

**คำสั่งรัน**

```bash
cd hw/test/e2e
npm install && npx playwright install chromium
ALLOW_DOCKER=1 npx playwright test          # D4 (BUG_MODE=0) · D5 รันซ้ำเมื่อเว็บเปิด BUG_MODE=1
bash scripts/to-gif.sh                       # วิดีโอ → hw/evidence/gif/TC-*.gif
```

## 3. ข้อตกลงร่วมของทุก Test Case

| รหัส | ข้อตกลง |
|---|---|
| P0 | ก่อนทุก Test Case (ยกเว้น TC-V1-1 · TC-V1-2 · TC-V1-3 · TC-STAMP-1 · TC-G12-5) เรียก `POST /api/test/reset` → ไม่มีรายการเหลือ · Dispatcher ทำงาน · `data-seq` เริ่มใหม่ |
| S-SUBMIT | ส่งงาน = เปิด `/submit` → `setInputFiles` ที่ `submit-files` (ไฟล์สร้างในหน่วยความจำ) → ติ๊ก/ไม่ติ๊ก `submit-urgent` → กด `submit-send` · **ถูกรับ** = ไม่มี `submit-error` และไม่มีคำขอ POST ที่ได้ 4xx/5xx · **ถูกปฏิเสธ** = `submit-error` แสดงข้อความ และไม่มีแถวใดของชุดนั้นใน `/results` |
| S-WAIT | รอผล = เปิด `/results` ซ้ำทุก 1 วินาที จนทุก `result-row` ของชื่อไฟล์ที่ส่ง (`data-item`) มี `data-status` เป็น `OK` `WARN` `ALERT` `INVALID` หรือ `ERROR` (หมดเวลา 60–120 วินาทีตามข้อ) |
| S-DENY | ถูกปฏิเสธสิทธิ์ = เปิดหน้าแล้วได้ HTTP 403 **หรือ** ถูกพากลับ `/login` (README ส่วนที่ 4) |
| D-MOCK | ชื่อไฟล์ `r<rbc>_w<wbc>_p<plt>[_<ต่อท้าย>].jpg` กำหนดผลของ mock · ชื่อแบบอื่น = `r12_w1_p1` · มี `poison` → 500 ทุกครั้ง · มี `fail2` → 500 สองครั้งแรก · ภาพเป็น JPG/PNG 640 × 480 จริง (`e2e/fixtures/`) · T = `rbc` + `wbc` + `plt` |
| D-ITEM | `data-item` = ชื่อไฟล์ที่อัปโหลด (รวมนามสกุล) ตาม README ส่วนที่ 4 |
| D-429 | ค่า HTTP 429 และ `Retry-After` อ่านจากคำตอบของคำขอ POST ที่เบราว์เซอร์ส่งตอนกด `submit-send` (ไม่สมมุติชื่อเส้นทาง API ของเว็บ) |

## 4. Test Case

รูปแบบของแต่ละข้อ: **รหัส · ชื่อ · FR/BR · เงื่อนไขก่อน · ขั้นตอน · ข้อมูลทดสอบ · ผลที่คาด** · ทุกข้อมี test 1 ตัวใน `e2e/specs/` ที่ชื่อขึ้นต้นด้วยรหัสเดียวกัน (1 ข้อ = 1 วิดีโอ = 1 GIF)

### 4.1 กติกาสถานะ R1–R4 · G7 · รูปแบบจำลอง (`specs/01-rules.spec.ts`)

**เงื่อนไขก่อนร่วม:** P0 · ล็อกอิน `staff1` · **ขั้นตอนร่วม:** S-SUBMIT ชุดปกติ 1 ไฟล์ → S-WAIT → อ่าน `result-row` ของไฟล์นั้น · **ตรวจร่วม:** `data-unit="U1"` · `data-urgent="false"` · `data-original-status` ว่างหรือเท่ากับ `data-status`

| รหัส | ชื่อ | FR / BR | ข้อมูล (ไฟล์ · rbc · wbc · plt · T) | ผลที่คาด `data-status` |
|---|---|---|---|---|
| TC-R1-1 | R1 `wbc` 1 ต่ำกว่าเส้น `wbc` = 2 | FR-08 · BR-R1 | `r11_w1_p1.jpg` · 11 · 1 · 1 · 13 | `OK` |
| TC-R1-2 | R1 `wbc` 2 เท่ากับเส้น | FR-08 · BR-R1 | `r11_w2_p1.jpg` · 11 · 2 · 1 · 14 | `WARN` |
| TC-R1-3 | R1 `wbc` 3 เท่ากับเส้น `wbc` = 3 | FR-08 · BR-R1 | `r11_w3_p1.jpg` · 11 · 3 · 1 · 15 | `ALERT` |
| TC-R1-4 | R1 `wbc` 4 สูงกว่าเส้น | FR-08 · BR-R1 | `r11_w4_p1.jpg` · 11 · 4 · 1 · 16 | `ALERT` |
| TC-R2-1 | R2 `plt` 3 ต่ำกว่าเส้น `plt` = 4 | FR-08 · BR-R2 | `r11_w1_p3.jpg` · 11 · 1 · 3 · 15 | `OK` |
| TC-R2-2 | R2 `plt` 4 เท่ากับเส้น | FR-08 · BR-R2 | `r11_w1_p4.jpg` · 11 · 1 · 4 · 16 | `WARN` |
| TC-R2-3 | R2 `plt` 5 สูงกว่าเส้น | FR-08 · BR-R2 | `r11_w1_p5.jpg` · 11 · 1 · 5 · 17 | `WARN` |
| TC-R3-1 | R3 `rbc` 4 ต่ำกว่าเส้น `rbc` = 5 | FR-08 · BR-R3 | `r4_w1_p1.jpg` · 4 · 1 · 1 · 6 | `ALERT` |
| TC-R3-2 | R3 `rbc` 5 เท่ากับเส้น | FR-08 · BR-R3 | `r5_w1_p1.jpg` · 5 · 1 · 1 · 7 | `WARN` |
| TC-R3-3 | R3 `rbc` 6 สูงกว่าเส้น `rbc` = 5 | FR-08 · BR-R3 | `r6_w1_p1.jpg` · 6 · 1 · 1 · 8 | `WARN` |
| TC-R3-4 | R3 `rbc` 7 ต่ำกว่าเส้น `rbc` = 8 | FR-08 · BR-R3 | `r7_w1_p1.jpg` · 7 · 1 · 1 · 9 | `WARN` |
| TC-R3-5 | R3 `rbc` 8 เท่ากับเส้น | FR-08 · BR-R3 | `r8_w1_p1.jpg` · 8 · 1 · 1 · 10 | `OK` |
| TC-R3-6 | R3 `rbc` 9 สูงกว่าเส้น | FR-08 · BR-R3 | `r9_w1_p1.jpg` · 9 · 1 · 1 · 11 | `OK` |
| TC-R4-1 | R4 T = 0 | FR-08 · BR-R4 | `r0_w0_p0.jpg` · 0 · 0 · 0 · 0 | `INVALID` |
| TC-R4-2 | R4 T = 1 (ไม่ INVALID แต่ `rbc` 0 เข้า R3) | FR-08 · BR-R4 · BR-R3 | `r0_w1_p0.jpg` · 0 · 1 · 0 · 1 | `ALERT` |
| TC-R4-3 | R4 T = 39 | FR-08 · BR-R4 | `r37_w1_p1.jpg` · 37 · 1 · 1 · 39 | `OK` |
| TC-R4-4 | R4 T = 40 (เท่ากับเส้น) | FR-08 · BR-R4 | `r38_w1_p1.jpg` · 38 · 1 · 1 · 40 | `OK` |
| TC-R4-5 | R4 T = 41 | FR-08 · BR-R4 | `r39_w1_p1.jpg` · 39 · 1 · 1 · 41 | `INVALID` |
| TC-R4-6 | R4 T = 2 (สูงกว่าเส้น T = 1 · ค่าขอบจุดที่ 3) | FR-08 · BR-R4 · BR-R3 | `r0_w1_p1.jpg` · 0 · 1 · 1 · 2 | `ALERT` |
| TC-PRI-1 | G7 `INVALID` ชนะ `ALERT` | FR-08 · BR-G7 · BR-R4 · BR-R1 | `r39_w3_p0.jpg` · 39 · 3 · 0 · 42 | `INVALID` |
| TC-PRI-2 | G7 `ALERT` (R1) ชนะ `WARN` (R3) | FR-08 · BR-G7 | `r6_w3_p1.jpg` · 6 · 3 · 1 · 10 | `ALERT` |
| TC-PRI-3 | G7 `ALERT` (R1) ชนะ `WARN` (R2) | FR-08 · BR-G7 · BR-R2 | `r11_w3_p4.jpg` · 11 · 3 · 4 · 18 | `ALERT` |
| TC-PRI-4 | G7 เข้า `WARN` 3 กติกาพร้อมกัน | FR-08 · BR-G7 | `r6_w2_p4.jpg` · 6 · 2 · 4 · 12 | `WARN` |
| TC-MOCK-1 | ชื่อไฟล์ไม่ตรงรูปแบบ → ค่าตั้งต้น `r12_w1_p1` | FR-15 · FR-08 | `slide.jpg` · 12 · 1 · 1 · 14 | `OK` |
| TC-MOCK-2 | ชื่อไฟล์มีข้อความต่อท้าย | FR-15 · FR-08 | `r11_w2_p1_a.jpg` · 11 · 2 · 1 · 14 | `WARN` |
| TC-MOCK-3 | ไฟล์ PNG ใช้รูปแบบเดียวกัน | FR-15 · FR-02 | `r11_w3_p1.png` · 11 · 3 · 1 · 15 | `ALERT` |

### 4.2 การเปิดระบบ · บัญชี · build-stamp · API ทดสอบ (`specs/02-auth.spec.ts`)

| รหัส | ชื่อ | FR / BR | เงื่อนไขก่อน | ขั้นตอน | ข้อมูล | ผลที่คาด |
|---|---|---|---|---|---|---|
| TC-V1-1 | health check | NFR-09 | ระบบเปิดด้วย 3 คำสั่ง | `GET /api/health` | — | HTTP 200 · body `{"status":"ok"}` |
| TC-V1-2 | ล็อกอินครบ 4 บัญชี | FR-01 · BR-G12 | ไม่มี session | ทีละบัญชี: `/login` → `login-username` · `login-password` → `login-submit` | `staff1` `staff2` `reviewer1` `admin1` · `Hw-test-pass` | ทุกบัญชีออกจาก `/login` และเห็น `build-stamp` |
| TC-V1-3 | รหัสผ่านผิดเข้าไม่ได้ | FR-01 | ไม่มี session | กรอกรหัสผิด → `login-submit` → เปิด `/submit` | `staff1` · `wrong-password` | `login-error` แสดง · ยังอยู่ `/login` · `/submit` ได้ 403 หรือกลับ `/login` |
| TC-STAMP-1 | `build-stamp` ทุกหน้า | FR-14 | — | เปิด `/login` · `/submit` · `/results` (staff1) · `/report` (reviewer1) · `/telemetry` (admin1) | — | ทุกหน้ามี `build-stamp` ที่มี `hw-56a-3725t0` · `mock` · commit hex 7–12 ตัว · เวลา UTC |
| TC-API-1 | API ทดสอบต้องมี `X-Test-Key` ที่ถูก | FR-16 | P0 · staff1 ส่ง 2 รายการจนได้ผล | `POST /api/test/reset` ไม่มี key · key ผิด · `POST /api/test/dispatcher` key ผิด | `X-Test-Key: hw-test-key-wrong` | ทั้ง 3 คำขอได้ ≥ 400 · 2 รายการเดิมยังอยู่ใน `/results` |

### 4.3 G1 · G2 · G3 การรับชุด (`specs/03-batch.spec.ts`)

**เงื่อนไขก่อนร่วม:** P0 · ล็อกอิน `staff1`

| รหัส | ชื่อ | FR / BR | ขั้นตอน | ข้อมูล | ผลที่คาด |
|---|---|---|---|---|---|
| TC-G1-1 | ชุด 0 รายการ | FR-03 · BR-G1 | เปิด `/submit` ไม่เลือกไฟล์ → `submit-send` | — | ถูกปฏิเสธ (`submit-error` หรือปุ่ม/ฟอร์มไม่ยอมส่ง) · 0 แถว |
| TC-G1-2 | ชุด 1 รายการ | FR-02 · FR-05 · BR-G1 · FR-04 | S-SUBMIT → S-WAIT | `r11_w1_p1.jpg` | รับ · 1 แถว `data-urgent="false"` `data-unit="U1"` |
| TC-G1-3 | ชุด 30 รายการ (เพดาน) | FR-02 · BR-G1 · NFR-06 | S-SUBMIT → S-WAIT (≤ 60 วินาที) | `r11_w1_p1_b01.jpg` … `_b30.jpg` | รับ 30 แถว · สถานะสุดท้ายครบ (`OK`) ภายใน 60 วินาทีนับจากกดส่ง |
| TC-G1-4 | ชุด 31 รายการ | FR-03 · BR-G1 | S-SUBMIT | `r11_w1_p1_x01.jpg` … `_x31.jpg` | ปฏิเสธทั้งชุด · `submit-error` · 0 แถว |
| TC-G2-1 | ภาพ 5,242,879 ไบต์ | FR-03 · BR-G2 | S-SUBMIT → S-WAIT | `r11_w1_p1_5mbm1.jpg` (JPG เติม `0x00` หลัง `FF D9`) | รับ · `OK` |
| TC-G2-2 | ภาพ 5,242,880 ไบต์ (= 5 × 1024 × 1024) | FR-03 · BR-G2 | S-SUBMIT → S-WAIT | `r11_w1_p1_5mb.jpg` | รับ · `OK` |
| TC-G2-3 | ภาพ 5,242,881 ไบต์ ปนภาพปกติ 2 ภาพ | FR-03 · BR-G2 | S-SUBMIT | `r11_w1_p1_ok1.jpg` · `r11_w1_p1_5mbp1.jpg` · `r11_w1_p1_ok2.jpg` | ปฏิเสธทั้งชุด · `submit-error` · 0 แถว |
| TC-G2-4 | ภาพ PNG | FR-02 · BR-G2 | S-SUBMIT → S-WAIT | `r11_w1_p1_png.png` | รับ · `OK` |
| TC-G2-5 | ภาพ GIF ปนภาพปกติ | FR-03 · BR-G2 | S-SUBMIT | `r11_w1_p1_ok1.jpg` · `r11_w1_p1_gif.gif` | ปฏิเสธทั้งชุด · 0 แถว |
| TC-G3-1 | ชุดด่วน 4 รายการ | FR-04 · BR-G3 | ติ๊ก `submit-urgent` → S-SUBMIT → S-WAIT | `r11_w1_p1_u01` … `_u04.jpg` | รับ 4 แถว `data-urgent="true"` |
| TC-G3-2 | ชุดด่วน 5 รายการ (เพดาน) | FR-04 · BR-G3 | ติ๊ก `submit-urgent` → S-SUBMIT → S-WAIT | `_u01` … `_u05` | รับ 5 แถว `data-urgent="true"` |
| TC-G3-3 | ชุดด่วน 6 รายการ | FR-03 · BR-G3 | ติ๊ก `submit-urgent` → S-SUBMIT | `_u01` … `_u06` | ปฏิเสธทั้งชุด · `submit-error` · 0 แถว |

### 4.4 G4 · G5 · Outbox (`specs/04-dispatcher.spec.ts`)

**เงื่อนไขก่อนร่วม:** P0 · ล็อกอิน `staff1` · ข้อที่หยุด Dispatcher เปิดคืนใน `afterEach`

| รหัส | ชื่อ | FR / BR | ขั้นตอน | ข้อมูล | ผลที่คาด |
|---|---|---|---|---|---|
| TC-G4-1 | ลำดับ 4 : 1 ตาม V9 | FR-06 · BR-G4 | `dispatcher paused=true` → ส่งปกติ 10 → ด่วน 5 (A) → ด่วน 5 (B) → `paused=false` → S-WAIT → เรียงตาม `data-seq` | `_n01`–`_n10` · `_ua01`–`_ua05` · `_ub01`–`_ub05` | `data-seq` = 1…20 ไม่ซ้ำ · ไม่มีด่วนติดกันเกิน 4 ขณะมีปกติรอ · ด่วนทุกรายการ `seq` < ปกติรายการที่ 3 · ลำดับชนิด = `UUUUNUUUUNUUNNNNNNNN` · ด่วนชุด A ทั้งหมดก่อนชุด B (เรียงตามเวลารับ) |
| TC-G4-2 | ค่าขอบด่วนติดกัน 3 และ 4 | FR-06 · BR-G4 | หยุด → ปกติ 2 → ด่วน 5 → เปิด → S-WAIT | `_n01`–`_n02` · `_u01`–`_u05` | หยิบที่ 4 (หลังด่วน 3) เป็นด่วน · หยิบที่ 5 (หลังด่วน 4) เป็นปกติ · ลำดับ `UUUUNUN` |
| TC-G4-3 | ไม่มีปกติรอ ด่วนติดกันได้ไม่จำกัด | FR-06 · BR-G4 | หยุด → ด่วน 5 → ด่วน 5 → เปิด → S-WAIT | `_ua01`–`_ua05` · `_ub01`–`_ub05` | `data-seq` 1–10 เป็นด่วนทั้งหมด `UUUUUUUUUU` |
| TC-G5-1 | `fail2` สำเร็จครั้งที่ 3 | FR-07 · BR-G5 | S-SUBMIT → S-WAIT | `r11_w1_p1_fail2.jpg` | `OK` · `data-attempts="3"` |
| TC-G5-2 | `poison` ครบ 3 ครั้ง → `ERROR` | FR-07 · BR-G5 | S-SUBMIT → S-WAIT → รอเพิ่ม 5 วินาที อ่านซ้ำ | `r11_w2_p1_o1.jpg` · `r11_w1_p1_poison.jpg` · `r11_w1_p1_o2.jpg` | poison `ERROR` `data-attempts="3"` และยัง 3 หลังรอ (ไม่มีครั้งที่ 4) · o1 `WARN` · o2 `OK` |
| TC-G5-3 | สำเร็จครั้งแรก | FR-06 · FR-07 · FR-09 · BR-G5 | S-SUBMIT → S-WAIT | `r11_w1_p1.jpg` | `OK` · `data-attempts="1"` · `data-seq="1"` · `data-upstream` และ `data-request-id` ไม่ว่าง |
| TC-G5-4 | ส่งรายการที่ได้ `ERROR` ใหม่ได้ | FR-07 · BR-G5 | ส่ง poison → S-WAIT → ส่งไฟล์เดิมอีกครั้ง → S-WAIT | `r11_w1_p1_poison.jpg` 2 ครั้ง | ชุดที่ 2 ถูกรับ · มี 2 แถวชื่อเดียวกัน · ทุกแถว `ERROR` และ `data-attempts` ≤ 3 |
| TC-RES-1 | สถานะก่อนถูกหยิบ และแถวใหม่อยู่บน | FR-05 · FR-09 | หยุด → ส่ง 3 (a) → ส่ง 2 (b) → อ่าน `/results` → เปิด → S-WAIT | `_a01`–`_a03` · `_b01`–`_b02` | ก่อนเปิด: 5 แถว `QUEUED` · `data-seq` ว่าง · `data-attempts="0"` · 2 แถวบนสุดเป็นชุด b · หลังเปิด: `OK` ทุกแถว มี `data-seq` |

### 4.5 G6 เพดาน 429 และ telemetry (`specs/05-backlog.spec.ts`)

**เงื่อนไขก่อนร่วม:** P0 · `dispatcher paused=true` · ล็อกอิน `staff1` · หลังจบ: เปิด Dispatcher + reset · "เติมคิว P = x" = ส่งชุดปกติชุดละ ≤ 30 จนมีปกติ `QUEUED` x รายการ

| รหัส | ชื่อ | FR / BR | ขั้นตอน | ข้อมูล | ผลที่คาด |
|---|---|---|---|---|---|
| TC-G6-1 | P + n = 199 และ 200 รับ | FR-03 · BR-G6 | เติมคิว P = 180 → ส่งปกติ 19 → ส่งปกติ 1 | `_e199_01`–`_19` · `_e200_01` | ทั้งสองชุดถูกรับ · ปกติ 200 แถว |
| TC-G6-2 | P + n = 201 → 429 | FR-03 · BR-G6 | เติมคิว P = 200 → ส่งปกติ 1 | `_e201_01` | HTTP 429 · `Retry-After: 60` · `submit-error` · ยัง 200 แถว ไม่มี `e201_` |
| TC-G6-3 | P + n = 209 → `Retry-After: 120` | FR-03 · BR-G6 | เติมคิว P = 200 → ส่งปกติ 9 | `_e209_01`–`_09` | 429 · `Retry-After` = max(60, ⌈9 ÷ 8⌉ × 60) = 120 · ไม่บันทึก |
| TC-G6-4 | ชุดด่วนไม่ถูกนับและไม่ถูกปฏิเสธ | FR-03 · BR-G6 · BR-G3 | เติมคิว P = 200 → ส่งด่วน 5 → admin1 เปิด `/telemetry` | `_urg_01`–`_05` | ด่วน 5 ถูกรับ (ไม่มี 429) · `telemetry-pending` = 200 |
| TC-TEL-1 | `telemetry-pending` นับเฉพาะปกติ | FR-13 · BR-G6 · BR-G12 | ส่งปกติ 7 + ด่วน 3 → admin1 เปิด `/telemetry` → เปิด Dispatcher | `_n01`–`_n07` · `_u01`–`_u03` | `telemetry-pending` = 7 · หลังเปิด Dispatcher ลดเป็น 0 ภายใน 60 วินาที |

### 4.6 G8 การแก้ผล (`specs/06-override.spec.ts`)

**เงื่อนไขก่อนร่วม:** P0 · `staff1` ส่ง `r11_w1_p1_ov.jpg` · `r11_w1_p1_ov2.jpg` → ได้ `OK` ทั้งคู่ · ล็อกอิน `reviewer1` · **ขั้นตอนแก้ผล:** `/results` → `override-open` ในแถว → `override-status` → `override-reason` → `override-submit`

| รหัส | ชื่อ | FR / BR | ข้อมูล (สถานะใหม่ · เหตุผล · จำนวน code point หลัง trim) | ผลที่คาด |
|---|---|---|---|---|
| TC-G8-1 | เหตุผล 9 ตัวอักษร | FR-10 · BR-G8 | `WARN` · `abcdefghi` · 9 | `override-error` แสดง · `data-status` ยัง `OK` |
| TC-G8-2 | เหตุผล 10 ตัวอักษร | FR-10 · BR-G8 | `WARN` · `abcdefghij` · 10 | ไม่มี `override-error` · `data-status="WARN"` · `data-original-status="OK"` |
| TC-G8-3 | เหตุผล 11 ตัวอักษร | FR-10 · BR-G8 | `ALERT` · `abcdefghijk` · 11 | `data-status="ALERT"` · `data-original-status="OK"` |
| TC-G8-4 | นับเป็น code point (ภาษาไทย) | FR-10 · BR-G8 | `WARN` · `ภาพไม่ชัด` (9) แล้ว `ภาพไม่ชัดๆ` (10) | 9 → ปฏิเสธ สถานะยัง `OK` · 10 → รับ `WARN` · เดิม `OK` |
| TC-G8-5 | ตัดช่องว่างหัวท้ายก่อนนับ | FR-10 · BR-G8 | `WARN` · `"   abcdefghi   "` (9) แล้ว `"  abcdefghij  "` (10) | 9 → ปฏิเสธ · 10 → รับ `WARN` |
| TC-G8-6 | ผู้ส่งงานแก้ผลไม่ได้ | FR-10 · BR-G8 · BR-G12 | reviewer1 แก้ `OK→WARN` (จับคำขอไว้) แล้ว `WARN→ALERT` · สลับเป็น staff1 · ส่งคำขอที่จับได้ซ้ำด้วย cookie ของ staff1 | staff1 ไม่เห็น `override-open` · หลังส่งซ้ำ `data-status` ยัง `ALERT` · `data-original-status` ยัง `OK` |

### 4.7 G9 · G10 · G11 รายงาน (`specs/07-report.spec.ts`)

**เงื่อนไขก่อนร่วม:** P0 · ผู้ส่งงานส่งไฟล์ตามจำนวนสถานะที่ต้องการ (ชุดละ ≤ 30) จนได้ผลครบ · อ่าน `/report` ด้วย `reviewer1` (วันนี้ Asia/Bangkok) · ไฟล์: OK `r11_w1_p1_*` · WARN `r11_w2_p1_*` · ALERT `r11_w3_p1_*` · INVALID `r0_w0_p0_*` · ERROR `r11_w1_p1_poison_*`

| รหัส | ชื่อ | FR / BR | ข้อมูล (หน่วย U1 ถ้าไม่ระบุ) | ผลที่คาด (`report-row` ของ U1) |
|---|---|---|---|---|
| TC-G9-1 | ตัวหารเป็น 0 → `NA` | FR-11 · BR-G9 | INVALID 1 · ERROR 1 | `data-ok-rate="NA"` · `data-total="2"` · `data-n-invalid="1"` · `data-n-error="1"` |
| TC-G9-2 | ไม่นับ INVALID / ERROR ในตัวหาร | FR-11 · BR-G9 | OK 7 · WARN 3 · INVALID 2 · ERROR 1 | `70.0` · total 13 · n-ok 7 · n-warn 3 · n-alert 0 · n-invalid 2 · n-error 1 |
| TC-G9-3 | ใช้สถานะหลังแก้ผล | FR-11 · FR-10 · BR-G9 · BR-G10 | OK 7 · WARN 3 → reviewer1 แก้ OK 1 รายการเป็น WARN (เหตุผล 22 ตัว) | ก่อนแก้ `70.0` · หลังแก้ `60.0` · n-ok 6 · n-warn 4 · `data-alert="red"` |
| TC-G9-4 | ปัดครึ่งขึ้น | FR-11 · BR-G9 | OK 1 · WARN 15 (1 ÷ 16 = 6.25) | `6.3` (ไม่ใช่ `6.2`) · `red` |
| TC-G10-1 | ต่ำกว่าเกณฑ์ 0.1 | FR-11 · BR-G10 | OK 51 · WARN 22 (69.86…) | `69.9` · `data-alert="red"` |
| TC-G10-2 | เท่ากับเกณฑ์ | FR-11 · BR-G10 · BR-G9 | OK 7 · ALERT 3 | `70.0` · `data-alert="none"` |
| TC-G10-3 | สูงกว่าเกณฑ์ 0.1 | FR-11 · BR-G10 | OK 47 · WARN 20 (70.149…) | `70.1` · `data-alert="none"` |
| TC-G11-1 | CSV ตรงกับ `report-row` | FR-12 · BR-G11 | U1: OK 7 · WARN 3 · INVALID 2 · ERROR 1 · U2 (staff2): OK 1 · ALERT 1 · กด `report-export-csv` | หัว `date,unit,total,ok,warn,alert,invalid,error,ok_rate` · แถว U1 และ U2 แถวละ 1 · `date` = ค่า `report-date` · ตัวเลขและ `ok_rate` เท่ากับ `data-*` ของ `report-row` · U2 `50.0` |
| TC-RPT-1 | ค่าเริ่มต้นของ `/report` และ total | FR-11 · BR-G9 | U1 OK 2 · U2 WARN 1 · แล้วหยุด Dispatcher ส่ง U1 อีก 2 (ค้าง `QUEUED`) | `report-date` = วันนี้ Asia/Bangkok · `data-unit` ไม่ซ้ำ · U1 total 2 (ไม่นับ 2 รายการที่ยังไม่สุดท้าย) · U2 total 1 n-warn 1 |

### 4.8 G12 สิทธิ์ (`specs/08-access.spec.ts`)

| รหัส | ชื่อ | FR / BR | เงื่อนไขก่อน · ขั้นตอน | ผลที่คาด |
|---|---|---|---|---|
| TC-G12-1 | ผู้ส่งงานเห็นเฉพาะหน่วยตัวเอง | FR-09 · BR-G12 | P0 · staff1 ส่ง 3 · staff2 ส่ง 2 · แต่ละคนเปิด `/results` | staff2 เห็น 2 แถว U2 ไม่มี U1 · staff1 เห็น 3 แถว U1 ไม่มี U2 |
| TC-G12-2 | ผู้ตรวจทานเห็นทุกหน่วย | FR-09 · FR-10 · FR-11 · BR-G12 | P0 · staff1 ส่ง 2 · staff2 ส่ง 2 · reviewer1 เปิด `/results` · `/report` | เห็น U1 และ U2 · `override-open` 4 ปุ่ม · `/report` เปิดได้มี `report-row` |
| TC-G12-3 | ผู้ดูแลระบบดู `/telemetry` อย่างเดียว | FR-13 · BR-G12 | P0 · staff1 ส่ง 1 (จับคำขอส่งงาน) · admin1 เปิด `/telemetry` `/submit` `/results` `/report` · ส่งคำขอส่งงานที่จับได้ซ้ำด้วย cookie ของ admin1 | `/telemetry` เปิดได้ · อีก 3 หน้า S-DENY · ไม่มีรายการใหม่จากคำขอของ admin1 (ไฟล์นั้นยังมี 1 แถว) |
| TC-G12-4 | ผู้ส่งงานเปิด `/telemetry` `/report` ไม่ได้ | BR-G12 · FR-10 | P0 · staff1 ส่ง 1 · เปิด `/results` `/telemetry` `/report` | ไม่มี `override-open` · `/telemetry` `/report` S-DENY |
| TC-G12-5 | ยังไม่ล็อกอิน | FR-01 · BR-G12 | ไม่มี session · เปิด 4 หน้า | ทุกหน้า S-DENY |

### 4.9 Load balance และ Failover (`specs/09-infra.spec.ts`)

| รหัส | ชื่อ | FR / BR | เงื่อนไขก่อน · ขั้นตอน | ข้อมูล | ผลที่คาด |
|---|---|---|---|---|---|
| TC-LB-1 | กระจายไป 2 upstream (V15) | FR-06 · FR-13 · FR-15 | P0 · staff1 ส่ง 30 → S-WAIT · admin1 เปิด `/telemetry` · อ่าน `hw/app/logs/nginx_access.log` | `r11_w1_p1_lb01`–`_lb30` | 30 แถว `OK` · `data-upstream` ≥ 2 ค่า · `upstream-row` 2 แถว `data-count` > 0 และ `up` ทั้งคู่ · ผลรวม count ≥ 30 · ล็อกมี upstream ≥ 2 ที่อยู่ · `data-request-id` ทั้ง 30 อยู่ในล็อก |
| TC-FO-1 | Failover เมื่อหยุด `mock-ai-1` (V16) | FR-15 · FR-07 · NFR-05 | `ALLOW_DOCKER=1` · P0 · `docker compose stop mock-ai-1` → รอ 10 วินาที → ส่ง 20 → S-WAIT → admin1 `/telemetry` · `finally`: `docker compose start mock-ai-1` | `r11_w1_p1_fo01`–`_fo20` | 20 แถว สถานะสุดท้ายไม่ใช่ `ERROR` ครบ (`OK`) · `upstream-row` เป็น `down` 1 แถว และ `up` 1 แถว ภายใน 20 วินาที |

## 5. Test Case ขั้นต่ำของไฟล์โจทย์ (หัวข้อ 9) · ครบ 20 ข้อ

| รหัสในโจทย์ | อยู่ในแผน | ผลที่คาด |
|---|---|---|
| TC-R1-1 · TC-R1-2 · TC-R1-3 · TC-R1-4 | ✓ ข้อ 4.1 | `OK` · `WARN` · `ALERT` · `ALERT` |
| TC-R2-1 · TC-R2-2 · TC-R2-3 | ✓ ข้อ 4.1 | `OK` · `WARN` · `WARN` |
| TC-R3-1 · TC-R3-2 · TC-R3-3 · TC-R3-4 · TC-R3-5 · TC-R3-6 | ✓ ข้อ 4.1 | `ALERT` · `WARN` · `WARN` · `WARN` · `OK` · `OK` |
| TC-R4-1 · TC-R4-2 · TC-R4-3 · TC-R4-4 · TC-R4-5 | ✓ ข้อ 4.1 (T = 0 · 1 · 39 · 40 · 41) | `INVALID` · `ALERT` · `OK` · `OK` · `INVALID` |
| TC-PRI-1 | ✓ ข้อ 4.1 | `INVALID` |
| TC-MOCK-1 | ✓ ข้อ 4.1 | `OK` |

## 6. ตาราง Traceability

### 6.1 FR → Test Case

| FR | Test Case |
|---|---|
| FR-01 ล็อกอิน | TC-V1-2 · TC-V1-3 · TC-G12-5 |
| FR-02 ส่งหลายไฟล์เป็น 1 ชุด | TC-G1-2 · TC-G1-3 · TC-G2-4 · TC-MOCK-3 |
| FR-03 ตรวจทั้งชุดก่อนบันทึก | TC-G1-1 · TC-G1-4 · TC-G2-3 · TC-G2-5 · TC-G3-3 · TC-G6-2 · TC-G6-3 |
| FR-04 ชุดด่วน `data-urgent` | TC-G3-1 · TC-G3-2 · TC-G1-2 |
| FR-05 บันทึก `QUEUED` (Outbox) | TC-RES-1 · TC-G1-2 |
| FR-06 Dispatcher · `X-Request-Id` · `X-Upstream` | TC-G4-1 · TC-G4-2 · TC-G4-3 · TC-G5-3 · TC-LB-1 |
| FR-07 ลองซ้ำ G5 | TC-G5-1 · TC-G5-2 · TC-G5-3 · TC-G5-4 · TC-FO-1 |
| FR-08 แปลงผลเป็นสถานะ R1–R4 · G7 | TC-R1-1 … TC-R4-6 · TC-PRI-1 … TC-PRI-4 · TC-MOCK-1 · TC-MOCK-2 |
| FR-09 หน้า `/results` และ `data-*` | TC-RES-1 · TC-G5-3 · TC-G12-1 · TC-G12-2 |
| FR-10 แก้ผล | TC-G8-1 … TC-G8-6 · TC-G9-3 · TC-G12-4 |
| FR-11 `/report` | TC-G9-1 … TC-G9-4 · TC-G10-1 … TC-G10-3 · TC-RPT-1 · TC-G12-2 |
| FR-12 CSV | TC-G11-1 |
| FR-13 `/telemetry` | TC-TEL-1 · TC-G6-4 · TC-LB-1 · TC-FO-1 · TC-G12-3 |
| FR-14 `build-stamp` | TC-STAMP-1 · TC-V1-2 |
| FR-15 โหมด mock · 2 upstream | TC-MOCK-1 · TC-MOCK-2 · TC-MOCK-3 · TC-LB-1 · TC-FO-1 |
| FR-16 API ทดสอบ | TC-API-1 · TC-G4-1 (`paused`) · TC-G5-3 (`data-seq` เริ่ม 1 หลัง reset) |
| FR-17 `BUG_MODE` | `BUG_MODE=0`: ทุกข้อของกติกาที่ค่าขอบต้องผ่าน (TC-R1-1 … TC-R4-6 · TC-PRI-1 · TC-G3-1 … TC-G6-4) · `BUG_MODE=1`: รันทั้งชุดซ้ำในระยะ D5 แล้วนับกติกาที่ไม่ผ่าน (`BUG-HUNT.md`) |

### 6.2 BR → Test Case

| BR | Test Case |
|---|---|
| BR-G1 | TC-G1-1 (0) · TC-G1-2 (1) · TC-G1-3 (30) · TC-G1-4 (31) |
| BR-G2 | TC-G2-1 (5,242,879) · TC-G2-2 (5,242,880) · TC-G2-3 (5,242,881) · TC-G2-4 (PNG) · TC-G2-5 (GIF) |
| BR-G3 | TC-G3-1 (4) · TC-G3-2 (5) · TC-G3-3 (6) · TC-G6-4 |
| BR-G4 | TC-G4-1 · TC-G4-2 (ด่วนติดกัน 3 / 4) · TC-G4-3 (ไม่มีปกติรอ) |
| BR-G5 | TC-G5-1 (ล้ม 2 สำเร็จครั้งที่ 3) · TC-G5-2 (ล้ม 3) · TC-G5-3 (สำเร็จครั้งแรก) · TC-G5-4 (ส่งใหม่) |
| BR-G6 | TC-G6-1 (199 · 200) · TC-G6-2 (201 → 60) · TC-G6-3 (209 → 120) · TC-G6-4 (ด่วน) · TC-TEL-1 |
| BR-G7 | TC-PRI-1 · TC-PRI-2 · TC-PRI-3 · TC-PRI-4 |
| BR-G8 | TC-G8-1 (9) · TC-G8-2 (10) · TC-G8-3 (11) · TC-G8-4 · TC-G8-5 · TC-G8-6 |
| BR-G9 | TC-G9-1 (NA) · TC-G9-2 · TC-G9-3 (หลังแก้) · TC-G9-4 (ปัดครึ่งขึ้น) · TC-RPT-1 |
| BR-G10 | TC-G10-1 (69.9) · TC-G10-2 (70.0) · TC-G10-3 (70.1) · TC-G9-3 |
| BR-G11 | TC-G11-1 |
| BR-G12 | TC-G12-1 … TC-G12-5 · TC-G8-6 · TC-V1-2 · TC-TEL-1 |
| BR-R1 | TC-R1-1 · TC-R1-2 · TC-R1-3 · TC-R1-4 · TC-PRI-1 |
| BR-R2 | TC-R2-1 · TC-R2-2 · TC-R2-3 · TC-PRI-3 |
| BR-R3 | TC-R3-1 … TC-R3-6 · TC-R4-2 · TC-R4-6 |
| BR-R4 | TC-R4-1 … TC-R4-6 · TC-PRI-1 |

### 6.3 NFR ที่ตรวจได้ในโหมดจำลอง

| NFR | Test Case |
|---|---|
| NFR-05 Failover (โหมดจำลอง) | TC-FO-1 |
| NFR-06 ชุด 30 รายการ ≤ 60 วินาที | TC-G1-3 · TC-LB-1 |
| NFR-09 เปิดระบบ → `/api/health` | TC-V1-1 |
| NFR-01 · 02 · 03 · 04 · 07 · 08 · 10 | วัดในระยะ C/M (`results/serving/` · `results/quality/` · `results/train/`) ไม่อยู่ใน Test Plan นี้ |

### 6.4 V1–V17 ของผู้สอน → Test Case

| V | Test Case |
|---|---|
| V1 | TC-V1-1 · TC-V1-2 · TC-V1-3 · TC-R1-1 · TC-MOCK-1 |
| V2 · V3 · V4 · V5 | TC-R1-* · TC-R2-* · TC-R3-* · TC-R4-* |
| V6 | TC-PRI-1 … TC-PRI-4 |
| V7 | TC-G1-3 · TC-G1-4 · TC-G2-2 · TC-G2-3 |
| V8 | TC-G3-2 · TC-G3-3 |
| V9 | TC-G4-1 |
| V10 | TC-G5-1 · TC-G5-2 |
| V11 | TC-G6-2 · TC-G6-4 |
| V12 | TC-G8-1 · TC-G8-2 · TC-G8-3 · TC-G8-6 |
| V13 | TC-G10-1 · TC-G10-2 · TC-G10-3 · TC-G9-2 · TC-G9-3 · TC-G11-1 |
| V14 | TC-G12-1 · TC-G12-3 · TC-G12-4 · TC-G8-6 |
| V15 | TC-LB-1 |
| V16 | TC-FO-1 |
| V17 | ระยะ D5: รันทั้งชุดกับ `BUG_MODE=1` |

## 7. Exit Criteria (ส่งมอบได้เมื่อครบทุกข้อ)

| # | เงื่อนไข | ค่า |
|---|---|---|
| E1 | Test Case ทั้งหมดถูกรัน (ไม่ skip) ในรอบสุดท้ายที่ `BUG_MODE=0` | 78 / 78 = **100%** (รวม TC-FO-1 ที่รันด้วย `ALLOW_DOCKER=1`) |
| E2 | อัตราผ่านของทั้งชุดที่ `BUG_MODE=0` | **≥ 95%** (≥ 75 จาก 78 ข้อ) |
| E3 | Test Case ขั้นต่ำของไฟล์โจทย์ (20 ข้อ ข้อ 5) และทุกข้อของ G1–G12 ที่ค่าขอบ | ผ่าน **100%** |
| E4 | ข้อบกพร่องที่จัดเป็น "เว็บผิด" ระดับรุนแรงสูง (กติกา R1–R4 / G1–G12 ผิด หรือเปิดระบบไม่ได้) ที่ยังเปิดอยู่ | **0** ข้อ |
| E5 | ข้อที่ไม่ผ่านทุกข้อถูกจัดสาเหตุเป็น เว็บผิด / แผนผิด / สคริปต์ผิด ใน `TEST-REPORT.md` | **100%** |
| E6 | GIF ต่อ Test Case ใน `hw/evidence/gif/` ตามเพดาน (10 fps · กว้าง 960 · ≤ 3 MB · ≤ 20 วินาที) | **78** ไฟล์ · ไม่มีไฟล์เกิน 3 MB |
| E7 | เวลาได้สถานะสุดท้ายของชุด 30 รายการ (TC-G1-3) | **≤ 60 วินาที** |
| E8 | รอบ D5 ที่ `BUG_MODE=1`: กติกาที่ไม่ผ่าน (ในกลุ่ม R1–R4 และ G3–G6) | **≥ 3** กติกา |

## 8. ความกำกวมของข้อกำหนดและสิ่งที่เลือก

| # | ประเด็น | ที่เลือกในแผนนี้ |
|---|---|---|
| A1 | `data-item` มีนามสกุลไฟล์หรือไม่ | ใช้ชื่อไฟล์เต็มรวมนามสกุลตาม README ("ชื่อไฟล์") |
| A2 | ค่า `data-original-status` ก่อนมีการแก้ผล | README ไม่กำหนด · ยอมรับค่าว่างหรือเท่ากับ `data-status` · หลังแก้ต้องเป็นสถานะเดิมของระบบ |
| A3 | เว็บส่งชุดผ่าน API แบบไหน | ไม่สมมุติเส้นทาง · อ่าน 429 / `Retry-After` จากคำขอ POST ที่เบราว์เซอร์ส่งตอนกด `submit-send` · ถ้าเว็บตอบ 429 เฉพาะใน API ภายในที่เบราว์เซอร์มองไม่เห็น TC-G6-2/3 จะไม่ผ่าน และจัดเป็น "เว็บผิด" ตาม README ส่วนที่ 4 |
| A4 | T ของ R4 | คำนวณจากชื่อไฟล์ `r<rbc>_w<wbc>_p<plt>` เท่านั้น (T = rbc + wbc + plt) ไม่มีช่องแยก |
| A5 | ชุด 0 รายการ | ยอมรับ `submit-error` หรือการที่ฟอร์มไม่ยอมส่ง (ปุ่มปิด / `required`) เพราะไม่มีรายการถูกบันทึก |
| A6 | สี `data-alert` เมื่อ `NA` | README ไม่กำหนด · ไม่ตรวจ |
| A7 | ผู้แก้และเวลาแก้ผล (G8) | README ไม่มี `data-*` ของผู้แก้/เวลา · ตรวจด้วยตาใน Charter CH-03 |
| A8 | ชนิดไฟล์ที่ใช้นามสกุล `.jpg` แต่เนื้อไม่ใช่ภาพ | README ระบุเพียง "JPG หรือ PNG" · ไม่อยู่ในชุดอัตโนมัติ สำรวจใน CH-01 |
| A9 | การกันสิทธิ์ที่ระดับ API | ไม่สมมุติเส้นทาง · จับคำขอจริงของผู้มีสิทธิ์แล้วส่งซ้ำด้วย cookie ของผู้ไม่มีสิทธิ์ (TC-G8-6 · TC-G12-3) และตรวจว่าข้อมูลไม่เปลี่ยน |
