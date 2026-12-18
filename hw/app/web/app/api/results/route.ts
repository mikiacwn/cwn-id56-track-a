import { NextRequest, NextResponse } from 'next/server';
import { appPool, userFromCookieValue, SESSION_COOKIE } from '../../../lib/session';
export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';
export async function GET(req: NextRequest) {
  const u = await userFromCookieValue(req.cookies.get(SESSION_COOKIE)?.value);
  if (!u) return NextResponse.json({ ok: false, error: 'AUTH' }, { status: 401 });
  if (u.role === 'admin') return NextResponse.json({ ok: false, error: 'forbidden' }, { status: 403 });
  const where = u.role === 'staff' ? 'WHERE unit = $1' : 'WHERE $1::text IS NULL OR true';
  const { rows } = await appPool().query(
    `SELECT id, filename, unit, urgent, status, original_status, seq, attempts, upstream, request_id, rbc, wbc, plt
       FROM items ${where} ORDER BY created_at DESC, enqueue_order DESC`, [u.role === 'staff' ? u.unit : null]);
  return NextResponse.json({ ok: true, items: rows });
}
