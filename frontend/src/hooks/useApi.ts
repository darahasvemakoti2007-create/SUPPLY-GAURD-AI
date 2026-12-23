import { useCallback, useEffect, useState } from 'react'
import { ApiError } from '../services/api'

export type ApiState<T> = { data: T | null; loading: boolean; error: ApiError | null }

/** Loads one API request and exposes explicit loading, success and failure states. */
export function useApi<T>(load: () => Promise<T>, dependencies: readonly unknown[] = []) {
  const [state, setState] = useState<ApiState<T>>({ data: null, loading: true, error: null })
  const reload = useCallback(async () => {
    setState(previous => ({ ...previous, loading: true, error: null }))
    try { setState({ data: await load(), loading: false, error: null }) }
    catch (error) { setState(previous => ({ ...previous, loading: false, error: error instanceof ApiError ? error : new ApiError(error instanceof Error ? error.message : 'Request failed.') })) }
  // The caller controls request identity through dependencies.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, dependencies)
  useEffect(() => { void reload() }, [reload])
  return { ...state, reload }
}
