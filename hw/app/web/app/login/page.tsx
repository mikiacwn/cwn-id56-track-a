import { Shell } from '../../components/Shell';
export const dynamic = 'force-dynamic';
export default async function LoginPage({ searchParams }: { searchParams?: Promise<{ error?: string }> | { error?: string } }) {
  const sp = (await searchParams) ?? {};
  return (
    <Shell user={null} title="เข้าสู่ระบบ">
      <form action="/api/login" method="post" style={{ display: 'grid', gap: 10, maxWidth: 320 }}>
        <input data-testid="login-username" name="username" placeholder="ชื่อผู้ใช้" autoComplete="username" required />
        <input data-testid="login-password" name="password" type="password" placeholder="รหัสผ่าน" autoComplete="current-password" required />
        <button data-testid="login-submit" type="submit">เข้าสู่ระบบ</button>
        {sp.error && <p data-testid="login-error" role="alert" style={{ color: '#a3161a' }}>ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง</p>}
      </form>
    </Shell>
  );
}
