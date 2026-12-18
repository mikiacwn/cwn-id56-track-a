import { appPool } from './session';
import { summarizeDay } from './rules';

export interface ReportRow {
  date: string; unit: string; total: number; ok: number; warn: number; alert: number; invalid: number; error: number;
  okRate: string; alertColor: 'red' | 'none';
}

export function todayBangkok(): string {
  return new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Bangkok' }).format(new Date());
}
export const isDate = (s: string | null | undefined): s is string => !!s && /^\d{4}-\d{2}-\d{2}$/.test(s) && !Number.isNaN(Date.parse(s));

export async function loadReport(date: string): Promise<ReportRow[]> {
  const { rows } = await appPool().query<Record<string, string | number>>(
    `SELECT u.unit,
            count(*) FILTER (WHERE i.status = 'OK')::int AS ok,
            count(*) FILTER (WHERE i.status = 'WARN')::int AS warn,
            count(*) FILTER (WHERE i.status = 'ALERT')::int AS alert,
            count(*) FILTER (WHERE i.status = 'INVALID')::int AS invalid,
            count(*) FILTER (WHERE i.status = 'ERROR')::int AS error
       FROM (VALUES ('U1'),('U2')) AS u(unit)
       LEFT JOIN items i ON i.unit = u.unit
        AND (i.created_at AT TIME ZONE 'Asia/Bangkok')::date = $1::date
      GROUP BY u.unit ORDER BY u.unit`, [date]);
  return rows.map((r) => {
    const c = { ok: Number(r.ok), warn: Number(r.warn), alert: Number(r.alert), invalid: Number(r.invalid), error: Number(r.error) };
    const s = summarizeDay(c);
    return { date, unit: String(r.unit), total: s.total, ...c, okRate: s.okRate, alertColor: s.alert };
  });
}

export function toCsv(rows: ReportRow[]): string {
  const head = 'date,unit,total,ok,warn,alert,invalid,error,ok_rate';
  return [head, ...rows.map((r) => [r.date, r.unit, r.total, r.ok, r.warn, r.alert, r.invalid, r.error, r.okRate].join(','))].join('\r\n') + '\r\n';
}
