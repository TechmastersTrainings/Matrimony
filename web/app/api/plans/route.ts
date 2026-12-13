import { NextResponse } from 'next/server';
import { getDbPool } from '../../../lib/db';

export const dynamic = 'force-dynamic';

export async function GET() {
  try {
    const pool = getDbPool();
    const result = await pool.query(
      `SELECT id, plan_code, name, price_inr, duration_days, contact_reveals_limit, features, is_active
       FROM subscription_plans
       WHERE is_active = TRUE
       ORDER BY price_inr ASC`
    );

    return NextResponse.json({
      success: true,
      source: 'neon-postgres',
      plans: result.rows,
    });
  } catch (error: any) {
    return NextResponse.json(
      {
        success: false,
        error: error?.message || 'Failed to fetch subscription plans from Neon Postgres',
      },
      { status: 500 }
    );
  }
}
