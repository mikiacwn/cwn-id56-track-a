# คำตอบของ AI · ระยะ B

ผลลัพธ์ของระยะ B คือแผนใน [`plan/`](../../plan/) · บันทึกทีมใน [`agent-team/`](../../agent-team/) · และโค้ดใน [`app/`](../../app/) · ไฟล์นี้สรุปสิ่งที่ AI ตัดสินใจและตัวเลขที่อยู่ในไฟล์เหล่านั้น · พรอมต์อยู่ใน [`PROMPTS.md`](../../PROMPTS.md) หัวข้อ "ระยะ B"

| ขั้น | ไฟล์ | สรุป |
|---|---|---|
| B1 | [`plan/blocks.json`](../../plan/blocks.json) | 12 บล็อก B01–B12 (S 3 · M 6 · L 3) · 4 สกิล: `yolo` 7 · `cyolo` 2 · `review` 2 (B04 · B06) · `image` 1 (B02) |
| B2 | [`plan/PLAN.md`](../../plan/PLAN.md) · [`plan/dag.png`](../../plan/dag.png) · [`plan/gantt-plan.png`](../../plan/gantt-plan.png) · [`plan/whatif/PLAN.md`](../../plan/whatif/PLAN.md) | สายวิกฤต B01 → B03 → B07 → B08 → B12 · เวลาประมาณ 88.1 นาที · agent พร้อมกันสูงสุด 4 · บล็อกเสี่ยงที่สุด B06 Outbox Dispatcher (เหตุผล 4 ข้อ) อันดับรอง B08 · What-if `cyolo1` เหลือ 3% → แจกได้ 0 จาก 12 บล็อก เพราะ B01 เป็นสกิล `cyolo` ที่ต้นทางของ DAG |
| B3 | [`plan/REPORT.md`](../../plan/REPORT.md) · [`plan/gantt-actual.png`](../../plan/gantt-actual.png) · [`agent-team/board.md`](../../agent-team/board.md) · [`state.json`](../../agent-team/state.json) · [`ledger.jsonl`](../../agent-team/ledger.jsonl) | run `bloodcount-20261218-140212` · เสร็จ 12/12 บล็อก · 22 การเรียก (`yolo1` Claude 14 · `cyolo1` Codex 8) · tokens รวมของบล็อก 1,177,162 ตรงกับผลรวมใน ledger · เวลาแผน 88.1 นาที · เวลานาฬิกาจริง 135.2 นาที |

## แผนเทียบของจริง (จาก `plan/REPORT.md`)

- บล็อกที่คลาดจากแผนมากที่สุดคือ **B04 กติกาสถานะ** ไม่ใช่ B06 ที่แผนคาดไว้: 9 การเรียก (แผน 2) · 412,935 tokens = 35% ของทั้ง run · ผู้ตรวจถูกเรียก 4 ครั้งใน 3 ครั้งที่รัน (ไม่อนุมัติ 3 · อนุมัติ 1 · ผู้ทำถูกเรียก 5 ครั้ง) · สาเหตุคือเกณฑ์ `done` ใน `blocks.json` เขียนให้นับความยาวเหตุผลของ G8 แบบ grapheme แต่โจทย์กำหนดเป็น code point
- B02 โลโก้: `cyolo1` (ChatGPT แบบ free) ไม่มีเครื่องมือสร้างภาพ จึงเปลี่ยนเป็นให้ `yolo1` เขียน `web/public/make_logo.py` วาด PNG 512×512 (กราฟที่ใช้ resume: `plan/graph.fixed.json`)
- ดิสก์ของ Docker เต็มทำให้ทีมค้าง ~1 ชม. 50 นาที · เวลา 135.2 นาทีรวมช่วงนี้ · ผลรวมเวลาทุกการเรียกใน ledger = 35.7 นาที
- ตัวปรับเวลา k ที่ได้: `cyolo` 0.09 · `image` 0.0667 · `yolo` 0.1664 · `review` 0.1385

## สิ่งที่พบภายหลัง

- B11 รายงาน ok แต่ส่งมาเฉพาะ `ai/loadgen/loadgen.py` · ขาด `ai/eval/eval_hidden.py` · `ai/loadgen/failover.py` · `app/dashboard/` จึงเขียนเพิ่มนอกทีม agent เมื่อ 2026-12-19 (บันทึกใน `plan/REPORT.md` และ `app/TEST.md`)
