import { NextRequest, NextResponse } from 'next/server';
import { testApiAllowed } from '../../../../lib/session';
import { setPaused } from '../../../../lib/dispatcher';
export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';
export async function POST(req: NextRequest) {
  if (!testApiAllowed(req)) return NextResponse.json({ ok: false, error: 'forbidden' }, { status: 403 });
  const b = await req.json().catch(() => null);
  if (!b || typeof b.paused !== 'boolean') return NextResponse.json({ ok: false, error: 'paused must be boolean' }, { status: 400 });
  await setPaused(b.paused);
  return NextResponse.json({ ok: true, paused: b.paused });
}
