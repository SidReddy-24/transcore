"use client";

import { useState } from "react";
import Link from "next/link";
import { authClient } from "@/lib/auth-client";

export default function ActivationKey({ machineId }: { machineId: string }) {
  const session = authClient.useSession();
  const [key, setKey] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const callback = `/activate?machine_id=${encodeURIComponent(machineId)}`;

  async function issue() {
    setBusy(true); setMessage(""); setError(""); setKey("");
    try {
      const response = await fetch("/api/licenses/issue", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ machineId }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.error || "Could not issue an activation key.");
      setKey(data.activationKey);
      setMessage(`This key is for this computer and expires ${new Date(data.expiresAt * 1000).toLocaleString()}. Copy it into TransCore.`);
    } catch (e) { setError(e instanceof Error ? e.message : "Could not issue an activation key."); }
    finally { setBusy(false); }
  }

  async function copy() {
    try { await navigator.clipboard.writeText(key); setMessage("Activation key copied. Paste it into the TransCore app."); }
    catch { setError("Clipboard access was blocked. Select and copy the full key manually."); }
  }

  if (session.isPending) return <p>Checking your account…</p>;
  if (!session.data) return <div className="form">
    <p>Log in or create an account. After email verification and admin approval, return here to get your key.</p>
    <div className="row"><Link href={`/login?callbackURL=${encodeURIComponent(callback)}`}><button>Log in</button></Link>
      <Link href={`/register?callbackURL=${encodeURIComponent(callback)}`}><button className="secondary">Create account</button></Link></div>
  </div>;

  return <div className="form">
    <p>Signed in as <b>{session.data.user.email}</b>.</p>
    <p><b>Computer ID</b><code className="machineCode">{machineId}</code></p>
    <p>Only enter the Computer ID shown by the TransCore app you plan to activate.</p>
    <button onClick={issue} disabled={busy || !/^[0-9A-F]{32}$/.test(machineId)}>{busy ? "Checking access…" : "Get activation key"}</button>
    {message && <div className="notice" role="status">{message}</div>}
    {error && <div className="notice error" role="alert">{error}</div>}
    {key && <><textarea className="activationKey" aria-label="Activation key" readOnly value={key} />
      <button className="secondary" onClick={copy}>Copy activation key</button></>}
  </div>;
}
