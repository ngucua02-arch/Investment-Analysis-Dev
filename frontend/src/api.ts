import type {
  AIConfigView,
  AIPreset,
  CatalogItem,
  DashboardData,
  MinuteSeries,
  NewsResponse,
  PlanConfig,
  RadarData,
  WatchlistData,
} from './types'

async function request<T>(url: string, options?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    headers: { 'Content-Type': 'application/json', ...(options?.headers || {}) },
    ...options,
  })
  if (!res.ok) {
    const text = await res.text()
    throw new Error(text || `请求失败 (${res.status})`)
  }
  return res.json() as Promise<T>
}

export const api = {
  getDashboard: (refresh = false) =>
    request<DashboardData>(`/api/dashboard?refresh=${refresh ? 'true' : 'false'}`),

  getWatchlist: (refresh = false) =>
    request<WatchlistData>(`/api/watchlist?refresh=${refresh ? 'true' : 'false'}`),

  getEtfMinute: (symbol: string) =>
    request<MinuteSeries>(`/api/etf/${encodeURIComponent(symbol)}/minute`),

  getRadar: (refresh = false) =>
    request<RadarData>(`/api/radar?refresh=${refresh ? 'true' : 'false'}`),

  searchCatalog: (q: string) =>
    request<{
      items: CatalogItem[]
      templates: Record<string, { name: string; desc: string; weights: Record<string, number> }>
    }>(`/api/catalog/search?q=${encodeURIComponent(q)}`),

  upsertHolding: (payload: Record<string, unknown>) =>
    request('/api/holdings', { method: 'POST', body: JSON.stringify(payload) }),

  patchHolding: (fundCode: string, payload: Record<string, unknown>) =>
    request(`/api/holdings/${encodeURIComponent(fundCode)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  deleteHolding: (fundCode: string) =>
    request(`/api/holdings/${encodeURIComponent(fundCode)}`, { method: 'DELETE' }),

  getPenetration: (fundCode: string) =>
    request<{
      fund_code: string
      top_holdings: { stock_code: string; stock_name: string; weight_pct: number; quarter: string }[]
    }>(`/api/holdings/${encodeURIComponent(fundCode)}/penetration`),

  addTransaction: (payload: Record<string, unknown>) =>
    request('/api/transactions', { method: 'POST', body: JSON.stringify(payload) }),

  clearDemo: () => request('/api/demo/clear', { method: 'POST' }),
  loadDemo: () => request('/api/demo/load', { method: 'POST' }),

  updatePlanConfig: (payload: PlanConfig) =>
    request('/api/plan/config', { method: 'PUT', body: JSON.stringify(payload) }),

  applyTemplate: (templateKey: string) =>
    request(`/api/plan/apply-template/${encodeURIComponent(templateKey)}`, { method: 'POST' }),

  getNews: (sentiment = 'all', onlyPortfolio = false, refresh = false) =>
    request<NewsResponse>(
      `/api/news?sentiment=${sentiment}&only_portfolio=${onlyPortfolio}&refresh=${refresh}`,
    ),

  getAIConfig: () =>
    request<{ config: AIConfigView; presets: Record<string, AIPreset> }>('/api/ai/config'),

  saveAIConfig: (payload: {
    provider: string
    base_url: string
    model: string
    api_key: string
    enabled?: boolean
  }) => request('/api/ai/config', { method: 'PUT', body: JSON.stringify(payload) }),

  testAI: () => request<{ ok: boolean; message: string }>('/api/ai/test', { method: 'POST' }),

  generateAIReview: () =>
    request<{ mode: string; content: string }>('/api/ai/review', { method: 'POST' }),

  runRiskChallenge: (payload: { fund_code: string; action: 'buy' | 'sell'; amount: number }) =>
    request<{ mode: string; content: string }>('/api/ai/challenge', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  interpretNews: (payload: { title: string; content: string }) =>
    request<{ mode: string; content: string }>('/api/ai/news-interpret', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),
}

export function fmtMoney(v: number, signed = false): string {
  const abs = Math.abs(v).toLocaleString('zh-CN', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })
  if (signed) {
    return `${v > 0 ? '+' : v < 0 ? '-' : ''}¥${abs}`
  }
  return `${v < 0 ? '-' : ''}¥${abs}`
}

export function fmtPct(v: number, signed = true): string {
  const s = v > 0 && signed ? '+' : ''
  return `${s}${v.toFixed(2)}%`
}

export function toneColor(v: number): string {
  if (v > 0) return 'var(--up)'
  if (v < 0) return 'var(--down)'
  return 'var(--text-secondary)'
}

export function signalToneColors(tone: string): { fg: string; bg: string } {
  switch (tone) {
    case 'opportunity':
      return { fg: 'var(--accent)', bg: 'var(--accent-soft)' }
    case 'good':
      return { fg: 'var(--info)', bg: 'var(--info-soft)' }
    case 'caution':
      return { fg: 'var(--warn)', bg: 'var(--warn-soft)' }
    case 'risk':
      return { fg: 'var(--up)', bg: 'var(--up-soft)' }
    default:
      return { fg: 'var(--text-secondary)', bg: 'var(--bg-subtle)' }
  }
}
