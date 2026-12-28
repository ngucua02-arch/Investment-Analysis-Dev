export type ThemeMode = 'light' | 'dark'
export type NavTab = 'overview' | 'watchlist' | 'radar' | 'plan' | 'news' | 'ai'

export interface TradingWindow {
  phase: string
  title: string
  countdown_text: string
  is_decision_window: boolean
  is_trading_hours: boolean
}

export interface DataFreshness {
  is_live: boolean
  source_label: string
  latest_quote_time: string
  latest_history_date: string
  unmapped_count: number
}

export interface LiveQuote {
  symbol: string
  name: string
  code: string
  price: number
  prev_close: number
  open: number
  high: number
  low: number
  change_amt: number
  change_pct: number
  volume: number
  turnover_yi: number
  amplitude: number
  quote_time: string
  source: string
  fetched_at: string
}

export interface MetricsAudit {
  basis_label: string
  history_start: string
  history_end: string
  history_days: number
  min_price: number
  max_price: number
  price_percentile: number | null
  quote_source: string
}

export interface ETFMetrics {
  data_ready: boolean
  latest_price: number
  change_pct: number
  temperature: number | null
  temp_zone: string
  ma20_bias_pct: number
  ma60_bias_pct: number
  ma120_bias_pct: number
  drawdown_1y_pct: number
  max_drawdown_pct: number
  volatility_60d_pct: number
  sharpe_1y: number
  volume_ratio_20d: number
  timing_score: number | null
  signal_label: string
  signal_tone: 'opportunity' | 'good' | 'neutral' | 'caution' | 'risk'
  beginner_advice: string
  audit: MetricsAudit
}

export interface EnrichedHolding {
  id: number
  fund_code: string
  fund_name: string
  category: string
  share_class: string
  etf_code: string
  etf_market: string
  etf_name: string
  index_code: string
  index_name: string
  is_qdii: boolean
  mapping_status: 'confirmed' | 'inferred' | 'manual' | 'unmapped'
  version: number
  has_7d_fee_risk: boolean
  cost_amount: number
  current_amount: number
  shares: number
  target_weight: number
  stop_profit_pct: number
  is_demo: boolean
  first_buy_date: string
  notes: string
  profit: number
  profit_pct: number
  today_est_pct: number
  today_est_profit: number
  xirr_pct: number | null
  weight_pct: number
  tx_count: number
  live_quote: LiveQuote | null
  metrics: ETFMetrics
}

export interface ActionPlanItem {
  fund_code: string
  fund_name: string
  category: string
  mapping_status: string
  current_weight_pct: number
  target_weight_pct: number
  drift_pct: number
  temperature: number | null
  suggested_amount: number
  action: string
  reason: string
}

export interface ActionPlan {
  budget: number
  total_allocated: number
  reserve_cash: number
  items: ActionPlanItem[]
  summary: string
}

export interface CorrelationData {
  labels: { fund_code: string; name: string; category: string }[]
  matrix: number[][]
  risk_parity_weights: Record<string, number>
  high_overlap_warnings: string[]
}

export interface PlanConfig {
  template_key: string
  dca_budget: number
  dca_frequency: string
  dca_day: string
  rebalance_threshold_pct: number
  valuation_boost_low: number
  valuation_cut_high: number
  stop_profit_pct: number
  max_sector_weight_pct: number
}

export interface DashboardData {
  summary: {
    total_cost: number
    total_amount: number
    total_profit: number
    total_profit_pct: number
    today_est_profit: number
    today_est_pct: number
    xirr_pct: number | null
    avg_temperature: number | null
    weighted_max_drawdown_pct: number
    health_score: number
    holding_count: number
    has_demo_data: boolean
    updated_at: string
  }
  data_freshness: DataFreshness
  trading_window: TradingWindow
  category_breakdown: { category: string; amount: number; weight_pct: number }[]
  holdings: EnrichedHolding[]
  action_plan: ActionPlan
  correlation: CorrelationData
  plan_config: PlanConfig
}

export interface WatchlistItem {
  fund_code: string
  fund_name: string
  category: string
  mapping_status: string
  etf_code: string
  etf_symbol: string
  etf_name: string
  is_qdii: boolean
  has_7d_fee_risk: boolean
  current_amount: number
  today_est_pct: number
  today_est_profit: number
  live_quote: LiveQuote | null
  temperature: number | null
  signal_label: string
  signal_tone: string
  alert_text: string
  alert_tone: string
}

export interface WatchlistData {
  trading_window: TradingWindow
  data_freshness: DataFreshness
  summary: DashboardData['summary']
  items: WatchlistItem[]
  alerts: { fund_name: string; text: string; tone: string }[]
}

export interface MinuteSeries {
  symbol: string
  name: string
  prev_close: number
  points: { time: string; price: number; pct: number; volume: number }[]
  source: string
}

export interface BroadETFStatus {
  etf_code: string
  symbol: string
  name: string
  role: string
  price: number
  change_pct: number
  turnover_yi: number
  avg_turnover_20d_yi: number
  volume_ratio: number
  recent_5d_surge_days: number
  temperature: number
  status: string
  tone: string
}

export interface RadarData {
  data_freshness: DataFreshness
  smart_money: {
    radar_score: number
    verdict: string
    verdict_tone: string
    explanation: string
    basket_turnover_yi: number
    basket_avg_turnover_yi: number
    basket_volume_ratio: number
    avg_broad_temperature: number
    super_5d_net_yi: number
    main_5d_net_yi: number
    latest_flow_date: string
    methodology_note: string
    broad_etfs: BroadETFStatus[]
    market_flow_history: {
      date: string
      sh_close: number
      sh_pct: number
      main_net_yi: number
      super_net_yi: number
    }[]
  }
  holding_signals: {
    fund_code: string
    fund_name: string
    category: string
    mapping_status: string
    etf_code: string
    is_qdii: boolean
    metrics: ETFMetrics
  }[]
}

export interface NewsItem {
  id: string
  title: string
  content: string
  published_at: string
  source: string
  url: string
  sentiment: 'bullish' | 'bearish' | 'neutral'
  sentiment_label: string
  sentiment_score: number
  hit_keywords: string[]
  categories: string[]
  relates_to_portfolio: boolean
}

export interface NewsResponse {
  counts: { total: number; bullish: number; bearish: number; neutral: number }
  user_categories: string[]
  items: NewsItem[]
}

export interface CatalogItem {
  fund_code: string
  fund_name: string
  category: string
  share_class: string
  etf_code: string
  etf_market: string
  etf_name: string
  index_code: string
  index_name: string
  is_qdii: boolean
  mapping_status?: string
  official_fund_type?: string
  tencent_symbol?: string
}

export interface AIConfigView {
  provider: string
  base_url: string
  model: string
  enabled: boolean
  has_api_key: boolean
  api_key_masked: string
}

export interface AIPreset {
  label: string
  base_url: string
  default_model: string
  protocol: string
}
