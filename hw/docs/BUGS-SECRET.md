# BUGS-SECRET · `BUG_MODE=1` · BloodCount (โจทย์ 9 · แทร็ก A)

> **ไฟล์ลับของระยะ D5** · ผู้ทำ Bug Hunt ต้องรันชุดทดสอบกับเว็บที่เปิด `BUG_MODE=1` **ก่อน** เปิดอ่านไฟล์นี้ · หน้าเว็บ ล็อก และข้อความตอบกลับของ API ห้ามบอกใบ้ถึงบั๊กเหล่านี้

ทั้ง 3 บั๊กอยู่ในกลุ่มที่โจทย์อนุญาต (R1–R4 และ G3–G6) · ทุกข้อผิด **ที่ค่าขอบพอดี** (off-by-one) · ค่าอื่นยังถูก จึงรายการปกติยังได้ `OK` (V1 ยังผ่าน) · เปิดด้วย `BUG_MODE=1` ใน `.env` แล้ว `docker compose up -d` · `BUG_MODE=0` ถูกทุกข้อ

## ตาราง 3 บั๊ก

| # | กติกา | ค่าที่ถูก (`BUG_MODE=0`) | ค่าที่ผิด (`BUG_MODE=1`) | ค่าขอบที่ผิด | ค่าที่ยังถูก | Test Case ที่ควรจับได้ · ชุดผู้สอน |
|---|---|---|---|---|---|---|
| BUG-01 | **R1** เส้น `wbc` = 3 | `wbc` ≥ 3 → `ALERT` | `wbc` ≥ 4 → `ALERT` | `r11_w3_p1` ควรได้ `ALERT` แต่ได้ `WARN` | `r11_w2_p1` → `WARN` · `r11_w4_p1` → `ALERT` | TC-R1-3 · V2 |
| BUG-02 | **R4** เส้น T = 40 | T > 40 → `INVALID` | T > 41 → `INVALID` | `r39_w1_p1` (T 41) ควรได้ `INVALID` แต่ได้ `OK` | `r38_w1_p1` (T 40) → `OK` · `r39_w3_p0` (T 42) → `INVALID` | TC-R4-5 · V5 |
| BUG-03 | **G6** เพดาน 200 | P + n ≤ 200 → รับ | P + n ≤ 199 → รับ | P + n = 200 ควรรับ แต่ได้ 429 | P + n = 199 → รับ · 201 → 429 | TC-G6-1 · V11 |

## ตำแหน่งในโค้ด (`web/lib/rules.ts` ไฟล์เดียว)

```ts
const MODE: 0 | 1 = process.env.BUG_MODE?.trim() === '1' ? 1 : 0;

export const WBC_ALERT_MIN = 3 + MODE;       // BUG-01: ปกติ 3 · BUG_MODE=1 → 4
export const TOTAL_MAX = 40 + MODE;          // BUG-02: ปกติ T > 40 · BUG_MODE=1 → T > 41
export const NORMAL_QUEUE_CAP = 200 - MODE;  // BUG-03: ปกติ P + n ≤ 200 · BUG_MODE=1 → ≤ 199
```

- `evaluateStatus` ใช้ `WBC_ALERT_MIN` และ `TOTAL_MAX` · API ส่งชุดใช้ `NORMAL_QUEUE_CAP` · ไม่มีที่อื่นฮาร์ดโค้ดตัวเลขเหล่านี้
- สูตร `Retry-After` ยังใช้ 200 ตามโจทย์ ไม่เปลี่ยนตาม `MODE` เพื่อให้บั๊กมีจุดเดียว

## สอดคล้องกับเกณฑ์

- V17: เปิด `BUG_MODE=1` แล้วชุดทดสอบของผู้สอนต้องไม่ผ่าน ≥ 3 กติกา → V2 (R1) · V5 (R4) · V11 (G6)
- D5: Test Case ใน [TEST-DATA.md](TEST-DATA.md) ที่ตรงกับค่าขอบทั้ง 3 จุด (TC-R1-3 · TC-R4-5 · TC-G6-1) มีอยู่แล้ว ผล Bug Hunt คาดว่าจับได้ 3 จาก 3
