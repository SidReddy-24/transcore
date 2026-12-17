import { NextRequest, NextResponse } from "next/server";
import { db } from "@/lib/db";
import { sha256 } from "@/lib/desktop";
import { signOnlineLicense } from "@/lib/license";

export const runtime = "nodejs";

export async function POST(request: NextRequest) {
  const body = await request.json().catch(() => null) as null | { deviceCode?: string };
  const code = body?.deviceCode || "";
  if (code.length < 40 || code.length > 100) return NextResponse.json({ error: "Invalid device code." }, { status: 400 });
  const result = await db.query(
    `SELECT d.status, d.expires_at, d.license_envelope, d.id, d.machine_id, d.user_id,
            a.status AS access_status, a.trial_days, a.trial_expires_at, u.email
       FROM transcore_device_logins d
       LEFT JOIN transcore_customer_access a ON a.user_id = d.user_id
       LEFT JOIN "user" u ON u.id = d.user_id
      WHERE d.device_code_hash = $1`,
    [sha256(code)],
  );
  const row = result.rows[0];
  if (!row) return NextResponse.json({ status: "invalid" }, { status: 404 });
  if (new Date(row.expires_at).getTime() <= Date.now()) {
    await db.query(`UPDATE transcore_device_logins SET status = 'expired' WHERE device_code_hash = $1 AND status = 'pending'`, [sha256(code)]);
    return NextResponse.json({ status: "expired" });
  }
  if (row.status === "authorized" && row.license_envelope) {
    if (row.access_status !== "approved" || !row.trial_expires_at || new Date(row.trial_expires_at).getTime() <= Date.now()) {
      await db.query(`UPDATE transcore_device_logins SET status = 'denied' WHERE device_code_hash = $1`, [sha256(code)]);
      return NextResponse.json({ status: "denied" });
    }
    const license = signOnlineLicense({
      machineId: row.machine_id,
      userId: row.user_id,
      email: row.email,
      expiresAt: Math.floor(new Date(row.trial_expires_at).getTime() / 1000),
      trialDays: Number(row.trial_days),
    });
    await db.query(`UPDATE transcore_device_logins SET license_envelope = $2::jsonb WHERE id = $1`, [row.id, JSON.stringify(license)]);
    return NextResponse.json({ status: "authorized", license });
  }
  return NextResponse.json({ status: row.status });
}
