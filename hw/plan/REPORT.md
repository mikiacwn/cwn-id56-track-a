# REPORT · bloodcount

**run:** `bloodcount-20261218-140212` · `/workspace/.agent-team/bloodcount-20261218-140212` · โจทย์: สร้างระบบ BloodCount (โจทย์ 9 · แทร็ก A · ผู้สอบ 56 · ป้ายเครื่อง hw-56a-3725t0 · SEED 1201939752) ครบทั้งเว็บ Next.js + PostgreSQL Outbox + Dispatcher + โหมดจำลอง (NGINX least_conn :8080 → mock-ai-0/mock-ai-1) ที่พอร์ต 3430 ตาม /workspace/hw56a/docs/DESIGN.md และชุด AI: เทรน YOLO11s นับ RBC/WBC/Platelets, GPU Serving FastAPI Micro-batching (GPU0 8101-8104 · GPU1 8201-8204) + NGINX c1/c2/c3, สคริปต์วัดชุดลับ/Loadgen/Failover และ Live Training Dashboard

## ตารางบล็อก (แผน vs จริง)

| บล็อก | สกิล | บัญชีแผน | บัญชีจริง | นาทีแผน | นาทีจริง | tokens (ไม่รวม cache read) | ครั้ง | สถานะ | ไฟล์ผล |
|---|---|---|---|---|---|---|---|---|---|
| **B01** | ⚙️ cyolo | cyolo1(ทำ) | cyolo1(ทำ) | 7.50 | 0.77 | 14,840 | 1 | ok | ✅ docker-compose.yml |
| B02 | 🖼️ image | cyolo1(ทำ) | cyolo1(ทำ), yolo1(ทำ) | 7.50 | 0.50 | 35,418 | 2 | ok | ✅ web/public/logo.png |
| **B03** | 🧠 yolo | yolo1(ทำ) | yolo1(ทำ) | 12.50 | 0.48 | 28,667 | 1 | ok | ✅ web/db/schema.sql |
| B04 | 🔍 review | yolo1(ทำ), cyolo1(ตรวจ) | yolo1(ทำ), cyolo1(ตรวจ) | 18.12 | 1.92 | 412,935 | 9 | ok | ✅ web/lib/rules.ts |
| B05 | ⚙️ cyolo | cyolo1(ทำ) | cyolo1(ทำ) | 7.50 | 0.58 | 20,961 | 1 | ok | ✅ nginx/nginx.conf |
| B06 | 🔍 review | yolo1(ทำ), cyolo1(ตรวจ) | yolo1(ทำ), cyolo1(ตรวจ) | 36.25 | 5.62 | 143,380 | 2 | ok | ✅ web/lib/dispatcher.ts |
| **B07** | 🧠 yolo | yolo1(ทำ) | yolo1(ทำ) | 25.00 | 3.20 | 88,015 | 1 | ok | ✅ web/app/api/submit/route.ts |
| **B08** | 🧠 yolo | yolo1(ทำ) | yolo1(ทำ) | 25.00 | 5.02 | 118,677 | 1 | ok | ✅ web/app/results/page.tsx |
| B09 | 🧠 yolo | yolo1(ทำ) | yolo1(ทำ) | 12.50 | 1.97 | 74,152 | 1 | ok | ✅ ai/train/train.py |
| B10 | 🧠 yolo | yolo1(ทำ) | yolo1(ทำ) | 12.50 | 2.15 | 56,145 | 1 | ok | ✅ ai/serve/server.py |
| B11 | 🧠 yolo | yolo1(ทำ) | yolo1(ทำ) | 12.50 | 2.63 | 87,892 | 1 | ok | ✅ ai/loadgen/loadgen.py |
| **B12** | 🧠 yolo | yolo1(ทำ) | yolo1(ทำ) | 12.50 | 3.27 | 96,080 | 1 | ok | ✅ TEST.md |

> **บันทึกเพิ่ม 2026-12-19:** แถว B11 ด้านบนแสดง "ok ✅" ตามผลที่ทีม agent รายงาน แต่ตรวจย้อนหลังพบว่า B11 ส่งมาเฉพาะ `ai/loadgen/loadgen.py` · ยังขาด `ai/eval/eval_hidden.py` · `ai/loadgen/failover.py` และ `app/dashboard/` (Live Training Dashboard) · ทั้ง 3 ส่วนเขียนเพิ่มนอกทีม agent เมื่อ 2026-12-19 (ระหว่างเตรียมวันเช่า) ดูรายละเอียดที่ `app/TEST.md` หัวข้อ "บันทึกเพิ่ม 2026-12-19" · ตัวเลขเวลาและ tokens ในตารางนี้ไม่รวมงานส่วนนี้

- tokens รวมของบล็อก **1,177,162** = ผลรวมจาก ledger ของ run (22 การเรียก) **1,177,162** ✅ ตรงกัน
- การเรียกที่ไม่ใช่บล็อก (ตรวจความพร้อม ฯลฯ): 0 ครั้ง · 0 tokens (ไม่นับในตาราง)
- เวลารวม: แผน 88.1 นาที · จริง 135.2 นาที
- บล็อกเสร็จ 12/12

## ภาพ

![Gantt จริง](gantt-actual.png)

![แผน vs จริง](compare.png)

## ความต่างระหว่างแผนกับของจริง

- B02: แผน cyolo1(ทำ) → จริง cyolo1(ทำ), yolo1(ทำ)
- (export ส่งเป็นฝั่ง yolo/cyolo ไม่ผูกบัญชี เพื่อให้ failover ของ agent-team ทำงาน → agent-team เลือกบัญชีในฝั่งเองตามโหลด/โควตา ดู references/run.md)

## ตัวปรับเวลา k (calib.json)

`/workspace/plans/calib.json`: {"cyolo": 0.09, "image": 0.0667, "yolo": 0.1664, "review": 0.1385}

k = นาทีจริง ÷ นาทีแผน (ก่อนคูณ k) แยกตามสกิล · `plan` ครั้งถัดไปคูณเวลาแต่ละบล็อกด้วย k ของสกิลนั้น

## บล็อกที่คลาดจากแผนมากที่สุด: **B04 · กติกาสถานะ (`rules.ts`)**

| | แผน | จริง |
|---|---|---|
| รอบ `review` | 1 รอบ (ทำ → ตรวจ → ผ่าน) | 3 รอบใน 2 ครั้งที่รัน (ไม่ผ่าน 2 รอบ แล้วรันใหม่ผ่านรอบแรก) |
| การเรียกโมเดล | 2 | 9 |
| tokens | ไม่เกิน 1.5M (บล็อกขนาด M) | 412,935 = **35%** ของ tokens ทั้ง run ทั้งที่เป็น 1 ใน 12 บล็อก |
| ผลต่อบล็อกอื่น | — | B06 · B07 · B08 · B12 ถูกบล็อกจน B04 ผ่าน |

**สาเหตุ:** เกณฑ์ `done` ที่เขียนใน `blocks.json` ผิดเอง: ให้นับความยาวเหตุผลของ G8 "แบบ grapheme" แต่โจทย์ (HOMEWORK-README กติกากลาง และ TC-G8-2) กำหนดให้นับเป็น Unicode code point · ผู้ทำ (Claude) เขียนตามโจทย์และให้เหตุผลชัด (`ภาพไม่ชัดๆ` = 10 code points แต่ 8 graphemes) ส่วนผู้ตรวจ (Codex) ยึดเกณฑ์ใน `done` จึงไม่อนุมัติครบ `max_rounds=2` · แก้เกณฑ์ใน `blocks.json` เป็น code point แล้ว `run --resume` → ผ่านรอบแรก · Codex ฝั่งผู้ตรวจอ่านไฟล์มาก (117k–280k input tokens ต่อรอบ) จึงกิน tokens สูง

**บทเรียน:** เกณฑ์ `done` ของบล็อก `review` ต้องคัดลอกจากโจทย์ตรงตัว เพราะผู้ตรวจยึดเกณฑ์นี้มากกว่าเอกสารอ้างอิง

## เหตุการณ์อื่นที่ทำให้ของจริงต่างจากแผน

1. **B02 โลโก้ (`image`):** บัญชี `cyolo1` เป็น ChatGPT แบบ free ไม่มีเครื่องมือ `image_gen` → `bad_output` ครั้งแรก · ตอน resume เปลี่ยนเป็นงาน `task` ของ `yolo1` ให้เขียน `web/public/make_logo.py` (Python มาตรฐาน zlib + struct) วาด PNG 512×512 · กราฟที่ใช้ resume อยู่ที่ `graph.fixed.json` · สกิลในแผนยังเป็น `image`
2. **ดิสก์ของ Docker เต็มเวลา 14:08:** ดิสก์จำลองของ Docker Desktop (59 GB) เต็มจาก image/volume ของโปรเจกต์อื่น → `team.py` เขียน `state.json` ไม่ได้และหยุดค้าง ~1 ชม. 50 นาที · ขยายดิสก์เป็น 504 GB แล้ว `run --resume` · เวลาจริงรวม 135.2 นาที จึงรวมช่วงค้างนี้ด้วย ถ้าไม่นับ ทีมใช้ราว 25 นาที
3. **ทุกบล็อกเร็วกว่าแผนมาก (k = 0.07–0.17):** ค่าความเร็วตั้งต้นของ KC-QUEST (yolo 7.2 · cyolo 4.8 M tokens/ชม.) ระวังเกินไป และ tokens จริงต่อบล็อก (15k–120k) น้อยกว่าขนาด S/M/L ที่สมมติ (0.6/1.5/3M) มาก · `calib.json` บันทึก k ใหม่ไว้แล้ว แผนของแทร็ก B จะใช้ค่านี้
