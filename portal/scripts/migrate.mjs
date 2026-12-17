import { readdir, readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import pg from "pg";

const { Pool } = pg;
if (!process.env.DATABASE_URL) throw new Error("DATABASE_URL is required.");
const pool = new Pool({ connectionString: process.env.DATABASE_URL, max: 1, allowExitOnIdle: true });
const migrationsPath = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "../migrations");
try {
  await pool.query(`CREATE TABLE IF NOT EXISTS transcore_schema_migrations (
    name TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT NOW())`);
  const files = (await readdir(migrationsPath)).filter((name) => name.endsWith(".sql")).sort();
  for (const name of files) {
    const existing = await pool.query("SELECT 1 FROM transcore_schema_migrations WHERE name = $1", [name]);
    if (existing.rowCount) continue;
    const sql = await readFile(path.join(migrationsPath, name), "utf8");
    const client = await pool.connect();
    try {
      await client.query("BEGIN");
      await client.query(sql);
      await client.query("INSERT INTO transcore_schema_migrations (name) VALUES ($1)", [name]);
      await client.query("COMMIT");
      console.log(`Applied ${name}`);
    } catch (error) {
      await client.query("ROLLBACK");
      throw error;
    } finally { client.release(); }
  }
} finally { await pool.end(); }
