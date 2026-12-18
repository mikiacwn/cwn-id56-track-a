import { redirect } from 'next/navigation';
import { Shell } from '../../components/Shell';
import { currentUser } from '../../lib/session';
import { getTelemetry, ensureDispatcherStarted } from '../../lib/dispatcher';
export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';
export default async function TelemetryPage() {
  const u = await currentUser();
  if (!u || u.role !== 'admin') redirect('/login');
  ensureDispatcherStarted();
  const t = await getTelemetry();
  return (
    <Shell user={u} title="สถานะระบบ">
      <meta httpEquiv="refresh" content="3" />
      <p>งานค้าง: <b data-testid="telemetry-pending">{t.pending}</b></p>
      <table border={1} cellPadding={6} style={{ borderCollapse: 'collapse' }}>
        <thead><tr><th>upstream</th><th>สถานะ</th><th>จำนวนคำตอบ</th></tr></thead>
        <tbody>
          {t.upstreams.map((r) => (
            <tr key={r.upstream} data-testid="upstream-row" data-upstream={r.upstream} data-state={r.state} data-count={r.count}>
              <td>{r.upstream}</td><td>{r.state}</td><td>{r.count}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Shell>
  );
}
