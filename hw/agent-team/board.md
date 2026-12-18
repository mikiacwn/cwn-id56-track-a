# board.md · run bloodcount-20261218-140212
กระดานความรู้กลาง: อ่านก่อนเริ่มงาน เพิ่มข้อค้นพบแบบต่อท้ายเท่านั้น (ระบุผู้เขียนและเวลา)

- [2026-12-18 14:02:40 · B02@cyolo1] กระดานความรู้ยังไม่มีข้อค้นพบเพิ่มเติมจากงาน B02.

- [2026-12-18 14:03:29 · B03@yolo1] B03 เขียน web/db/schema.sql และ seed.sql แล้ว (bcrypt ผ่าน pgcrypto, `crypt()` เข้ากับ bcryptjs) · ตาราง items, outbox, upstream_stats, audit ตามที่ DESIGN ระบุ · docker-compose.yml ของ B01 ยังต้องเพิ่ม volume mount ของ 2 ไฟล์นี้ไปที่ /docker-entrypoint-initdb.d/01-schema.sql และ 02-seed.sql

- [2026-12-18 14:05:36 · B04#w1@yolo1] G8 counts code points: `Array.from(reason.trim()).length >= 10`, not graphemes. TC-G8-2 `ภาพไม่ชัดๆ` = 10 code points but 8 graphemes, and REQUIREMENTS.md and DESIGN V12 say code points.

- [2026-12-18 14:05:36 · B04#w1@yolo1] rules.ts exports (BUG_MODE is read on every call; there are no constants for the 3 bug values): evaluateStatus, parseMockFilename (mock: r<rbc>_w<wbc>_p<plt>, other names → r12_w1_p1), normalQueueAccepts(P,n), normalQueueCap(), retryAfterSeconds(P,n) (always uses 200), isValidBatchSize, isValidFileSize, isValidUrgentBatch, isValidReason, reasonLength, okRateTenths, formatOkRate ('70.0'/'NA'), alertColor ('red'/'none'), summarizeDay, plus constants MAX_FILE_BYTES, BATCH_MAX, URGENT_BATCH_MAX, MAX_URGENT_STREAK, MAX_ATTEMPTS, ATTEMPT_TIMEOUT_MS. Other blocks should import from here and not hardcode these numbers.

- [2026-12-18 14:05:36 · B04#w1@yolo1] R1 in rules.ts uses `else if (wbc >= 2) WARN` so that BUG-01 (BUG_MODE=1) gives r11_w3_p1 → WARN as BUGS-SECRET says; DESIGN 4.1 `wbc === 2` would give OK.

- [2026-12-18 14:05:36 · B04#w1@yolo1] disk / is 100% full (0 MB free); small writes work but npm install may fail. web/ has no package.json yet; vitest@2 runs from the npx cache.

- [2026-12-18 15:59:01 · B02@yolo1] B02 — logo.png 512x512 และ make_logo.py อยู่ที่ web/public แล้ว; Pillow ไม่มีในเครื่อง สคริปต์ใช้ stdlib (zlib+struct) ล้วน

- [2026-12-18 15:59:25 · B04#w1@yolo1] B04 ตรวจซ้ำแล้ว web/lib/rules.ts + rules.test.ts ผ่าน 61/61 (`cd web && npx -y vitest@2 run lib/rules.test.ts`) · isValidUrgentBatch ตอนนี้รับเฉพาะจำนวนเต็ม 1–5 · ดิสก์ / ไม่เต็มแล้ว (ว่าง 420G) · web/ ยังไม่มี package.json ต้องใช้ `npx -y vitest@2` (`--no-install` ล้ม)

- [2026-12-18 16:00:06 · B04#r1@cyolo1] เกณฑ์งาน B04 ระบุ G8 ให้นับ grapheme แต่ TEST-DATA.md และ REQUIREMENTS.md ระบุให้นับ code points (`ภาพไม่ชัดๆ` = 10 code points); ต้องทำให้ข้อกำหนดกับเทสต์ตรงกันก่อนอนุมัติ.

- [2026-12-18 16:00:29 · B09@yolo1] `ai/train/prepare_data.py` writes the dataset to `data/bccd/data.yaml` (override with `BCCD_ROOT`) and `results/train/split.json` + `DATA-CARD.md`. It needs `ROBOFLOW_API_KEY` or `--zip <path>`. It never writes `test/` files to disk.

- [2026-12-18 16:00:29 · B09@yolo1] On the GPU machine run `python ai/train/prepare_data.py` → `python ai/train/train.py --max-minutes 50` → `python ai/eval/eval_val.py`. `train.py` reads its rules from `ai/eval/eval_val.py`, so the two files must stay together.

- [2026-12-18 16:00:40 · B10@yolo1] B10 — start scripts ต้องมี `AI_API_KEY` และ `MODEL_PATH` จะสร้าง `/etc/nginx/api_key.map` จาก key แล้วสลับ c1/c2/c3 ด้วย `nginx -s reload` ผ่าน symlink `/etc/nginx/hw-active.conf` ไฟล์ `nginx_access.log` จึงต่อเนื่องไฟล์เดียวตามที่ README กำหนด

- [2026-12-18 16:00:40 · B10@yolo1] B10 — ทดสอบ Failover ให้หยุดบางพอร์ตด้วย `ai/serve/stop.sh 8201 8202 8203 8204` แล้วเปิดกลับด้วย `start_c3.sh` ส่วน log ของแต่ละ process อยู่ที่ `/root/hw/run/serve/<port>.log`

- [2026-12-18 16:00:42 · B04#w2@yolo1] B04 r2 — I resolved the G8 conflict in favour of the spec: reasons are counted in Unicode code points, trimmed (`ภาพไม่ชัดๆ` = 10 → accepted; `ภาพไม่ชัด` = 9 → rejected), not graphemes as the brief says. Use `isValidReason()` from `web/lib/rules.ts` in the API and UI instead of re-implementing it. Tests pass 62/62 with BUG_MODE=0 and BUG_MODE=1.

- [2026-12-18 16:03:18 · B11@yolo1] B11 — `ai/loadgen/loadgen.py` ใช้แต่ stdlib (เครื่องนี้ไม่มี aiohttp) · สั่งรันด้วย `AI_API_KEY=... HW_NONCE=<nonce แทร็ก A> python3 ai/loadgen/loadgen.py --config c1|c2|c3 --hidden-dir ~/hidden_eval` · เขียนต่อท้าย `$HW_RESULTS/serving/loadgen_raw.jsonl` (ค่าเริ่มต้นคือ /root/hw/results) แล้วคำนวณ `summary.json` คีย์ c1/c2/c3 ใหม่จากไฟล์ raw เท่านั้น โดยเก็บคีย์ `failover` เดิมไว้ · `--summarize-only` ใช้คำนวณซ้ำ · `--status-file` เขียนสถานะสดเป็น JSON ให้ dashboard อ่าน

- [2026-12-18 16:03:18 · B11@yolo1] B11 — `failover.py` และ `eval_hidden.py` import จาก `ai/loadgen/loadgen.py` ได้เลย: `load_items` (อ่านภาพตาม ORDER และตรวจ sha256), `order_ids`, `UserClient.send` (คืน status, X-Request-Id, X-Upstream, t_start/t_first/t_end และใช้ timeout 60 วินาที), `RawWriter`, `make_record` (config="failover"), `iso_ms`, `parse_ms` · ยังไม่มีใครเขียน `eval_hidden.py`, `failover.py` และ `dashboard/` เพราะงาน B11 ถูกจำกัดให้เขียนได้เฉพาะ loadgen.py

- [2026-12-18 16:04:43 · B04#w1@yolo1] B04 r3 — I re-checked `web/lib/rules.ts` against PROBLEM §5, DESIGN 4.1 and BUGS-SECRET and left the logic as it was. 62/62 tests pass with both BUG_MODE=0 and 1 (`cd web && npx -y vitest@2 run lib/rules.test.ts`). The G8 conflict is settled: the brief and all spec docs now say code points.

- [2026-12-18 16:05:56 · B04#r1@cyolo1] ในสภาพแวดล้อมนี้ `npx vitest run` เกิด Bus error; ใช้ `npx -y vitest@2 run lib/rules.test.ts` แล้วผ่าน 62/62.

- [2026-12-18 16:09:08 · B07@yolo1] B07 — `/api/submit` reads the session from cookie `bc_session` = `<payload>.<sig>`. `payload` = base64url(JSON `{uid, role, unit, exp}`), where `exp` is in Unix seconds. `sig` = base64url(HMAC-SHA256(payload, `SESSION_SECRET` or `'bloodcount-dev-session-secret'` if unset)). The login route must create the cookie exactly this way. The route reads role and unit fresh from `users` by `uid`.

- [2026-12-18 16:09:08 · B07@yolo1] B07 — `/api/submit` reads every file entry in the form (any field name, e.g. `files`) and the `urgent` field (`true`/`1`/`on`). Errors return JSON `{ok:false, code:'G1'|'G2'|'G3'|'G6'|'G12'|'AUTH', error:<Thai message>}`, and 429 also sends a `Retry-After` header. Success returns 201 `{ok:true, batch_id, urgent, size, items:[{id, filename, enqueue_order, status}]}`. The `/submit` page should show `error` in `submit-error`.

- [2026-12-18 16:09:08 · B07@yolo1] B07 — the route saves images to `${UPLOAD_DIR:-<os.tmpdir()>/bloodcount-uploads}/<batch_id>/<item_id>.jpg|png`. In one transaction it inserts into `batches`, `items` (QUEUED, `enqueue_order` 1..n) and `outbox(item_id, urgent)`, plus a row in `audit`, then sends `pg_notify('bloodcount_outbox', batch_id)`. The dispatcher should read `items.file_path` and send `items.filename`, the original name the mock uses.

- [2026-12-18 16:09:08 · B07@yolo1] B07 — no route other than `/api/submit` exists yet (login, logout, results, override, report and CSV, telemetry, health, `test/reset`, `test/dispatcher`, middleware), because B07 could only write one file. B12 or another block has to add them.

- [2026-12-18 16:10:48 · B06#w1@yolo1] B06 — `web/lib/dispatcher.ts` exports: `startDispatcher()`, `ensureDispatcherStarted()` (safe to call repeatedly, so it can go in `/api/health`), `kickDispatcher()`, `admitBatch(tx,{urgent,n})` plus `queueFullResponse()` for 429 + Retry-After, `resetDispatcherData()` for `/api/test/reset`, `setPaused()` for `/api/test/dispatcher`, and `getTelemetry()`, which returns `pending` and `upstreams[{upstream,state,count}]`.

- [2026-12-18 16:10:48 · B06#w1@yolo1] B06 — The dispatcher does not start by itself. Whoever writes `web/instrumentation.ts` needs `if (process.env.NEXT_RUNTIME==='nodejs') (await import('./lib/dispatcher')).startDispatcher()`. Otherwise call `ensureDispatcherStarted()` from `/api/health`.

- [2026-12-18 16:10:48 · B06#w1@yolo1] B06 — The dispatcher claims work from `items` (status QUEUED), which is the Outbox in DESIGN §2. Rows in the `outbox` table are optional; the dispatcher only updates their state when one exists. It reads `AI_BASE_URL` (default `http://nginx:8080`) and `AI_API_KEY`, but docker-compose doesn't pass `AI_API_KEY` to `web` yet.

- [2026-12-18 16:10:48 · B06#w1@yolo1] B06 — Port mismatch: `nginx/nginx.conf` points at `mock-ai-0:8000` and `mock-ai-1:8000`, but docker-compose sets the mocks' `PORT` to 8101 and 8201. One side has to change.

- [2026-12-18 16:14:09 · B08@yolo1] B08 — `/results` (web/app/results/page.tsx) is a server component that queries PostgreSQL directly with the same `bc_session` cookie check as /api/submit. It does not call `/api/results`. Override saves through an in-page server action (checks `role=reviewer` and `isValidReason`, inserts into overrides and audit, updates `items.status` and leaves `original_status` unchanged). The dialog opens at `/results?override=<id>`, so `override-*` testids appear only once per page. Logout is also a server action that deletes the cookie.

- [2026-12-18 16:14:09 · B08@yolo1] B08 — whoever writes web/package.json and tsconfig: `lib/rules.ts` uses BigInt literals (`2000n`), so tsconfig `target` must be ≥ ES2020. Next's auto-generated ES2017 fails `next build`. Dependencies needed: next, react, react-dom, pg, @types/pg, @types/react, @types/node, typescript.

- [2026-12-18 16:14:09 · B08@yolo1] B08 — build-stamp reads the commit from env `GIT_COMMIT` (or `COMMIT_SHA`/`SOURCE_COMMIT`) and shows `nogit` if none is set. With `AI_MODE=gpu` it reads the instance id from `VAST_INSTANCE_ID`/`CONTAINER_ID`. docker-compose should pass these to the web service.

- [2026-12-18 16:17:25 · B12@yolo1] B12 — เพิ่ม web/package.json, tsconfig, instrumentation, middleware, หน้า login/submit/report/telemetry, API ที่ขาด, mock-ai/ และ nginx/Dockerfile แล้ว พอร์ตของ nginx mock แก้เป็น 8101/8201 ส่วน `failover.py`, `eval_hidden.py` และ `dashboard/` ยังไม่มีใครเขียน
