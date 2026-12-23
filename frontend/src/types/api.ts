export interface ApiEnvelope<T> {
  success: boolean
  data: T
  data_origin: string
  is_synthetic: boolean
}

export interface SimulationEnvelope<T> extends ApiEnvelope<T> {
  is_simulated: boolean
}

export interface ApiErrorBody { detail?: string | Array<{ msg?: string }> }

/** Response shapes returned directly by the API's health and root endpoints. */
export interface HealthResponse { status: string; service: string }
export interface RootResponse { name: string; message: string; version: string }

export type UserRole = 'ADMIN' | 'ANALYST' | 'VIEWER'

export interface AuthUser {
  id: string
  email: string
  role: UserRole
  is_active: boolean
  created_at: string
  updated_at: string
}

export interface AuthSession {
  access_token: string
  token_type: string
  expires_in: number
  user: AuthUser
}
