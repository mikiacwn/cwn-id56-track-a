import { NextRequest, NextResponse } from 'next/server';
import { appPool, signSession, SESSION_COOKIE, type Role } from '../../../lib/session';
export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';

export async function POST(req: NextRequest) {
  const ct = req.headers.get('content-type') || '';
  let username = '', password = '';
  const isJson = ct.includes('application/json');
  if (isJson) {
    const b = await req.json().catch(() => ({}));
    username = String(b.username ?? ''); password = String(b.password ?? '');
  } else {
    const f = await req.formData().catch(() => null);
    username = String(f?.get('username') ?? ''); password = String(f?.get('password') ?? '');
  }
  const { rows } = await appPool().query<{ id: number; role: Role; unit: string | null }>(
    'SELECT id, role, unit FROM users WHERE username = $1 AND password_hash = crypt($2, password_hash)', [username, password]);
  const u = rows[0];
  if (!u) {
    if (isJson) return NextResponse.json({ ok: false, error: 'ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง' }, { status: 401 });
    return NextResponse.redirect(new URL('/login?error=1', publicOrigin(req)), 303);
  }
  const dest = u.role === 'admin' ? '/telemetry' : u.role === 'reviewer' ? '/results' : '/submit';
  const res = isJson ? NextResponse.json({ ok: true, role: u.role, redirect: dest }) : NextResponse.redirect(new URL(dest, publicOrigin(req)), 303);
  res.cookies.set(SESSION_COOKIE, signSession(u.id, u.role, u.unit), { httpOnly: true, sameSite: 'lax', path: '/', maxAge: 8 * 3600 });
  return res;
}

function publicOrigin(req: NextRequest): string {
  const host = req.headers.get('x-forwarded-host') || req.headers.get('host') || 'localhost:3430';
  const proto = req.headers.get('x-forwarded-proto') || 'http';
  return `${proto}://${host}`;
}
