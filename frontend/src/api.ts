import type {
  ChecklistRecord,
  DecisionCreate,
  DecisionRecord,
  FaultMode,
  GroupReviewResponse,
  PrecheckRequest,
  PrecheckResponse,
  ReviewResponse,
  TickerItem,
} from './types'

async function req<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...(init?.headers || {}),
    },
  })
  if (!res.ok) {
    const errText = await res.text()
    throw new Error(errText || `HTTP ${res.status}`)
  }
  return res.json() as Promise<T>
}

export const api = {
  health: () => req<{ status: string; fuyao_configured: boolean; ifind_configured: boolean; deepseek_configured: boolean }>('/api/health'),
  searchTickers: (q: string) => req<{ ok: boolean; items: TickerItem[] }>(`/api/tickers/search?q=${encodeURIComponent(q)}`),
  listDecisions: () => req<DecisionRecord[]>('/api/decisions'),
  createDecision: (payload: DecisionCreate) =>
    req<DecisionRecord>('/api/decisions', { method: 'POST', body: JSON.stringify(payload) }),
  importDecisionsCsv: (file: File) => {
    const fd = new FormData()
    fd.append('file', file)
    return req<{ imported_count: number; errors: string[]; items: DecisionRecord[] }>('/api/decisions/import-csv', {
      method: 'POST',
      body: fd,
    })
  },
  deleteDecision: (id: string) => req<{ deleted: boolean }>(`/api/decisions/${id}`, { method: 'DELETE' }),
  runReview: (decisionId: string, faultMode: FaultMode = 'none') =>
    req<ReviewResponse>(`/api/decisions/${decisionId}/review?fault_mode=${faultMode}`, { method: 'POST' }),
  getLatestReview: (decisionId: string) =>
    req<ReviewResponse | null>(`/api/decisions/${decisionId}/review/latest`),
  runGroupReview: (decisionIds: string[]) =>
    req<GroupReviewResponse>('/api/reviews/group', {
      method: 'POST',
      body: JSON.stringify({ decision_ids: decisionIds }),
    }),
  listChecklists: () => req<ChecklistRecord[]>('/api/checklists'),
  createChecklist: (payload: {
    title: string
    trigger_condition: string
    action_rule: string
    category: string
    source_decision_id?: string | null
    source_stock?: string
  }) => req<ChecklistRecord>('/api/checklists', { method: 'POST', body: JSON.stringify(payload) }),
  toggleChecklist: (id: string) => req<ChecklistRecord>(`/api/checklists/${id}/toggle`, { method: 'PATCH' }),
  deleteChecklist: (id: string) => req<{ deleted: boolean }>(`/api/checklists/${id}`, { method: 'DELETE' }),
  runPrecheck: (payload: PrecheckRequest) =>
    req<PrecheckResponse>('/api/precheck', { method: 'POST', body: JSON.stringify(payload) }),
}
