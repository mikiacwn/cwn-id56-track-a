# TEST.md · B12 รวมระบบและทดสอบ (hw-56a-3725t0)

## คำสั่งที่รันและผลจริง
| คำสั่ง | ผล |
|---|---|
| `cd web && npm install` | ผ่าน (esbuild postinstall ถูกบล็อกโดย allowScripts แต่ vitest ใช้งานได้) |
| `npx tsc --noEmit` | ผ่าน ไม่มี error |
| `npx vitest run` | ผ่าน 2 ไฟล์ 85 เทส (rules 62 · dispatcher 23) · `BUG_MODE=1` ก็ผ่าน 85/85 |
| `DATABASE_URL=... npm run build` | ผ่าน (Next 14.2.15) 14 เส้นทาง + middleware |
| `python3 -m py_compile` ทุก `*.py` ใต้ `ai/` และ `mock-ai/` | ผ่าน · `bash -n ai/serve/*.sh` ผ่าน |
| `docker compose up -d --build` (docker ใช้ได้ในเครื่องนี้) | ขึ้นครบ 5 service · `/api/health` ตอบ 200 `{"status":"ok"}` |

## Smoke test บน docker compose (โหมดจำลอง)
- login staff1 → ส่ง 5 ไฟล์ผ่าน `/api/submit` → ได้ 201 · ผลสุดท้าย: `r12_w1_p1`=OK seq1 · `r11_w3_p1`=ALERT · `r3_w0_p0_x`=ALERT · `fail2_*`=OK (attempts 3) · `poison_*`=ERROR (attempts 3) · upstream สลับ 8101/8201
- ไฟล์ที่ไม่ใช่ JPG/PNG → 400 (G2) · `/api/test/reset` ไม่มี key → 403 · มี key → 200 · `/api/results` ไม่ login → 401
- reviewer1 ดึง CSV ได้หัว `date,unit,total,ok,warn,alert,invalid,error,ok_rate` · admin1 ดึง `/api/telemetry` ได้ · `localhost:8080` ผ่าน NGINX ได้ header `X-Request-Id` / `X-Upstream` และมี `logs/nginx_access.log`

## รายการที่แก้/เพิ่มเพื่อให้รวมกันได้ (ไม่แตะค่าใน `web/lib/rules.ts`)
- เพิ่ม `web/package.json` · `tsconfig.json` (target ES2020) · `next.config.mjs` · `vitest.config.ts` · `web/Dockerfile` · `.dockerignore`
- เพิ่ม `instrumentation.ts` (เริ่ม Dispatcher) · `middleware.ts` · `lib/session.ts` · `lib/report.ts` · `components/Shell.tsx`
- เพิ่มหน้า `/login` `/submit` `/report` `/telemetry` `/` และ API `login` `logout` `health` `results` `report` (+CSV) `telemetry` `test/reset` `test/dispatcher`
- เพิ่ม `mock-ai/` (server.py stdlib + Dockerfile) · `nginx/Dockerfile` · `.env.example` · `logs/`
- แก้ `nginx/nginx.conf` พอร์ต mock `8000` → `8101` / `8201` ให้ตรง docker-compose
- แก้ `docker-compose.yml`: ส่ง `AI_API_KEY` `AI_MODE` `STUDENT_TAG` `UPLOAD_DIR` ให้ web · mount schema.sql/seed.sql เข้า `db` · volume `uploads`

## สิ่งที่ยังไม่ได้ทดสอบ / ยังไม่มี

> รายการในหัวข้อนี้คือสถานะตอนจบบล็อก B12 (2026-12-18) · ส่วนที่ทดสอบแล้วภายหลังดู "บันทึกเพิ่ม 2026-12-21" ท้ายไฟล์

- ยังไม่ได้เขียน `ai/loadgen/failover.py` · `ai/eval/eval_hidden.py` · `dashboard/` (Live Training Dashboard) — ไม่อยู่ในไฟล์ที่ B11 ส่งมา และไม่ใช่เกณฑ์ของ B12
- NGINX โหมดจำลองยังไม่ตรวจ Bearer key (ไม่มี `api_key.map`) ทำให้ไม่ตอบ 401 ตามข้อ 5.2 · โหมด GPU (`nginx/gpu`) ตรวจได้
- ไม่ได้ทดสอบ UI ด้วยเบราว์เซอร์ (ปุ่ม override, `/submit` ฝั่ง client, หน้า `/report`) · ไม่ได้ทดสอบ G4 4:1, G6 429, Failover (หยุด mock-ai ตัวเดียว) และ ≥300 แถวบน `/results` ใน compose
- ไม่ได้ทดสอบ `BUG_MODE=1` บน compose · ฝั่ง GPU (`ai/serve`, `ai/train`) ตรวจแค่ py_compile เพราะไม่มี GPU/โมเดล
- `.env` ถูกสร้างจาก `.env.example` เพื่อรัน compose (ค่า dev ไม่มี secret จริง)

## บันทึกเพิ่ม 2026-12-19 (เตรียมวันเช่า · ตรวจย้อนหลัง)

- **แก้ความคลาดเคลื่อน:** `plan/REPORT.md` แถว B11 แสดง "ok ✅" แต่ไฟล์ที่ B11 ส่งมามีแค่ `ai/loadgen/loadgen.py` · `ai/eval/eval_hidden.py` · `ai/loadgen/failover.py` · `dashboard/` ยังไม่มี (ตามที่หัวข้อด้านบนบันทึกไว้) · ตอนนี้เขียนแล้วที่:
  - `ai/eval/eval_hidden.py` (ORDER จาก nonce · 4 พร้อมกัน · ผ่าน 127.0.0.1:8080 เท่านั้น · ไม่ส่งซ้ำ · preflight ก่อนส่งภาพลับ · `--dry-run`)
  - `ai/loadgen/failover.py` (N_f · kill -9 กลุ่ม 82xx ที่วินาที 30 · กติกา 3 ช่วง · `--self-test`)
  - `dashboard/` (พอร์ตจาก track B · `--demo` · `capture.py --once --no-upload`) · `dashboard/vast_backcheck.py`
  - `tools/` : `check_results.py` (K7–K11 ออฟไลน์ · `--self-test`) · `make_e2e.py` · `web_feeder.py` · `vast_json.py` · `fill_reports.py`
  - `ai/train/select_checkpoint.py` (ย้ายการเลือก conf_threshold จากช่วง train ไปช่วง eval) · `ai/serve/fake_predictor.py` (`HW_FAKE_MODEL=1` ใช้ซ้อมเท่านั้น)
- ซ้อมใน container Linux (`python:3.12-slim` + nginx) ด้วย `start_c1/2/3.sh` จริง · NGINX conf จริง · kill -9 จริง และกับ stack mock `hw56a` · คำสั่งวันเช่าอยู่ที่ `hw/RUNBOOK.md`
- ยังไม่ได้ทดสอบบน GPU จริง (HALF · util · เวลาเทรน) และ recorder.py ทั้งวงจร

## บันทึกเพิ่ม 2026-12-21 (สถานะล่าสุดของรายการ "ยังไม่ได้ทดสอบ" ด้านบน)

| รายการที่เคยเขียนว่ายังไม่ได้ทดสอบ | สถานะล่าสุด | หลักฐาน |
|---|---|---|
| UI ด้วยเบราว์เซอร์ (ปุ่ม override · `/submit` ฝั่ง client · หน้า `/report`) | ทดสอบแล้วในระยะ D ด้วย Playwright (chromium) 78 Test Case · รอบ 2–4 ผ่าน 78/78 | [`hw/test/TEST-REPORT.md`](../test/TEST-REPORT.md) (เช่น TC-G8-1…6 · TC-G11-1 · TC-RPT-1) |
| G4 4 : 1 · G6 429 · Failover (หยุด `mock-ai` ตัวเดียว) บน compose | ทดสอบแล้ว ผ่าน | `TEST-REPORT.md` ข้อ TC-G4-1…3 · TC-G6-1…4 · TC-FO-1 |
| `BUG_MODE=1` บน compose | ทดสอบแล้วในระยะ D5: 78 TC ผ่าน 69 ไม่ผ่าน 9 · จับได้ 3 จาก 3 บั๊ก (R1 · R4 · G6) | [`hw/test/BUG-HUNT.md`](../test/BUG-HUNT.md) |
| ≥ 300 แถวบน `/results` | ยังไม่มี Test Case เฉพาะ (TEST-PLAN ผูก FR-09 กับ TC-RES-1 · TC-G5-3 · TC-G12-1 · TC-G12-2 ซึ่งไม่ได้สร้าง 300 แถว) | `hw/test/TEST-PLAN.md` ตาราง Traceability |
| ฝั่ง GPU จริง (`ai/serve` · `ai/train`) | รันจริงวันเช่า 2026-12-20 | `hw/results/serving/SERVING.md` · `hw/results/deploy/E2E.md` · `hw/results/train/` |
| NGINX โหมดจำลองไม่ตรวจ Bearer key | ยังเป็นเช่นเดิม (`nginx/nginx.conf` ไม่มี `api_key.map`) · โหมด GPU ตรวจ | `hw/app/nginx/nginx.conf` · `hw/app/nginx/gpu/nginx.conf` |
