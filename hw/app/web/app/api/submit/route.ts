/**
 * POST /api/submit — ส่งภาพเป็น 1 ชุด (FR-02 · FR-03 · FR-04 · FR-05)
 *
 * DESIGN.md §3 · §6.1 · §6.2 · §7:
 *   1. ตรวจสิทธิ์ G12 — ผู้ส่งงาน (role = staff) เท่านั้น · ไม่มี session → 401 · บทบาทอื่น → 403
 *   2. ตรวจตามลำดับ G1 (1–30) → G2 (JPG/PNG ตาม magic bytes · ≤ 5,242,880 ไบต์) → G3 (ด่วน ≤ 5) → 400
 *   3. BEGIN · pg_advisory_xact_lock(56) · ชุดปกตินับ P (G6) · P + n > เพดาน → ROLLBACK · 429 + Retry-After
 *   4. INSERT batches + items (QUEUED · enqueue_order 1..n) + outbox · COMMIT → 201
 *   ทุกการปฏิเสธเกิดก่อน COMMIT จึงไม่มีรายการใดของชุดนั้นถูกบันทึก (ไฟล์ที่เขียนไว้ถูกลบทิ้ง)
 *
 * ค่าขอบทุกค่ามาจาก web/lib/rules.ts (ห้ามฮาร์ดโค้ดที่นี่ · BUG_MODE เปลี่ยนที่นั่นที่เดียว)
 *
 * Session (สัญญากับ /api/login): cookie `bc_session` = `<payload>.<sig>`
 *   payload = base64url(JSON {uid:number, role, unit, exp:unix-seconds})
 *   sig     = base64url(HMAC-SHA256(payload, SESSION_SECRET ?? DEFAULT_SESSION_SECRET))
 * route นี้ใช้แค่ uid จาก cookie แล้วอ่าน role/unit ล่าสุดจากตาราง users
 *
 * ไฟล์ภาพเขียนที่ `${UPLOAD_DIR}/<batch_id>/<item_id>.<jpg|png>` (ค่าเริ่มต้น <tmpdir>/bloodcount-uploads)
 * Dispatcher อ่านจาก items.file_path และใช้ items.filename (ชื่อเดิม) ส่งให้ mock/GPU
 */
import { NextRequest, NextResponse } from 'next/server';
import { Pool, type PoolClient } from 'pg';
import { createHmac, randomUUID, timingSafeEqual } from 'node:crypto';
import { mkdir, rm, writeFile } from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import {
  BATCH_MAX,
  MAX_FILE_BYTES,
  URGENT_BATCH_MAX,
  isValidBatchSize,
  isValidFileSize,
  isValidUrgentBatch,
  normalQueueAccepts,
  normalQueueCap,
  retryAfterSeconds,
} from '../../../lib/rules';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

/* ------------------------------------------------------------------ */
/* ค่าตั้ง                                                              */
/* ------------------------------------------------------------------ */

const SESSION_COOKIE = 'bc_session';
const DEFAULT_SESSION_SECRET = 'bloodcount-dev-session-secret';
const ADVISORY_LOCK_KEY = 56; // DESIGN 6.2
/** เผื่อ header ของ multipart ต่อไฟล์ — ใช้กันคำขอที่ใหญ่จนผิด G1/G2 แน่นอนก่อน parse */
const MULTIPART_SLACK_BYTES = 1_048_576;

function uploadRoot(): string {
  return process.env.UPLOAD_DIR || path.join(os.tmpdir(), 'bloodcount-uploads');
}

/* ------------------------------------------------------------------ */
/* PostgreSQL pool (singleton ต่อ process · กัน hot reload สร้างซ้ำ)       */
/* ------------------------------------------------------------------ */

const globalForPg = globalThis as unknown as { __bloodcountSubmitPool?: Pool };

function pool(): Pool {
  if (!globalForPg.__bloodcountSubmitPool) {
    globalForPg.__bloodcountSubmitPool = new Pool({
      connectionString: process.env.DATABASE_URL,
      max: Number(process.env.PG_POOL_MAX || 10),
    });
  }
  return globalForPg.__bloodcountSubmitPool;
}

/* ------------------------------------------------------------------ */
/* Session                                                             */
/* ------------------------------------------------------------------ */

interface SessionUser {
  id: number;
  username: string;
  role: 'staff' | 'reviewer' | 'admin';
  unit: string | null;
}

function sessionUserId(raw: string | undefined): number | null {
  if (!raw) return null;
  const dot = raw.indexOf('.');
  if (dot <= 0 || dot === raw.length - 1) return null;
  const payload = raw.slice(0, dot);
  const sig = raw.slice(dot + 1);
  const secret = process.env.SESSION_SECRET || DEFAULT_SESSION_SECRET;
  const expected = createHmac('sha256', secret).update(payload).digest();
  let given: Buffer;
  try {
    given = Buffer.from(sig, 'base64url');
  } catch {
    return null;
  }
  if (given.length !== expected.length || !timingSafeEqual(given, expected)) return null;
  try {
    const data = JSON.parse(Buffer.from(payload, 'base64url').toString('utf8')) as {
      uid?: unknown;
      exp?: unknown;
    };
    if (typeof data.exp === 'number' && data.exp * 1000 < Date.now()) return null;
    const uid = Number(data.uid);
    return Number.isInteger(uid) && uid > 0 ? uid : null;
  } catch {
    return null;
  }
}

async function currentUser(req: NextRequest): Promise<SessionUser | null> {
  const uid = sessionUserId(req.cookies.get(SESSION_COOKIE)?.value);
  if (uid === null) return null;
  const { rows } = await pool().query<SessionUser>(
    'SELECT id, username, role, unit FROM users WHERE id = $1',
    [uid],
  );
  return rows[0] ?? null;
}

/* ------------------------------------------------------------------ */
/* การตรวจไฟล์ (G2)                                                     */
/* ------------------------------------------------------------------ */

type ImageKind = 'jpg' | 'png';

function sniffImage(head: Uint8Array): ImageKind | null {
  if (head.length >= 3 && head[0] === 0xff && head[1] === 0xd8 && head[2] === 0xff) return 'jpg';
  if (
    head.length >= 4 &&
    head[0] === 0x89 &&
    head[1] === 0x50 &&
    head[2] === 0x4e &&
    head[3] === 0x47
  ) {
    return 'png';
  }
  return null;
}

/** ชื่อไฟล์เดิมแบบไม่มี path (mock ตัดสินผลจากชื่อนี้) */
function baseName(name: string): string {
  const parts = name.split(/[\\/]/);
  return (parts[parts.length - 1] || '').trim() || 'image';
}

function parseUrgent(v: FormDataEntryValue | null): boolean {
  if (typeof v !== 'string') return false;
  return ['true', '1', 'on', 'yes'].includes(v.trim().toLowerCase());
}

function isFileEntry(v: FormDataEntryValue): v is File {
  return typeof v !== 'string';
}

function reject(status: number, code: string, error: string, headers?: Record<string, string>) {
  return NextResponse.json({ ok: false, code, error }, { status, headers });
}

/* ------------------------------------------------------------------ */
/* Handler                                                             */
/* ------------------------------------------------------------------ */

export async function POST(req: NextRequest) {
  // G12 · สิทธิ์
  let user: SessionUser | null;
  try {
    user = await currentUser(req);
  } catch (err) {
    console.error('[submit] auth lookup failed', err);
    return reject(500, 'DB', 'ระบบฐานข้อมูลไม่พร้อม ลองใหม่อีกครั้ง');
  }
  if (!user) return reject(401, 'AUTH', 'กรุณาเข้าสู่ระบบ');
  if (user.role !== 'staff' || !user.unit) {
    return reject(403, 'G12', 'บัญชีนี้ไม่มีสิทธิ์ส่งงาน (เฉพาะผู้ส่งงาน)');
  }

  const contentType = req.headers.get('content-type') || '';
  if (!contentType.toLowerCase().startsWith('multipart/form-data')) {
    return reject(400, 'FORMAT', 'ต้องส่งแบบ multipart/form-data');
  }

  // คำขอที่ใหญ่กว่า 30 ไฟล์ × 5 MB (+ส่วนหัว) ย่อมผิด G1 หรือ G2 แน่นอน
  const contentLength = Number(req.headers.get('content-length') || 0);
  if (contentLength > BATCH_MAX * (MAX_FILE_BYTES + MULTIPART_SLACK_BYTES)) {
    return reject(
      400,
      'G2',
      `ชุดใหญ่เกินกำหนด (ไม่เกิน ${BATCH_MAX} ไฟล์ · ไฟล์ละไม่เกิน ${MAX_FILE_BYTES.toLocaleString('en-US')} ไบต์)`,
    );
  }

  let form: FormData;
  try {
    form = await req.formData();
  } catch {
    return reject(400, 'FORMAT', 'อ่านข้อมูลที่ส่งมาไม่ได้');
  }

  const urgent = parseUrgent(form.get('urgent'));
  // input type=file ที่ไม่ได้เลือกไฟล์จะส่ง entry ชื่อว่าง ขนาด 0 มา — ไม่นับเป็นไฟล์
  const files = Array.from(form.values())
    .filter(isFileEntry)
    .filter((f) => !(f.name === '' && f.size === 0));
  const n = files.length;

  // G1 · ขนาดชุด
  if (!isValidBatchSize(n)) {
    return reject(400, 'G1', `ชุดต้องมี 1–${BATCH_MAX} ไฟล์ (ส่งมา ${n} ไฟล์) · ไม่บันทึกรายการใด`);
  }

  // G2 · ชนิด (magic bytes) และขนาดไฟล์
  const kinds: ImageKind[] = [];
  for (let i = 0; i < n; i++) {
    const f = files[i];
    const name = baseName(f.name);
    if (!isValidFileSize(f.size)) {
      return reject(
        400,
        'G2',
        `ไฟล์ "${name}" ขนาด ${f.size.toLocaleString('en-US')} ไบต์ เกิน ${MAX_FILE_BYTES.toLocaleString('en-US')} ไบต์หรือว่างเปล่า · ไม่บันทึกรายการใด`,
      );
    }
    const kind = sniffImage(new Uint8Array(await f.slice(0, 4).arrayBuffer()));
    if (!kind) {
      return reject(400, 'G2', `ไฟล์ "${name}" ไม่ใช่ภาพ JPG หรือ PNG · ไม่บันทึกรายการใด`);
    }
    kinds.push(kind);
  }

  // G3 · ชุดด่วน
  if (urgent && !isValidUrgentBatch(n)) {
    return reject(
      400,
      'G3',
      `ชุดด่วนส่งได้ไม่เกิน ${URGENT_BATCH_MAX} ไฟล์ (ส่งมา ${n} ไฟล์) · ไม่บันทึกรายการใด`,
    );
  }

  // เขียนไฟล์ก่อน COMMIT เพื่อให้ Dispatcher หยิบได้ทันทีหลัง COMMIT · ปฏิเสธ/ล้ม → ลบทิ้ง
  const batchId = randomUUID();
  const batchDir = path.join(uploadRoot(), batchId);
  const itemIds = files.map(() => randomUUID());
  const filenames = files.map((f) => baseName(f.name));
  const filePaths = itemIds.map((id, i) => path.join(batchDir, `${id}.${kinds[i]}`));
  const sizes = files.map((f) => f.size);
  const orders = files.map((_, i) => i + 1);

  const cleanup = () => rm(batchDir, { recursive: true, force: true }).catch(() => undefined);

  try {
    await mkdir(batchDir, { recursive: true });
    for (let i = 0; i < n; i++) {
      await writeFile(filePaths[i], Buffer.from(await files[i].arrayBuffer()));
    }
  } catch (err) {
    console.error('[submit] write upload failed', err);
    await cleanup();
    return reject(500, 'STORAGE', 'บันทึกไฟล์ไม่สำเร็จ ลองใหม่อีกครั้ง · ไม่บันทึกรายการใด');
  }

  let client: PoolClient;
  try {
    client = await pool().connect();
  } catch (err) {
    console.error('[submit] db connect failed', err);
    await cleanup();
    return reject(500, 'DB', 'ระบบฐานข้อมูลไม่พร้อม ลองใหม่อีกครั้ง · ไม่บันทึกรายการใด');
  }

  try {
    await client.query('BEGIN');
    // G6 · กันสองหน่วยส่งพร้อมกันแล้วนับ P ซ้อนกัน
    await client.query('SELECT pg_advisory_xact_lock($1)', [ADVISORY_LOCK_KEY]);

    if (!urgent) {
      const { rows } = await client.query<{ p: number }>(
        `SELECT count(*)::int AS p FROM items
          WHERE urgent = false AND status IN ('QUEUED','PROCESSING')`,
      );
      const P = rows[0]?.p ?? 0;
      if (!normalQueueAccepts(P, n)) {
        await client.query('ROLLBACK');
        await cleanup();
        const retryAfter = retryAfterSeconds(P, n);
        return NextResponse.json(
          {
            ok: false,
            code: 'G6',
            error: `คิวงานปกติเต็ม (รออยู่ ${P} รายการ + ชุดนี้ ${n} รายการ เกิน ${normalQueueCap()}) · ลองใหม่ในอีก ${retryAfter} วินาที · ไม่บันทึกรายการใด`,
            pending: P,
            retry_after: retryAfter,
          },
          { status: 429, headers: { 'Retry-After': String(retryAfter) } },
        );
      }
    }

    await client.query(
      'INSERT INTO batches (id, user_id, unit, urgent, size) VALUES ($1, $2, $3, $4, $5)',
      [batchId, user.id, user.unit, urgent, n],
    );
    await client.query(
      `INSERT INTO items (id, batch_id, unit, urgent, enqueue_order, filename, file_path, size_bytes, status)
       SELECT t.id, $2, $3, $4, t.ord, t.filename, t.file_path, t.size_bytes, 'QUEUED'
         FROM unnest($1::uuid[], $5::int[], $6::text[], $7::text[], $8::int[])
              AS t(id, ord, filename, file_path, size_bytes)`,
      [itemIds, batchId, user.unit, urgent, orders, filenames, filePaths, sizes],
    );
    await client.query(
      `INSERT INTO outbox (item_id, urgent)
       SELECT t.id, $2 FROM unnest($1::uuid[], $3::int[]) AS t(id, ord) ORDER BY t.ord`,
      [itemIds, urgent, orders],
    );
    await client.query(
      `INSERT INTO audit (user_id, action, detail) VALUES ($1, 'submit', $2::jsonb)`,
      [user.id, JSON.stringify({ batch_id: batchId, unit: user.unit, urgent, size: n })],
    );
    await client.query(`SELECT pg_notify('bloodcount_outbox', $1)`, [batchId]);
    await client.query('COMMIT');
  } catch (err) {
    await client.query('ROLLBACK').catch(() => undefined);
    await cleanup();
    console.error('[submit] insert failed', err);
    return reject(500, 'DB', 'บันทึกชุดไม่สำเร็จ ลองใหม่อีกครั้ง · ไม่บันทึกรายการใด');
  } finally {
    client.release();
  }

  return NextResponse.json(
    {
      ok: true,
      batch_id: batchId,
      unit: user.unit,
      urgent,
      size: n,
      items: itemIds.map((id, i) => ({
        id,
        filename: filenames[i],
        enqueue_order: orders[i],
        size_bytes: sizes[i],
        status: 'QUEUED',
      })),
    },
    { status: 201 },
  );
}
