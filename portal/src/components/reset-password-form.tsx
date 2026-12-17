"use client";

import { FormEvent, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { authClient } from "@/lib/auth-client";

export default function ResetPasswordForm() {
  const router = useRouter();
  const params = useSearchParams();
  const token = params.get("token") || "";
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      if (!token) throw new Error("This reset link is missing or expired. Request a new one.");
      const result = await authClient.resetPassword({ newPassword: password, token });
      if (result.error) throw new Error(result.error.message || "Could not reset password.");
      router.push("/login");
    } catch (e) { setError(e instanceof Error ? e.message : "Could not reset password."); }
    finally { setBusy(false); }
  }
  return <form className="form" onSubmit={submit}><label>New password<input type="password" minLength={8} maxLength={128} autoComplete="new-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></label><button disabled={busy}>{busy ? "Saving…" : "Reset password"}</button>{error && <div className="notice error">{error}</div>}</form>;
}
