import { NextRequest, NextResponse } from "next/server";
import { auth } from "@/lib/auth";
import { db } from "@/lib/db";

export const runtime = "nodejs";

export async function GET(request: NextRequest) {
  const session = await auth.api.getSession({ headers: request.headers });
  if (!session) return NextResponse.json({ error: "Sign in required." }, { status: 401 });
  const result = await db.query(
    `SELECT status, trial_days, trial_starts_at, trial_expires_at
       FROM transcore_customer_access WHERE user_id = $1`,
    [session.user.id],
  );
  const access = result.rows[0];
  return NextResponse.json({
    email: session.user.email,
    status: access?.status ?? "pending",
    trialDays: access?.trial_days ?? null,
    trialStartsAt: access?.trial_starts_at ?? null,
    trialExpiresAt: access?.trial_expires_at ?? null,
  });
}
