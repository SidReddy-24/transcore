import { createPrivateKey, randomUUID, sign } from "node:crypto";

function canonicalize(value: unknown): string {
  if (Array.isArray(value)) return `[${value.map(canonicalize).join(",")}]`;
  if (value && typeof value === "object") {
    const record = value as Record<string, unknown>;
    return `{${Object.keys(record).sort().map((key) => `${asciiJson(key)}:${canonicalize(record[key])}`).join(",")}}`;
  }
  return typeof value === "string" ? asciiJson(value) : JSON.stringify(value);
}

function asciiJson(value: string): string {
  return JSON.stringify(value).replace(/[\u007f-\uffff]/g, (char) =>
    `\\u${char.charCodeAt(0).toString(16).padStart(4, "0")}`,
  );
}

export function signOnlineLicense(input: {
  machineId: string;
  userId: string;
  email: string;
  expiresAt: number;
  trialDays: number;
}) {
  const privatePem = process.env.TRANSCORE_LICENSE_PRIVATE_KEY?.replace(/\\n/g, "\n");
  if (!privatePem) throw new Error("TRANSCORE_LICENSE_PRIVATE_KEY is not configured.");
  const payload = {
    product: "TransCore",
    license_id: `TC-ONLINE-${randomUUID().toUpperCase()}`,
    type: "online",
    machine_id: input.machineId,
    user_id: input.userId,
    email: input.email,
    trial_days: input.trialDays,
    issued_at: Math.floor(Date.now() / 1000),
    expires_at: input.expiresAt,
  };
  const bytes = Buffer.from(canonicalize(payload), "ascii");
  const signature = sign(null, bytes, createPrivateKey(privatePem));
  return {
    payload: bytes.toString("base64"),
    signature: signature.toString("base64"),
  };
}
