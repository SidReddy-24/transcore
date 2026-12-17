"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";
import { authClient } from "@/lib/auth-client";

export default function AuthForm({ mode, callbackURL = "/dashboard" }: { mode: "login" | "register"; callbackURL?: string }) {
  const router = useRouter();
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(""); setMessage("");
    try {
      if (mode === "register") {
        const result = await authClient.signUp.email({ name, email, password, callbackURL });
        if (result.error) throw new Error(result.error.message || "Could not create account.");
        setMessage("Check your email and verify your address. Your access request will then appear as pending for TransCore admin approval.");
      } else {
        const result = await authClient.signIn.email({ email, password, callbackURL });
        if (result.error) throw new Error(result.error.message || "Could not log in.");
        router.push(callbackURL); router.refresh();
      }
    } catch (e) { setError(e instanceof Error ? e.message : "Authentication failed."); }
    finally { setBusy(false); }
  }

  return <form className="form" onSubmit={submit}>
    {mode === "register" && <label>Full name<input autoComplete="name" required value={name} onChange={(e) => setName(e.target.value)} /></label>}
    <label>Email<input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></label>
    <label>Password<input type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} minLength={8} maxLength={128} required value={password} onChange={(e) => setPassword(e.target.value)} /></label>
    <button disabled={busy}>{busy ? "Please wait…" : mode === "login" ? "Log in" : "Create account"}</button>
    {error && <div className="notice error" role="alert">{error}</div>}
    {message && <div className="notice" role="status">{message}</div>}
  </form>;
}
