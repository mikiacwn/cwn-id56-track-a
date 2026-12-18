import { NextResponse } from 'next/server';
import { appPool } from '../../../lib/session';
import { ensureDispatcherStarted } from '../../../lib/dispatcher';
export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';
export async function GET() {
  try {
    await appPool().query('SELECT 1');
    ensureDispatcherStarted();
    return NextResponse.json({ status: 'ok' });
  } catch (e) {
    return NextResponse.json({ status: 'error', error: String((e as Error).message) }, { status: 503 });
  }
}
