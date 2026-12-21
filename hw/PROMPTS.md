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

### พรอมต์ที่ทีม agent ได้รับตอน resume (หลังแก้ `blocks.json` · B02 · B04)

พรอมต์ของแต่ละบล็อกที่ `agent-team` ส่งให้โมเดลอยู่ในไฟล์กราฟ ไม่ได้พิมพ์ในแชต: ก่อนแก้ [`plan/graph.json`](plan/graph.json) · ที่ใช้ตอน `run --resume` ครั้งสุดท้าย [`plan/graph.fixed.json`](plan/graph.fixed.json) (ต่างกัน 2 บล็อก · ตาม `agent-team/ledger.jsonl` มี resume 2 ครั้ง: 15:58 หลังเปลี่ยน B02 · 16:04 หลังแก้เกณฑ์ B04) · สถานะก่อน resume [`agent-team/state.before-resume.json`](agent-team/state.before-resume.json) · เหตุผลอยู่ใน [`plan/REPORT.md`](plan/REPORT.md)

- **B04** เกณฑ์เสร็จ (`criteria`) เดิม:

```text
ฟังก์ชัน G8 (เหตุผล ≥ 10 ตัวอักษร นับแบบ grapheme)
```

  แก้เป็น:

```text
ฟังก์ชัน G8 (เหตุผล ≥ 10 ตัวอักษร นับแบบ Unicode code point หลังตัดช่องว่างหัวท้าย ตาม HOMEWORK-README.md และ TC-G8-2)
```

- **B02** เปลี่ยนจาก `type: image` บัญชี `cyolo` เป็นงานเขียนโค้ดของบัญชี `yolo` · พรอมต์ใหม่มีบรรทัด:

```text
หมายเหตุ: รอบแรกบล็อกนี้ใช้ทักษะ image บนบัญชี Codex แต่บัญชีนั้นไม่มีเครื่องมือสร้างภาพ จึงเปลี่ยนมาวาดด้วยโค้ดแทน
```

  (พรอมต์เต็มของ B02 และ B04 ดูที่ช่อง `prompt` ใน `plan/graph.fixed.json`)

ใน repository ไม่มีบันทึกข้อความในแชตที่สั่ง resume แยกจาก 2 พรอมต์ด้านบน จึงไม่ได้เขียนขึ้นใหม่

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

### พรอมต์ที่ผู้ตรวจ D3 ได้รับ (Codex CLI · บัญชี `cyolo1`)

คัดตรงตัวจากช่อง `prompt` ของ node `D3` ใน [`agent-team/d3-review/graph.json`](agent-team/d3-review/graph.json) (run `hw56a-d3-review` · การเรียกบันทึกใน [`agent-team/d3-review/ledger.jsonl`](agent-team/d3-review/ledger.jsonl)) · `PROBLEM.md` และ `HOMEWORK-README.md` ในพรอมต์คือสำเนาของไฟล์โจทย์ 9 และ README กลางที่วางไว้ใน workspace ของทีม

```text
คุณคือผู้ตรวจไขว้ (cross-review) Test Plan ของระบบ BloodCount (โจทย์ 9 · แทร็ก A · ผู้สอบ 56) ซึ่งเขียนโดย Claude (คนละค่ายกับคุณ)
อ่าน:
- /workspace/hw56a/test/TEST-PLAN.md (ไฟล์ที่ต้องตรวจ)
- /workspace/hw56a/docs/PROBLEM.md (โจทย์ โดยเฉพาะหัวข้อ 4 · 5 · 9)
- /workspace/hw56a/docs/HOMEWORK-README.md หัวข้อ "กติกากลาง" · "ระยะ D" · "ข้อกำหนดของเว็บเพื่อการตรวจ" · เกณฑ์ D2
- /workspace/hw56a/docs/REQUIREMENTS.md (รหัส FR/BR)
ห้ามเปิด /workspace/hw56a/docs/BUGS-SECRET.md
ตรวจ: (1) มี Test Case ขั้นต่ำของโจทย์หัวข้อ 9 ครบทุกรหัส และผลที่คาดตรงตารางค่าขอบ (2) ทุก FR และ BR มี TC (3) ผลที่คาดของ TC ทุกข้อตรงกับโจทย์และ README (ค่าขอบ · การปัด · หน่วยนับ · สิทธิ์) (4) Exit Criteria เป็นตัวเลข (5) ช่องโหว่ที่ควรมี TC เพิ่ม
เขียนผลเป็นไฟล์ /workspace/hw56a/test/PLAN-REVIEW.md ภาษาไทย มีหัวข้อ: ผู้ตรวจ (บัญชีและ CLI ของคุณ) · สรุป · ตารางข้อค้นพบ (รหัส F-1, F-2, … · ความรุนแรง สูง/กลาง/ต่ำ · ตำแหน่งใน TEST-PLAN (รหัส TC หรือหัวข้อ) · ปัญหา · หลักฐานจากโจทย์/README (บรรทัด/หัวข้อ) · ข้อเสนอแก้) · ถ้าไม่พบข้อรุนแรงสูงให้เขียนว่าไม่พบพร้อมเหตุผล
ความรุนแรงสูง = ผลที่คาดผิดจากโจทย์ ขาด TC ขั้นต่ำ หรือ FR/BR ไม่มี TC · ห้ามแก้ TEST-PLAN.md เอง เขียนเฉพาะ PLAN-REVIEW.md
เมื่อเสร็จ ตอบสั้น ๆ: จำนวนข้อค้นพบแยกตามความรุนแรง
```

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

## ระยะ M · C · E · วันเช่า GPU (M1–M4 · C1–C5 · E1–E3)

- **วันที่:** 2026-12-20 (instance `66892951` · heartbeat 04:49:31–05:50:55 UTC) · **เครื่องมือ:** Claude Code เป็น agent ที่ทำตาม brief (Claude Opus 5.5 ตามบรรทัด Co-Authored-By ของ commit `6e8bc64` · `5c87ce8` · ส่วนปิดงานค่าเช่า commit `3d3691f` เป็น Claude Fable 5.2)
- **วิธีสั่งงาน:** วันเช่าไม่ได้สั่งทีละขั้นด้วยพรอมต์ในแชต · brief ที่ agent ทำตามคือ [`RUNBOOK.md`](RUNBOOK.md) ซึ่งเขียนและซ้อมไว้ตั้งแต่ 2026-12-19 (พรอมต์ของหัวข้อ "เตรียมวันเช่า" ด้านบน) · "พรอมต์" ของแต่ละขั้นจึงเป็นคำสั่งในหัวข้อของ RUNBOOK ตามตารางนี้ (คัดลอกคำสั่งหลักมาตรงตัว · ค่าใน `<...>` แทนด้วยค่าจริงตอนรัน · key และ token พิมพ์ใน shell เท่านั้น ไม่อยู่ในไฟล์ใด)
- สิ่งที่ทำต่างจาก brief ในวันจริง บันทึกไว้ที่ RUNBOOK หัวข้อ "สิ่งที่ต่างจากแผนในวันจริง" (10 เรื่อง)

| ขั้น | ช่วง | หัวข้อของ RUNBOOK | คำสั่งหลักที่ใช้ (ตรงตัวจาก RUNBOOK) | คำตอบ/ผล |
|---|---|---|---|---|
| (ก่อน M1) | `setup` | 1.1–1.3 | `nohup python3 ~/recorder.py --nonce "$HW_NONCE" --examinee 56a --instance-id <id> --repo ~/evidence --watch ~/hw/results --phase-file ~/hw/PHASE > ~/recorder.log 2>&1 &` | branch `evidence-live` |
| M1 | `setup` | 1.4 | `python3 ai/train/prepare_data.py` | [`results/answers/M-phase.md`](results/answers/M-phase.md) |
| M2 | `train` | 2.1–2.3 | `echo train > ~/hw/PHASE` · `source ~/hw.env && python3 ai/train/train.py 2>&1 \| tee ~/train.log` · `[เรา]` `python3 hw/app/dashboard/capture.py --ssh root@$RHOST --ssh-port $RPORT` | เดียวกัน |
| M3 | `eval` | 3 | `echo eval > ~/hw/PHASE` · `python3 ai/train/select_checkpoint.py` · `python3 ai/eval/eval_val.py --models baseline` · `python3 ai/eval/eval_val.py --models trained` | เดียวกัน |
| M4 | (หลังลบเครื่อง) | 9.2 | `python3 hw/app/tools/fill_reports.py compare` แล้วเขียนส่วนวิเคราะห์เอง | เดียวกัน |
| C2 | `eval` | 3 | `MODEL_PATH=$RESULTS_DIR/train/weights/baseline.pt start_c3.sh` · `python3 ai/eval/eval_hidden.py --model baseline` · `MODEL_PATH=$RESULTS_DIR/train/weights/best.pt start_c3.sh` · `python3 ai/eval/eval_hidden.py --model trained` · `python3 ai/eval/eval_hidden.py --check-only` | [`results/answers/C-phase.md`](results/answers/C-phase.md) |
| C1 | `serve` | 4 | `node scripts/gpu-scene.mjs --scene e2e --hidden-dir $T0KIT/hidden_eval --nonce $HW_NONCE --instance-id $INST` · `python3 hw/app/tools/make_e2e.py --hidden-dir $T0KIT/hidden_eval --instance-id $INST --access-log /tmp/nginx_access.log --out ~/hw56a_out/E2E.md` | เดียวกัน |
| C3 | `load` | 5 | `echo load > ~/hw/PHASE` · `start_c1.sh && python3 ai/loadgen/loadgen.py --config c1` · `start_c2.sh && python3 ai/loadgen/loadgen.py --config c2` · `start_c3.sh && python3 ai/loadgen/loadgen.py --config c3` · `[เรา]` `node scripts/gpu-scene.mjs --scene load --seconds 20 --instance-id $INST` | เดียวกัน |
| C4 | `failover` | 6 | `echo failover > ~/hw/PHASE` · `python3 ai/loadgen/failover.py --start-at <T0>` · `[เรา]` `node scripts/gpu-scene.mjs --scene failover --start-at <T0> --instance-id $INST` · `python3 tools/check_results.py --results $RESULTS_DIR --rejected-log /root/hw/logs/nginx_rejected.log` | เดียวกัน |
| C5 | (หลังลบเครื่อง) | 9.2 | `python3 hw/app/tools/fill_reports.py serving` แล้วเขียนส่วนวิเคราะห์เอง | เดียวกัน |
| E1 | `teardown` | 7–8 · 9.3–9.4 | `stop.sh` · `ffmpeg -framerate 1 -i frames/train_%04d.jpg -vf scale=1280:-2 -c:v libx264 -crf 28 -preset slow -pix_fmt yuv420p train.mp4` · `echo teardown > ~/hw/PHASE` · `python3 hw/app/dashboard/vast_backcheck.py --nonce $HW_NONCE --out ~/hw56a_out/vast_backcheck.mp4` · `python3 hw/app/tools/fill_reports.py cost --billing ~/hw56a_out/vast_billing.csv --instance-id $INST` | [`results/answers/E-phase.md`](results/answers/E-phase.md) |
| E2 | — | 9.1 | `python3 hw/app/tools/check_results.py --results hw/results` | เดียวกัน |
| E3 | — | 9.3 | `python3 hw/app/tools/fill_reports.py delivery` (เติมตัวเลขข้อ 3–4) ส่วนอื่นเขียนเอง | เดียวกัน |

คำสั่งที่ใช้แทนของใน RUNBOOK ในวันจริง: `vastai` CLI ไม่มีบนเครื่องเรา จึงเก็บ `vast_instance_*.json` · ลบเครื่อง · สร้าง `instances_empty.txt` ผ่าน REST API ของ Vast.ai · `make_e2e.py --scp` ใช้ไม่ได้ จึง `scp` `E2E.md` ขึ้นเครื่องเองระหว่างช่วง `serve` · `vast_backcheck.py` ใช้ `--find 66892951` (รายละเอียดทั้งหมดอยู่ในตารางท้าย RUNBOOK)
