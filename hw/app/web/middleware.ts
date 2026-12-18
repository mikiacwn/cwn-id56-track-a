import { NextRequest, NextResponse } from 'next/server';

const PUBLIC = ['/login', '/api/login', '/api/logout', '/api/health', '/api/test/', '/_next', '/logo.png', '/favicon'];

async function validSession(raw: string | undefined): Promise<boolean> {
  if (!raw) return false;
  const dot = raw.indexOf('.');
  if (dot <= 0) return false;
  const payload = raw.slice(0, dot);
  const secret = process.env.SESSION_SECRET || 'bloodcount-dev-session-secret';
  const key = await crypto.subtle.importKey('raw', new TextEncoder().encode(secret), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign']);
  const sig = new Uint8Array(await crypto.subtle.sign('HMAC', key, new TextEncoder().encode(payload)));
  const expected = btoa(String.fromCharCode(...sig)).replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '');
  if (expected !== raw.slice(dot + 1)) return false;
  try {
    const d = JSON.parse(atob(payload.replace(/-/g, '+').replace(/_/g, '/')));
    return !(typeof d.exp === 'number' && d.exp * 1000 < Date.now());
  } catch { return false; }
}

export async function middleware(req: NextRequest) {
  const p = req.nextUrl.pathname;
  if (p === '/' || PUBLIC.some((x) => p === x || p.startsWith(x.endsWith('/') ? x : x + '/'))) return NextResponse.next();
  if (await validSession(req.cookies.get('bc_session')?.value)) return NextResponse.next();
  if (p.startsWith('/api/')) return NextResponse.json({ ok: false, code: 'AUTH', error: 'กรุณาเข้าสู่ระบบ' }, { status: 401 });
  const host = req.headers.get('x-forwarded-host') || req.headers.get('host') || 'localhost:3430';
  return NextResponse.redirect(new URL('/login', `${req.headers.get('x-forwarded-proto') || 'http'}://${host}`));
}
export const config = { matcher: ['/((?!_next/static|_next/image).*)'] };
