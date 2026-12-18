import { NextRequest, NextResponse } from "next/server";
import { auth } from "@/lib/auth";
import { db } from "@/lib/db";
import { isPortalAdmin } from "@/lib/session";

export const runtime = "nodejs";

async function adminSession(request: NextRequest) {
  const session = await auth.api.getSession({ headers: request.headers });
  return session && isPortalAdmin(session.user.email) ? session : null;
}

function sameOrigin(request: NextRequest) {
  const origin = request.headers.get("origin");
  if (!origin) return true;
  const expected = process.env.NEXT_PUBLIC_APP_URL || process.env.BETTER_AUTH_URL;
  if (!expected) return false;
  try { return new URL(origin).origin === new URL(expected).origin; }
  catch { return false; }
}

export async function GET(request: NextRequest) {
  if (!await adminSession(request)) return NextResponse.json({ error: "Admin access required." }, { status: 403 });
  const result = await db.query(
    `SELECT u.id, u.name, u.email, u."emailVerified" AS email_verified, u."createdAt" AS created_at,
            COALESCE(a.status, 'pending') AS status, a.trial_days, a.trial_starts_at, a.trial_expires_at
       FROM "user" u LEFT JOIN transcore_customer_access a ON a.user_id = u.id
      ORDER BY u."createdAt" DESC LIMIT 1000`,
  );
  return NextResponse.json({ customers: result.rows });
}

export async function POST(request: NextRequest) {
  const admin = await adminSession(request);
  if (!admin) return NextResponse.json({ error: "Admin access required." }, { status: 403 });
  if (!sameOrigin(request)) return NextResponse.json({ error: "Origin check failed." }, { status: 403 });
  const body = await request.json().catch(() => null) as null | { userId?: string; action?: string; trialDays?: number };
  const userId = body?.userId?.trim();
  const action = body?.action;
  if (!userId || !["approve", "set_timer", "deny", "revoke"].includes(action || "")) {
    return NextResponse.json({ error: "Invalid account action." }, { status: 400 });
  }
  if (action === "approve" || action === "set_timer") {
    const days = Number(body?.trialDays);
    if (!Number.isInteger(days) || days < 1 || days > 365) {
      return NextResponse.json({ error: "Trial days must be between 1 and 365." }, { status: 400 });
    }
    const result = await db.query(`SELECT id FROM "user" WHERE id = $1`, [userId]);
    if (!result.rowCount) return NextResponse.json({ error: "Account not found." }, { status: 404 });
    await db.query(
      `INSERT INTO transcore_customer_access (user_id, status, trial_days, trial_starts_at, trial_expires_at, updated_by, updated_at)
       VALUES ($1, 'approved', $2, NOW(), NOW() + ($2::text || ' days')::interval, $3, NOW())
       ON CONFLICT (user_id) DO UPDATE SET status = 'approved', trial_days = EXCLUDED.trial_days,
         trial_starts_at = EXCLUDED.trial_starts_at, trial_expires_at = EXCLUDED.trial_expires_at,
         updated_by = EXCLUDED.updated_by, updated_at = NOW()`,
      [userId, days, admin.user.id],
    );
    return NextResponse.json({ ok: true, status: "approved", trialDays: days,
      message: action === "set_timer" ? "Timer updated. The new term starts now." : "Account approved and timer started." });
  }
  const status = action === "deny" ? "denied" : "revoked";
  const result = await db.query(
    `INSERT INTO transcore_customer_access (user_id, status, updated_by, updated_at)
     SELECT id, $2, $3, NOW() FROM "user" WHERE id = $1
     ON CONFLICT (user_id) DO UPDATE SET status = EXCLUDED.status, updated_by = EXCLUDED.updated_by,
       updated_at = NOW()`,
    [userId, status, admin.user.id],
  );
  if (!result.rowCount) return NextResponse.json({ error: "Account not found." }, { status: 404 });
  return NextResponse.json({ ok: true, status });
}
