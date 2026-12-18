# PROMPTS · แทร็ก A ข้อ 9 BloodCount

พรอมต์ทุกขั้นที่ใช้จริง เรียงตามรหัสขั้น (A1 … E3) · คำตอบของ AI เก็บใน `results/answers/`

## ระยะ A · Requirement และ Design (A1–A4)

- **วันที่:** 2026-12-18 · **เครื่องมือ:** Claude Code (Claude Opus 5.5) บัญชีหลัก ใน session เดียว · ยังไม่ใช้ทีม `agent-team` (ใช้ในระยะ B)
- **ข้อมูลที่ให้ AI อ่าน:** `05_Final_Homework/README.md` (โจทย์กลาง) · `problems/09_bloodcount.md` (รวมบทสัมภาษณ์หัวข้อ 1.1) · ตัวอย่าง `example/A_sitefleet/docs/` เพื่อดูรูปแบบ

### พรอมต์ที่ใช้

```text
เริ่มระยะ A เลย
```

(ต่อจากบทสนทนาก่อนหน้าที่ให้ AI อ่านโจทย์ทั้งหมดและสรุปว่าต้องส่งอะไร · AI วางขั้นงานเองดังนี้)

1. A1 · อ่านบทสัมภาษณ์ L34–L94 แล้วเขียน User Story ≥ 15 เรื่อง ผู้ใช้เป็น 1 ใน 3 บทบาท ทุกเรื่องมี Must/Should/Could และอ้างบรรทัดบทพูด → `docs/USER-STORIES.md`
2. A2 · FR · BR G1–G12 + R1–R4 พร้อมค่าขอบ 3 จุดของทุกกติกาที่มีตัวเลขตรงกับโจทย์ · NFR ≥ 6 ข้อที่มี SLO (p95 ≤ 500 ms · error < 1%) และเกณฑ์คุณภาพ (≥ 70.0 · ≥ +5.0) · ตาราง User Story → Requirement → `docs/REQUIREMENTS.md`
3. A3 · Mermaid 4 ภาพ (Architecture · ER · Sequence · State) · API contract Dispatcher ↔ NGINX · Outbox/Dispatcher ของ G3–G6 · ข้อกำหนดเว็บเพื่อการตรวจ 5 ส่วน → `docs/DESIGN.md`
4. A4 · ข้อมูลทดสอบทุกค่าขอบ · `BUG_MODE=1` ผิด 3 กติกาที่ค่าขอบ → `docs/TEST-DATA.md` · `docs/BUGS-SECRET.md`

คำตอบของ AI: [`results/answers/A-phase.md`](results/answers/A-phase.md)
