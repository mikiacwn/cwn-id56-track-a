# TEST-REPORT · BloodCount (โจทย์ 9 · แทร็ก A · ผู้สอบ 56)

เว็บโหมดจำลอง `http://127.0.0.1:3430` เปิดด้วย `cd hw/app && cp .env.example .env && docker compose up -d --build` (`BUG_MODE=0`) · ชุดทดสอบ `hw/test/e2e/` (Playwright 1.66.1 · chromium · workers 1) · รันด้วย `ALLOW_DOCKER=1 npx playwright test`

## สรุป

| รอบ | วันเวลา (Asia/Bangkok) | ผ่าน | ไม่ผ่าน | ข้าม | หลักฐาน |
|---|---|---|---|---|---|
| 1 | 2026-12-18 ~16:27 | 76 | 2 | 0 | [`evidence/d4/run1.log`](evidence/d4/run1.log) |
| 2 (หลังแก้ telemetry) | 2026-12-18 ~16:30 | 78 | 0 | 0 | [`evidence/d4/run2.log`](evidence/d4/run2.log) · [`run2-results.json`](evidence/d4/run2-results.json) |
| 3 (หลังแก้ 4 จุดจาก D1) | 2026-12-18 ~17:10 | 78 | 0 | 0 | [`evidence/d4/run3.log`](evidence/d4/run3.log) · [`run3-results.json`](evidence/d4/run3-results.json) |
| 4 (หลังแก้กดส่งซ้ำ · ข้อความผิดพลาดดิบ) | 2026-12-19 | 78 | 0 | 0 | [`evidence/d4/run4.log`](evidence/d4/run4.log) · [`run4-results.json`](evidence/d4/run4-results.json) |

- Test Case ใน TEST-PLAN.md: **78** ข้อ · test ใน Playwright: **78** ข้อ (1 test ต่อ 1 TC ชื่อขึ้นต้นด้วยรหัส TC)
- GIF: **78** ไฟล์ใน `hw/evidence/gif/TC-*.gif` (10 fps · กว้าง 960 px · ทุกไฟล์ ≤ 3 MB และ ≤ 20 วินาที · รวม ~45 MB) สร้างด้วย `e2e/scripts/to-gif.sh` จากวิดีโอของรอบ 4

## ข้อที่ไม่ผ่านและการจัดสาเหตุ

| รอบ | TC | ผลที่คาด | ผลจริง | สาเหตุ | การแก้ | ผลหลังแก้ |
|---|---|---|---|---|---|---|
| 1 | TC-TEL-1 | `telemetry-pending` = 7 (ปกติ 7 รอ · ด่วน 3 ไม่นับ) | 10 | **เว็บผิด** · `getTelemetry()` ใน `web/lib/dispatcher.ts` นับ QUEUED + PROCESSING ทุกรายการรวมด่วน แต่ README ข้อกำหนดเว็บ ข้อ 4 ให้นับเฉพาะรายการปกติ | `pending` = จำนวนรายการปกติ (`urgent = false`) | ผ่านในรอบ 2 |
| 1 | TC-G6-4 | P = 200 หลังรับชุดด่วน 5 รายการ (ด่วนไม่นับใน P) | 205 | **เว็บผิด** · สาเหตุเดียวกับ TC-TEL-1 (เทสต์อ่าน P จาก `telemetry-pending`) · การรับ/ปฏิเสธชุดตาม G6 ที่ API ถูกต้องแล้ว (ชุดด่วนถูกรับ) | แก้จุดเดียวกัน | ผ่านในรอบ 2 |

ไม่มีข้อที่จัดเป็น **แผนผิด** หรือ **สคริปต์ผิด** ในทุกรอบ · รอบ 2 รอบ 3 และรอบ 4 ผ่านทุกข้อ

### แก้เว็บเพิ่มจากผลสำรวจ D1 (ก่อนรอบ 3)

ไม่มี TC ที่ไม่ผ่าน แต่ [EXPLORATION.md](EXPLORATION.md) พบ 4 จุดที่เสี่ยงต่อชุดทดสอบของผู้สอน จึงแก้แล้วรันทั้งชุดซ้ำ (รอบ 3):

| จุด (D1) | ประเภท | แก้ |
|---|---|---|
| C5-F4 แถว `upstream-row` ชื่อ `bloodcount` เมื่อ upstream ล่มทั้งกลุ่ม | เว็บผิด | `parseUpstreams()` รับเฉพาะ `host:port` |
| C5-F3 `data-upstream` มี 2 ที่อยู่เมื่อ failover | เว็บผิด | เก็บเฉพาะที่อยู่สุดท้าย (ตัวที่ตอบจริง) |
| C3-F7 เปลี่ยน `report-date` แล้วตารางไม่เปลี่ยน | เว็บผิด | เลือกวันแล้วโหลดรายงานวันนั้นทันที (`app/report/DateInput.tsx`) |
| C5-F5 ส่งซ้ำห่าง 100 ms ไม่มี backoff | เว็บผิด | รอ 2 วินาที และ 4 วินาทีก่อนครั้งที่ 2 และ 3 · NGINX `fail_timeout` 10s → 5s |

ตรวจด้วยมือหลังแก้: หยุด `mock-ai-0` และ `mock-ai-1` → ส่ง 1 รายการ → เปิดกลับหลัง 12 วินาที → `upstream-row` ยังมี 2 แถว และรายการได้ `OK` ที่ `data-attempts` = 3 (ก่อนแก้ได้ `ERROR`)

### แก้เว็บเพิ่มหลังเทียบกับผลสำรวจของแทร็ก B (ก่อนรอบ 4)

การสำรวจเว็บแทร็ก B (โครงเดียวกัน) พบ 2 เรื่องที่แทร็ก A มีเหมือนกัน จึงแก้แล้วรันทั้งชุดซ้ำ (รอบ 4 ผ่าน 78/78):

| เรื่อง | สาเหตุ | การแก้ | ยืนยัน |
|---|---|---|---|
| กดส่งซ้ำเร็ว ๆ แล้วได้หลายชุด (ใบเดียวกันถูกนับซ้ำ) | **เว็บผิด** · `web/app/submit/SubmitForm.tsx` ไม่มีตัวกันกดซ้ำ ปุ่ม `disabled` มีผลหลัง render เท่านั้น | ล็อกด้วย `useRef` ทันทีที่กด | คลิก 3 ครั้งติดกัน → `POST /api/submit` 1 ครั้ง |
| พนักงานเห็นข้อความผิดพลาดดิบของ upstream/NGINX (`HTTP 500 {...}`) | **ข้อเสนอแนะ UX** · `web/app/results/page.tsx` แสดง `last_error` ตรง ๆ | `friendlyError()` แปลงเป็นข้อความไทยตามประเภท · ข้อความดิบยังอยู่ใน DB | หน้า `/results` ไม่มีข้อความดิบ · ภาพ [`fix-friendly-error.png`](evidence/exploration/fix-friendly-error.png) |

ตรวจด้วยว่า mock ของแทร็ก A รับข้อความต่อท้ายชื่อไฟล์แบบใดก็ได้อยู่แล้ว (`r11_w2_p1-a.jpg` → `WARN`) จึงไม่ต้องแก้

## Exit Criteria (จาก TEST-PLAN.md)

เทียบทีละข้อกับ [TEST-PLAN.md](TEST-PLAN.md) ข้อ 7 (E1–E8) · ค่าที่วัดมาจากรอบ 4 (`evidence/d4/run4-results.json`: คาด 78 · ผ่าน 78 · ข้าม 0) เว้นแต่ระบุ · ตรงกับตารางใน `hw/DELIVERY.md` ข้อ 6

| # | เงื่อนไข (เกณฑ์) | ค่าที่วัดได้ | ผล |
|---|---|---|---|
| E1 | Test Case ทั้งหมดถูกรัน (ไม่ skip) ในรอบสุดท้ายที่ `BUG_MODE=0` (100%) | 78 / 78 รัน · ข้าม 0 (รอบ 4 · รวม TC-FO-1) | ✅ ผ่าน |
| E2 | อัตราผ่านของทั้งชุดที่ `BUG_MODE=0` (≥ 95%) | 78 / 78 = 100% (รอบ 2 · 3 · 4) | ✅ ผ่าน |
| E3 | Test Case ขั้นต่ำของไฟล์โจทย์ 20 ข้อ และทุกข้อของ G1–G12 ที่ค่าขอบ (ผ่าน 100%) | ผ่านครบ (อยู่ใน 78 ข้อที่ผ่านทั้งหมด · ดูตารางผลรายข้อ) | ✅ ผ่าน |
| E4 | ข้อบกพร่อง "เว็บผิด" ระดับรุนแรงสูงที่ยังเปิดอยู่ (0 ข้อ) | 0 ข้อ (TC-TEL-1 · TC-G6-4 ของรอบ 1 แก้แล้วในรอบ 2) | ✅ ผ่าน |
| E5 | ข้อที่ไม่ผ่านทุกข้อถูกจัดสาเหตุ (100%) | 2 / 2 ข้อ จัดเป็นเว็บผิด (ตารางด้านบน) | ✅ ผ่าน |
| E6 | GIF ต่อ Test Case ตามเพดาน (78 ไฟล์ · ไม่มีไฟล์เกิน 3 MB) | 78 ไฟล์ · ไฟล์ใหญ่สุด `TC-G5-4.gif` 2,228,037 ไบต์ | ✅ ผ่าน |
| E7 | เวลาได้สถานะสุดท้ายของชุด 30 รายการ · TC-G1-3 (≤ 60 วินาที) | **2.4 วินาที** (เวลาทั้ง test ของ TC-G1-3: รอบ 3 2,428 ms · รอบ 4 2,394 ms) · TC-LB-1 ซึ่งส่ง 30 รายการเหมือนกันใช้ 2.5 วินาที | ✅ ผ่าน |
| E8 | รอบ D5 ที่ `BUG_MODE=1`: กติกาที่ไม่ผ่านในกลุ่ม R1–R4 และ G3–G6 (≥ 3 กติกา) | 3 กติกา (R1 · R4 · G6) · 9 TC ไม่ผ่าน ([BUG-HUNT.md](BUG-HUNT.md)) | ✅ ผ่าน |

ครบทั้ง 8 ข้อ

## ผลรายข้อ (รอบ 3 · รอบ 4 ผลเหมือนกันทุกข้อ ดู `run4-results.json`)

| # | TC | ชื่อ | ไฟล์ spec | ผล | เวลา (วินาที) | GIF |
|---|---|---|---|---|---|---|
| 1 | TC-R1-1 | R1 wbc=1 (ต่ำกว่าเส้น wbc=2) → OK | 01-rules.spec.ts | ✅ ผ่าน | 1.6 | [TC-R1-1.gif](../evidence/gif/TC-R1-1.gif) |
| 2 | TC-R1-2 | R1 wbc=2 (เท่ากับเส้น WARN) → WARN | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-R1-2.gif](../evidence/gif/TC-R1-2.gif) |
| 3 | TC-R1-3 | R1 wbc=3 (เท่ากับเส้น ALERT) → ALERT | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-R1-3.gif](../evidence/gif/TC-R1-3.gif) |
| 4 | TC-R1-4 | R1 wbc=4 (สูงกว่าเส้น wbc=3) → ALERT | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-R1-4.gif](../evidence/gif/TC-R1-4.gif) |
| 5 | TC-R2-1 | R2 plt=3 (ต่ำกว่าเส้น plt=4) → OK | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-R2-1.gif](../evidence/gif/TC-R2-1.gif) |
| 6 | TC-R2-2 | R2 plt=4 (เท่ากับเส้น) → WARN | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-R2-2.gif](../evidence/gif/TC-R2-2.gif) |
| 7 | TC-R2-3 | R2 plt=5 (สูงกว่าเส้น) → WARN | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-R2-3.gif](../evidence/gif/TC-R2-3.gif) |
| 8 | TC-R3-1 | R3 rbc=4 (ต่ำกว่าเส้น rbc=5) → ALERT | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-R3-1.gif](../evidence/gif/TC-R3-1.gif) |
| 9 | TC-R3-2 | R3 rbc=5 (เท่ากับเส้น rbc=5) → WARN | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-R3-2.gif](../evidence/gif/TC-R3-2.gif) |
| 10 | TC-R3-3 | R3 rbc=6 (สูงกว่าเส้น rbc=5) → WARN | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-R3-3.gif](../evidence/gif/TC-R3-3.gif) |
| 11 | TC-R3-4 | R3 rbc=7 (ต่ำกว่าเส้น rbc=8) → WARN | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-R3-4.gif](../evidence/gif/TC-R3-4.gif) |
| 12 | TC-R3-5 | R3 rbc=8 (เท่ากับเส้น rbc=8) → OK | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-R3-5.gif](../evidence/gif/TC-R3-5.gif) |
| 13 | TC-R3-6 | R3 rbc=9 (สูงกว่าเส้น rbc=8) → OK | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-R3-6.gif](../evidence/gif/TC-R3-6.gif) |
| 14 | TC-R4-1 | R4 T=0 → INVALID | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-R4-1.gif](../evidence/gif/TC-R4-1.gif) |
| 15 | TC-R4-2 | R4 T=1 (rbc 0 → R3 ALERT) → ALERT | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-R4-2.gif](../evidence/gif/TC-R4-2.gif) |
| 16 | TC-R4-3 | R4 T=39 → OK | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-R4-3.gif](../evidence/gif/TC-R4-3.gif) |
| 17 | TC-R4-4 | R4 T=40 → OK | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-R4-4.gif](../evidence/gif/TC-R4-4.gif) |
| 18 | TC-R4-5 | R4 T=41 → INVALID | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-R4-5.gif](../evidence/gif/TC-R4-5.gif) |
| 19 | TC-R4-6 | R4 T=2 (สูงกว่าเส้น T=1 · R3 ALERT) → ALERT | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-R4-6.gif](../evidence/gif/TC-R4-6.gif) |
| 20 | TC-PRI-1 | G7 r39_w3_p0 (T 42) INVALID ชนะ ALERT → INVALID | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-PRI-1.gif](../evidence/gif/TC-PRI-1.gif) |
| 21 | TC-PRI-2 | G7 r6_w3_p1 ALERT (R1) ชนะ WARN (R3) → ALERT | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-PRI-2.gif](../evidence/gif/TC-PRI-2.gif) |
| 22 | TC-PRI-3 | G7 r11_w3_p4 ALERT (R1) ชนะ WARN (R2) → ALERT | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-PRI-3.gif](../evidence/gif/TC-PRI-3.gif) |
| 23 | TC-PRI-4 | G7 r6_w2_p4 WARN หลายกติกาได้ WARN → WARN | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-PRI-4.gif](../evidence/gif/TC-PRI-4.gif) |
| 24 | TC-MOCK-1 | ชื่อไฟล์ไม่ตรงรูปแบบ slide.jpg ได้ค่าตั้งต้น r12_w1_p1 → OK | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-MOCK-1.gif](../evidence/gif/TC-MOCK-1.gif) |
| 25 | TC-MOCK-2 | ข้อความต่อท้าย r11_w2_p1_a.jpg อ่านส่วนนำหน้า → WARN | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-MOCK-2.gif](../evidence/gif/TC-MOCK-2.gif) |
| 26 | TC-MOCK-3 | ไฟล์ PNG r11_w3_p1.png ใช้รูปแบบเดียวกัน → ALERT | 01-rules.spec.ts | ✅ ผ่าน | 1.3 | [TC-MOCK-3.gif](../evidence/gif/TC-MOCK-3.gif) |
| 27 | TC-V1-1 | GET /api/health ตอบ 200 {"status":"ok"} | 02-auth.spec.ts | ✅ ผ่าน | 0.1 | [TC-V1-1.gif](../evidence/gif/TC-V1-1.gif) |
| 28 | TC-V1-2 | ล็อกอินได้ครบ 4 บัญชีด้วยรหัสผ่านของโหมดจำลอง | 02-auth.spec.ts | ✅ ผ่าน | 0.7 | [TC-V1-2.gif](../evidence/gif/TC-V1-2.gif) |
| 29 | TC-V1-3 | รหัสผ่านผิดเข้าไม่ได้และแสดง login-error | 02-auth.spec.ts | ✅ ผ่าน | 0.3 | [TC-V1-3.gif](../evidence/gif/TC-V1-3.gif) |
| 30 | TC-STAMP-1 | build-stamp ทุกหน้าแสดง STUDENT_TAG · AI_MODE · commit สั้น · เวลา UTC | 02-auth.spec.ts | ✅ ผ่าน | 0.7 | [TC-STAMP-1.gif](../evidence/gif/TC-STAMP-1.gif) |
| 31 | TC-API-1 | API ทดสอบปฏิเสธเมื่อไม่มีหรือผิด X-Test-Key และไม่ล้างข้อมูล | 02-auth.spec.ts | ✅ ผ่าน | 1.3 | [TC-API-1.gif](../evidence/gif/TC-API-1.gif) |
| 32 | TC-G1-1 | ชุด 0 รายการถูกปฏิเสธ | 03-batch.spec.ts | ✅ ผ่าน | 1.5 | [TC-G1-1.gif](../evidence/gif/TC-G1-1.gif) |
| 33 | TC-G1-2 | ชุด 1 รายการถูกรับ และ data-urgent=false | 03-batch.spec.ts | ✅ ผ่าน | 1.3 | [TC-G1-2.gif](../evidence/gif/TC-G1-2.gif) |
| 34 | TC-G1-3 | ชุด 30 รายการถูกรับครบ 30 แถว และได้สถานะสุดท้ายภายใน 60 วินาที | 03-batch.spec.ts | ✅ ผ่าน | 2.4 | [TC-G1-3.gif](../evidence/gif/TC-G1-3.gif) |
| 35 | TC-G1-4 | ชุด 31 รายการถูกปฏิเสธทั้งชุด ไม่มีแถวใหม่ | 03-batch.spec.ts | ✅ ผ่าน | 1.3 | [TC-G1-4.gif](../evidence/gif/TC-G1-4.gif) |
| 36 | TC-G2-1 | ภาพ 5,242,879 ไบต์ (ต่ำกว่าเพดาน 1 ไบต์) ถูกรับ | 03-batch.spec.ts | ✅ ผ่าน | 1.5 | [TC-G2-1.gif](../evidence/gif/TC-G2-1.gif) |
| 37 | TC-G2-2 | ภาพ 5,242,880 ไบต์ (เท่าเพดาน 5 MB) ถูกรับ | 03-batch.spec.ts | ✅ ผ่าน | 1.5 | [TC-G2-2.gif](../evidence/gif/TC-G2-2.gif) |
| 38 | TC-G2-3 | ภาพ 5,242,881 ไบต์ปนกับภาพปกติ 2 ภาพ ปฏิเสธทั้งชุด | 03-batch.spec.ts | ✅ ผ่าน | 1.5 | [TC-G2-3.gif](../evidence/gif/TC-G2-3.gif) |
| 39 | TC-G2-4 | ภาพ PNG ถูกรับ | 03-batch.spec.ts | ✅ ผ่าน | 1.3 | [TC-G2-4.gif](../evidence/gif/TC-G2-4.gif) |
| 40 | TC-G2-5 | ภาพ GIF (ไม่ใช่ JPG/PNG) ปนกับภาพปกติ ปฏิเสธทั้งชุด | 03-batch.spec.ts | ✅ ผ่าน | 1.3 | [TC-G2-5.gif](../evidence/gif/TC-G2-5.gif) |
| 41 | TC-G3-1 | ชุดด่วน 4 รายการถูกรับ data-urgent=true | 03-batch.spec.ts | ✅ ผ่าน | 1.3 | [TC-G3-1.gif](../evidence/gif/TC-G3-1.gif) |
| 42 | TC-G3-2 | ชุดด่วน 5 รายการถูกรับ data-urgent=true | 03-batch.spec.ts | ✅ ผ่าน | 1.3 | [TC-G3-2.gif](../evidence/gif/TC-G3-2.gif) |
| 43 | TC-G3-3 | ชุดด่วน 6 รายการถูกปฏิเสธทั้งชุด | 03-batch.spec.ts | ✅ ผ่าน | 1.3 | [TC-G3-3.gif](../evidence/gif/TC-G3-3.gif) |
| 44 | TC-G4-1 | หยุด → ปกติ 10 + ด่วน 5 + ด่วน 5 → เปิด: ไม่มีด่วนติดกันเกิน 4 ขณะมีปกติรอ และด่วนทุกรายการถูกหยิบก่อนปกติรายการที่ 3 | 04-dispatcher.spec.ts | ✅ ผ่าน | 5.3 | [TC-G4-1.gif](../evidence/gif/TC-G4-1.gif) |
| 45 | TC-G4-2 | ค่าขอบ: ด่วนติดกัน 3 → ถัดไปเป็นด่วนได้ · ด่วนติดกัน 4 → ถัดไปต้องเป็นปกติ | 04-dispatcher.spec.ts | ✅ ผ่าน | 3.3 | [TC-G4-2.gif](../evidence/gif/TC-G4-2.gif) |
| 46 | TC-G4-3 | ไม่มีปกติรอ: ด่วน 10 รายการถูกหยิบติดกันได้ data-seq 1–10 | 04-dispatcher.spec.ts | ✅ ผ่าน | 3.3 | [TC-G4-3.gif](../evidence/gif/TC-G4-3.gif) |
| 47 | TC-G5-1 | fail2: ล้มเหลว 2 ครั้งแล้วครั้งที่ 3 สำเร็จ → ผลปกติ data-attempts=3 | 04-dispatcher.spec.ts | ✅ ผ่าน | 7.6 | [TC-G5-1.gif](../evidence/gif/TC-G5-1.gif) |
| 48 | TC-G5-2 | poison: ล้มเหลว 3 ครั้ง → ERROR data-attempts=3 ไม่มีครั้งที่ 4 · รายการอื่นในชุดได้ผลครบ | 04-dispatcher.spec.ts | ✅ ผ่าน | 12.9 | [TC-G5-2.gif](../evidence/gif/TC-G5-2.gif) |
| 49 | TC-G5-3 | สำเร็จครั้งแรก → data-attempts=1 และมี data-seq · data-upstream · data-request-id | 04-dispatcher.spec.ts | ✅ ผ่าน | 1.3 | [TC-G5-3.gif](../evidence/gif/TC-G5-3.gif) |
| 50 | TC-G5-4 | ผู้ส่งงานส่งรายการที่ได้ ERROR ใหม่ได้ (ได้แถวใหม่ แถวเดิมไม่ถูกลองครั้งที่ 4) | 04-dispatcher.spec.ts | ✅ ผ่าน | 14.9 | [TC-G5-4.gif](../evidence/gif/TC-G5-4.gif) |
| 51 | TC-RES-1 | ก่อนถูกหยิบ: QUEUED · data-seq ว่าง · data-attempts=0 · แถวใหม่อยู่บน | 04-dispatcher.spec.ts | ✅ ผ่าน | 3.3 | [TC-RES-1.gif](../evidence/gif/TC-RES-1.gif) |
| 52 | TC-G6-1 | P + n = 199 รับ และ P + n = 200 รับ | 05-backlog.spec.ts | ✅ ผ่าน | 7.8 | [TC-G6-1.gif](../evidence/gif/TC-G6-1.gif) |
| 53 | TC-G6-2 | P = 200 ส่งปกติ 1 (P + n = 201) → 429 + Retry-After: 60 และไม่บันทึกรายการ | 05-backlog.spec.ts | ✅ ผ่าน | 7.8 | [TC-G6-2.gif](../evidence/gif/TC-G6-2.gif) |
| 54 | TC-G6-3 | P = 200 ส่งปกติ 9 (P + n = 209) → 429 + Retry-After: 120 | 05-backlog.spec.ts | ✅ ผ่าน | 7.8 | [TC-G6-3.gif](../evidence/gif/TC-G6-3.gif) |
| 55 | TC-G6-4 | P = 200 ชุดด่วน 5 รายการยังถูกรับ (ด่วนไม่นับใน P) | 05-backlog.spec.ts | ✅ ผ่าน | 8.0 | [TC-G6-4.gif](../evidence/gif/TC-G6-4.gif) |
| 56 | TC-TEL-1 | telemetry-pending นับเฉพาะรายการปกติ QUEUED + PROCESSING | 05-backlog.spec.ts | ✅ ผ่าน | 3.5 | [TC-TEL-1.gif](../evidence/gif/TC-TEL-1.gif) |
| 57 | TC-G8-1 | เหตุผล 9 ตัวอักษรถูกปฏิเสธ แสดง override-error และสถานะไม่เปลี่ยน | 06-override.spec.ts | ✅ ผ่าน | 2.5 | [TC-G8-1.gif](../evidence/gif/TC-G8-1.gif) |
| 58 | TC-G8-2 | เหตุผล 10 ตัวอักษรถูกรับ: data-status ใหม่ · data-original-status คงเดิม | 06-override.spec.ts | ✅ ผ่าน | 2.5 | [TC-G8-2.gif](../evidence/gif/TC-G8-2.gif) |
| 59 | TC-G8-3 | เหตุผล 11 ตัวอักษรถูกรับ | 06-override.spec.ts | ✅ ผ่าน | 2.5 | [TC-G8-3.gif](../evidence/gif/TC-G8-3.gif) |
| 60 | TC-G8-4 | นับเป็น code point: ภาษาไทย 9 ตัว (ภาพไม่ชัด) ปฏิเสธ · 10 ตัว (ภาพไม่ชัดๆ) รับ | 06-override.spec.ts | ✅ ผ่าน | 3.5 | [TC-G8-4.gif](../evidence/gif/TC-G8-4.gif) |
| 61 | TC-G8-5 | ตัดช่องว่างหัวท้ายก่อนนับ: "   abcdefghi   " ปฏิเสธ · "  abcdefghij  " รับ | 06-override.spec.ts | ✅ ผ่าน | 3.5 | [TC-G8-5.gif](../evidence/gif/TC-G8-5.gif) |
| 62 | TC-G8-6 | ผู้ส่งงานแก้ผลไม่ได้: ไม่เห็น override-open และส่งคำขอแก้ผลซ้ำด้วยสิทธิ์ staff1 ไม่มีผล | 06-override.spec.ts | ✅ ผ่าน | 3.7 | [TC-G8-6.gif](../evidence/gif/TC-G8-6.gif) |
| 63 | TC-G9-1 | ตัวหารเป็น 0 (มีแต่ INVALID และ ERROR) → data-ok-rate=NA · total นับ INVALID และ ERROR | 07-report.spec.ts | ✅ ผ่าน | 7.8 | [TC-G9-1.gif](../evidence/gif/TC-G9-1.gif) |
| 64 | TC-G9-2 | OK 7 · WARN 3 · INVALID 2 · ERROR 1 → 70.0 (ไม่นับ INVALID/ERROR) total 13 | 07-report.spec.ts | ✅ ผ่าน | 8.9 | [TC-G9-2.gif](../evidence/gif/TC-G9-2.gif) |
| 65 | TC-G9-3 | ใช้สถานะหลังแก้ผล: แก้ OK 1 รายการเป็น WARN → 60.0 และขึ้นแดง | 07-report.spec.ts | ✅ ผ่าน | 2.5 | [TC-G9-3.gif](../evidence/gif/TC-G9-3.gif) |
| 66 | TC-G9-4 | ปัดครึ่งขึ้น: OK 1 · WARN 15 (6.25) → 6.3 | 07-report.spec.ts | ✅ ผ่าน | 2.5 | [TC-G9-4.gif](../evidence/gif/TC-G9-4.gif) |
| 67 | TC-G10-1 | OK 51 · WARN 22 (69.86 → 69.9) ต่ำกว่าเกณฑ์ 0.1 → red | 07-report.spec.ts | ✅ ผ่าน | 5.5 | [TC-G10-1.gif](../evidence/gif/TC-G10-1.gif) |
| 68 | TC-G10-2 | OK 7 · ALERT 3 (70.0) เท่ากับเกณฑ์ → none (ALERT อยู่ในตัวหาร) | 07-report.spec.ts | ✅ ผ่าน | 1.4 | [TC-G10-2.gif](../evidence/gif/TC-G10-2.gif) |
| 69 | TC-G10-3 | OK 47 · WARN 20 (70.15 → 70.1) สูงกว่าเกณฑ์ 0.1 → none | 07-report.spec.ts | ✅ ผ่าน | 5.4 | [TC-G10-3.gif](../evidence/gif/TC-G10-3.gif) |
| 70 | TC-G11-1 | CSV คอลัมน์ตามลำดับ และตัวเลขตรงกับ report-row ทุกหน่วยงาน | 07-report.spec.ts | ✅ ผ่าน | 10.0 | [TC-G11-1.gif](../evidence/gif/TC-G11-1.gif) |
| 71 | TC-RPT-1 | /report เปิดมาเป็นวันนี้ (Asia/Bangkok) · 1 แถวต่อหน่วยงาน · total นับเฉพาะสถานะสุดท้าย | 07-report.spec.ts | ✅ ผ่าน | 3.6 | [TC-RPT-1.gif](../evidence/gif/TC-RPT-1.gif) |
| 72 | TC-G12-1 | ผู้ส่งงานเห็นเฉพาะหน่วยงานตัวเอง: staff2 ไม่เห็น U1 · staff1 ไม่เห็น U2 | 08-access.spec.ts | ✅ ผ่าน | 2.5 | [TC-G12-1.gif](../evidence/gif/TC-G12-1.gif) |
| 73 | TC-G12-2 | ผู้ตรวจทานเห็นทุกหน่วยงาน มีปุ่ม override-open และเปิด /report ได้ | 08-access.spec.ts | ✅ ผ่าน | 3.1 | [TC-G12-2.gif](../evidence/gif/TC-G12-2.gif) |
| 74 | TC-G12-3 | ผู้ดูแลระบบเปิดได้เฉพาะ /telemetry: /submit · /results · /report ถูกปฏิเสธ และส่งงานซ้ำด้วยสิทธิ์ admin1 ไม่บันทึก | 08-access.spec.ts | ✅ ผ่าน | 2.3 | [TC-G12-3.gif](../evidence/gif/TC-G12-3.gif) |
| 75 | TC-G12-4 | ผู้ส่งงานเปิด /telemetry และ /report ไม่ได้ และไม่เห็น override-open | 08-access.spec.ts | ✅ ผ่าน | 1.3 | [TC-G12-4.gif](../evidence/gif/TC-G12-4.gif) |
| 76 | TC-G12-5 | ผู้ที่ยังไม่ล็อกอินถูกพากลับ /login หรือได้ 403 ทุกหน้า | 08-access.spec.ts | ✅ ผ่าน | 0.2 | [TC-G12-5.gif](../evidence/gif/TC-G12-5.gif) |
| 77 | TC-LB-1 | ส่ง 30 รายการ → upstream-row 2 แถว data-count > 0 ทั้งคู่ และ nginx_access.log มี upstream 2 ที่อยู่ | 09-infra.spec.ts | ✅ ผ่าน | 2.5 | [TC-LB-1.gif](../evidence/gif/TC-LB-1.gif) |
| 78 | TC-FO-1 | docker compose stop mock-ai-1 → รอ 10 วินาที → ส่ง 20 รายการ → ได้สถานะสุดท้ายไม่ใช่ ERROR ครบ 20 | 09-infra.spec.ts | ✅ ผ่าน | 19.1 | [TC-FO-1.gif](../evidence/gif/TC-FO-1.gif) |
