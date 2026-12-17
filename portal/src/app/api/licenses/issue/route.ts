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
    return NextResponse.json({ error: "Verify your email and sign in before requesting an activation key." }, { status: 401 });
  }
  const body = await request.json().catch(() => null) as null | { machineId?: string };
  const machineId = body?.machineId?.trim().toUpperCase() || "";
  if (!/^[0-9A-F]{32}$/.test(machineId)) {
    return NextResponse.json({ error: "Enter the 32-character computer ID displayed in TransCore." }, { status: 400 });
  }
  const result = await db.query(
    `SELECT status, trial_days, trial_expires_at FROM transcore_customer_access WHERE user_id = $1`,
    [session.user.id],
  );
  const access = result.rows[0];
  if (!access || access.status !== "approved") {
    return NextResponse.json({ error: access?.status === "denied" || access?.status === "revoked"
      ? "This account does not currently have access. Contact TransCore support."
      : "Your account is waiting for TransCore admin approval." }, { status: 403 });
  }
  const expiresAt = Math.floor(new Date(access.trial_expires_at).getTime() / 1000);
  if (!Number.isFinite(expiresAt) || expiresAt <= Math.floor(Date.now() / 1000)) {
    return NextResponse.json({ error: "The demo period has expired." }, { status: 403 });
  }
  const activationKey = signOnlineLicense({
    machineId,
    userId: session.user.id,
    email: session.user.email,
    expiresAt,
    trialDays: Number(access.trial_days),
  });
  return NextResponse.json({ activationKey, expiresAt, trialDays: Number(access.trial_days) });
}
