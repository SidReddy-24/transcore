import { NextRequest, NextResponse } from "next/server";
import { auth } from "@/lib/auth";
import { db } from "@/lib/db";
import { signOnlineLicense } from "@/lib/license";

export const runtime = "nodejs";

function sameOrigin(request: NextRequest) {
  const origin = request.headers.get("origin");
  const expected = process.env.NEXT_PUBLIC_APP_URL || process.env.BETTER_AUTH_URL;
  if (!origin || !expected) return false;
  try { return new URL(origin).origin === new URL(expected).origin; }
  catch { return false; }
}

export async function POST(request: NextRequest) {
  if (!sameOrigin(request)) return NextResponse.json({ error: "Origin check failed." }, { status: 403 });
  const session = await auth.api.getSession({ headers: request.headers });
  if (!session || !session.user.emailVerified) {
    return NextResponse.json({ error: "Verify your email and sign in before authorizing this computer." }, { status: 401 });
  }
  const body = await request.json().catch(() => null) as null | { userCode?: string };
  const userCode = body?.userCode?.trim().toUpperCase() || "";
  if (!/^[0-9A-F]{16}$/.test(userCode)) return NextResponse.json({ error: "Invalid or expired pairing code." }, { status: 400 });
  const accessResult = await db.query(
    `SELECT status, trial_days, trial_expires_at FROM transcore_customer_access WHERE user_id = $1`,
    [session.user.id],
  );
  const access = accessResult.rows[0];
  if (!access || access.status !== "approved") {
    return NextResponse.json({ error: access?.status === "denied" || access?.status === "revoked"
      ? "This account does not currently have access. Contact TransCore support."
      : "Your account is waiting for TransCore admin approval." }, { status: 403 });
  }
  const expiresAt = Math.floor(new Date(access.trial_expires_at).getTime() / 1000);
  if (!Number.isFinite(expiresAt) || expiresAt <= Math.floor(Date.now() / 1000)) {
    return NextResponse.json({ error: "The trial for this account has expired." }, { status: 403 });
  }
  const deviceResult = await db.query(
    `SELECT id, machine_id FROM transcore_device_logins
      WHERE user_code = $1 AND status = 'pending' AND expires_at > NOW()`, [userCode],
  );
  const device = deviceResult.rows[0];
  if (!device) return NextResponse.json({ error: "Pairing code is invalid or expired. Start login again in TransCore." }, { status: 404 });
  const license = signOnlineLicense({
    machineId: device.machine_id,
    userId: session.user.id,
    email: session.user.email,
    expiresAt,
    trialDays: Number(access.trial_days),
  });
  const update = await db.query(
    `UPDATE transcore_device_logins SET status = 'authorized', user_id = $2, license_envelope = $3::jsonb
      WHERE id = $1 AND status = 'pending' AND expires_at > NOW() RETURNING id`,
    [device.id, session.user.id, JSON.stringify(license)],
  );
  if (!update.rowCount) return NextResponse.json({ error: "This pairing request has already been used." }, { status: 409 });
  return NextResponse.json({ ok: true, email: session.user.email, expiresAt });
}
