import { del, get, post, put } from './http'
import type {
  LoginResult,
  LookupResult,
  MetaData,
  OverviewData,
  PageResult,
  Row
} from '../types'

export const authApi = {
  login(username: string, password: string) {
    return post<LoginResult>('/auth/login', { username, password })
  },
  me() {
    return get<{ username: string; displayName: string }>('/auth/me')
  }
}

export const dataApi = {
  meta() {
    return get<MetaData>('/meta')
  },
  overview() {
    return get<OverviewData>('/overview')
  },
  lookup(resource: string, keyword = '', limit = 200) {
    return get<LookupResult>(`/lookup/${resource}`, { keyword, limit })
  },
  list(resource: string, params: Record<string, unknown>) {
    return get<PageResult>(`/data/${resource}`, params)
  },
  get(resource: string, id: string) {
    return get<Row>(`/data/${resource}/${encodeURIComponent(id)}`)
  },
  create(resource: string, payload: Row) {
    return post<Row>(`/data/${resource}`, payload)
  },
  update(resource: string, id: string, payload: Row) {
    return put<Row>(`/data/${resource}/${encodeURIComponent(id)}`, payload)
  },
  remove(resource: string, id: string) {
    return del<{ id: string; deleted: boolean }>(
      `/data/${resource}/${encodeURIComponent(id)}`
    )
  },
  regradeAnswer(
    answerId: string,
    payload: {
      score: number
      reviewer: string
      reason: string
      operationId?: string
    }
  ) {
    return post<Row>(
      `/data/practice_answers/${encodeURIComponent(answerId)}/regrade`,
      payload
    )
  }
}
