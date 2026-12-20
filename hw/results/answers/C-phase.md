# คำตอบของ AI · ระยะ C (วันเช่า 2026-12-20 · instance 66892951)

ผลของระยะ C คือไฟล์ใน [`results/deploy/`](../deploy/) · [`results/quality/`](../quality/) · [`results/serving/`](../serving/) และ GIF 3 ไฟล์ใน `evidence/gif/` · ตัวเลขด้านล่างคำนวณซ้ำจากไฟล์ดิบแล้ว · เวลาเป็น UTC

| ขั้น | ช่วง | ไฟล์ | สรุป |
|---|---|---|---|
| C1 | `serve` 05:05:13–05:06:13 | `deploy/E2E.md` · `gpu-e2e.gif` | เว็บโหมด GPU ส่ง 10 รายการแรกของ `ORDER` ผ่าน `/submit` ได้สถานะครบ 10/10 · `request_id` ทุกบรรทัดพบใน `nginx_access.log` |
| C2 | `eval` 05:02:28–05:05:11 | `quality/baseline_predictions.jsonl` · `quality/predictions.jsonl` · `quality/manifest.csv` | 36 บรรทัดต่อไฟล์ · error 0 · เรียงตาม `ORDER` · ตอบจากกลุ่ม GPU0 / GPU1 = 17 / 19 ทั้ง 2 ไฟล์ |
| C3 | `load` 05:06:39–05:44:47 | `serving/loadgen_raw.jsonl.gz` · `nginx_access.log.gz` · `nginx_error.log` · `nginx.conf` · `nginx_c1.conf` · `nginx_c2.conf` · `summary.json` · `gpu-load.gif` | ความจุ c1 / c2 / c3 = 32 / 64 / 256 |
| C4 | `failover` 05:44:49–05:49:17 | `serving/failover_timeline.json` · `gpu-failover.gif` | error 0 / 0 / 0 |
| C5 | — | `serving/SERVING.md` | สรุปและวิเคราะห์คอขวด |

## ตัวเลขที่คำนวณซ้ำจากไฟล์ดิบ

- ชุดวัดผลลับ (ไม่มีเฉลย): สถานะที่โมเดลที่เทรนตอบ `OK` 34 · `WARN` 2 · Baseline ตอบ `INVALID` 33 · `OK` 3 · ทั้ง 2 รอบใช้ conf_threshold 0.1 · imgsz 640
- ความจุ (SLO p95 ≤ 500 ms · error < 1% · หยุดเมื่อไม่ผ่าน 2 ขั้นติดกัน):

| แบบ | ความจุ | ขั้นสุดท้ายที่ผ่าน | 2 ขั้นที่ไม่ผ่าน | คำขอที่นับ · error |
|---|---|---|---|---|
| c1 | 32 | N=32 p95 406 ms | N=48 p95 609 · N=64 p95 860 | 37,374 · 0 |
| c2 | 64 | N=64 p95 385 ms | N=96 p95 532 · N=128 p95 669 | 95,354 · 0 |
| c3 | 256 | N=256 p95 383 ms (ผ่านครบ 12 ขั้น) | ไม่มี | 395,043 · 0 |

- throughput สูงสุดของ c3 = 915.3333 req/s ที่ N=128 · จาก N=128 ถึง 256 แบน (915.3 → 912.9 → 910.5)
- `loadgen_raw.jsonl` 666,595 บรรทัด (c1 43,554 · c2 111,047 · c3 460,091 · failover 51,903 · รวมช่วง warm-up) · `nginx_access.log` 675,111 บรรทัด (`POST /v1/count` 675,047 + `GET /health` 64) · `request_id` ของทุกบรรทัดใน loadgen พบใน access log
- สัดส่วนคำขอของ c3: GPU0 49.5% · GPU1 50.5%
- Failover: N_f = 128 (= ⌊256 × 0.5⌋) · t0 05:46:24.000 · หยุด 8201–8204 ที่ 05:46:54.488 (วินาที 30.488) · เปิดกลับ 05:47:55.141 · คำขอ/ error ช่วง [0, 30) 25,586 / 0 · [30, 40) 4,569 / 0 · [40, 90) 21,748 / 0
- `nginx_error.log` 344 บรรทัด: 12 บรรทัดที่ 05:06:45 (คำขอแรกของ c1) ที่เหลืออยู่ในช่วง Failover ตั้งแต่ 05:46:54

## สิ่งที่ AI บอกว่ายังไม่ดี

- c1 · c2 คอขวดที่ process เดียวฝั่ง CPU · GPU0 ใช้ 20–27% (`SERVING.md` ข้อ 4)
- ช่วง `load` ระหว่าง c1 GPU1 ไม่มีโมเดลโหลด (heartbeat 1 MiB) และคำขอแรกของ c1 ถูกลอง 7 upstream (`DELIVERY.md` ข้อ 5)
- ความจุ c3 = 256 เป็นค่าขั้นต่ำ เพราะผ่านถึงขั้นสูงสุดของวิธีวัด
