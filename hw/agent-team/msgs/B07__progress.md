## 2026-12-18 B07@yolo1
- อ่าน DESIGN §6–7, REQUIREMENTS, schema.sql, rules.ts แล้ว · ยังไม่มี package.json/tsconfig/lib/db/lib/auth (B01 ยังไม่สร้าง)
- เขียนได้เฉพาะ web/app/api/submit/route.ts → ทำ route ให้ self-contained (pg Pool + ตรวจ cookie session HMAC เอง)
- typecheck ทำใน /tmp/b07-tsc (scratch นอก repo, ไม่ใช่ไฟล์ผล)
- เสร็จ: web/app/api/submit/route.ts · tsc --noEmit (strict, scratch tsconfig) ผ่าน · smoke test กับ postgres:16 + schema/seed จริง: 401/403 · G1 0/31 · G2 txt/5242881 · G3 6 → 400 ไม่บันทึก · 5242880/30/ด่วน 5 → 201 · G6 201→429 RA 60, 209→429 RA 120 · ด่วนตอนเต็ม → 201
- ยังไม่ทำ (ห้ามเขียนนอกไฟล์นี้): login/logout · results · override · report(+csv) · telemetry · health · test/reset · test/dispatcher · middleware
