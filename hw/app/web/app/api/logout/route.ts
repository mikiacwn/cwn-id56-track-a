import { NextRequest, NextResponse } from 'next/server';
import { SESSION_COOKIE } from '../../../lib/session';
export const dynamic = 'force-dynamic';
export async function POST(req: NextRequest) {
  const host = req.headers.get('x-forwarded-host') || req.headers.get('host') || 'localhost:3430';
  const res = NextResponse.redirect(new URL('/login', `${req.headers.get('x-forwarded-proto') || 'http'}://${host}`), 303);
  res.cookies.set(SESSION_COOKIE, '', { path: '/', maxAge: 0 });
  return res;
}
