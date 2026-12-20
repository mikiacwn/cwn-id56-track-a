# PLAN · bloodcount

**โจทย์:** สร้างระบบ BloodCount (โจทย์ 9 · แทร็ก A · ผู้สอบ 56 · ป้ายเครื่อง hw-56a-3725t0 · SEED 1201939752) ครบทั้งเว็บ Next.js + PostgreSQL Outbox + Dispatcher + โหมดจำลอง (NGINX least_conn :8080 → mock-ai-0/mock-ai-1) ที่พอร์ต 3430 ตาม /workspace/hw56a/docs/DESIGN.md และชุด AI: เทรน YOLO11s นับ RBC/WBC/Platelets, GPU Serving FastAPI Micro-batching (GPU0 8101-8104 · GPU1 8201-8204) + NGINX c1/c2/c3, สคริปต์วัดชุดลับ/Loadgen/Failover และ Live Training Dashboard

วางแผนเมื่อ 18/12/2026 14:00 · MAX_AGENTS 4 · บัญชี cyolo1, yolo1 · ตัวปรับเวลา k (ยังไม่มี calib.json → k=1)

> แผนนี้ยังไม่ได้รันจริง — KC-QUEST เลือกบัญชีจากโควตา แล้วจำลองเวลาตาม dependency

## 1) โควตาของแต่ละบัญชี

| บัญชี | แพลน | ใช้ไป 5 ชม. | ใช้ไปสัปดาห์ | headroom | รีเซ็ต/หมดอายุ (ชม.) | U | slot | ที่มา |
|---|---|---|---|---|---|---|---|---|
| cyolo1 | free | 97% | 0% | **3%** | 168.0 | 0.125 | 1 | สมมติ (--accounts) |
| yolo1 | default | 12% | 6% | **88%** | 133.0 | 0.153 | 3 | team.py quota |


## 2) DAG + สกิล + บัญชี

ภาพ DAG: `dagplan.py plan bloodcount-whatif` ไม่ได้สร้าง `dag.png` ของกรณีนี้ (ไม่มีบล็อกใดได้บัญชี) · โครงบล็อกและเส้น dependency เหมือนแผนปกติทุกเส้น ดูได้ที่ [`../dag.png`](../dag.png) โดยป้ายบัญชีในภาพนั้นเป็นของแผนปกติ ไม่ใช่ของ What-if

**สายวิกฤต:** B01 → B03 → B07 → B08 → B12 · ยาว 9.6M tok

## 3) ตารางแจกงาน (เหตุผล KC-QUEST ทุกบล็อก)

| บล็อก | สกิล | ชื่อ | ขนาด · c | รอ | rank | บัญชี (บทบาท) | เริ่ม–จบ (นาที) | เหตุผล KC-QUEST |
|---|---|---|---|---|---|---|---|---|
| **B01** | ⚙️ cyolo | โครงโปรเจกต์ Docker Compose, .env.example และ Next.js scaffold | S · 0.6 | – | 9.6 | ❌ | unassigned | ไม่มีบัญชีชุดไหนปิดบล็อกนี้ได้ (แบ่งให้เล็กลง / เพิ่มบัญชี / ลด n) |
| **B03** | 🧠 yolo | PostgreSQL schema, migration และ seed บัญชีทดสอบ | M · 1.5 | B01 | 9 | ❌ | blocked | รอบล็อกที่ไม่มีบัญชีรับ |
| B04 | 🔍 review | กติกา R1–R4 · G7–G10 · BUG_MODE และ unit test | M · 1.5 | B01 | 9 | ❌ | blocked | รอบล็อกที่ไม่มีบัญชีรับ |
| **B07** | 🧠 yolo | API routes ทั้งหมด (login · submit · results · override · report · telemetry · test API) | L · 3 | B03, B04 | 7.5 | ❌ | blocked | รอบล็อกที่ไม่มีบัญชีรับ |
| B02 | 🖼️ image | โลโก้ BloodCount (PNG) | S · 0.6 | – | 5.1 | ❌ | unassigned | ไม่มีบัญชีชุดไหนปิดบล็อกนี้ได้ (แบ่งให้เล็กลง / เพิ่มบัญชี / ลด n) |
| B05 | ⚙️ cyolo | mock-ai (FastAPI ตอบจากชื่อไฟล์) และ NGINX โหมดจำลอง | S · 0.6 | B01 | 5.1 | ❌ | blocked | รอบล็อกที่ไม่มีบัญชีรับ |
| B06 | 🔍 review | Outbox Dispatcher (G3 ชุดด่วน · G4 4:1 · G5 ลองซ้ำ 3 ครั้ง · G6 เพดาน 200) และ telemetry | L · 3 | B03, B04, B05 | 4.5 | ❌ | blocked | รอบล็อกที่ไม่มีบัญชีรับ |
| **B08** | 🧠 yolo | หน้าเว็บทุกหน้า พร้อม data-testid · data-* และ build-stamp | L · 3 | B02, B07 | 4.5 | ❌ | blocked | รอบล็อกที่ไม่มีบัญชีรับ |
| B09 | 🧠 yolo | เตรียมข้อมูล BCCD และสคริปต์เทรน YOLO11s (baseline จบ epoch 3) + วัด validation | M · 1.5 | B01 | 4.5 | ❌ | blocked | รอบล็อกที่ไม่มีบัญชีรับ |
| B10 | 🧠 yolo | GPU Serving: FastAPI micro-batching (8101–8104 · 8201–8204) + NGINX c1/c2/c3 + สคริปต์เปิดบริการ | M · 1.5 | B01 | 4.5 | ❌ | blocked | รอบล็อกที่ไม่มีบัญชีรับ |
| B11 | 🧠 yolo | สคริปต์วัดชุดลับ · Loadgen · Failover และ Live Training Dashboard | M · 1.5 | B09, B10 | 3 | ❌ | blocked | รอบล็อกที่ไม่มีบัญชีรับ |
| **B12** | 🧠 yolo | รวมระบบ ตรวจ build และ unit test ทั้งหมด เขียน TEST.md | M · 1.5 | B06, B08, B11 | 1.5 | ❌ | blocked | รอบล็อกที่ไม่มีบัญชีรับ |

## 4) Gantt แผน

![Gantt](gantt-plan.png)

## 5) รอบแจกงาน

| นาทีที่ | บล็อกที่เริ่ม |
|---|---|

## 6) สรุป

- บล็อก 12 · แจกได้ 0 · agent พร้อมกันสูงสุด 0/4
- เวลาประมาณ 0.0 นาที (แท่ง Gantt) · ไฟล์ผลของทีม: `/workspace/plans/bloodcount-whatif/app/`
- ⚠ บล็อกที่ไม่มีบัญชีรับ: B01, B02, B03, B04, B05, B06, B07, B08, B09, B10, B11, B12 → แบ่งให้เล็กลง / เพิ่มบัญชี / ลด n

ต่อไป: `dagplan.py export bloodcount-whatif` → `dagplan.py run bloodcount-whatif` → `dagplan.py report bloodcount-whatif`
