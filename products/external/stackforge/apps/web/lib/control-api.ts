export interface PlatformResource {
  id: string
  kind: string
  name: string
  status: string
  region: string
  metadata: Record<string, unknown>
  created_at: string
  updated_at: string
}

export async function controlApi<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api/control/${path}`, {
    ...init,
    headers: init?.body ? { 'Content-Type': 'application/json', ...init.headers } : init?.headers,
  })
  if (!response.ok) {
    const body = await response.json().catch(() => ({ detail: 'Request failed' }))
    throw new Error(body.detail ?? `Request failed with ${response.status}`)
  }
  if (response.status === 204) return undefined as T
  return response.json()
}
