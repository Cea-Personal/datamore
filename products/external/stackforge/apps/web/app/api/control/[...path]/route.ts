import { NextRequest, NextResponse } from 'next/server'

const API_URL = process.env.STACKFORGE_API_URL ?? 'http://127.0.0.1:8000'

async function proxy(request: NextRequest, context: { params: Promise<{ path: string[] }> }) {
  const { path } = await context.params
  const target = `${API_URL}/api/v1/${path.join('/')}${request.nextUrl.search}`
  try {
    const body = ['GET', 'HEAD'].includes(request.method) ? undefined : await request.text()
    const response = await fetch(target, {
      method: request.method,
      headers: body ? { 'Content-Type': request.headers.get('content-type') ?? 'application/json' } : undefined,
      body: body || undefined,
      cache: 'no-store',
      signal: AbortSignal.timeout(8000),
    })
    if (response.status === 204) return new NextResponse(null, { status: 204 })
    const text = await response.text()
    return new NextResponse(text, { status: response.status, headers: { 'Content-Type': response.headers.get('content-type') ?? 'application/json' } })
  } catch {
    return NextResponse.json({ detail: 'Stackforge API is unavailable' }, { status: 503 })
  }
}

export const GET = proxy
export const POST = proxy
export const PUT = proxy
export const PATCH = proxy
export const DELETE = proxy
