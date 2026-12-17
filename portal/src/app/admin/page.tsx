import Link from "next/link";
import { redirect } from "next/navigation";
import AdminDashboard from "@/components/admin-dashboard";
import { getSession, isPortalAdmin } from "@/lib/session";

export default async function AdminPage() {
  const session = await getSession();
  if (!session) redirect("/login?callbackURL=/admin");
  if (!isPortalAdmin(session.user.email)) redirect("/dashboard");
  return <main className="shell"><header className="topbar"><Link className="brand" href="/">TransCore Admin</Link><Link href="/dashboard">Customer portal</Link></header><AdminDashboard /></main>;
}
