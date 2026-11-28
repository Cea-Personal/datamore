import { NextResponse } from 'next/server'

const API_URL = process.env.STACKFORGE_API_URL ?? 'http://127.0.0.1:8000'

export async function GET() {
  try {
    const response = await fetch(`${API_URL}/api/v1/dashboard`, { cache: 'no-store', signal: AbortSignal.timeout(3000) })
    if (!response.ok) throw new Error(`API responded with ${response.status}`)
    return NextResponse.json(await response.json())
  } catch {
    return NextResponse.json({ detail: 'Stackforge API is unavailable' }, { status: 503 })
  }
}
