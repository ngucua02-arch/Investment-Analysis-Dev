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
  cost_nav?: number
  nav_price?: number
  nav_date?: string
  target_weight: number
  stop_profit_pct: number
  is_demo: boolean
  first_buy_date: string
  notes: string
  profit: number
  profit_pct: number
  today_est_pct: number
  today_est_profit: number
  prev_session_est_pct?: number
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
  defensive_gap_cash?: number
  items: ActionPlanItem[]
  summary: string
}

export interface PortfolioDiagnosis {
  health_score: number
  health_grade: string
  health_tone: string
  tech_high_vol_weight_pct: number
  defensive_weight_pct: number
  is_missing_defensive: boolean
  is_tech_heavy: boolean
  red_flags: { title: string; detail: string; tone: string }[]
  missing_ballast_options: {
    fund_code: string
    fund_name: string
    category: string
    role: string
  }[]
}

export interface TodayPlanStep {
  kind: string
  badge: string
  title: string
  detail: string
  tone: string
}

export interface TodayPlan {
  headline: string
  timing_hint: string
  sell_proceeds_total: number
  defensive_fill_amount: number
  steps: TodayPlanStep[]
}

export interface SellPlanItem {
  fund_code: string
  fund_name: string
  category: string
  profit_pct: number
  temperature: number | null
  trigger: string
  suggest_sell_pct: number
  suggest_sell_amount: number
  has_7d_fee_risk: boolean
  fee_warning: string
  advice: string
}

export interface SellPlan {
  items: SellPlanItem[]
  summary: string
}

export interface RecoverySimTier {
  add_amount: number
  new_cost_nav: number | null
  new_loss_pct: number
  new_need_rise_pct: number
  saved_rise_pct: number
  post_weight_pct: number
  breaches_sector_cap: boolean
}

export interface RecoveryItem {
  fund_code: string
  fund_name: string
  category: string
  cost_amount: number
  current_amount: number
  shares: number
  cost_nav: number
  nav_price: number
  loss_amount: number
  loss_pct: number
  need_rise_pct: number
  temperature: number | null
  weight_pct: number
  allow_averaging: boolean
  strategy_tag: string
  strategy_tone: string
  advice: string
  simulations: RecoverySimTier[]
}

export interface RecoveryPlan {
  losing_count: number
  total_loss_amount: number
  portfolio_underwater: boolean
  portfolio_need_rise_pct: number
  summary: string
  items: RecoveryItem[]
}

export interface BacktestStrategy {
  key: string
  name: string
  total_invested: number
  final_value: number
  profit: number
  total_return_pct: number
  est_annualized_pct: number
  max_drawdown_pct: number
  ending_cash: number
}

export interface BacktestResult {
  available: boolean
  reason?: string
  start_date?: string
  end_date?: string
  trading_days?: number
  monthly_budget?: number
  stop_profit_pct?: number
  verdict?: string
  strategies: BacktestStrategy[]
  curve: {
    date: string
    plain_ret_pct: number
    temp_ret_pct: number
    rebal_ret_pct: number
  }[]
}

export interface NotifyConfigView {
  enabled: boolean
  channel: string
  push_time: string
  last_sent_date: string
  version?: number
  has_webhook: boolean
  webhook_masked: string
}

export interface NotifyChannelDef {
  label: string
  hint: string
}

export interface StressTest {
  weighted_beta?: number
  risk_tolerance_pct?: number
  fits_tolerance: boolean
  verdict: string
  scenarios: { label: string; est_pct: number; est_amount: number }[]
}

export interface RiskProfileDef {
  label: string
  max_drawdown_tolerance: number
  desc: string
  template_key: string
  stop_profit_pct: number
  trailing_stop_pct: number
  max_sector_weight_pct: number
  valuation_boost_low: number
}

export interface CorrelationData {
  labels: { fund_code: string; name: string; category: string }[]
  matrix: number[][]
  risk_parity_weights: Record<string, number>
  high_overlap_warnings: string[]
}

export interface PlanConfig {
  risk_profile: string
  template_key: string
  dca_budget: number
  dca_frequency: string
  dca_day: string
  rebalance_threshold_pct: number
  valuation_boost_low: number
  valuation_cut_high: number
  stop_profit_pct: number
  trailing_stop_pct: number
  max_sector_weight_pct: number
}

export interface DashboardData {
  app_version?: string
  summary: {
    total_cost: number
    total_amount: number
    total_profit: number
    total_profit_pct: number
    today_est_profit: number
    today_est_pct: number
    today_est_is_live?: boolean
    today_est_status_text?: string
    prev_session_est_pct?: number
    xirr_pct: number | null
    avg_temperature: number | null
    weighted_max_drawdown_pct: number
    health_score: number
    health_grade?: string
    holding_count: number
    has_demo_data: boolean
    updated_at: string
  }
  data_freshness: DataFreshness
  trading_window: TradingWindow
  category_breakdown: { category: string; amount: number; weight_pct: number }[]
  holdings: EnrichedHolding[]
  diagnosis?: PortfolioDiagnosis
  today_plan?: TodayPlan
  action_plan: ActionPlan
  sell_plan: SellPlan
  recovery_plan?: RecoveryPlan
  stress_test: StressTest
  risk_profiles: Record<string, RiskProfileDef>
  correlation: CorrelationData
  plan_config: PlanConfig
}

export interface TransactionRecord {
  id: number
  fund_code: string
  tx_date: string
  tx_type: 'buy' | 'sell' | 'dividend'
  amount: number
  shares: number
  nav: number
  fee: number
  notes: string
  synced_holding?: number
  cost_delta?: number | null
  curr_delta?: number | null
  shares_delta?: number | null
}

export interface HoldingDetail {
  holding: EnrichedHolding
  price_series: { date: string; close: number }[]
  est_cost_price: number | null
  est_stop_price: number | null
  transactions: TransactionRecord[]
  top_holdings: { stock_code: string; stock_name: string; weight_pct: number; quarter: string }[]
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

export interface SniperTarget {
  id: number
  fund_code: string
  fund_name: string
  category: string
  etf_code: string
  etf_market: string
  etf_name: string
  etf_symbol: string
  target_temp_below: number
  target_vol_ratio: number
  notes: string
  live_quote: LiveQuote | null
  temperature: number | null
  volume_ratio: number
  triggered: boolean
  trigger_reason: string
}

export interface WatchlistData {
  trading_window: TradingWindow
  data_freshness: DataFreshness
  summary: DashboardData['summary']
  items: WatchlistItem[]
  sniper_targets: SniperTarget[]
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
  projected_turnover_yi: number
  avg_turnover_20d_yi: number
  volume_ratio: number
  recent_5d_surge_days: number
  temperature: number | null
  status: string
  tone: string
}

export interface SectorHotItem {
  etf_code: string
  symbol: string
  name: string
  sector: string
  alipay_code: string
  alipay_name: string
  price: number
  change_1d_pct: number
  return_5d_pct: number
  return_20d_pct: number
  turnover_yi: number
  projected_turnover_yi: number
  volume_ratio: number
  temperature: number | null
  tag: string
  tone: string
  risk_flag?: string
}

export interface ERPSnapshot {
  available: boolean
  csi300_pe: number
  csi300_div_yield_pct: number
  bond_10y_yield_pct: number
  earnings_yield_pct?: number
  erp_pct: number | null
  dividend_spread_pct?: number
  pe_date: string
  bond_source: string
  zone: string
  tone: string
  advice: string
}

export interface RadarData {
  smart_money: {
    radar_score: number
    verdict: string
    verdict_tone: string
    explanation: string
    basket_turnover_yi: number
    basket_projected_turnover_yi: number
    basket_avg_turnover_yi: number
    basket_volume_ratio: number
    intraday_progress_pct: number
    is_intraday_projected: boolean
    avg_broad_temperature: number | null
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
  sector_board: SectorHotItem[]
  erp: ERPSnapshot
  existing_sniper_codes?: string[]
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
