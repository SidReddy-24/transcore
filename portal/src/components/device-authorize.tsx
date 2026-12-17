"use client";

import { useState } from "react";
import { authClient } from "@/lib/auth-client";
import Link from "next/link";

export default function DeviceAuthorize({ userCode }: { userCode: string }) {
  const session = authClient.useSession();
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  async function authorize() {
    setBusy(true); setMessage(""); setError("");
    try {
      const response = await fetch("/api/desktop/approve", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ userCode }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Could not authorize this computer.");
      setMessage(`Computer authorized for ${data.email}. Return to TransCore; activation will finish automatically.`);
    } catch (e) { setError(e instanceof Error ? e.message : "Could not authorize this computer."); }
    finally { setBusy(false); }
  }
  if (session.isPending) return <div>Checking your account…</div>;
  if (!session.data) {
    const callback = `/device?user_code=${encodeURIComponent(userCode)}`;
    return <div className="form"><p>Log in or create an account to continue pairing this computer.</p><div className="row"><Link href={`/login?callbackURL=${encodeURIComponent(callback)}`}><button>Log in</button></Link><Link href={`/register?callbackURL=${encodeURIComponent(callback)}`}><button className="secondary">Create account</button></Link></div></div>;
  }
  return <div className="form"><p>Signed in as <b>{session.data.user.email}</b>. Confirm this code matches the one shown by TransCore.</p><div className="code">{userCode.match(/.{1,4}/g)?.join("-")}</div><button onClick={authorize} disabled={busy || !userCode}>{busy ? "Authorizing…" : "Authorize this computer"}</button>{message && <div className="notice">{message}</div>}{error && <div className="notice error">{error}</div>}</div>;
}
