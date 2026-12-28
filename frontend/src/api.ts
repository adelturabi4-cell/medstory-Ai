export const API = (import.meta.env.VITE_API_URL ?? '').replace(/\/$/, '')

if (import.meta.env.PROD && API) {
  const endpoint = new URL(API)
  if (endpoint.protocol !== 'https:' || endpoint.origin !== API || /^(localhost|127\.|0\.0\.0\.0|\[::1\])/.test(endpoint.hostname)) {
    throw new Error('Set VITE_API_URL to the public HTTPS API origin.')
  }
}

export async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(API + path, { credentials: 'include', cache: 'no-store', ...options })
  const result = await response.json().catch(() => null)
  if (!response.ok || !result) {
    if (response.status === 401 && !path.startsWith('/api/auth/')) window.dispatchEvent(new Event('medstory-signin'))
    throw new Error(typeof result?.detail === 'string' ? result.detail : 'The request failed. Please check the form and try again.')
  }
  return result
}

export function send<T>(path: string, body: unknown, method = 'POST') {
  return request<T>(path, { method, headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
}

