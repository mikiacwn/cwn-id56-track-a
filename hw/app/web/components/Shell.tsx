import type { ReactNode } from 'react';
import { buildStamp, type SessionUser } from '../lib/session';

export function Shell({ user, title, children }: { user: SessionUser | null; title: string; children: ReactNode }) {
  const s = buildStamp();
  return (
    <div style={{ fontFamily: 'system-ui, sans-serif', minHeight: '100vh', display: 'flex', flexDirection: 'column' }}>
      <header style={{ padding: '10px 20px', background: '#8b1a1a', color: '#fff', display: 'flex', gap: 16, alignItems: 'center' }}>
        <b>BloodCount</b>
        <nav style={{ display: 'flex', gap: 12 }}>
          {user?.role === 'staff' && <a style={{ color: '#fff' }} href="/submit">ส่งงาน</a>}
          {(user?.role === 'staff' || user?.role === 'reviewer') && <a style={{ color: '#fff' }} href="/results">ผล</a>}
          {user?.role === 'reviewer' && <a style={{ color: '#fff' }} href="/report">รายงาน</a>}
          {user?.role === 'admin' && <a style={{ color: '#fff' }} href="/telemetry">สถานะระบบ</a>}
        </nav>
        <span style={{ marginLeft: 'auto' }}>{user ? `${user.username} (${user.role})` : ''}</span>
        {user && (
          <form action="/api/logout" method="post"><button type="submit">ออกจากระบบ</button></form>
        )}
      </header>
      <main style={{ flex: 1, padding: 20 }}>
        <h1 style={{ marginTop: 0 }}>{title}</h1>
        {children}
      </main>
      <footer data-testid="build-stamp" data-student-tag={s.tag} data-ai-mode={s.aiMode} data-commit={s.commit} data-utc={s.utc}
        {...(s.instance ? { 'data-instance': s.instance } : {})}
        style={{ padding: '6px 20px', fontSize: 12, fontFamily: 'ui-monospace, monospace', background: '#1f2933', color: '#e4e7eb', display: 'flex', gap: 14 }}>
        <span>{s.tag}</span><span>AI_MODE={s.aiMode}</span><span>commit {s.commit}</span>
        {s.instance && <span>instance {s.instance}</span>}<span>{s.utc}</span>
      </footer>
    </div>
  );
}
