# คำตอบของ AI · ระยะ D

ผลลัพธ์ของระยะ D อยู่ใน [`test/`](../../test/) และ GIF ใน [`evidence/gif/`](../../evidence/gif/) · ไฟล์นี้สรุปตัวเลขที่อยู่ในไฟล์เหล่านั้น · พรอมต์อยู่ใน [`PROMPTS.md`](../../PROMPTS.md) หัวข้อ "ระยะ D"

| ขั้น | ไฟล์ | สรุป |
|---|---|---|
| D1 | [`test/CHARTERS.md`](../../test/CHARTERS.md) · [`test/EXPLORATION.md`](../../test/EXPLORATION.md) | Charter 5 ใบ (CH-01 … CH-05) · สำรวจด้วย `playwright-cli` · ตารางสรุปปัญหา 21 ข้อ · เสนอ Test Case ใหม่ TC-EXP-1 … TC-EXP-12 (12 ข้อ) |
| D2 | [`test/TEST-PLAN.md`](../../test/TEST-PLAN.md) | 78 Test Case · ครบ Test Case ขั้นต่ำของไฟล์โจทย์ 20 ข้อ · ตาราง Traceability ของ FR และ BR · Exit Criteria E1–E8 เป็นตัวเลข |
| D3 | [`test/PLAN-REVIEW.md`](../../test/PLAN-REVIEW.md) · [`agent-team/d3-review/`](../../agent-team/d3-review/) | Codex CLI บัญชี `cyolo1` ตรวจไขว้ (ผู้เขียนคือ Claude Code) · ไม่พบข้อรุนแรงสูง · F-1 กลาง · F-2 ต่ำ มีผลการพิจารณาทั้ง 2 ข้อ |
| D4 | [`test/TEST-REPORT.md`](../../test/TEST-REPORT.md) · [`test/e2e/`](../../test/e2e/) · [`test/evidence/d4/`](../../test/evidence/d4/) | 4 รอบ · รอบ 1 ผ่าน 76 ไม่ผ่าน 2 · รอบ 2–4 ผ่าน 78/78 · GIF 78 ไฟล์ (10 fps · กว้าง 960 px · ≤ 3 MB · ≤ 20 วินาที) |
| D5 | [`test/BUG-HUNT.md`](../../test/BUG-HUNT.md) · [`test/evidence/bughunt/run.log`](../../test/evidence/bughunt/run.log) | `BUG_MODE=1` จับได้ 3 จาก 3: R1 เส้น `wbc` = 3 (TC-R1-3) · R4 เส้น T = 40 (TC-R4-5) · G6 เพดาน 200 (TC-G6-1) |

## ข้อที่ไม่ผ่านและการแก้ (จาก `TEST-REPORT.md`)

| รอบ | เรื่อง | สาเหตุ | แก้ |
|---|---|---|---|
| 1 | TC-TEL-1 · TC-G6-4 (`telemetry-pending` นับรายการด่วนด้วย) | เว็บผิด | `getTelemetry()` ใน `web/lib/dispatcher.ts` → รอบ 2 ผ่านครบ |
| ก่อนรอบ 3 | 4 จุดจากผลสำรวจ D1: C5-F4 · C5-F3 · C3-F7 · C5-F5 | เว็บผิด | upstream เทียม · `data-upstream` ที่อยู่เดียว · `report-date` โหลดทันที · backoff การส่งซ้ำ 2 และ 4 วินาที |
| ก่อนรอบ 4 | กดส่งซ้ำได้หลายชุด · ข้อความผิดพลาดดิบ | เว็บผิด · ข้อเสนอแนะ UX | ตัวกันกดซ้ำใน `SubmitForm.tsx` · `friendlyError()` |

ไม่มีข้อที่จัดเป็นแผนผิดหรือสคริปต์ผิดในทุกรอบ
