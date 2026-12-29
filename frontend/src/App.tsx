import { useCallback, useEffect, useState } from 'react'
import {
  Compass,
  Activity,
  Radar,
  PieChart,
  Newspaper,
  Sparkles,
  Sun,
  Moon,
  RefreshCw,
} from 'lucide-react'
import { api } from './api'
import type { DashboardData, NavTab, ThemeMode } from './types'
import { OverviewPage } from './components/OverviewPage'
import { WatchlistPage } from './components/WatchlistPage'
import { RadarPage } from './components/RadarPage'
import { PlanPortfolioPage } from './components/PlanPortfolioPage'
import { NewsPage } from './components/NewsPage'
import { AICopilotPage } from './components/AICopilotPage'

interface NavItemDef {
  id: NavTab
  label: string
  icon: typeof Compass
  subtitle: string
  group: 'core' | 'advanced'
}

const NAV_ITEMS: NavItemDef[] = [
  { id: 'overview', label: '总览罗盘', icon: Compass, subtitle: '资产体检、买入/卖出清单与压力测试', group: 'core' },
  { id: 'watchlist', label: '实时盯盘', icon: Activity, subtitle: '实时分时联动与自选蹲坑观察池', group: 'core' },
  { id: 'plan', label: '持仓与计划', icon: PieChart, subtitle: '单只全景体检、历史流水与复利配比', group: 'core' },
  { id: 'radar', label: '全场资金雷达', icon: Radar, subtitle: '18大赛道主力热榜、国家队放量与股债ERP', group: 'advanced' },
  { id: 'news', label: '利好 / 利空资讯', icon: Newspaper, subtitle: '实时财经快讯降噪与持仓板块过滤', group: 'advanced' },
  { id: 'ai', label: 'AI 副驾与验真', icon: Sparkles, subtitle: '大V/研报观点验真、复盘与多模型设置', group: 'advanced' },
]

export function App() {
  const [theme, setTheme] = useState<ThemeMode>(() => {
    const saved = window.localStorage.getItem('cc_theme')
    return saved === 'dark' ? 'dark' : 'light'
  })
  const [activeTab, setActiveTab] = useState<NavTab>('overview')
  const [dashboard, setDashboard] = useState<DashboardData | null>(null)
  const [loading, setLoading] = useState(true)
  const [refreshing, setRefreshing] = useState(false)
  const [refreshTick, setRefreshTick] = useState(0)
  const [error, setError] = useState('')

  const applyTheme = useCallback((next: ThemeMode) => {
    document.documentElement.setAttribute('data-theme', next)
    document.documentElement.classList.toggle('dark', next === 'dark')
    window.localStorage.setItem('cc_theme', next)
    setTheme(next)
  }, [])

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme)
    document.documentElement.classList.toggle('dark', theme === 'dark')
    window.localStorage.setItem('cc_theme', theme)
  }, [theme])

  const loadDashboard = useCallback(async (forceRefresh = false) => {
    if (forceRefresh) setRefreshing(true)
    else setLoading((prev) => (dashboard ? prev : true))
    setError('')
    try {
      const res = await api.getDashboard(forceRefresh)
      setDashboard(res)
    } catch (err) {
      setError(`后端数据加载失败：${String(err)}`)
    } finally {
      setLoading(false)
      setRefreshing(false)
    }
  }, [dashboard])

  useEffect(() => {
    loadDashboard(false)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const handleGlobalSync = () => {
    loadDashboard(true)
    setRefreshTick((t) => t + 1)
  }

  const currentNav = NAV_ITEMS.find((n) => n.id === activeTab) || NAV_ITEMS[0]
  const coreNav = NAV_ITEMS.filter((n) => n.group === 'core')
  const advNav = NAV_ITEMS.filter((n) => n.group === 'advanced')
  const freshness = dashboard?.data_freshness

  return (
    <div className="min-h-screen flex flex-col lg:flex-row">
      {/* Desktop Two-Tier Quiet Sidebar (zero duplicate theme toggle) */}
      <aside
        className="hidden lg:flex lg:flex-col lg:w-[236px] shrink-0 px-4 py-5 sticky top-0 h-screen"
        style={{
          backgroundColor: 'var(--bg-surface)',
          borderRight: '1px solid var(--border-hairline)',
        }}
      >
        <div className="px-2 pb-5">
          <div className="flex items-center gap-2.5">
            <div
              className="w-8 h-8 rounded-lg flex items-center justify-center shrink-0"
              style={{ backgroundColor: 'var(--accent)', color: 'var(--accent-contrast)' }}
            >
              <Compass size={17} />
            </div>
            <div>
              <div className="flex items-center gap-1.5">
                <span className="text-base font-semibold tracking-tight leading-tight">复利罗盘</span>
                <span
                  className="num px-1.5 py-0.5 rounded text-[11px] font-semibold leading-none"
                  style={{ backgroundColor: 'var(--accent-soft)', color: 'var(--accent)' }}
                >
                  v{(dashboard?.app_version || '5.0.0').slice(0, 3)}
                </span>
              </div>
              <div className="text-xs mt-0.5" style={{ color: 'var(--text-muted)' }}>
                支付宝场外 ETF 桌面端
              </div>
            </div>
          </div>
        </div>

        <nav className="flex-1 space-y-4 overflow-y-auto" aria-label="主导航">
          <div className="space-y-1">
            <div className="px-3 pb-1 text-xs font-medium" style={{ color: 'var(--text-muted)' }}>
              日常必看
            </div>
            {coreNav.map((item) => {
              const Icon = item.icon
              return (
                <button
                  key={item.id}
                  type="button"
                  data-active={activeTab === item.id}
                  onClick={() => setActiveTab(item.id)}
                  className="nav-item"
                >
                  <Icon size={16} />
                  <span>{item.label}</span>
                </button>
              )
            })}
          </div>

          <div className="pt-3 space-y-1" style={{ borderTop: '1px solid var(--border-hairline)' }}>
            <div className="px-3 pb-1 text-xs font-medium" style={{ color: 'var(--text-muted)' }}>
              进阶参考
            </div>
            {advNav.map((item) => {
              const Icon = item.icon
              return (
                <button
                  key={item.id}
                  type="button"
                  data-active={activeTab === item.id}
                  onClick={() => setActiveTab(item.id)}
                  className="nav-item"
                >
                  <Icon size={16} />
                  <span>{item.label}</span>
                </button>
              )
            })}
          </div>
        </nav>

        <div
          className="pt-4 px-2 text-xs space-y-1"
          style={{ borderTop: '1px solid var(--border-hairline)', color: 'var(--text-muted)' }}
        >
          <div className="num font-medium">版本 v{dashboard?.app_version || '5.0.0'}</div>
          <div>全本地 SQLite 私有存储</div>
          {freshness && <div className="num">历史截至 {freshness.latest_history_date}</div>}
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 min-w-0 flex flex-col">
        {/* Single Source of Truth Global Status Header */}
        <header
          className="sticky top-0 z-20 px-4 lg:px-8 py-3"
          style={{
            backgroundColor: 'var(--bg-canvas)',
            borderBottom: '1px solid var(--border-hairline)',
          }}
        >
          <div className="max-w-[1260px] mx-auto flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <div
                className="lg:hidden w-7 h-7 rounded-lg flex items-center justify-center shrink-0"
                style={{ backgroundColor: 'var(--accent)', color: 'var(--accent-contrast)' }}
              >
                <Compass size={15} />
              </div>
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <h1 className="text-lg font-semibold tracking-tight m-0 truncate">
                    {currentNav.label}
                  </h1>
                  <span
                    className="lg:hidden num px-1.5 py-0.5 rounded text-[11px] font-semibold"
                    style={{ backgroundColor: 'var(--accent-soft)', color: 'var(--accent)' }}
                  >
                    v{(dashboard?.app_version || '5.0.0').slice(0, 3)}
                  </span>
                </div>
                <div className="text-xs truncate" style={{ color: 'var(--text-muted)' }}>
                  {dashboard?.trading_window.title || currentNav.subtitle}
                </div>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              {freshness && (
                <div
                  className="hidden sm:flex items-center gap-1.5 text-xs px-2.5 py-1.5 rounded-lg num"
                  style={{
                    backgroundColor: freshness.is_live ? 'var(--accent-soft)' : 'var(--warn-soft)',
                    color: freshness.is_live ? 'var(--accent)' : 'var(--warn)',
                  }}
                  title={`行情来源：${freshness.source_label}；历史日K截至：${freshness.latest_history_date}`}
                >
                  <span>{freshness.source_label}</span>
                  <span>·</span>
                  <span>
                    {freshness.latest_quote_time.length > 5
                      ? freshness.latest_quote_time.slice(5)
                      : freshness.latest_quote_time}
                  </span>
                </div>
              )}

              {dashboard?.trading_window && (
                <div
                  className="hidden xl:block text-xs px-3 py-1.5 rounded-lg"
                  style={{
                    backgroundColor: dashboard.trading_window.is_decision_window
                      ? 'var(--up-soft)'
                      : 'var(--bg-subtle)',
                    color: dashboard.trading_window.is_decision_window
                      ? 'var(--up)'
                      : 'var(--text-secondary)',
                  }}
                >
                  {dashboard.trading_window.countdown_text}
                </div>
              )}

              <button
                type="button"
                onClick={handleGlobalSync}
                disabled={refreshing}
                className="btn-secondary px-3 py-1.5 text-xs inline-flex items-center gap-1.5"
                title="全局同步实时行情与当前页数据"
              >
                <RefreshCw size={13} className="pointer-events-none" />
                <span className="hidden sm:inline pointer-events-none">
                  {refreshing ? '同步中' : '同步行情'}
                </span>
              </button>

              <div
                className="inline-flex rounded-lg p-0.5"
                style={{ backgroundColor: 'var(--bg-subtle)', border: '1px solid var(--border-hairline)' }}
                role="group"
                aria-label="主题切换"
              >
                <button
                  type="button"
                  data-testid="theme-light"
                  onClick={() => applyTheme('light')}
                  className="px-2.5 py-1 text-xs font-medium rounded-md border-0 cursor-pointer inline-flex items-center gap-1"
                  style={{
                    backgroundColor: theme === 'light' ? 'var(--bg-surface)' : 'transparent',
                    color: theme === 'light' ? 'var(--text-primary)' : 'var(--text-muted)',
                    boxShadow: theme === 'light' ? 'var(--shadow-subtle)' : 'none',
                  }}
                >
                  <Sun size={12} className="pointer-events-none" />
                  <span className="pointer-events-none">瓷白</span>
                </button>
                <button
                  type="button"
                  data-testid="theme-dark"
                  onClick={() => applyTheme('dark')}
                  className="px-2.5 py-1 text-xs font-medium rounded-md border-0 cursor-pointer inline-flex items-center gap-1"
                  style={{
                    backgroundColor: theme === 'dark' ? 'var(--bg-surface)' : 'transparent',
                    color: theme === 'dark' ? 'var(--accent)' : 'var(--text-muted)',
                    boxShadow: theme === 'dark' ? 'var(--shadow-subtle)' : 'none',
                  }}
                >
                  <Moon size={12} className="pointer-events-none" />
                  <span className="pointer-events-none">暗夜</span>
                </button>
              </div>
            </div>
          </div>

          <nav
            className="lg:hidden flex items-center gap-1.5 overflow-x-auto no-scrollbar pt-3 pb-0.5"
            aria-label="移动端导航"
          >
            {coreNav.map((item) => {
              const active = activeTab === item.id
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setActiveTab(item.id)}
                  className="px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap border-0 cursor-pointer shrink-0"
                  style={{
                    backgroundColor: active ? 'var(--accent-soft)' : 'var(--bg-surface)',
                    color: active ? 'var(--accent)' : 'var(--text-secondary)',
                  }}
                >
                  {item.label}
                </button>
              )
            })}
            <span
              className="w-px h-4 mx-1 shrink-0"
              style={{ backgroundColor: 'var(--border-strong)' }}
              aria-hidden="true"
            />
            {advNav.map((item) => {
              const active = activeTab === item.id
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setActiveTab(item.id)}
                  className="px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap border-0 cursor-pointer shrink-0"
                  style={{
                    backgroundColor: active ? 'var(--accent-soft)' : 'transparent',
                    color: active ? 'var(--accent)' : 'var(--text-muted)',
                  }}
                >
                  {item.label}
                </button>
              )
            })}
          </nav>
        </header>

        {/* Active Page Stage */}
        <main className="flex-1 px-4 lg:px-8 py-6">
          <div className="max-w-[1260px] mx-auto">
            {error && (
              <div
                className="surface-panel p-4 mb-5 text-sm"
                style={{ borderLeft: '3px solid var(--up)', color: 'var(--up)' }}
              >
                {error}
              </div>
            )}

            {loading && !dashboard ? (
              <div className="surface-panel p-12 text-center space-y-2">
                <div className="text-base font-medium">正在初始化复利罗盘与近 3 年市场数据...</div>
                <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                  首次启动会直连同步全量基金名录与 3 年行情到本地 SQLite 缓存，后续打开瞬间响应
                </div>
              </div>
            ) : dashboard ? (
              <>
                {activeTab === 'overview' && (
                  <OverviewPage
                    data={dashboard}
                    theme={theme}
                    onNavigate={setActiveTab}
                    onReload={loadDashboard}
                  />
                )}
                {activeTab === 'watchlist' && (
                  <WatchlistPage theme={theme} refreshTick={refreshTick} onNavigate={setActiveTab} />
                )}
                {activeTab === 'radar' && (
                  <RadarPage theme={theme} refreshTick={refreshTick} onNavigate={setActiveTab} />
                )}
                {activeTab === 'plan' && (
                  <PlanPortfolioPage data={dashboard} theme={theme} onReload={loadDashboard} />
                )}
                {activeTab === 'news' && <NewsPage />}
                {activeTab === 'ai' && <AICopilotPage data={dashboard} />}
              </>
            ) : null}
          </div>
        </main>
      </div>
    </div>
  )
}

export default App
