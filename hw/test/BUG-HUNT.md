# BUG-HUNT · `BUG_MODE=1` · BloodCount (โจทย์ 9 · แทร็ก A · ผู้สอบ 56)

## ผล: จับได้ **3 จาก 3**

| บั๊ก (เปิดดูหลังรันแล้ว) | กติกา | Test Case ที่จับได้ | ผลที่คาด → ผลจริง |
|---|---|---|---|
| BUG-01 | R1 เส้น `wbc` = 3 | **TC-R1-3** (+ TC-MOCK-3 · TC-PRI-2 · TC-PRI-3 ที่ใช้ `wbc` = 3 ล้มตาม) | `r11_w3_p1.jpg` → `ALERT` แต่ได้ `WARN` |
| BUG-02 | R4 เส้น T = 40 | **TC-R4-5** | `r39_w1_p1.jpg` (T 41) → `INVALID` แต่ได้ `OK` |
| BUG-03 | G6 เพดาน 200 | **TC-G6-1** (+ TC-G6-2 · TC-G6-3 · TC-G6-4 ล้มที่ขั้นเตรียม P = 200) | P 199 + n 1 = 200 ต้องรับ แต่ได้ HTTP 429 `Retry-After: 60` |

ไม่มีข้อที่จับไม่ได้ (D5b: จับได้ครบ 3)

## ขั้นตอน (ตามลำดับเวลา 2026-12-18 Asia/Bangkok)

1. ~16:33 แก้ `hw/app/.env` เป็น `BUG_MODE=1` แล้ว `docker compose up -d web` · ตรวจ `docker compose exec web printenv BUG_MODE` = `1` · `/api/health` = ok
2. รันชุดเดียวกับระยะ D4 ทั้ง 78 TC: `ALLOW_DOCKER=1 npx playwright test` → **69 ผ่าน · 9 ไม่ผ่าน** · ล็อกเต็ม [`evidence/bughunt/run.log`](evidence/bughunt/run.log) · ผลรายข้อ [`evidence/bughunt/results.json`](evidence/bughunt/results.json)
3. TC ที่ไม่ผ่าน 9 ข้อ: TC-R1-3 · TC-R4-5 · TC-G6-1 · TC-G6-2 · TC-G6-3 · TC-G6-4 · TC-MOCK-3 · TC-PRI-2 · TC-PRI-3 → จัดกลุ่มตามกติกาได้ 3 กติกา (R1 · R4 · G6) ก่อนเปิดไฟล์ลับ
4. หลังรันเสร็จจึงเปิด `hw/docs/BUGS-SECRET.md` เทียบ → ตรงทั้ง 3 ข้อ
5. แก้ `.env` กลับเป็น `BUG_MODE=0` และเปิดเว็บใหม่

เทียบกับ D4 รอบ 2 (`BUG_MODE=0` ผ่าน 78/78): ข้อที่ไม่ผ่านทั้ง 9 ข้อเกิดจาก `BUG_MODE` เท่านั้น

## ความโปร่งใสเรื่องการรู้บั๊กล่วงหน้า

- ผู้สอบทำงานคนเดียว `BUGS-SECRET.md` ถูกเขียนขึ้นในระยะ A โดยผู้สอบเอง (ร่วมกับ Claude Code) จึงแยกคนออกแบบบั๊กกับคนล่าบั๊กไม่ได้จริง
- ชุดทดสอบ `hw/test/e2e/` และ `TEST-PLAN.md` เขียนโดย subagent ของ Claude ที่สั่งไว้ชัดว่า **ห้ามเปิด `BUGS-SECRET.md`** และให้ได้ค่าที่คาดจากไฟล์โจทย์และ README เท่านั้น · ทุกกติกา (R1–R4 · G1–G12) ได้ Test Case ค่าขอบ 3 จุดเท่ากัน ไม่เน้นเฉพาะ 3 กติกาที่มีบั๊ก
- ข้อจำกัด: `docs/DESIGN.md` แถว V17 ฉบับระยะ A (commit `eb5dc1d`) เคยระบุชื่อ 3 กติกาไว้ และ subagent อ่าน DESIGN.md · subagent รายงานว่าเห็นแถวนี้แต่ไม่ได้ปรับเทสต์ตาม · แก้แถวนี้เป็นข้อความกลางใน commit `3d7829a` แล้ว
