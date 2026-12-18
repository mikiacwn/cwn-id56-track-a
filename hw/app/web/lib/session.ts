import { createHmac, timingSafeEqual } from 'node:crypto';
import { readFileSync } from 'node:fs';
import { cookies } from 'next/headers';
import { Pool } from 'pg';

export const SESSION_COOKIE = 'bc_session';
const DEFAULT_SECRET = 'bloodcount-dev-session-secret';
export type Role = 'staff' | 'reviewer' | 'admin';
export interface SessionUser { id: number; username: string; role: Role; unit: string | null }

const g = globalThis as unknown as { __bcAppPool?: Pool };
export function appPool(): Pool {
  if (!g.__bcAppPool) g.__bcAppPool = new Pool({ connectionString: process.env.DATABASE_URL, max: 8 });
  return g.__bcAppPool;
}

const secret = () => process.env.SESSION_SECRET || DEFAULT_SECRET;

export function signSession(uid: number, role: Role, unit: string | null, ttlSec = 8 * 3600): string {
  const payload = Buffer.from(JSON.stringify({ uid, role, unit, exp: Math.floor(Date.now() / 1000) + ttlSec })).toString('base64url');
  const sig = createHmac('sha256', secret()).update(payload).digest('base64url');
  return `${payload}.${sig}`;
}

export function verifySession(raw: string | undefined): number | null {
  if (!raw) return null;
  const dot = raw.indexOf('.');
  if (dot <= 0) return null;
  const payload = raw.slice(0, dot);
  const given = Buffer.from(raw.slice(dot + 1), 'base64url');
  const expected = createHmac('sha256', secret()).update(payload).digest();
  if (given.length !== expected.length || !timingSafeEqual(given, expected)) return null;
  try {
    const d = JSON.parse(Buffer.from(payload, 'base64url').toString('utf8'));
    if (typeof d.exp === 'number' && d.exp * 1000 < Date.now()) return null;
    const uid = Number(d.uid);
    return Number.isInteger(uid) && uid > 0 ? uid : null;
  } catch { return null; }
}

export async function userFromCookieValue(raw: string | undefined): Promise<SessionUser | null> {
  const uid = verifySession(raw);
  if (uid === null) return null;
  const { rows } = await appPool().query<SessionUser>('SELECT id, username, role, unit FROM users WHERE id = $1', [uid]);
  return rows[0] ?? null;
}

export async function currentUser(): Promise<SessionUser | null> {
  const jar = await cookies();
  return userFromCookieValue(jar.get(SESSION_COOKIE)?.value);
}

export function testApiAllowed(req: Request): boolean {
  return process.env.ENABLE_TEST_API === '1' && req.headers.get('x-test-key') === (process.env.TEST_KEY || 'hw-test-key');
}

/** รหัส commit แบบสั้นของ repository: ค่าจาก env ก่อน ถ้าไม่มีอ่านจาก .git ที่ mount ไว้ที่ GIT_DIR (ค่าเริ่มต้น /repo-git) */
export function gitCommit(): string {
  const env = process.env;
  const fromEnv = env.GIT_COMMIT || env.COMMIT_SHA || env.SOURCE_COMMIT;
  if (fromEnv && fromEnv !== 'nogit') return fromEnv.slice(0, 7);
  const dir = env.GIT_DIR || '/repo-git';
  try {
    const head = readFileSync(`${dir}/HEAD`, 'utf8').trim();
    if (!head.startsWith('ref: ')) return head.slice(0, 7);
    const ref = head.slice(5);
    try {
      return readFileSync(`${dir}/${ref}`, 'utf8').trim().slice(0, 7);
    } catch {
      const line = readFileSync(`${dir}/packed-refs`, 'utf8').split('\n').find((l) => l.endsWith(` ${ref}`));
      if (line) return line.slice(0, 7);
    }
  } catch {
    /* ไม่มี .git ให้อ่าน */
  }
  return 'nogit';
}

export function buildStamp() {
  const env = process.env;
  const aiMode = env.AI_MODE || 'mock';
  const commit = gitCommit();
  const instance = aiMode === 'gpu' ? env.VAST_INSTANCE_ID || env.CONTAINER_ID || 'unknown-instance' : null;
  return { tag: env.STUDENT_TAG || 'hw-56a-3725t0', aiMode, commit, instance, utc: new Date().toISOString().replace(/\.\d{3}Z$/, 'Z') };
}
