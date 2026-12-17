import { NextRequest, NextResponse } from "next/server";
import { createDeviceRequest, newDeviceCode, newUserCode } from "@/lib/desktop";

export const runtime = "nodejs";

export async function POST(request: NextRequest) {
  const body = await request.json().catch(() => null) as null | { machineId?: string; deviceName?: string };
  const machineId = body?.machineId?.trim().toUpperCase() || "";
  if (!/^[0-9A-F]{32}$/.test(machineId)) {
    return NextResponse.json({ error: "Invalid machine identifier." }, { status: 400 });
  }
  const baseURL = process.env.NEXT_PUBLIC_APP_URL || process.env.BETTER_AUTH_URL;
  if (!baseURL) return NextResponse.json({ error: "Portal URL is not configured." }, { status: 503 });
  const origin = new URL(baseURL);
  if (origin.protocol !== "https:" && origin.hostname !== "localhost") {
    return NextResponse.json({ error: "The production portal must use HTTPS." }, { status: 503 });
  }
  const code = newDeviceCode();
  const userCode = newUserCode();
  await createDeviceRequest({
    code, userCode, machineId,
    deviceName: String(body?.deviceName || "Windows computer"),
  });
  return NextResponse.json({
    deviceCode: code,
    verificationUri: `${origin.origin}/device?user_code=${userCode}`,
    expiresIn: 600,
    pollInterval: 3,
  });
}
