# Design · BloodCount (โจทย์ 9 · แทร็ก A)

**ป้ายเครื่อง:** `hw-56a-3725t0` · **อ้างอิง:** [REQUIREMENTS.md](REQUIREMENTS.md) · [USER-STORIES.md](USER-STORIES.md)

ระบบมี 2 ฝั่งที่คุยกันด้วย HTTP โดยตรง ไม่มีโบรกเกอร์ข้อความ: **เครื่องเรา** (เว็บ Next.js + PostgreSQL + Dispatcher) และ **เครื่องที่เช่า 1 โหนด × 2 GPU** (NGINX + YOLO11s ที่เทรนเอง) · เครื่องที่เช่าเรียกกลับมาหาเครื่องเราไม่ได้ Dispatcher จึงเป็นฝ่ายเรียก NGINX เสมอ · กติกาสถานะคิดที่เว็บ ฝั่ง GPU ส่งกลับเฉพาะผลของโมเดล

## 1. Architecture (Mermaid 1/4)

```mermaid
flowchart LR
    subgraph LOCAL["เครื่องเรา · docker compose"]
        B["เบราว์เซอร์<br/>staff1 · staff2 · reviewer1 · admin1"]
        W["web · Next.js :3430<br/>หน้าจอ · ตรวจ G1–G3 G6 · rules.ts R1–R4 G7<br/>รายงาน · /telemetry"]
        DB[("db · PostgreSQL<br/>items = Outbox")]
        D["Dispatcher<br/>(worker ใน service web)<br/>G4 · G5"]
        NM["nginx (โหมดจำลอง) :8080<br/>least_conn + Failover"]
        M0["mock-ai-0 :8101"]
        M1["mock-ai-1 :8201"]
    end
    subgraph GPU["เครื่องที่เช่า Vast.ai · hw-56a-3725t0"]
        NG["NGINX :8080<br/>ตรวจ API key · least_conn<br/>X-Request-Id · X-Upstream"]
        subgraph G0["GPU 0 · CUDA_VISIBLE_DEVICES=0"]
            P0["FastAPI micro-batch<br/>127.0.0.1:8101–8104"]
        end
        subgraph G1["GPU 1 · CUDA_VISIBLE_DEVICES=1"]
            P1["FastAPI micro-batch<br/>127.0.0.1:8201–8204"]
        end
    end
    B -->|HTTP| W
    W <--> DB
    D <-->|"FOR UPDATE SKIP LOCKED"| DB
    D -->|"AI_MODE=mock · Bearer key"| NM
    NM --> M0
    NM --> M1
    D -->|"AI_MODE=gpu · AI_BASE_URL · Bearer key"| NG
    NG --> P0
    NG --> P1
```

| ส่วน | อยู่ที่ | หน้าที่ |
|---|---|---|
| `web` | เครื่องเรา `:3430` | หน้าจอทั้งหมด · ตรวจสิทธิ์และขนาดชุด · แปลงผลเป็นสถานะด้วย `lib/rules.ts` · รายงาน · `/telemetry` · API ทดสอบ |
| `db` | เครื่องเรา | บัญชี รายการ ผล ประวัติการแก้ผล และเป็น Outbox |
| Dispatcher | worker ใน process ของ `web` (เริ่มตอน server start) | หยิบรายการตาม G4 → ส่ง HTTP ไป NGINX → บันทึกผล · ลองซ้ำตาม G5 |
| `nginx` · `mock-ai-0` · `mock-ai-1` | เครื่องเรา (โหมดจำลอง) | config และรูปแบบล็อกเดียวกับโหมด GPU · mock ตอบจากชื่อไฟล์ |
| NGINX + upstream 8 process | เครื่องที่เช่า (โหมด GPU) | YOLO11s ที่เทรนเอง · 4 process ต่อ GPU · Micro-batching |

## 2. ER Diagram (Mermaid 2/4)

```mermaid
erDiagram
    users ||--o{ batches : "ส่ง"
    batches ||--|{ items : "มี"
    items ||--o{ overrides : "ถูกแก้"
    users ||--o{ overrides : "แก้"

    users {
        int id PK
        text username UK
        text password_hash
        text role "staff / reviewer / admin"
        text unit "U1 / U2 / null"
    }
    batches {
        uuid id PK
        int user_id FK
        text unit
        bool urgent
        int size
        timestamptz created_at
    }
    items {
        uuid id PK
        uuid batch_id FK
        text unit
        bool urgent
        int enqueue_order "ลำดับไฟล์ในชุด"
        text filename
        text file_path
        int size_bytes
        text status "QUEUED PROCESSING OK WARN ALERT INVALID ERROR"
        text original_status "สถานะจากโมเดลก่อนแก้"
        int rbc
        int wbc
        int plt
        jsonb raw "boxes conf_threshold imgsz"
        int attempts "0-3"
        int seq "data-seq"
        text upstream "X-Upstream"
        text request_id "X-Request-Id"
        text last_error
        timestamptz created_at
        timestamptz picked_at
        timestamptz finished_at
    }
    overrides {
        int id PK
        uuid item_id FK
        int reviewer_id FK
        text old_status
        text new_status
        text reason
        timestamptz created_at
    }
    dispatcher_state {
        int id PK "มีแถวเดียว id = 1"
        bool paused
        int consecutive_urgent
        int next_seq
    }
    upstream_stats {
        text upstream PK
        int response_count
        timestamptz last_response_at
        timestamptz last_ok_at
        timestamptz last_fail_at
    }
```

ดัชนี: `items(status, urgent, created_at, enqueue_order)` สำหรับการหยิบ · `items(unit, created_at)` สำหรับ `/results` และรายงาน

## 3. Sequence Diagram (Mermaid 3/4)

```mermaid
sequenceDiagram
    actor S as ผู้ส่งงาน (staff1)
    participant W as web + PostgreSQL
    participant D as Dispatcher
    participant N as NGINX :8080
    participant U as upstream (GPU 0 / GPU 1)
    S->>W: POST /api/submit (ไฟล์ 1–30 · urgent)
    W->>W: ตรวจสิทธิ์ G12 · G1 · G2 · G3
    W->>W: BEGIN · advisory lock · นับ P (G6)
    alt ผิด G1–G3
        W-->>S: 400 + ข้อความ (ไม่บันทึกรายการใด)
    else ชุดปกติและ P + n > 200
        W-->>S: 429 + Retry-After
    else ผ่าน
        W->>W: INSERT batches + items (QUEUED) · COMMIT
        W-->>S: 201 รับแล้ว
    end
    loop จนคิวว่าง
        D->>W: claim ตาม G4 (FOR UPDATE SKIP LOCKED) → PROCESSING · seq
        D->>N: POST /v1/count · Bearer key · X-Attempt
        N->>U: least_conn (ล้ม → proxy_next_upstream)
        U-->>N: 200 {raw, answer}
        N-->>D: + X-Request-Id · X-Upstream
        alt 200 และ JSON ถูก
            D->>W: evaluateStatus(rbc, wbc, plt) → status · original_status
        else ล้มเหลว และ attempts < 3
            D->>N: ส่งซ้ำ (attempts + 1)
        else ล้มเหลวครบ 3 ครั้ง
            D->>W: ERROR
        end
    end
    S->>W: GET /results
    W-->>S: result-row + data-status
```

## 4. State Diagram ของรายการ (Mermaid 4/4)

```mermaid
stateDiagram-v2
    state "สถานะใหม่ที่แก้แล้ว (original_status คงเดิม)" as OK_WARN_ALERT_INVALID
    [*] --> QUEUED: รับชุด (ผ่าน G1–G3 · G6)
    QUEUED --> PROCESSING: Dispatcher หยิบ (G4) · seq · attempts = 1
    PROCESSING --> PROCESSING: ล้มเหลว · attempts < 3 · ส่งซ้ำ (G5)
    PROCESSING --> ERROR: ล้มเหลวครบ 3 ครั้ง
    PROCESSING --> INVALID: R4 (T = 0 หรือ T > 40)
    PROCESSING --> ALERT: R1 wbc ≥ 3 · R3 rbc < 5
    PROCESSING --> WARN: R1 wbc = 2 · R2 plt ≥ 4 · R3 rbc 5–7
    PROCESSING --> OK: ไม่เข้ากติกาใด
    OK --> OK_WARN_ALERT_INVALID: ผู้ตรวจทานแก้ผล (G8)
    WARN --> OK_WARN_ALERT_INVALID: ผู้ตรวจทานแก้ผล (G8)
    ALERT --> OK_WARN_ALERT_INVALID: ผู้ตรวจทานแก้ผล (G8)
    INVALID --> OK_WARN_ALERT_INVALID: ผู้ตรวจทานแก้ผล (G8)
    ERROR --> [*]: ผู้ส่งงานส่งภาพใหม่เป็นรายการใหม่
```

การเลือกสถานะเมื่อเข้าหลายกติกา (G7): `INVALID` > `ALERT` > `WARN` > `OK`

### 4.1 ฟังก์ชันกติกา (`web/lib/rules.ts` · ใช้ทั้ง 2 โหมด)

```ts
export type Status = 'OK' | 'WARN' | 'ALERT' | 'INVALID';
export const STATUS_RANK: Record<Status, number> = { OK: 0, WARN: 1, ALERT: 2, INVALID: 3 };

export function evaluateStatus({ rbc, wbc, plt }: Counts): Status {
  // ตรวจก่อนว่า rbc · wbc · plt เป็นจำนวนเต็มไม่ติดลบ (assertCount)
  const T = rbc + wbc + plt;
  const hits: Status[] = ['OK'];
  if (T === 0 || T > totalMax()) hits.push('INVALID');     // R4 · totalMax() = 40
  if (wbc >= wbcAlertMin()) hits.push('ALERT');            // R1 · wbcAlertMin() = 3
  else if (wbc >= WBC_WARN) hits.push('WARN');             // WBC_WARN = 2 · เท่ากับ wbc === 2 เมื่อ BUG_MODE=0
  if (plt >= PLT_WARN_MIN) hits.push('WARN');              // R2 (อย่างน้อย WARN) · PLT_WARN_MIN = 4
  if (rbc < RBC_ALERT_BELOW) hits.push('ALERT');           // R3 · RBC_ALERT_BELOW = 5
  else if (rbc <= RBC_WARN_MAX) hits.push('WARN');         // RBC_WARN_MAX = 7
  return mostSevere(hits);                                 // G7 (เลือกจาก STATUS_RANK)
}
```

(ปรับ 2026-12-21 ให้ตรงกับโค้ดจริงใน `hw/app/web/lib/rules.ts`: แบบร่างระยะ A เขียนตัวเลขตรง ๆ และ `else if (wbc === 2)` · โค้ดจริงใช้ค่าคงที่ชื่อ `WBC_WARN` ฯลฯ ใช้ `else if (wbc >= WBC_WARN)` และอ่านเส้น R1 · R4 ผ่านฟังก์ชัน `wbcAlertMin()` · `totalMax()` ที่อ่าน `BUG_MODE` ทุกครั้งที่เรียก · ผลของทุกค่าเท่ากับแบบร่างเมื่อ `BUG_MODE=0` · เหตุผลของผู้ทำอยู่ใน `hw/agent-team/board.md` รายการ `B04#w1` เวลา 14:05:36)

ค่าตัวเลขเส้นทุกเส้น (และเพดาน G3 · G6) อยู่ในไฟล์นี้ไฟล์เดียว เพื่อให้ `BUG_MODE=1` เปลี่ยนได้ที่เดียว ([BUGS-SECRET.md](BUGS-SECRET.md))

## 5. API Contract · Dispatcher ↔ NGINX ↔ upstream

ใช้สัญญาเดียวกันทั้งโหมด GPU และโหมดจำลอง

### 5.1 Endpoints

| Method · Path | ผู้ตอบ | Auth | ใช้ทำอะไร |
|---|---|---|---|
| `GET /lb/health` | NGINX | ไม่ต้อง | NGINX พร้อม → `200 {"status":"ok"}` |
| `GET /health` | upstream (ผ่าน NGINX) | Bearer | process พร้อม · โหลดโมเดลแล้ว |
| `POST /v1/count` | NGINX → upstream (`least_conn`) | `Authorization: Bearer <AI_API_KEY>` | นับเซลล์ในภาพ 1 ภาพ |

### 5.2 Request · `POST /v1/count`

| ส่วน | ค่า |
|---|---|
| `Authorization` | `Bearer <AI_API_KEY>` · NGINX ตรวจด้วย `map $http_authorization` ไม่ตรง → `401` ไม่ส่งต่อ |
| `Content-Type` | `multipart/form-data` · field `file` = ไบต์ของภาพ JPG/PNG พร้อม `filename` เดิม (mock ใช้ชื่อไฟล์) |
| `X-Attempt` | `1` · `2` · `3` (ใช้ให้ mock ตอบ `fail2` ได้สม่ำเสมอแม้ NGINX สลับ container) |
| `X-Item-Id` | uuid ของรายการ (trace) |
| timeout | Dispatcher 60 วินาที · NGINX `proxy_connect_timeout 2s` · `proxy_read_timeout 60s` |

### 5.3 Response `200`

Header ที่ NGINX แนบเสมอ: `X-Request-Id` (`$request_id` 32 ตัวฐาน 16) · `X-Upstream` (`$upstream_addr` · หลายที่อยู่คั่นด้วยจุลภาคเมื่อ NGINX ลองซ้ำ)

```json
{
  "server": "gpu1-8203",
  "batch_size": 7,
  "queue_ms": 3.1,
  "model_ms": 21.4,
  "raw": {
    "boxes": [
      {"cls": "RBC", "conf": 0.9134, "xyxy": [12, 40, 118, 96]},
      {"cls": "WBC", "conf": 0.8820, "xyxy": [300, 210, 420, 330]},
      {"cls": "Platelets", "conf": 0.1840, "xyxy": [500, 60, 522, 81]}
    ],
    "conf_threshold": 0.25,
    "imgsz": 640
  },
  "answer": {"rbc": 1, "wbc": 1, "plt": 0}
}
```

- `raw.boxes` มี **ทุกกรอบที่ `conf` ≥ 0.10** · `conf` ทศนิยม 4 ตำแหน่ง · `xyxy` เป็นพิกเซลของภาพต้นฉบับ (640 × 480)
- `raw.conf_threshold` 1 ค่าที่เลือกจาก validation (0.10–0.90) ใช้ตลอดทั้ง Baseline และโมเดลที่เทรน · `raw.imgsz` เท่ากับตอนเทรน
- `answer` = จำนวนกรอบที่ `conf` ≥ `conf_threshold` แยกคลาส · map ชื่อคลาส `RBC` → `rbc` · `WBC` → `wbc` · `Platelets` → `plt` (ยึดชื่อคลาส ไม่ยึดเลขคลาส) · จำนวนเต็ม 0–999
- Dispatcher คำนวณ `answer` ซ้ำจาก `raw` ก่อนบันทึก ถ้าไม่ตรงถือเป็นคำตอบแปลงไม่ได้ (ล้มเหลว)
- Error: `400` ภาพอ่านไม่ได้ · `401` key ผิด · `413` ใหญ่เกิน · `500` inference ล้ม หรือ mock `poison` / `fail2` · `502` `504` upstream ล้มหรือ timeout

### 5.4 NGINX (`hw/app/nginx/gpu/nginx.conf` · แบบที่ 3)

```nginx
log_format hw '$request_id|$msec|$upstream_addr|$upstream_response_time|$request_time|$status|$request_method|$uri|hw-56a-3725t0';
access_log /root/hw/results/serving/nginx_access.log hw;   # โหมดจำลอง: mount ออกมาที่ hw/app/logs/nginx_access.log
error_log  /root/hw/results/serving/nginx_error.log warn;
client_max_body_size 32m;

map $http_authorization $auth_ok { default 0; include /etc/nginx/api_key.map; }   # ไฟล์ key ไม่ commit

upstream bloodcount {
    least_conn;
    server 127.0.0.1:8101 max_fails=1 fail_timeout=10s;
    server 127.0.0.1:8102 max_fails=1 fail_timeout=10s;
    server 127.0.0.1:8103 max_fails=1 fail_timeout=10s;
    server 127.0.0.1:8104 max_fails=1 fail_timeout=10s;
    server 127.0.0.1:8201 max_fails=1 fail_timeout=10s;
    server 127.0.0.1:8202 max_fails=1 fail_timeout=10s;
    server 127.0.0.1:8203 max_fails=1 fail_timeout=10s;
    server 127.0.0.1:8204 max_fails=1 fail_timeout=10s;
    keepalive 64;
}
server {
    listen 8080;
    location = /lb/health { return 200 '{"status":"ok"}'; }
    location / {
        if ($auth_ok = 0) { return 401; }
        proxy_pass http://bloodcount;
        proxy_next_upstream error timeout non_idempotent;
        proxy_connect_timeout 2s;
        proxy_read_timeout 60s;
        add_header X-Request-Id $request_id always;
        add_header X-Upstream   $upstream_addr always;
    }
}
```

| ไฟล์ | upstream | ใช้กับ |
|---|---|---|
| `nginx_c1.conf` | `127.0.0.1:8101` ตัวเดียว · process ตั้ง `MAX_BATCH=1` | แบบที่ 1 |
| `nginx_c2.conf` | `127.0.0.1:8101` ตัวเดียว · `MAX_BATCH=32` · รอ 5 ms | แบบที่ 2 |
| `nginx.conf` | 8 upstream ตามด้านบน · `least_conn` + Failover | แบบที่ 3 · ระบบจริง · Failover |

โหมดจำลองใช้ไฟล์โครงเดียวกัน (`hw/app/nginx/nginx.conf`) แต่ upstream เป็น `mock-ai-0:8101` และ `mock-ai-1:8201` (`max_fails=1 fail_timeout=5s` · แบบร่างระยะ A ตั้ง 10s ลดเป็น 5s ตอนแก้ C5-F5 ดู `hw/test/TEST-REPORT.md` · ไฟล์ของโหมด GPU ที่อยู่ใน `hw/app/nginx/gpu/` ยังเป็น 10s)

### 5.5 ฝั่ง GPU (upstream)

- FastAPI 1 process ต่อ 1 พอร์ต · GPU 0 รัน 4 process พอร์ต `8101`–`8104` ด้วย `CUDA_VISIBLE_DEVICES=0` · GPU 1 พอร์ต `8201`–`8204` ด้วย `CUDA_VISIBLE_DEVICES=1`
- Micro-batching: คิวภายใน process รวมคำขอได้สูงสุด `MAX_BATCH=32` หรือรอ 5 ms แล้วเรียก `model.predict(batch, imgsz, conf=0.10)` ครั้งเดียว
- ทุก process ตรวจ Bearer key ซ้ำ และ bind เฉพาะ `127.0.0.1`

## 6. Outbox และ Dispatcher (G3 · G4 · G5 · G6)

### 6.1 G3 · ชุดด่วน
- `POST /api/submit` อ่าน `urgent` (boolean) · ผู้ส่งงานเท่านั้น (G12)
- ตรวจตามลำดับ: n = 0 หรือ n > 30 → 400 (G1) · ไฟล์ใดไม่ใช่ JPG (`FF D8 FF`) / PNG (`89 50 4E 47`) ตาม magic bytes หรือใหญ่กว่า 5,242,880 ไบต์ → 400 (G2) · `urgent` และ n > 5 → 400 (G3)
- ทุกการปฏิเสธเกิดก่อน `INSERT` จึงไม่มีรายการใดของชุดนั้นถูกบันทึก

### 6.2 G6 · เพดาน 200 และ HTTP 429
ใน transaction เดียว:
1. `SELECT pg_advisory_xact_lock(56)` กันสองหน่วยส่งพร้อมกันแล้วนับ P ซ้อนกัน
2. ชุดด่วน → ข้ามข้อ 3
3. `P = SELECT count(*) FROM items WHERE urgent = false AND status IN ('QUEUED','PROCESSING')` · ถ้า `P + n > 200` → `ROLLBACK` · ตอบ `429` พร้อม `Retry-After = max(60, ceil((P + n − 200) / 8) × 60)` และข้อความใน `submit-error`
4. `INSERT` `batches` และ `items` (`QUEUED` · `enqueue_order` = ลำดับไฟล์) แล้ว `COMMIT`

### 6.3 G4 · ลำดับ 4 : 1 และ `data-seq`
claim transaction (`dispatcher_state` แถวเดียว `FOR UPDATE` ทำให้การหยิบเรียงกันแน่นอน):
1. `paused = true` → ไม่หยิบ รอ 100 ms
2. `normal_waiting = EXISTS (QUEUED AND urgent = false)`
3. ถ้า `normal_waiting` และ `consecutive_urgent ≥ 4` → หยิบปกติที่เก่าสุด ตั้ง `consecutive_urgent = 0`
4. มิฉะนั้นหยิบด่วนที่เก่าสุด (`consecutive_urgent += 1`) · ไม่มีด่วน → หยิบปกติที่เก่าสุด (`consecutive_urgent = 0`)
5. เรียงในกลุ่มด้วย `created_at, enqueue_order` · `FOR UPDATE SKIP LOCKED LIMIT 1`
6. ตั้ง `status = PROCESSING` · `seq = next_seq` แล้ว `next_seq += 1` · `attempts = 1` · `picked_at = now()` · `COMMIT` แล้วจึงส่ง HTTP นอก transaction
- worker หลายตัว (4) ทำงานขนานได้ เพราะ `seq` ถูกกำหนดใน claim transaction ที่ล็อกแถวเดียวกัน

### 6.4 G5 · ลองซ้ำ 3 ครั้ง
- ล้มเหลว = HTTP ≠ 200 · เกิน 60 วินาที · เชื่อมต่อไม่ได้ · JSON แปลงไม่ได้ หรือ `answer` ไม่ตรงกับ `raw`
- ล้มเหลวและ `attempts < 3` → บันทึก `last_error` · `attempts += 1` · ส่งซ้ำพร้อม `X-Attempt` ใหม่ (คง `seq` เดิม ไม่นับเป็นการหยิบใหม่ของ G4)
- ล้มเหลวและ `attempts = 3` → `status = original_status = ERROR` · `finished_at = now()`
- สำเร็จ → `rbc` `wbc` `plt` จาก `answer` · `status = original_status = evaluateStatus(...)` · บันทึก `raw` · `upstream` · `request_id` ตามที่ได้รับ

### 6.5 `data-state` ของ `upstream-row`
- ทุกครั้งที่ได้คำตอบ HTTP จาก upstream (รวม 500) → `response_count += 1` · `last_response_at = now()` · สำเร็จตั้ง `last_ok_at` · ล้มตั้ง `last_fail_at`
- `down` เมื่อ (ก) คำขอล่าสุดที่ส่งไป upstream นั้นล้มเหลว หรือ (ข) ไม่มีคำตอบจาก upstream นั้นใน 30 วินาทีล่าสุดขณะที่ upstream อื่นมี · มิฉะนั้น `up`

## 7. ข้อกำหนดของเว็บเพื่อการตรวจ (5 ส่วน)

### ส่วนที่ 1 · การเปิดระบบ
```bash
cd hw/app
cp .env.example .env
docker compose up -d --build
```
- `GET http://127.0.0.1:3430/api/health` → `200 {"status":"ok"}` ภายใน 600 วินาที โดยไม่ต้องแก้ไฟล์ใด
- `.env.example`: `AI_MODE=mock` · `ENABLE_TEST_API=1` · `TEST_KEY=hw-test-key` · `BUG_MODE=0` · `MOCK_DELAY_MS=200` · `STUDENT_TAG=hw-56a-3725t0`
- service ใน `docker-compose.yml`: `web` · `db` · `nginx` · `mock-ai-0` · `mock-ai-1`
- NGINX โหมดจำลองใช้ `least_conn` + Failover และรูปแบบล็อกตามข้อ 5.4 เขียนที่ `hw/app/logs/nginx_access.log`
- ชุด 30 รายการได้สถานะสุดท้ายครบภายใน 60 วินาที (4 worker × `MOCK_DELAY_MS` 200 ms)

### ส่วนที่ 2 · บัญชีทดสอบ
รหัสผ่านทุกบัญชี `Hw-test-pass` (โหมดจำลอง · seed ตอนเริ่ม `db`)

| ชื่อผู้ใช้ | บทบาท | หน่วยงาน |
|---|---|---|
| `staff1` | ผู้ส่งงาน | `U1` หอผู้ป่วยใน |
| `staff2` | ผู้ส่งงาน | `U2` แผนกผู้ป่วยนอก |
| `reviewer1` | ผู้ตรวจทาน | ทุกหน่วยงาน |
| `admin1` | ผู้ดูแลระบบ | — |

### ส่วนที่ 3 · ตัวประมวลผลจำลองและ API ทดสอบ
- `mock-ai-0` · `mock-ai-1` ใช้ API contract ข้อ 5 · ผลมาจากชื่อไฟล์ `r<rbc>_w<wbc>_p<plt>` (ต่อท้ายได้ เช่น `r11_w1_p2_a.jpg`) · ชื่อแบบอื่น = `r12_w1_p1` · หน่วงตาม `MOCK_DELAY_MS`
- mock สร้าง `raw.boxes` สังเคราะห์ `conf` 0.9000 ตามจำนวน เพื่อให้ `answer` คำนวณซ้ำจาก `raw` ได้
- ชื่อมี `poison` → 500 ทุกครั้ง · มี `fail2` → 500 เมื่อ `X-Attempt` = 1 หรือ 2 แล้วตอบปกติเมื่อ 3
- API ทดสอบ (เมื่อ `ENABLE_TEST_API=1` และ header `X-Test-Key: hw-test-key` · ไม่ตรง → 403):

| API | ผล |
|---|---|
| `POST /api/test/reset` | ลบ items · batches · overrides · ล้าง `upstream_stats` · คงบัญชี · `paused = false` · `next_seq = 1` (เลขล่าสุดกลับเป็น 0 · รายการแรกหลัง reset ได้ `data-seq` 1) · `consecutive_urgent = 0` |
| `POST /api/test/dispatcher` `{"paused": true\|false}` | หยุดหรือเปิด Dispatcher |

### ส่วนที่ 4 · หน้าเว็บ · `data-testid` · `data-*`

| หน้า | เส้นทาง | `data-testid` |
|---|---|---|
| เข้าสู่ระบบ | `/login` | `login-username` · `login-password` · `login-submit` · `login-error` |
| ส่งงาน | `/submit` | `submit-files` (input file multiple) · `submit-urgent` · `submit-send` · `submit-error` |
| ผล | `/results` | `result-row` · ปุ่ม `override-open` (เฉพาะผู้ตรวจทาน) |
| แก้ผล | กล่องโต้ตอบ | `override-status` · `override-reason` · `override-submit` · `override-error` |
| รายงานรายวัน | `/report` | `report-date` · `report-row` · `report-export-csv` |
| สถานะระบบ | `/telemetry` | `telemetry-pending` · `upstream-row` |
| ทุกหน้า | — | `build-stamp`: `STUDENT_TAG` · `AI_MODE` · commit สั้น · เวลา UTC (โหมด GPU เพิ่ม instance id) |

| องค์ประกอบ | แอตทริบิวต์ |
|---|---|
| `result-row` | `data-item` (ชื่อไฟล์) · `data-unit` · `data-urgent` · `data-status` · `data-original-status` · `data-seq` (ว่างเมื่อยังไม่ถูกหยิบ) · `data-attempts` (0–3) · `data-upstream` · `data-request-id` |
| `report-row` | `data-unit` · `data-ok-rate` (`90.0` หรือ `NA`) · `data-alert` (`red`/`none`) · `data-total` · `data-n-ok` · `data-n-warn` · `data-n-alert` · `data-n-invalid` · `data-n-error` |
| `upstream-row` | `data-upstream` · `data-state` (`up`/`down`) · `data-count` |

- `/results` แสดงทุกรายการที่มีสิทธิ์ในหน้าเดียว (≥ 300 แถว) ใหม่อยู่บน
- `/report` เปิดมาเป็นวันนี้ตาม Asia/Bangkok · `total` = รายการที่ได้สถานะสุดท้ายแล้ว (OK + WARN + ALERT + INVALID + ERROR)
- การปฏิเสธแสดงใน `submit-error` / `override-error` และไม่บันทึกรายการใด · G6 ตอบ 429 + `Retry-After` ที่ API ส่งชุด
- ผู้ใช้ไม่มีสิทธิ์ → redirect `/login` หรือ 403 · หน้าเว็บไม่ฮาร์ดโค้ดเพดาน ตรวจที่ API เท่านั้น

### ส่วนที่ 5 · สิ่งที่ชุดทดสอบของผู้สอนตรวจ (หมวด V · V1–V17 · 22 คะแนน · K14)

3 คอลัมน์แรกหลังรหัส (ทดสอบอะไร · กติกา · คะแนน) คัดจากตารางหมวด V ของ README กลางตรงตัว · คอลัมน์สุดท้ายคือส่วนของการออกแบบนี้ที่ทำให้ข้อนั้นผ่าน

| รหัส | ทดสอบอะไร | กติกา | คะแนน | ออกแบบให้ผ่านด้วย |
|---|---|---|---|---|
| V1 | เปิดระบบได้ · `/api/health` · ล็อกอินครบ 4 บัญชี · รหัสผิดเข้าไม่ได้ · รายการปกติได้ `OK` | — | 1 | `/api/health` · seed 4 บัญชี · ไฟล์ `slide.jpg` → `OK` (ค่าตั้งต้น `r12_w1_p1`) |
| V2 · V3 · V4 · V5 | กติกาเฉพาะของโจทย์ที่ค่าขอบ 3 จุดตามตารางในไฟล์โจทย์ | R1 · R2 · R3 · R4 | ข้อละ 2 | `evaluateStatus` ข้อ 4.1 ตรงตารางค่าขอบ R1–R4 |
| V6 | รายการที่เข้าหลายเงื่อนไขได้สถานะตามลำดับ | G7 | 1 | ลำดับ G7 ใน `evaluateStatus` |
| V7 | ขนาดชุด 30 และ 31 · ขนาดรายการพอดีขีดจำกัดและเกิน | G1 · G2 | 1 | ตรวจ G1 · G2 ใน API ก่อน INSERT |
| V8 | ชุดด่วน 5 รายการรับ · 6 รายการปฏิเสธ · `data-urgent` ถูก | G3 | 1 | ตรวจ G3 · `data-urgent` จาก `items.urgent` |
| V9 | หยุด Dispatcher → ส่งปกติ 10 และด่วน 5 + 5 → เปิด → ตรวจ `data-seq` ว่าไม่มีด่วนติดกันเกิน 4 ขณะมีปกติรอ และด่วนทุกรายการถูกหยิบก่อนปกติรายการที่ 3 | G4 | 1 | claim transaction ข้อ 6.3 · `data-seq` |
| V10 | `fail2` ได้ผลปกติ `data-attempts` = 3 · `poison` ได้ `ERROR` `data-attempts` = 3 · รายการอื่นในชุดได้ผลครบ | G5 | 1 | `X-Attempt` + ข้อ 6.4 |
| V11 | หยุด Dispatcher → ค้าง 200 รับ · รายการที่ 201 ได้ 429 + `Retry-After: 60` · ชุดด่วนยังรับ | G6 | 1 | advisory lock + ข้อ 6.2 |
| V12 | การแก้ผล: สิทธิ์ · เหตุผล 9 · 10 · 11 ตัวอักษร · สถานะเดิมยังอยู่ | G8 | 1 | API แก้ผลตรวจ role และความยาวเหตุผลด้วย code point |
| V13 | อัตราปกติและสีแดงที่ค่าขอบ 3 จุด · ไม่นับ `INVALID` · เปลี่ยนตามการแก้ผล (1) · ไฟล์ CSV คอลัมน์ถูกและตัวเลขตรงกับ `report-row` (1) | G9 · G10 · G11 | 2 | รายงานคิดจากสถานะหลังแก้ · CSV สร้างจาก query เดียวกับ `report-row` |
| V14 | `staff2` ไม่เห็นรายการของ `U1` · `admin1` ส่งงานและแก้ผลไม่ได้ · `staff1` เปิด `/telemetry` ไม่ได้ | G12 | 1 | middleware ตรวจ role ทุก route และทุก API |
| V15 | ส่ง 30 รายการ → `upstream-row` 2 แถว `data-count` > 0 ทั้งคู่ และ `nginx_access.log` มี upstream 2 ที่อยู่ | — | 1 | `least_conn` 2 mock · `upstream_stats` |
| V16 | `docker compose stop mock-ai-1` → รอ 10 วินาที → ส่ง 20 รายการ → ได้สถานะสุดท้ายที่ไม่ใช่ `ERROR` ครบ 20 | — | 1 | `proxy_next_upstream error timeout non_idempotent` + `proxy_connect_timeout 2s` + `max_fails=1` |
| V17 | เปิดเว็บด้วย `BUG_MODE=1` แล้วชุดทดสอบของผู้สอนไม่ผ่านอย่างน้อย 3 กติกา (ในกลุ่ม R1–R4 และ G3–G6) | — | 1 | `BUG_MODE=1` ทำให้กติกาในกลุ่ม R1–R4 และ G3–G6 ผิดที่ค่าขอบ 3 ข้อ (รายละเอียดอยู่ใน [BUGS-SECRET.md](BUGS-SECRET.md) เท่านั้น) |

V2–V5: ถูกครบ 3 จุดได้ 2 · ผิด 1 จุดได้ 1 · ผิดตั้งแต่ 2 จุดได้ 0 · V13: ได้ส่วนละ 1 ตามวงเล็บในแถว · ข้ออื่นได้คะแนนเมื่อผ่านทุกเงื่อนไขในแถว ไม่ผ่านเงื่อนไขใดได้ 0 (รวม V1 1 + V2–V5 8 + V13 2 + อีก 11 ข้อ ข้อละ 1 = 22 คะแนน)

## 8. โครงโค้ดใต้ `hw/app/`

```text
hw/app/
├── docker-compose.yml    web · db · nginx · mock-ai-0 · mock-ai-1
├── .env.example
├── web/                  Next.js · lib/rules.ts · lib/dispatcher.ts · app/(login|submit|results|report|telemetry)
├── nginx/                nginx.conf (mock) · gpu/nginx.conf · nginx_c1.conf · nginx_c2.conf
├── mock-ai/              server.py · Python stdlib `http.server` (แผนระยะ A เขียนว่า FastAPI) ตอบจากชื่อไฟล์
├── dashboard/            Live Training Dashboard 1280 × 720 + สคริปต์ Playwright จับภาพทุก 20 วินาที
├── logs/                 nginx_access.log (mount)
└── ai/
    ├── train/            train.py (YOLO11s · seed 1201939752 · บันทึก baseline.pt จบ epoch 3)
    ├── serve/            server.py (FastAPI micro-batch) · start_c1.sh · start_c2.sh · start_c3.sh
    ├── eval/             eval_hidden.py (ORDER · 4 คำขอพร้อมกัน · ผ่าน :8080) · eval_val.py
    └── loadgen/          loadgen.py (closed-loop · ขั้น 1…256 · warm-up 10 + วัด 60 วินาที) · failover.py
```
