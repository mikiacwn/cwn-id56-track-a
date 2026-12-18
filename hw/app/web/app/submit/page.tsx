import { redirect } from 'next/navigation';
import { Shell } from '../../components/Shell';
import { currentUser } from '../../lib/session';
import SubmitForm from './SubmitForm';
export const dynamic = 'force-dynamic';
export default async function SubmitPage() {
  const u = await currentUser();
  if (!u || u.role !== 'staff') redirect('/login');
  return (<Shell user={u} title="ส่งงาน"><SubmitForm /></Shell>);
}
