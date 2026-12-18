import { NextRequest, NextResponse } from 'next/server';
import { userFromCookieValue, SESSION_COOKIE } from '../../../lib/session';
import { loadReport, toCsv, todayBangkok, isDate } from '../../../lib/report';
export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';
export async function GET(req: NextRequest) {
  const u = await userFromCookieValue(req.cookies.get(SESSION_COOKIE)?.value);
  if (!u) return NextResponse.json({ ok: false, error: 'AUTH' }, { status: 401 });
  if (u.role !== 'reviewer') return NextResponse.json({ ok: false, error: 'forbidden' }, { status: 403 });
  const d = req.nextUrl.searchParams.get('date');
  const date = isDate(d) ? d : todayBangkok();
  const rows = await loadReport(date);
  if (req.nextUrl.searchParams.get('format') === 'csv') {
    return new NextResponse(toCsv(rows), { headers: { 'content-type': 'text/csv; charset=utf-8', 'content-disposition': `attachment; filename="report-${date}.csv"` } });
  }
  return NextResponse.json({ ok: true, date, rows });
}
