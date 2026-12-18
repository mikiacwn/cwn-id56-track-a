import { redirect } from 'next/navigation';
import { Shell } from '../../components/Shell';
import { currentUser } from '../../lib/session';
import { loadReport, todayBangkok, isDate } from '../../lib/report';
export const runtime = 'nodejs';
export const dynamic = 'force-dynamic';
export default async function ReportPage({ searchParams }: { searchParams?: Promise<{ date?: string }> | { date?: string } }) {
  const u = await currentUser();
  if (!u || u.role !== 'reviewer') redirect('/login');
  const sp = (await searchParams) ?? {};
  const date = isDate(sp.date) ? sp.date : todayBangkok();
  const rows = await loadReport(date);
  return (
    <Shell user={u} title="รายงานรายวัน">
      <form method="get" style={{ display: 'flex', gap: 8, marginBottom: 12 }}>
        <input data-testid="report-date" type="date" name="date" defaultValue={date} />
        <button type="submit">ดูรายงาน</button>
        <a data-testid="report-export-csv" href={`/api/report?format=csv&date=${date}`} download>ดาวน์โหลด CSV</a>
      </form>
      <table border={1} cellPadding={6} style={{ borderCollapse: 'collapse' }}>
        <thead><tr><th>หน่วย</th><th>รวม</th><th>OK</th><th>WARN</th><th>ALERT</th><th>INVALID</th><th>ERROR</th><th>อัตราปกติ</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.unit} data-testid="report-row" data-unit={r.unit} data-ok-rate={r.okRate} data-alert={r.alertColor}
              data-total={r.total} data-n-ok={r.ok} data-n-warn={r.warn} data-n-alert={r.alert} data-n-invalid={r.invalid} data-n-error={r.error}>
              <td>{r.unit}</td><td>{r.total}</td><td>{r.ok}</td><td>{r.warn}</td><td>{r.alert}</td><td>{r.invalid}</td><td>{r.error}</td>
              <td style={r.alertColor === 'red' ? { color: '#fff', background: '#c0262b' } : undefined}>{r.okRate}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Shell>
  );
}
