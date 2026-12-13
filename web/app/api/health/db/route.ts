import { NextResponse } from 'next/server';
import { getDbPool } from '../../../../lib/db';

export const dynamic = 'force-dynamic';

export async function GET() {
  try {
    const pool = getDbPool();
    const infoRes = await pool.query(
      `SELECT 1 AS ok, current_database() AS database_name, current_user AS db_user, version() AS pg_version`
    );
    const tablesRes = await pool.query(
      `SELECT tablename FROM pg_tables WHERE schemaname = 'public' ORDER BY tablename`
    );

    const row = infoRes.rows[0] || {};
    return NextResponse.json({
      status: 'healthy',
      provider: 'Neon Lakebase Postgres',
      branch: process.env.NEON_BRANCH || 'production',
      branch_id: process.env.NEON_BRANCH_ID || null,
      database: row.database_name,
      pg_version: row.pg_version,
      tables: tablesRes.rows.map((r) => r.tablename),
      pooled: (process.env.DATABASE_URL || '').includes('-pooler'),
    });
  } catch (error: any) {
    return NextResponse.json(
      {
        status: 'unhealthy',
        provider: 'Neon Lakebase Postgres',
        error: error?.message || 'Database connection failed',
      },
      { status: 500 }
    );
  }
}
