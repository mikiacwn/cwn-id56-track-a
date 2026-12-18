import { NextRequest, NextResponse } from 'next/server';
import { testApiAllowed } from '../../../../lib/session';
import { resetDispatcherData } from '../../../../lib/dispatcher';
export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';
export async function POST(req: NextRequest) {
  if (!testApiAllowed(req)) return NextResponse.json({ ok: false, error: 'forbidden' }, { status: 403 });
  await resetDispatcherData();
  return NextResponse.json({ ok: true });
}
