import Link from "next/link";
import { redirect } from "next/navigation";
import CustomerDashboard from "@/components/dashboard";
import { getSession } from "@/lib/session";

export default async function DashboardPage() {
  const session = await getSession();
  if (!session) redirect("/login?callbackURL=/dashboard");
  return <main className="shell"><header className="topbar"><Link className="brand" href="/">TransCore</Link><Link href="/dashboard">My account</Link></header><CustomerDashboard /></main>;
}
