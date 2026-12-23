import type { ApiErrorBody, ApiEnvelope, AuthSession, AuthUser, UserRole } from '../types/api'

const baseUrl = (import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000').replace(/\/$/, '')
const DEFAULT_TIMEOUT_MS = 25000
const PDF_TIMEOUT_MS = 45000
const ASSISTANT_TIMEOUT_MS = 40000

let inMemoryAccessToken: string | null = null
let unauthorizedHandler: (() => void) | null = null

export function setAccessToken(token: string | null): void {
  inMemoryAccessToken = token
}

export function setOnUnauthorized(handler: (() => void) | null): void {
  unauthorizedHandler = handler
}

function getCookieValue(name: string): string | null {
  if (typeof document === 'undefined') return null
  const prefix = `${name}=`
  const parts = document.cookie.split(';')
  for (const part of parts) {
    const trimmed = part.trim()
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length))
    }
  }
  return null
}

function buildAuthHeaders(extra?: HeadersInit, includeCsrf = false): HeadersInit {
  const headers: Record<string, string> = {}
  if (inMemoryAccessToken) headers['Authorization'] = `Bearer ${inMemoryAccessToken}`
  if (includeCsrf) {
    const csrf = getCookieValue('sg_csrf')
    if (csrf) headers['X-CSRF-Token'] = csrf
  }
  if (extra) {
    if (extra instanceof Headers) {
      extra.forEach((v, k) => { headers[k] = v })
    } else if (Array.isArray(extra)) {
      for (const [k, v] of extra) headers[k] = v
    } else {
      Object.assign(headers, extra)
    }
  }
  return headers
}

export class ApiError extends Error {
  constructor(message: string, readonly status?: number) { super(message); this.name = 'ApiError' }
}

function queryString(params?: Record<string, string | number | boolean | null | undefined>): string {
  if (!params) return ''
  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(params)) if (value !== undefined && value !== null) query.set(key, String(value))
  const result = query.toString()
  return result ? `?${result}` : ''
}

async function fetchWithTimeout(url: string, init: RequestInit, timeoutMs: number): Promise<Response> {
  const controller = new AbortController()
  const timer = globalThis.setTimeout(() => controller.abort(), timeoutMs)
  try {
    return await fetch(url, { ...init, signal: controller.signal })
  } finally {
    globalThis.clearTimeout(timer)
  }
}

async function request<T>(
  path: string,
  init?: RequestInit,
  timeoutMs: number = DEFAULT_TIMEOUT_MS,
  options?: { includeCsrf?: boolean; skipUnauthorizedHandler?: boolean },
): Promise<T> {
  let response: Response
  try {
    response = await fetchWithTimeout(
      `${baseUrl}${path}`,
      {
        ...init,
        credentials: 'include',
        headers: {
          Accept: 'application/json',
          ...(init?.body ? { 'Content-Type': 'application/json' } : {}),
          ...buildAuthHeaders(init?.headers, options?.includeCsrf),
        },
      },
      timeoutMs,
    )
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') {
      throw new ApiError('Request timed out while waiting for SUPPLYGUARD API.', 504)
    }
    throw new ApiError(error instanceof Error ? `Unable to reach SUPPLYGUARD API: ${error.message}` : 'Unable to reach SUPPLYGUARD API.')
  }
  if (!response.ok) {
    if (response.status === 401 && !options?.skipUnauthorizedHandler && unauthorizedHandler) {
      unauthorizedHandler()
    }
    let message = `API request failed (${response.status})`
    try {
      const body = await response.json() as ApiErrorBody
      if (typeof body.detail === 'string') message = body.detail
      else if (Array.isArray(body.detail)) message = body.detail.map(item => item.msg).filter(Boolean).join('; ') || message
    } catch { /* Keep the status-based message when the response has no JSON body. */ }
    throw new ApiError(message, response.status)
  }
  return await response.json() as T
}

export const api = {
  get: <T>(path: string, params?: Record<string, string | number | boolean | null | undefined>) => request<T>(`${path}${queryString(params)}`),
  post: <T, B>(path: string, body: B) => request<T>(path, { method: 'POST', body: JSON.stringify(body) }),
  /** Generic envelope helper for endpoints that return the documented provenance envelope. */
  getEnvelope: <T>(path: string, params?: Record<string, string | number | boolean | null | undefined>) => request<ApiEnvelope<T>>(`${path}${queryString(params)}`),
}

/** Route helpers mirror the FastAPI paths and query/body names. Payload data remains generic because service outputs are dictionaries. */
export const endpoints = {
  network: {
    summary: <T>() => api.getEnvelope<T>('/api/v1/network/summary'),
    graph: <T>() => api.getEnvelope<T>('/api/v1/network/graph'),
    criticality: <T>() => api.getEnvelope<T>('/api/v1/network/criticality'),
    singlePointsOfFailure: <T>() => api.getEnvelope<T>('/api/v1/network/single-points-of-failure'),
    dependencies: <T>(supplierId: string) => api.getEnvelope<T>(`/api/v1/network/suppliers/${encodeURIComponent(supplierId)}/dependencies`),
    impact: <T>(supplierId: string) => api.getEnvelope<T>(`/api/v1/network/suppliers/${encodeURIComponent(supplierId)}/impact`),
  },
  ml: {
    prediction: <T>(supplierId: string, feature_period?: string) => api.getEnvelope<T>(`/api/v1/ml/predictions/${encodeURIComponent(supplierId)}`, { feature_period }),
    explanation: <T>(supplierId: string, options?: { feature_period?: string; top_k?: number }) => api.getEnvelope<T>(`/api/v1/ml/explanations/${encodeURIComponent(supplierId)}`, options),
    metadata: <T>() => api.getEnvelope<T>('/api/v1/ml/model/metadata'),
  },
  simulation: {
    run: <T>(body: { supplier_id: string; scenario_type?: string; severity?: number; feature_period?: string | null }) => api.post<import('../types/api').SimulationEnvelope<T>, typeof body>('/api/v1/simulation/run', body),
    history: <T>(options?: { limit?: number; offset?: number; supplier_id?: string }) => api.getEnvelope<T>('/api/v1/simulations/history', options),
    historyItem: <T>(simulationId: string) => api.getEnvelope<T>(`/api/v1/simulations/history/${encodeURIComponent(simulationId)}`),
    deleteHistory: <T>(simulationId: string) => request<ApiEnvelope<T>>(`/api/v1/simulations/history/${encodeURIComponent(simulationId)}`, { method: 'DELETE' }),
    createComparison: <T>(body: { name?: string | null; simulation_ids: string[] }) => api.post<ApiEnvelope<T>, typeof body>('/api/v1/simulations/comparisons', body),
    comparisons: <T>(options?: { limit?: number; offset?: number }) => api.getEnvelope<T>('/api/v1/simulations/comparisons', options),
    deleteComparison: <T>(comparisonId: string) => request<ApiEnvelope<T>>(`/api/v1/simulations/comparisons/${encodeURIComponent(comparisonId)}`, { method: 'DELETE' }),
  },
  recommendations: {
    suppliers: <T>(supplierId: string, options?: { component_id?: string; top_k?: number }) => api.getEnvelope<T>(`/api/v1/recommendations/suppliers/${encodeURIComponent(supplierId)}`, options),
  },
  suppliers: {
    directory: <T>(options?: {
      search?: string
      tier?: number
      region?: string
      risk_level?: string
      sort_by?: string
      sort_order?: 'asc' | 'desc'
      limit?: number
      offset?: number
      feature_period?: string
    }) => api.getEnvelope<T>('/api/v1/suppliers', options),
    filters: <T>() => api.getEnvelope<T>('/api/v1/suppliers/filters'),
    profile: <T>(supplierId: string, options?: { feature_period?: string }) =>
      api.getEnvelope<T>(`/api/v1/suppliers/${encodeURIComponent(supplierId)}/profile`, options),
  },
  geographic: {
    locations: <T>(options?: { region?: string; tier?: number; min_risk_index?: number; risk_level?: string }) => api.getEnvelope<T>('/api/v1/geographic/locations', options),
    summary: <T>() => api.getEnvelope<T>('/api/v1/geographic/summary'),
    regions: <T>() => api.getEnvelope<T>('/api/v1/geographic/regions'),
    location: <T>(locationId: string) => api.getEnvelope<T>(`/api/v1/geographic/locations/${encodeURIComponent(locationId)}`),
  },
  reports: {
    supplierPdf: async (body: {
      supplier_id: string
      feature_period?: string
      include_simulation?: boolean
      scenario_type?: string
      severity?: number
    }): Promise<{ blob: Blob; filename: string }> => {
      let response: Response
      try {
        response = await fetchWithTimeout(
          `${baseUrl}/api/v1/reports/supplier-pdf`,
          {
            method: 'POST',
            credentials: 'include',
            headers: buildAuthHeaders({ 'Content-Type': 'application/json', Accept: 'application/pdf' }),
            body: JSON.stringify(body),
          },
          PDF_TIMEOUT_MS,
        )
      } catch (error) {
        if (error instanceof DOMException && error.name === 'AbortError') {
          throw new ApiError('PDF generation timed out. Please try again.', 504)
        }
        throw new ApiError(
          error instanceof Error
            ? `Unable to reach SUPPLYGUARD API: ${error.message}`
            : 'Unable to reach SUPPLYGUARD API.',
        )
      }
      if (!response.ok) {
        let message = `PDF generation failed (${response.status})`
        try {
          const errBody = (await response.json()) as ApiErrorBody
          if (typeof errBody.detail === 'string') message = errBody.detail
          else if (Array.isArray(errBody.detail)) {
            message = errBody.detail.map((item) => item.msg).filter(Boolean).join('; ') || message
          }
        } catch { /* Keep status-based message when response is not JSON. */ }
        throw new ApiError(message, response.status)
      }
      const disp = response.headers.get('content-disposition') ?? ''
      const match = disp.match(/filename="?([^";]+)"?/i)
      const filename = match?.[1] ?? `SUPPLYGUARD-${body.supplier_id}-report.pdf`
      const blob = await response.blob()
      return { blob, filename }
    },
    history: <T>(options?: { limit?: number; offset?: number; supplier_id?: string }) => api.getEnvelope<T>('/api/v1/reports/history', options),
    deleteHistory: <T>(reportId: string) => request<ApiEnvelope<T>>(`/api/v1/reports/history/${encodeURIComponent(reportId)}`, { method: 'DELETE' }),
  },
  assistant: {
    status: <T>() => api.getEnvelope<T>('/api/v1/assistant/status'),
    chat: <T>(body: {
      message: string
      conversation_history?: Array<{ role: 'user' | 'assistant'; content: string }>
      supplier_id?: string | null
    }) => request<ApiEnvelope<T>>('/api/v1/assistant/chat', { method: 'POST', body: JSON.stringify(body) }, ASSISTANT_TIMEOUT_MS),
    saveConversation: <T>(body: { title: string; messages: Array<{ role: 'user' | 'assistant'; content: string }> }) =>
      api.post<ApiEnvelope<T>, typeof body>('/api/v1/assistant/conversations', body),
    conversations: <T>(options?: { limit?: number; offset?: number }) => api.getEnvelope<T>('/api/v1/assistant/conversations', options),
    deleteConversation: <T>(conversationId: string) =>
      request<ApiEnvelope<T>>(`/api/v1/assistant/conversations/${encodeURIComponent(conversationId)}`, { method: 'DELETE' }),
  },
  auth: {
    register: (body: { email: string; password: string }) =>
      request<{ success: boolean; data: AuthSession }>('/api/v1/auth/register', { method: 'POST', body: JSON.stringify(body) }, DEFAULT_TIMEOUT_MS, { skipUnauthorizedHandler: true }),
    login: (body: { email: string; password: string }) =>
      request<{ success: boolean; data: AuthSession }>('/api/v1/auth/login', { method: 'POST', body: JSON.stringify(body) }, DEFAULT_TIMEOUT_MS, { skipUnauthorizedHandler: true }),
    refresh: () =>
      request<{ success: boolean; data: AuthSession }>('/api/v1/auth/refresh', { method: 'POST' }, DEFAULT_TIMEOUT_MS, { includeCsrf: true, skipUnauthorizedHandler: true }),
    logout: () =>
      request<{ success: boolean; data: { logged_out: boolean } }>('/api/v1/auth/logout', { method: 'POST' }, DEFAULT_TIMEOUT_MS, { includeCsrf: true, skipUnauthorizedHandler: true }),
    me: () =>
      request<{ success: boolean; data: AuthUser }>('/api/v1/auth/me', undefined, DEFAULT_TIMEOUT_MS, { skipUnauthorizedHandler: true }),
    changePassword: (body: { current_password: string; new_password: string }) =>
      request<{ success: boolean; data: AuthSession }>('/api/v1/auth/change-password', { method: 'POST', body: JSON.stringify(body) }),
  },
  admin: {
    users: (options?: { limit?: number; offset?: number }) =>
      api.get<{ success: boolean; data: { total: number; limit: number; offset: number; items: AuthUser[] } }>('/api/v1/admin/users', options),
    updateUser: (userId: string, body: { role?: UserRole; is_active?: boolean }) =>
      request<{ success: boolean; data: AuthUser }>(`/api/v1/admin/users/${encodeURIComponent(userId)}`, { method: 'PATCH', body: JSON.stringify(body) }),
  },
}
