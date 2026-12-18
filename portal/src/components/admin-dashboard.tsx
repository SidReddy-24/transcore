"use client";

import { useEffect, useState } from "react";

type Customer = { id: string; name: string; email: string; email_verified: boolean; created_at: string; status: string; trial_days: number | null; trial_expires_at: string | null };
export default function AdminDashboard() {
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [days, setDays] = useState<Record<string, number>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  async function load() {
    const response = await fetch("/api/admin/customers", { cache: "no-store" });
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Could not load accounts.");
    setCustomers(data.customers);
  }
  useEffect(() => { load().catch((e) => setError(e.message)); }, []);
  async function change(customer: Customer, action: "approve" | "set_timer" | "deny" | "revoke") {
    setBusy(customer.id); setError("");
    try {
      const response = await fetch("/api/admin/customers", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ userId: customer.id, action, trialDays: days[customer.id] ?? 7 }) });
      const data = await response.json(); if (!response.ok) throw new Error(data.error || "Could not update access.");
      await load();
    } catch (e) { setError(e instanceof Error ? e.message : "Could not update access."); }
    finally { setBusy(""); }
  }
  return <section className="card"><h1>Customer licensing</h1><p>Set each account’s access timer in days. Approving or updating the timer starts a fresh term from now. The customer can then sign in on the activation website to get a key for their computer. A changed timer applies to newly issued keys; an existing offline key remains valid until its signed expiry.</p>{error && <div className="notice error">{error}</div>}<div className="tableHead"><span>Account</span><span>Status</span><span>Timer (days)</span><span>Action</span></div>{customers.map((customer) => <div className="customer" key={customer.id}>
    <span><b>{customer.name}</b><small>{customer.email}{customer.email_verified ? " · verified" : " · unverified"}</small>{customer.trial_expires_at && <small>Expires {new Date(customer.trial_expires_at).toLocaleString()}</small>}</span>
    <span>{customer.status}</span>
    <input aria-label={`Trial days for ${customer.email}`} type="number" min="1" max="365" value={days[customer.id] ?? customer.trial_days ?? 7} onChange={(e) => setDays({ ...days, [customer.id]: Number(e.target.value) })} />
    <div className="row">{customer.status === "approved" ? <><button disabled={busy === customer.id} onClick={() => change(customer, "set_timer")}>Update timer</button><button className="danger" disabled={busy === customer.id} onClick={() => change(customer, "revoke")}>Revoke</button></> : <button disabled={busy === customer.id || !customer.email_verified} onClick={() => change(customer, "approve")}>Approve & start</button>}<button className="secondary" disabled={busy === customer.id} onClick={() => change(customer, "deny")}>Deny</button></div>
  </div>)}</section>;
}
