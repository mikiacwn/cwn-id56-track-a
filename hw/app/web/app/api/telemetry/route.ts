import { NextRequest, NextResponse } from 'next/server';
import { userFromCookieValue, SESSION_COOKIE } from '../../../lib/session';
import { getTelemetry } from '../../../lib/dispatcher';
export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';
export async function GET(req: NextRequest) {
  const u = await userFromCookieValue(req.cookies.get(SESSION_COOKIE)?.value);
  if (!u) return NextResponse.json({ ok: false, error: 'AUTH' }, { status: 401 });
  if (u.role !== 'admin') return NextResponse.json({ ok: false, error: 'forbidden' }, { status: 403 });
  return NextResponse.json(await getTelemetry());
}
