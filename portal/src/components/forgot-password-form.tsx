"use client";

import { FormEvent, useState } from "react";
import { authClient } from "@/lib/auth-client";

export default function ForgotPasswordForm() {
  const [email, setEmail] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(""); setMessage("");
    try {
      const result = await authClient.requestPasswordReset({ email, redirectTo: `${window.location.origin}/reset-password` });
      if (result.error) throw new Error(result.error.message || "Could not send reset email.");
      setMessage("If the account exists, a password reset link will arrive by email.");
    } catch (e) { setError(e instanceof Error ? e.message : "Could not send reset email."); }
    finally { setBusy(false); }
  }
  return <form className="form" onSubmit={submit}><label>Email<input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></label><button disabled={busy}>{busy ? "Sending…" : "Send reset link"}</button>{message && <div className="notice">{message}</div>}{error && <div className="notice error">{error}</div>}</form>;
}
