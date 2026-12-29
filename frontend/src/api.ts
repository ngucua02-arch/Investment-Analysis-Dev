import type {
  AIConfigView,
  AIPreset,
  BacktestResult,
  CatalogItem,
  DashboardData,
  HoldingDetail,
  MinuteSeries,
  NewsResponse,
  NotifyChannelDef,
  NotifyConfigView,
  PlanConfig,
  RadarData,
  SectorHotItem,
  TransactionRecord,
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

  upsertWatchlistTarget: (payload: Record<string, unknown>) =>
    request('/api/watchlist-targets', { method: 'POST', body: JSON.stringify(payload) }),

  deleteWatchlistTarget: (fundCode: string) =>
    request(`/api/watchlist-targets/${encodeURIComponent(fundCode)}`, { method: 'DELETE' }),

  getEtfMinute: (symbol: string) =>
    request<MinuteSeries>(`/api/etf/${encodeURIComponent(symbol)}/minute`),

  getRadar: (refresh = false) =>
    request<RadarData>(`/api/radar?refresh=${refresh ? 'true' : 'false'}`),

  searchCatalog: (q: string) =>
    request<{
      items: CatalogItem[]
      templates: Record<string, { name: string; desc: string; weights: Record<string, number> }>
    }>(`/api/catalog/search?q=${encodeURIComponent(q)}`),

  getHoldingDetail: (fundCode: string) =>
    request<HoldingDetail>(`/api/holdings/${encodeURIComponent(fundCode)}/detail`),

  upsertHolding: (payload: Record<string, unknown>) =>
    request('/api/holdings', { method: 'POST', body: JSON.stringify(payload) }),

  patchHolding: (fundCode: string, payload: Record<string, unknown>) =>
    request(`/api/holdings/${encodeURIComponent(fundCode)}`, {
      method: 'PATCH',
      body: JSON.stringify(payload),
    }),

  deleteHolding: (fundCode: string) =>
    request(`/api/holdings/${encodeURIComponent(fundCode)}`, { method: 'DELETE' }),

  syncHoldingsNav: () =>
    request<{
      synced_count: number
      checked_count: number
      fetched_count: number
      failed_count: number
      details: Record<string, unknown>[]
    }>('/api/holdings/sync-nav', {
      method: 'POST',
    }),

  parseScreenshot: (imageBase64: string) =>
    request<{
      parsed: {
        fund_code: string
        current_amount: number | null
        profit_amount: number | null
        cost_amount: number | null
        cost_nav: number | null
        shares: number | null
        nav_price: number | null
        nav_date: string
        reconciled_notes: string[]
      }
      resolved: CatalogItem | null
    }>('/api/holdings/parse-screenshot', {
      method: 'POST',
      body: JSON.stringify({ image_base64: imageBase64 }),
    }),

  getBacktest: (budget?: number, stopProfitPct?: number) => {
    const qs = new URLSearchParams()
    if (budget !== undefined) qs.set('budget', String(budget))
    if (stopProfitPct !== undefined) qs.set('stop_profit_pct', String(stopProfitPct))
    const q = qs.toString()
    return request<BacktestResult>(`/api/backtest${q ? `?${q}` : ''}`)
  },

  getNotifyConfig: () =>
    request<{ config: NotifyConfigView; channels: Record<string, NotifyChannelDef> }>('/api/notify/config'),

  saveNotifyConfig: (payload: {
    enabled: boolean
    channel: string
    webhook_url: string
    push_time: string
  }) => request('/api/notify/config', { method: 'PUT', body: JSON.stringify(payload) }),

  testNotify: (expectedVersion?: number) =>
    request<{ ok: boolean; message: string }>('/api/notify/test', {
      method: 'POST',
      body: JSON.stringify({ expected_version: expectedVersion ?? null }),
    }),

  sendNotifyNow: (expectedVersion?: number) =>
    request<{ ok: boolean; message: string }>('/api/notify/send-now', {
      method: 'POST',
      body: JSON.stringify({ expected_version: expectedVersion ?? null }),
    }),

  listTransactions: (fundCode?: string) =>
    request<{ items: TransactionRecord[] }>(
      fundCode ? `/api/transactions?fund_code=${encodeURIComponent(fundCode)}` : '/api/transactions',
    ),

  addTransaction: (payload: Record<string, unknown>) =>
    request('/api/transactions', { method: 'POST', body: JSON.stringify(payload) }),

  deleteTransaction: (txId: number, rollback = false) =>
    request(`/api/transactions/${txId}?rollback=${rollback ? 'true' : 'false'}`, {
      method: 'DELETE',
    }),

  clearDemo: () => request('/api/demo/clear', { method: 'POST' }),
  loadDemo: () => request('/api/demo/load', { method: 'POST' }),

  updatePlanConfig: (payload: PlanConfig) =>
    request('/api/plan/config', { method: 'PUT', body: JSON.stringify(payload) }),

  applyTemplate: (templateKey: string) =>
    request(`/api/plan/apply-template/${encodeURIComponent(templateKey)}`, { method: 'POST' }),

  applyRiskProfile: (profileKey: string) =>
    request(`/api/plan/risk-profile/${encodeURIComponent(profileKey)}`, { method: 'POST' }),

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

  verifyOpinion: (opinionText: string) =>
    request<{ mode: string; matched_sectors: SectorHotItem[]; content: string }>(
      '/api/ai/verify-opinion',
      {
        method: 'POST',
        body: JSON.stringify({ opinion_text: opinionText }),
      },
    ),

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
