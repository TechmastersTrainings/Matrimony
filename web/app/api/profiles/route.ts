import { NextRequest, NextResponse } from 'next/server';
import { getDbPool } from '../../../lib/db';

export const dynamic = 'force-dynamic';

export async function GET(request: NextRequest) {
  try {
    const { searchParams } = new URL(request.url);
    const limitParam = parseInt(searchParams.get('limit') || '12', 10);
    const offsetParam = parseInt(searchParams.get('offset') || '0', 10);
    const limit = Number.isFinite(limitParam) ? Math.min(Math.max(limitParam, 1), 50) : 12;
    const offset = Number.isFinite(offsetParam) ? Math.max(offsetParam, 0) : 0;

    const denomination = searchParams.get('denomination');
    const gender = searchParams.get('gender');

    const conditions: string[] = [];
    const params: any[] = [];

    if (denomination) {
      params.push(denomination.toUpperCase());
      conditions.push(`UPPER(denomination) = $${params.length}`);
    }
    if (gender) {
      params.push(gender.toUpperCase());
      conditions.push(`UPPER(gender) = $${params.length}`);
    }

    const whereClause = conditions.length > 0 ? `WHERE ${conditions.join(' AND ')}` : '';
    params.push(limit, offset);

    const pool = getDbPool();
    const result = await pool.query(
      `SELECT id, first_name, LEFT(last_name, 1) AS last_initial, gender, age, height_cm,
              denomination, mother_tongue, highest_education, city, district, state,
              profile_created_by, status
       FROM profiles
       ${whereClause}
       ORDER BY id DESC
       LIMIT $${params.length - 1} OFFSET $${params.length}`,
      params
    );

    return NextResponse.json({
      success: true,
      source: 'neon-postgres',
      count: result.rowCount,
      profiles: result.rows,
    });
  } catch (error: any) {
    return NextResponse.json(
      {
        success: false,
        error: error?.message || 'Failed to query profiles from Neon Postgres',
      },
      { status: 500 }
    );
  }
}
