import { createHash, randomBytes, randomUUID } from "node:crypto";
import { db } from "@/lib/db";

export function sha256(value: string) {
  return createHash("sha256").update(value, "utf8").digest("hex");
}

export function newDeviceCode() {
  return randomBytes(32).toString("base64url");
}

export function newUserCode() {
  // 60 random bits; entered only once in the browser to pair the Windows app.
  return randomBytes(8).toString("hex").toUpperCase();
}

export async function createDeviceRequest(input: {
  code: string;
  userCode: string;
  machineId: string;
  deviceName: string;
}) {
  await db.query(
    `INSERT INTO transcore_device_logins
       (id, device_code_hash, user_code, machine_id, device_name, status, expires_at)
     VALUES ($1, $2, $3, $4, $5, 'pending', NOW() + INTERVAL '10 minutes')`,
    [randomUUID(), sha256(input.code), input.userCode, input.machineId, input.deviceName.slice(0, 100)],
  );
}
