/**
 * /results — ผลการนับของทุกภาพที่ผู้ใช้มีสิทธิ์เห็น (US-08 · US-13 · US-14 · DESIGN §7 ส่วนที่ 4)
 *
 * - ผู้ส่งงาน (staff) เห็นเฉพาะหน่วยงานตัวเอง (G12) · ผู้ตรวจทาน (reviewer) เห็นทุกหน่วยงาน
 * - ผู้ดูแลระบบ (admin) และผู้ไม่ได้เข้าสู่ระบบ → redirect /login
 * - แสดงทุกรายการในหน้าเดียว ไม่แบ่งหน้า (≥ 300 แถว) · ใหม่อยู่บน
 * - `result-row` มี data-item · data-unit · data-urgent · data-status · data-original-status ·
 *   data-seq (ว่างเมื่อยังไม่ถูกหยิบ) · data-attempts · data-upstream · data-request-id
 * - ผู้ตรวจทานเห็นปุ่ม `override-open` ในแถวที่มีสถานะสุดท้ายแล้ว (OK · WARN · ALERT · INVALID)
 *   กดแล้วเปิดกล่องโต้ตอบ (`override-status` · `override-reason` · `override-submit` · `override-error`)
 *   ซึ่งส่งด้วย Server Action → ตรวจสิทธิ์และเหตุผล (G8 · นับ code point ด้วย isValidReason ของ lib/rules.ts)
 *   → บันทึก overrides + เปลี่ยน items.status โดยคง original_status
 * - ท้ายหน้ามี `build-stamp`: STUDENT_TAG · AI_MODE · commit สั้น · เวลา UTC (โหมด GPU เพิ่ม instance id)
 *
 * Session: cookie `bc_session` = `<payload>.<sig>` ตามสัญญาเดียวกับ /api/submit (B07)
 * เพจนี้ใช้ uid จาก cookie แล้วอ่าน role/unit ล่าสุดจากตาราง users
 */
import type { CSSProperties } from 'react';
import { cookies } from 'next/headers';
import { redirect } from 'next/navigation';
import { Pool, type PoolClient } from 'pg';
import { createHmac, timingSafeEqual } from 'node:crypto';
import { isValidReason, reasonLength, REASON_MIN_CHARS } from '../../lib/rules';
import { gitCommit } from '../../lib/session';

export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';
export const revalidate = 0;

/* ------------------------------------------------------------------ */
/* ค่าตั้ง                                                              */
/* ------------------------------------------------------------------ */

const SESSION_COOKIE = 'bc_session';
const DEFAULT_SESSION_SECRET = 'bloodcount-dev-session-secret';
const UUID_RE = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

type Role = 'staff' | 'reviewer' | 'admin';
type ItemStatus = 'QUEUED' | 'PROCESSING' | 'OK' | 'WARN' | 'ALERT' | 'INVALID' | 'ERROR';

/** สถานะที่ผู้ตรวจทานแก้ได้ และสถานะใหม่ที่เลือกได้ (DESIGN §4) */
const OVERRIDABLE: readonly ItemStatus[] = ['OK', 'WARN', 'ALERT', 'INVALID'];

const STATUS_LABEL: Record<ItemStatus, string> = {
  QUEUED: 'รอคิว',
  PROCESSING: 'กำลังนับ',
  OK: 'ปกติ',
  WARN: 'เตือน',
  ALERT: 'ต้องจัดการทันที',
  INVALID: 'ภาพใช้ไม่ได้',
  ERROR: 'ประมวลผลไม่สำเร็จ',
};

const STATUS_COLOR: Record<ItemStatus, { bg: string; fg: string }> = {
  QUEUED: { bg: '#eef0f3', fg: '#4a5361' },
  PROCESSING: { bg: '#e3effc', fg: '#1d4f91' },
  OK: { bg: '#e3f5e8', fg: '#1d6b35' },
  WARN: { bg: '#fff4d6', fg: '#8a5a00' },
  ALERT: { bg: '#fde2e1', fg: '#a3161a' },
  INVALID: { bg: '#ece6f6', fg: '#5b3a8f' },
  ERROR: { bg: '#3b3f46', fg: '#ffffff' },
};

const UNIT_LABEL: Record<string, string> = {
  U1: 'U1 หอผู้ป่วยใน',
  U2: 'U2 แผนกผู้ป่วยนอก',
};

const ROLE_LABEL: Record<Role, string> = {
  staff: 'ผู้ส่งงาน',
  reviewer: 'ผู้ตรวจทาน',
  admin: 'ผู้ดูแลระบบ',
};

/** ข้อความปฏิเสธของกล่องแก้ผล (รหัสสั้นใน URL → ข้อความภาษาไทย) */
const OVERRIDE_ERRORS: Record<string, string> = {
  reason: `เหตุผลต้องมีอย่างน้อย ${REASON_MIN_CHARS} ตัวอักษร · ไม่บันทึกการแก้ไข`,
  status: 'กรุณาเลือกสถานะใหม่เป็น ปกติ · เตือน · ต้องจัดการทันที หรือ ภาพใช้ไม่ได้ · ไม่บันทึกการแก้ไข',
  forbidden: 'บัญชีนี้ไม่มีสิทธิ์แก้ผล (เฉพาะผู้ตรวจทาน) · ไม่บันทึกการแก้ไข',
  notfound: 'ไม่พบรายการนี้ · ไม่บันทึกการแก้ไข',
  notfinal: 'รายการนี้ยังไม่มีผลสุดท้ายหรือประมวลผลไม่สำเร็จ จึงแก้ผลไม่ได้ · ไม่บันทึกการแก้ไข',
  db: 'ระบบฐานข้อมูลไม่พร้อม ลองใหม่อีกครั้ง · ไม่บันทึกการแก้ไข',
};

/* ------------------------------------------------------------------ */
/* PostgreSQL pool (singleton ต่อ process)                              */
/* ------------------------------------------------------------------ */

const globalForPg = globalThis as unknown as { __bloodcountResultsPool?: Pool };

function pool(): Pool {
  if (!globalForPg.__bloodcountResultsPool) {
    globalForPg.__bloodcountResultsPool = new Pool({
      connectionString: process.env.DATABASE_URL,
      max: Number(process.env.PG_POOL_MAX || 10),
    });
  }
  return globalForPg.__bloodcountResultsPool;
}

/* ------------------------------------------------------------------ */
/* Session (สัญญาเดียวกับ /api/submit)                                  */
/* ------------------------------------------------------------------ */

interface SessionUser {
  id: number;
  username: string;
  role: Role;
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
  const given = Buffer.from(sig, 'base64url');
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

async function currentUser(): Promise<SessionUser | null> {
  const jar = await cookies();
  const uid = sessionUserId(jar.get(SESSION_COOKIE)?.value);
  if (uid === null) return null;
  const { rows } = await pool().query<SessionUser>(
    'SELECT id, username, role, unit FROM users WHERE id = $1',
    [uid],
  );
  return rows[0] ?? null;
}

/* ------------------------------------------------------------------ */
/* Server Actions                                                      */
/* ------------------------------------------------------------------ */

function backToDialog(itemId: string, code: string, status: string, reason: string): never {
  const q = new URLSearchParams({ override: itemId, err: code });
  if (status) q.set('st', status);
  if (reason) q.set('rs', reason.slice(0, 500));
  redirect(`/results?${q.toString()}#override-dialog`);
}

/** G8 · ผู้ตรวจทานแก้ผล: ตรวจสิทธิ์ → สถานะใหม่ → เหตุผล ≥ 10 code points → บันทึกใน transaction เดียว */
async function overrideAction(formData: FormData): Promise<void> {
  'use server';
  const itemId = String(formData.get('item_id') ?? '');
  const newStatus = String(formData.get('status') ?? '').trim().toUpperCase();
  const reasonRaw = String(formData.get('reason') ?? '');

  let user: SessionUser | null;
  try {
    user = await currentUser();
  } catch (err) {
    console.error('[results] override auth lookup failed', err);
    return backToDialog(itemId, 'db', newStatus, reasonRaw);
  }
  if (!user) redirect('/login');
  if (user.role !== 'reviewer') return backToDialog(itemId, 'forbidden', newStatus, reasonRaw);
  if (!UUID_RE.test(itemId)) return backToDialog(itemId, 'notfound', newStatus, reasonRaw);
  if (!(OVERRIDABLE as readonly string[]).includes(newStatus)) {
    return backToDialog(itemId, 'status', newStatus, reasonRaw);
  }
  if (!isValidReason(reasonRaw)) return backToDialog(itemId, 'reason', newStatus, reasonRaw);
  const reason = reasonRaw.trim();

  let outcome: 'ok' | 'notfound' | 'notfinal' | 'db' = 'db';
  let client: PoolClient | null = null;
  try {
    client = await pool().connect();
  } catch (err) {
    console.error('[results] override db connect failed', err);
  }
  if (client) {
    try {
      await client.query('BEGIN');
      const { rows } = await client.query<{ status: ItemStatus; original_status: string | null }>(
        'SELECT status, original_status FROM items WHERE id = $1 FOR UPDATE',
        [itemId],
      );
      const cur = rows[0];
      if (!cur) {
        outcome = 'notfound';
        await client.query('ROLLBACK');
      } else if (!OVERRIDABLE.includes(cur.status)) {
        outcome = 'notfinal';
        await client.query('ROLLBACK');
      } else {
        await client.query(
          `INSERT INTO overrides (item_id, reviewer_id, old_status, new_status, reason)
           VALUES ($1, $2, $3, $4, $5)`,
          [itemId, user.id, cur.status, newStatus, reason],
        );
        // original_status (ผลเดิมของโมเดล) ไม่ถูกแตะ · ถ้ายังว่างด้วยเหตุใดให้คงสถานะก่อนแก้ไว้
        await client.query(
          `UPDATE items SET status = $2, original_status = COALESCE(original_status, $3) WHERE id = $1`,
          [itemId, newStatus, cur.status],
        );
        await client.query(
          `INSERT INTO audit (user_id, action, item_id, detail) VALUES ($1, 'override', $2, $3::jsonb)`,
          [
            user.id,
            itemId,
            JSON.stringify({ old_status: cur.status, new_status: newStatus, reason_chars: reasonLength(reason) }),
          ],
        );
        await client.query('COMMIT');
        outcome = 'ok';
      }
    } catch (err) {
      await client.query('ROLLBACK').catch(() => undefined);
      console.error('[results] override failed', err);
      outcome = 'db';
    } finally {
      client.release();
    }
  }

  if (outcome !== 'ok') return backToDialog(itemId, outcome, newStatus, reasonRaw);
  redirect(`/results?updated=${encodeURIComponent(itemId)}#item-${itemId}`);
}

async function logoutAction(): Promise<void> {
  'use server';
  const jar = await cookies();
  jar.delete(SESSION_COOKIE);
  redirect('/login');
}

/* ------------------------------------------------------------------ */
/* ข้อมูล                                                               */
/* ------------------------------------------------------------------ */

interface ResultRow {
  id: string;
  filename: string;
  unit: string | null;
  urgent: boolean;
  status: ItemStatus;
  original_status: string | null;
  rbc: number | null;
  wbc: number | null;
  plt: number | null;
  attempts: number;
  seq: number | null;
  upstream: string | null;
  request_id: string | null;
  last_error: string | null;
  created_bkk: string;
  ov_reason: string | null;
  ov_by: string | null;
  ov_at_bkk: string | null;
}

async function loadRows(user: SessionUser): Promise<ResultRow[]> {
  const scoped = user.role === 'staff';
  const { rows } = await pool().query<ResultRow>(
    `SELECT i.id, i.filename, i.unit, i.urgent, i.status, i.original_status,
            i.rbc, i.wbc, i.plt, i.attempts, i.seq, i.upstream, i.request_id, i.last_error,
            to_char(i.created_at AT TIME ZONE 'Asia/Bangkok', 'YYYY-MM-DD HH24:MI:SS') AS created_bkk,
            o.reason AS ov_reason, o.username AS ov_by,
            to_char(o.created_at AT TIME ZONE 'Asia/Bangkok', 'YYYY-MM-DD HH24:MI') AS ov_at_bkk
       FROM items i
       LEFT JOIN LATERAL (
              SELECT ov.reason, ov.created_at, u.username
                FROM overrides ov JOIN users u ON u.id = ov.reviewer_id
               WHERE ov.item_id = i.id
               ORDER BY ov.created_at DESC, ov.id DESC
               LIMIT 1
            ) o ON true
      ${scoped ? 'WHERE i.unit = $1' : ''}
      ORDER BY i.created_at DESC, i.batch_id DESC, i.enqueue_order ASC`,
    scoped ? [user.unit] : [],
  );
  return rows;
}

async function loadItem(itemId: string, user: SessionUser): Promise<ResultRow | null> {
  if (!UUID_RE.test(itemId)) return null;
  const { rows } = await pool().query<ResultRow>(
    `SELECT i.id, i.filename, i.unit, i.urgent, i.status, i.original_status,
            i.rbc, i.wbc, i.plt, i.attempts, i.seq, i.upstream, i.request_id, i.last_error,
            to_char(i.created_at AT TIME ZONE 'Asia/Bangkok', 'YYYY-MM-DD HH24:MI:SS') AS created_bkk,
            NULL::text AS ov_reason, NULL::text AS ov_by, NULL::text AS ov_at_bkk
       FROM items i WHERE i.id = $1 ${user.role === 'staff' ? 'AND i.unit = $2' : ''}`,
    user.role === 'staff' ? [itemId, user.unit] : [itemId],
  );
  return rows[0] ?? null;
}

/* ------------------------------------------------------------------ */
/* build-stamp                                                         */
/* ------------------------------------------------------------------ */

function buildStamp() {
  const env = process.env;
  const aiMode = env.AI_MODE || 'mock';
  const commit = gitCommit();
  const instance =
    aiMode === 'gpu'
      ? env.VAST_INSTANCE_ID || env.CONTAINER_ID || env.VAST_CONTAINERLABEL || 'unknown-instance'
      : null;
  return {
    tag: env.STUDENT_TAG || 'unset',
    aiMode,
    commit,
    instance,
    utc: new Date().toISOString().replace(/\.\d{3}Z$/, 'Z'),
  };
}

/* ------------------------------------------------------------------ */
/* UI                                                                  */
/* ------------------------------------------------------------------ */

function first(v: string | string[] | undefined): string {
  return Array.isArray(v) ? v[0] ?? '' : v ?? '';
}

function StatusBadge({ status }: { status: string | null }) {
  if (!status) return <span style={{ color: '#9aa1ab' }}>—</span>;
  const s = status as ItemStatus;
  const c = STATUS_COLOR[s] ?? STATUS_COLOR.QUEUED;
  return (
    <span
      style={{
        display: 'inline-block',
        padding: '2px 8px',
        borderRadius: 999,
        background: c.bg,
        color: c.fg,
        fontWeight: 600,
        fontSize: 12,
        whiteSpace: 'nowrap',
      }}
    >
      {STATUS_LABEL[s] ?? s} <span style={{ opacity: 0.7, fontWeight: 400 }}>({s})</span>
    </span>
  );
}

const th: CSSProperties = {
  textAlign: 'left',
  padding: '8px 10px',
  borderBottom: '2px solid #d7dbe0',
  background: '#f6f7f9',
  position: 'sticky',
  top: 0,
  fontSize: 13,
  whiteSpace: 'nowrap',
};
const td: CSSProperties = {
  padding: '6px 10px',
  borderBottom: '1px solid #eceef1',
  fontSize: 13,
  verticalAlign: 'top',
};
const num: CSSProperties = { ...td, textAlign: 'right', fontVariantNumeric: 'tabular-nums' };

type SearchParams = Record<string, string | string[] | undefined>;

/** ข้อความผิดพลาดสำหรับผู้ใช้ · ไม่แสดงข้อความดิบของ upstream/NGINX (อาจมี HTML และเวอร์ชันซอฟต์แวร์) */
function friendlyError(raw: string): string {
  const m = /HTTP\s+(\d{3})/.exec(raw);
  const code = m ? Number(m[1]) : null;
  if (code === 502 || code === 503 || code === 504 || /^connect:|ECONNREFUSED|fetch failed|ENOTFOUND/i.test(raw))
    return 'บริการอ่านภาพไม่พร้อมชั่วคราว ระบบลองซ้ำครบแล้ว กรุณาส่งภาพนี้ใหม่ภายหลัง';
  if (/timeout|abort|lease expired/i.test(raw)) return 'บริการอ่านภาพตอบช้าเกินกำหนด กรุณาส่งภาพนี้ใหม่ภายหลัง';
  if (/^answer != raw/.test(raw)) return 'ผลที่อ่านได้ไม่สอดคล้องกัน กรุณาตรวจภาพแล้วส่งใหม่';
  if (/^file:/.test(raw)) return 'อ่านไฟล์ภาพที่ส่งมาไม่ได้ กรุณาส่งภาพใหม่';
  if (code !== null && code >= 500) return 'บริการอ่านภาพอ่านภาพนี้ไม่สำเร็จ กรุณาตรวจภาพแล้วส่งใหม่';
  if (code !== null) return `บริการอ่านภาพปฏิเสธคำขอ (รหัส ${code}) กรุณาส่งภาพนี้ใหม่`;
  return 'อ่านภาพไม่สำเร็จ กรุณาส่งภาพนี้ใหม่ภายหลัง';
}

export default async function ResultsPage(props: { searchParams?: Promise<SearchParams> }) {
  const sp: SearchParams = (await props.searchParams) ?? {};

  const user = await currentUser();
  if (!user) redirect('/login');
  if (user.role !== 'staff' && user.role !== 'reviewer') redirect('/login');

  const rows = await loadRows(user);
  const isReviewer = user.role === 'reviewer';

  const overrideId = first(sp.override);
  const dialogItem = isReviewer && overrideId ? await loadItem(overrideId, user) : null;
  const errCode = first(sp.err);
  const overrideError = errCode ? OVERRIDE_ERRORS[errCode] ?? OVERRIDE_ERRORS.db : '';
  const typedReason = first(sp.rs);
  const typedStatus = first(sp.st);
  const updatedId = first(sp.updated);
  const updatedRow = updatedId ? rows.find((r) => r.id === updatedId) : undefined;

  const counts = rows.reduce<Record<string, number>>((acc, r) => {
    acc[r.status] = (acc[r.status] ?? 0) + 1;
    return acc;
  }, {});

  const stamp = buildStamp();

  return (
    <div
      style={{
        fontFamily: '"Sarabun", "Noto Sans Thai", "Leelawadee UI", system-ui, sans-serif',
        color: '#1f2933',
        minHeight: '100vh',
        display: 'flex',
        flexDirection: 'column',
        background: '#fbfbfc',
      }}
    >
      <header
        style={{
          display: 'flex',
          alignItems: 'center',
          gap: 16,
          padding: '10px 20px',
          borderBottom: '1px solid #e1e4e8',
          background: '#ffffff',
          flexWrap: 'wrap',
        }}
      >
        <a href="/results" style={{ display: 'flex', alignItems: 'center', gap: 10, textDecoration: 'none', color: 'inherit' }}>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src="/logo.png" alt="โลโก้ BloodCount" width={40} height={40} data-testid="app-logo" />
          <strong style={{ fontSize: 18 }}>BloodCount</strong>
        </a>
        <nav style={{ display: 'flex', gap: 14, fontSize: 14 }}>
          {user.role === 'staff' && <a href="/submit">ส่งงาน</a>}
          <a href="/results" aria-current="page" style={{ fontWeight: 700 }}>
            ผลการนับ
          </a>
          {isReviewer && <a href="/report">รายงานรายวัน</a>}
        </nav>
        <div style={{ marginLeft: 'auto', display: 'flex', alignItems: 'center', gap: 12, fontSize: 13 }}>
          <span data-testid="current-user" data-role={user.role} data-unit={user.unit ?? ''}>
            {user.username} · {ROLE_LABEL[user.role]}
            {user.unit ? ` · ${UNIT_LABEL[user.unit] ?? user.unit}` : ' · ทุกหน่วยงาน'}
          </span>
          <form action={logoutAction}>
            <button type="submit" data-testid="logout" style={{ cursor: 'pointer' }}>
              ออกจากระบบ
            </button>
          </form>
        </div>
      </header>

      <main style={{ flex: 1, padding: '16px 20px' }}>
        <div style={{ display: 'flex', alignItems: 'baseline', gap: 16, flexWrap: 'wrap' }}>
          <h1 style={{ fontSize: 22, margin: '4px 0 8px' }}>ผลการนับเซลล์เม็ดเลือด</h1>
          <span data-testid="result-count" data-count={rows.length} style={{ fontSize: 14, color: '#52606d' }}>
            ทั้งหมด {rows.length.toLocaleString('th-TH')} รายการ
            {isReviewer ? ' (ทุกหน่วยงาน)' : user.unit ? ` (${UNIT_LABEL[user.unit] ?? user.unit})` : ''}
          </span>
          <a href="/results" data-testid="results-refresh" style={{ fontSize: 14 }}>
            โหลดผลล่าสุด
          </a>
        </div>

        <p style={{ fontSize: 13, color: '#52606d', margin: '0 0 12px' }}>
          {(['QUEUED', 'PROCESSING', 'OK', 'WARN', 'ALERT', 'INVALID', 'ERROR'] as ItemStatus[])
            .map((s) => `${STATUS_LABEL[s]} ${counts[s] ?? 0}`)
            .join(' · ')}
          {' · '}รายการใหม่อยู่บนสุด · ภาพที่ประมวลผลไม่สำเร็จ (ลองครบ 3 ครั้ง) ให้ส่งภาพนั้นใหม่ที่หน้าส่งงาน
        </p>

        {updatedRow && (
          <div
            role="status"
            data-testid="override-success"
            style={{ background: '#e3f5e8', color: '#1d6b35', padding: '8px 12px', borderRadius: 6, marginBottom: 12 }}
          >
            บันทึกการแก้ผลของ “{updatedRow.filename}” แล้ว: สถานะใหม่ {STATUS_LABEL[updatedRow.status]} · ผลเดิมของโมเดล{' '}
            {updatedRow.original_status ? STATUS_LABEL[updatedRow.original_status as ItemStatus] ?? updatedRow.original_status : '—'}
          </div>
        )}

        {rows.length === 0 ? (
          <p data-testid="results-empty" style={{ padding: 24, textAlign: 'center', color: '#52606d' }}>
            ยังไม่มีรายการ{user.role === 'staff' ? ' · เริ่มส่งภาพได้ที่หน้า ' : ''}
            {user.role === 'staff' && <a href="/submit">ส่งงาน</a>}
          </p>
        ) : (
          <div style={{ overflowX: 'auto', border: '1px solid #e1e4e8', borderRadius: 8, background: '#fff' }}>
            <table data-testid="results-table" style={{ borderCollapse: 'collapse', width: '100%' }}>
              <thead>
                <tr>
                  <th style={th}>ไฟล์</th>
                  <th style={th}>หน่วยงาน</th>
                  <th style={th}>ด่วน</th>
                  <th style={{ ...th, textAlign: 'right' }}>RBC</th>
                  <th style={{ ...th, textAlign: 'right' }}>WBC</th>
                  <th style={{ ...th, textAlign: 'right' }}>PLT</th>
                  <th style={th}>สถานะ</th>
                  <th style={th}>ผลเดิมของโมเดล</th>
                  <th style={{ ...th, textAlign: 'right' }}>ลำดับหยิบ</th>
                  <th style={{ ...th, textAlign: 'right' }}>ครั้งที่ส่ง</th>
                  <th style={th}>เครื่องนับ</th>
                  <th style={th}>Request ID</th>
                  <th style={th}>เวลารับ (ไทย)</th>
                  {isReviewer && <th style={th}>แก้ผล</th>}
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => {
                  const overridden = r.ov_reason !== null;
                  const highlight = r.id === updatedId;
                  return (
                    <tr
                      key={r.id}
                      id={`item-${r.id}`}
                      data-testid="result-row"
                      data-id={r.id}
                      data-item={r.filename}
                      data-unit={r.unit ?? ''}
                      data-urgent={r.urgent ? 'true' : 'false'}
                      data-status={r.status}
                      data-original-status={r.original_status ?? ''}
                      data-seq={r.seq ?? ''}
                      data-attempts={r.attempts}
                      data-upstream={r.upstream ?? ''}
                      data-request-id={r.request_id ?? ''}
                      data-rbc={r.rbc ?? ''}
                      data-wbc={r.wbc ?? ''}
                      data-plt={r.plt ?? ''}
                      data-overridden={overridden ? 'true' : 'false'}
                      style={highlight ? { background: '#f2fbf4' } : undefined}
                    >
                      <td style={{ ...td, fontFamily: 'ui-monospace, monospace', wordBreak: 'break-all' }}>{r.filename}</td>
                      <td style={td}>{r.unit ?? '—'}</td>
                      <td style={td}>
                        {r.urgent ? (
                          <span style={{ color: '#a3161a', fontWeight: 700 }}>ด่วน</span>
                        ) : (
                          <span style={{ color: '#52606d' }}>ปกติ</span>
                        )}
                      </td>
                      <td style={num}>{r.rbc ?? '—'}</td>
                      <td style={num}>{r.wbc ?? '—'}</td>
                      <td style={num}>{r.plt ?? '—'}</td>
                      <td style={td}>
                        <StatusBadge status={r.status} />
                        {overridden && (
                          <div style={{ fontSize: 11, color: '#52606d', marginTop: 3, maxWidth: 260 }}>
                            แก้โดย {r.ov_by} · {r.ov_at_bkk}
                            <br />
                            เหตุผล: {r.ov_reason}
                          </div>
                        )}
                        {r.status === 'ERROR' && r.last_error && (
                          <div style={{ fontSize: 11, color: '#52606d', marginTop: 3, maxWidth: 260 }}>
                            สาเหตุล่าสุด: {friendlyError(r.last_error)}
                          </div>
                        )}
                      </td>
                      <td style={td}>
                        <StatusBadge status={r.original_status} />
                      </td>
                      <td style={num}>{r.seq ?? '—'}</td>
                      <td style={num}>{r.attempts}</td>
                      <td style={{ ...td, fontFamily: 'ui-monospace, monospace' }}>{r.upstream ?? '—'}</td>
                      <td style={{ ...td, fontFamily: 'ui-monospace, monospace', fontSize: 11 }}>{r.request_id ?? '—'}</td>
                      <td style={{ ...td, whiteSpace: 'nowrap' }}>{r.created_bkk}</td>
                      {isReviewer && (
                        <td style={td}>
                          {OVERRIDABLE.includes(r.status) ? (
                            <a
                              href={`/results?override=${encodeURIComponent(r.id)}#override-dialog`}
                              role="button"
                              data-testid="override-open"
                              data-item={r.filename}
                              style={{
                                display: 'inline-block',
                                padding: '3px 10px',
                                border: '1px solid #9aa5b1',
                                borderRadius: 6,
                                textDecoration: 'none',
                                color: '#1f2933',
                                background: '#fff',
                                whiteSpace: 'nowrap',
                              }}
                            >
                              แก้ผล
                            </a>
                          ) : (
                            <span style={{ fontSize: 12, color: '#9aa1ab' }}>—</span>
                          )}
                        </td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </main>

      {isReviewer && overrideId && (
        <div
          style={{
            position: 'fixed',
            inset: 0,
            background: 'rgba(15, 23, 42, 0.45)',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            zIndex: 50,
          }}
        >
          <dialog
            open
            id="override-dialog"
            data-testid="override-dialog"
            aria-labelledby="override-title"
            style={{
              position: 'static',
              margin: 0,
              width: 'min(520px, 92vw)',
              border: 'none',
              borderRadius: 10,
              padding: 20,
              boxShadow: '0 12px 40px rgba(0,0,0,0.25)',
              background: '#fff',
              color: '#1f2933',
            }}
          >
            <h2 id="override-title" style={{ fontSize: 18, margin: '0 0 10px' }}>
              แก้ผลการนับ
            </h2>
            {dialogItem ? (
              <>
                <p style={{ fontSize: 13, margin: '0 0 12px', color: '#52606d', lineHeight: 1.6 }}>
                  ไฟล์ <code>{dialogItem.filename}</code> · หน่วยงาน {dialogItem.unit ?? '—'} · RBC {dialogItem.rbc ?? '—'} ·
                  WBC {dialogItem.wbc ?? '—'} · PLT {dialogItem.plt ?? '—'}
                  <br />
                  สถานะปัจจุบัน <StatusBadge status={dialogItem.status} /> · ผลเดิมของโมเดล{' '}
                  <StatusBadge status={dialogItem.original_status} />
                </p>
                <form action={overrideAction} style={{ display: 'grid', gap: 10 }}>
                  <input type="hidden" name="item_id" value={dialogItem.id} />
                  <label style={{ display: 'grid', gap: 4, fontSize: 14 }}>
                    สถานะใหม่
                    <select
                      name="status"
                      data-testid="override-status"
                      defaultValue={
                        (OVERRIDABLE as readonly string[]).includes(typedStatus) ? typedStatus : dialogItem.status
                      }
                      style={{ padding: 6, fontSize: 14 }}
                    >
                      {OVERRIDABLE.map((s) => (
                        <option key={s} value={s}>
                          {STATUS_LABEL[s]} ({s})
                        </option>
                      ))}
                    </select>
                  </label>
                  <label style={{ display: 'grid', gap: 4, fontSize: 14 }}>
                    เหตุผล (อย่างน้อย {REASON_MIN_CHARS} ตัวอักษร)
                    <textarea
                      name="reason"
                      data-testid="override-reason"
                      rows={3}
                      defaultValue={typedReason}
                      placeholder="เช่น ภาพไม่ชัด เกล็ดเลือดจับกลุ่ม"
                      style={{ padding: 6, fontSize: 14, fontFamily: 'inherit' }}
                    />
                  </label>
                  <p
                    data-testid="override-error"
                    role="alert"
                    aria-live="assertive"
                    style={{ color: '#a3161a', fontSize: 13, margin: 0, minHeight: 18 }}
                  >
                    {overrideError}
                  </p>
                  <div style={{ display: 'flex', gap: 10, justifyContent: 'flex-end' }}>
                    <a href="/results" data-testid="override-cancel" style={{ alignSelf: 'center', fontSize: 14 }}>
                      ยกเลิก
                    </a>
                    <button
                      type="submit"
                      data-testid="override-submit"
                      style={{
                        padding: '6px 16px',
                        background: '#b3261e',
                        color: '#fff',
                        border: 'none',
                        borderRadius: 6,
                        cursor: 'pointer',
                        fontSize: 14,
                      }}
                    >
                      บันทึกการแก้ผล
                    </button>
                  </div>
                </form>
              </>
            ) : (
              <>
                <p data-testid="override-error" role="alert" style={{ color: '#a3161a', fontSize: 14 }}>
                  {OVERRIDE_ERRORS.notfound}
                </p>
                <a href="/results">กลับไปหน้าผล</a>
              </>
            )}
          </dialog>
        </div>
      )}

      <footer
        data-testid="build-stamp"
        data-student-tag={stamp.tag}
        data-ai-mode={stamp.aiMode}
        data-commit={stamp.commit}
        data-utc={stamp.utc}
        {...(stamp.instance ? { 'data-instance': stamp.instance } : {})}
        style={{
          position: 'sticky',
          bottom: 0,
          padding: '6px 20px',
          fontSize: 12,
          fontFamily: 'ui-monospace, monospace',
          background: '#1f2933',
          color: '#e4e7eb',
          display: 'flex',
          gap: 14,
          flexWrap: 'wrap',
        }}
      >
        <span>{stamp.tag}</span>
        <span>AI_MODE={stamp.aiMode}</span>
        <span>commit {stamp.commit}</span>
        {stamp.instance && <span>instance {stamp.instance}</span>}
        <span>{stamp.utc}</span>
      </footer>
    </div>
  );
}
