import { Pool } from "pg";

const globalForDb = globalThis as unknown as { transcorePool?: Pool };

export const db = globalForDb.transcorePool ?? new Pool({
  connectionString: process.env.DATABASE_URL,
  max: 3,
  idleTimeoutMillis: 10_000,
  connectionTimeoutMillis: 10_000,
  allowExitOnIdle: true,
});

if (process.env.NODE_ENV !== "production") globalForDb.transcorePool = db;
