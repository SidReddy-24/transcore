import Link from "next/link";
import ActivationKey from "@/components/activation-key";

export default async function ActivatePage({ searchParams }: { searchParams: Promise<{ machine_id?: string }> }) {
  const params = await searchParams;
  const machineId = (params.machine_id || "").trim().toUpperCase();
  const valid = /^[0-9A-F]{32}$/.test(machineId);
  return <main className="shell"><header className="topbar"><Link className="brand" href="/">TransCore</Link><Link href="/dashboard">My account</Link></header>
    <section className="card narrow"><h1>Get a TransCore activation key</h1>
      <p>Sign in with your customer account. After TransCore admin approval, generate a key and paste it into the app.</p>
      {valid ? <ActivationKey machineId={machineId} /> : <div className="notice error">The computer ID is missing or invalid. Open this page using the button in the TransCore app, or enter the ID in your account dashboard.</div>}
    </section>
  </main>;
}
