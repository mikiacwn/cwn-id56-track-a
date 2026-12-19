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

## ระยะ B · แผนและทีม agent (B01–B12)

- **วันที่:** 2026-12-18 · **เครื่องมือ:** Claude Code (Claude Opus 5.5) เป็นผู้ประสาน + ทีม `agent-team` (yolo1 ทำ · cyolo1 ตรวจ) · บันทึกทีมใน `agent-team/` (board · state · ledger)
- **ข้อมูลที่ให้ AI อ่าน:** README กลาง หัวข้อระยะ B · `docs/` ของระยะ A · ตัวอย่าง `example/A_sitefleet/plan/`

### พรอมต์ที่ใช้

```text
เริ่มระยะ B
```

(2026-12-18 06:56Z · AI วางแผน 12 บล็อก → `plan/blocks.json` · DAG · Gantt · บล็อกเสี่ยงที่สุด · What-if แล้วรอให้สั่งรัน)

```text
รันเลย
```

(2026-12-18 07:01Z · ทีม agent สร้างครบ 12/12 บล็อก → `plan/REPORT.md` แผนเทียบจริง · commit e267bdc)

ข้อจำกัดที่พบภายหลัง: บล็อก B11 รายงาน ok แต่ขาด `eval_hidden.py` · `failover.py` · `dashboard/` (ดูบันทึก 2026-12-19 ใน `plan/REPORT.md` และ `app/TEST.md`)

## ระยะ D · ทดสอบ (D1–D5)

- **วันที่:** 2026-12-18 · **เครื่องมือ:** Claude Code (Claude Opus 5.5) · Playwright · playwright-cli (D1) · Codex ตรวจไขว้ Test Plan (D3)

### พรอมต์ที่ใช้

```text
ระหว่างรอ ทำระยะ D ของแทร็ก A เลย
```

(2026-12-18 09:09Z · Test Plan 78 TC · Charter 5 ใบ · สำรวจ D1 พบ 21 ข้อ · Bug Hunt D5 จับได้ 3/3 · commit 3d7829a · a92b014 · 38c9320)

```text
แก้ 4 จุดเลย
```

(2026-12-18 10:01Z · แก้เว็บ 4 จุดจากผลสำรวจ D1: upstream เทียม · data-upstream 2 ที่อยู่ · report-date · backoff การส่งซ้ำ แล้วรัน 78 TC ผ่านครบ · commit a887822)

## เตรียมวันเช่า (ก่อนระยะ M/C/E)

- **วันที่:** 2026-12-19 · **เครื่องมือ:** Claude Code (Claude Opus 5.5) ผู้ประสาน + subagent

### พรอมต์ที่ใช้

```text
Check track A
```

(2026-12-19 06:43Z · ตรวจความพร้อมของแทร็ก A เทียบ README กลางและไฟล์โจทย์)

```text
พอทำสิ่งนี้เสร็จ ฉันอยากให้คุณไปดูที่โจทย์กับทบทวนสิ่งที่ทำ ว่าตรงกับโจทน์มั่ยและ ดีกว่า สิ่งที่ให้ทำมั่ยหรือมีการเพิ่มออฟชั้นจากโจทย์ให้ดีขึเนมั่ย และ ถ้าตรงและวก้ทำต่อ ในส่วนงานที่เหลือแล้วทำให้ดี
```

(2026-12-19 06:46Z · พิมพ์ตามจริง ไม่แก้คำผิด · ผลคือรายการช่องว่าง 12 ข้อ)

```text
แก้ 3 จุดเลย
```

(ผล: `eval_hidden.py` · `failover.py` · `dashboard/` · `tools/` · `select_checkpoint.py` · `RUNBOOK.md` · แม่แบบรายงานใน `templates/` · ซ้อมใน container Linux และ stack mock)
