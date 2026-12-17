"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { authClient } from "@/lib/auth-client";

type Account = { email: string; status: string; trialDays: number | null; trialExpiresAt: string | null };
export default function CustomerDashboard() {
  const session = authClient.useSession();
  const [account, setAccount] = useState<Account | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    if (!session.data) return;
    fetch("/api/account/status", { cache: "no-store" }).then(async (r) => {
      const data = await r.json(); if (!r.ok) throw new Error(data.error || "Could not load account."); setAccount(data);
    }).catch((e) => setError(e instanceof Error ? e.message : "Could not load account."));
  }, [session.data]);
  async function signOut() { await authClient.signOut(); window.location.assign("/"); }
  if (session.isPending || !session.data) return <div className="card">Checking your session… <Link href="/login">Log in</Link></div>;
  return <>
    <section className="card"><h1>Customer access</h1><p>Signed in as <b>{session.data.user.email}</b></p>
      {error && <div className="notice error">{error}</div>}
      {!account && !error && <p>Loading access status…</p>}
      {account?.status === "pending" && <div className="notice warn">Your account is pending TransCore admin approval. You can return here after approval to authorize the Windows app.</div>}
      {account?.status === "denied" && <div className="notice error">Access was not approved. Contact TransCore for help.</div>}
      {account?.status === "revoked" && <div className="notice error">Access was revoked. Contact TransCore for help.</div>}
      {account?.status === "approved" && account.trialExpiresAt && new Date(account.trialExpiresAt).getTime() > Date.now() && <div className="notice">Demo access: {account.trialDays} days. Expires {new Date(account.trialExpiresAt).toLocaleString()}.</div>}
      {account?.status === "approved" && account.trialExpiresAt && new Date(account.trialExpiresAt).getTime() <= Date.now() && <div className="notice error">The demo period has expired.</div>}
      <div className="row" style={{ marginTop: 20 }}><Link href="/device"><button>Authorize a Windows computer</button></Link><button className="secondary" onClick={signOut}>Log out</button></div>
    </section>
  </>;
}
