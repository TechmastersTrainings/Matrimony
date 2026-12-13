import fs from 'node:fs';
import path from 'node:path';
import { Pool } from 'pg';
import { attachDatabasePool } from '@vercel/functions';
import { parseEnv } from '@neon/env';
import neonConfig from '../../neon';

declare global {
  // eslint-disable-next-line no-var
  var __neonPgPool: Pool | undefined;
}

function hydrateRootEnvFallback() {
  if (process.env.DATABASE_URL) return;
  const candidateFiles = [
    path.resolve(process.cwd(), '.env.local'),
    path.resolve(process.cwd(), '..', '.env.local'),
    path.resolve(process.cwd(), '..', '.env'),
  ];
  for (const filePath of candidateFiles) {
    try {
      if (!fs.existsSync(filePath)) continue;
      const lines = fs.readFileSync(filePath, 'utf8').split(/\r?\n/);
      for (const line of lines) {
        const trimmed = line.trim();
        if (!trimmed || trimmed.startsWith('#')) continue;
        const eqIdx = trimmed.indexOf('=');
        if (eqIdx === -1) continue;
        const key = trimmed.slice(0, eqIdx).trim();
        let value = trimmed.slice(eqIdx + 1).trim();
        if (
          (value.startsWith('"') && value.endsWith('"')) ||
          (value.startsWith("'") && value.endsWith("'"))
        ) {
          value = value.slice(1, -1);
        }
        if (!process.env[key]) {
          process.env[key] = value;
        }
      }
      if (process.env.DATABASE_URL) break;
    } catch {
      // Ignore fallback read errors cleanly
    }
  }
}

export function getNeonPostgresUrl(): string {
  hydrateRootEnvFallback();
  const { postgres } = parseEnv(neonConfig, ['DATABASE_URL']);
  return postgres.databaseUrl;
}

/**
 * Returns a shared node-postgres Pool configured for Neon Lakebase Postgres
 * on Next.js / Vercel Fluid compute using the pooled (-pooler) DATABASE_URL.
 */
export function getDbPool(): Pool {
  if (!globalThis.__neonPgPool) {
    const connectionString = getNeonPostgresUrl();
    const pool = new Pool({
      connectionString,
      max: 10,
      idleTimeoutMillis: 30000,
      connectionTimeoutMillis: 10000,
      ssl: connectionString.includes('sslmode=require')
        ? { rejectUnauthorized: false }
        : undefined,
    });
    attachDatabasePool(pool);
    globalThis.__neonPgPool = pool;
  }
  return globalThis.__neonPgPool;
}
