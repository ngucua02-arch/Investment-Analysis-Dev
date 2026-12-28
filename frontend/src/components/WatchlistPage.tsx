import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { EChartsOption } from 'echarts'
import { AlertCircle, Activity, Crosshair, Plus, Trash2, Search } from 'lucide-react'
import { api, fmtMoney, fmtPct, signalToneColors, toneColor } from '../api'
import type { CatalogItem, MinuteSeries, NavTab, ThemeMode, WatchlistData } from '../types'
import { EChartBox } from './EChartBox'

interface Props {
  theme: ThemeMode
  refreshTick: number
  onNavigate: (tab: NavTab) => void
}

export function WatchlistPage({ theme, refreshTick, onNavigate }: Props) {
  const [data, setData] = useState<WatchlistData | null>(null)
  const [loading, setLoading] = useState(true)
  const [autoRefresh, setAutoRefresh] = useState(true)
  const [countdown, setCountdown] = useState(20)
  const [selectedSymbol, setSelectedSymbol] = useState<string>('')
  const [selectedName, setSelectedName] = useState<string>('')
  const [minuteData, setMinuteData] = useState<MinuteSeries | null>(null)
  const [minuteLoading, setMinuteLoading] = useState(false)
  const initializedRef = useRef(false)
  const selectedSymbolRef = useRef('')

  // Sniper Observation Pool form state
  const [sniperQuery, setSniperQuery] = useState('')
  const [sniperCandidates, setSniperCandidates] = useState<CatalogItem[]>([])
  const [sniperSelected, setSniperSelected] = useState<CatalogItem | null>(null)
  const [sniperTempBelow, setSniperTempBelow] = useState('35')
  const [sniperVolRatio, setSniperVolRatio] = useState('1.5')

  useEffect(() => {
    selectedSymbolRef.current = selectedSymbol
  }, [selectedSymbol])

  const loadMinute = useCallback(async (sym: string, silent = false) => {
    if (!sym) return
    if (!silent) setMinuteLoading(true)
    try {
      const res = await api.getEtfMinute(sym)
      setMinuteData(res)
    } finally {
      if (!silent) setMinuteLoading(false)
    }
  }, [])

  const loadWatchlist = useCallback(
    async (force = false) => {
      try {
        const res = await api.getWatchlist(force)
        setData(res)
        let activeSym = selectedSymbolRef.current
        if (!initializedRef.current) {
          const firstMapped = res.items.find((it) => it.etf_symbol)
          if (firstMapped) {
            initializedRef.current = true
            activeSym = firstMapped.etf_symbol
            setSelectedSymbol(firstMapped.etf_symbol)
            setSelectedName(`${firstMapped.fund_name}（对应 ${firstMapped.etf_name}）`)
            loadMinute(firstMapped.etf_symbol, false)
            return
          }
        }
        // Keep intraday minute curve synchronized on every 20s poll!
        if (force && activeSym) {
          loadMinute(activeSym, true)
        }
      } finally {
        setLoading(false)
      }
    },
    [loadMinute],
  )

  useEffect(() => {
    loadWatchlist(refreshTick > 0)
  }, [loadWatchlist, refreshTick])

  useEffect(() => {
    if (!autoRefresh) return
    const timer = window.setInterval(() => {
      setCountdown((prev) => {
        if (prev <= 1) {
          loadWatchlist(true)
          return 20
        }
        return prev - 1
      })
    }, 1000)
    return () => window.clearInterval(timer)
  }, [autoRefresh, loadWatchlist])

  useEffect(() => {
    if (!sniperQuery.trim() || sniperSelected) {
      setSniperCandidates([])
      return
    }
    const t = window.setTimeout(() => {
      api.searchCatalog(sniperQuery).then((res) => setSniperCandidates(res.items.slice(0, 6)))
    }, 220)
    return () => window.clearTimeout(t)
  }, [sniperQuery, sniperSelected])

  const handleAddSniper = async (e: React.FormEvent) => {
    e.preventDefault()
    const code = sniperSelected?.fund_code || sniperQuery.trim().slice(0, 6)
    if (!/^\d{6}$/.test(code)) return
    await api.upsertWatchlistTarget({
      fund_code: code,
      fund_name: sniperSelected?.fund_name,
      category: sniperSelected?.category,
      etf_code: sniperSelected?.etf_code,
      etf_market: sniperSelected?.etf_market,
      etf_name: sniperSelected?.etf_name,
      target_temp_below: Number(sniperTempBelow) || 35,
      target_vol_ratio: Number(sniperVolRatio) || 1.5,
    })
    setSniperQuery('')
    setSniperSelected(null)
    loadWatchlist(true)
  }

  const handleDeleteSniper = async (code: string) => {
    await api.deleteWatchlistTarget(code)
    loadWatchlist(false)
  }

  const isDark = theme === 'dark'
  const minuteOption: EChartsOption = useMemo(() => {
    const pts = minuteData?.points || []
    const prevClose = minuteData?.prev_close || 0
    const latestPct = pts.length > 0 ? pts[pts.length - 1].pct : 0
    const lineColor = latestPct >= 0 ? (isDark ? '#e26464' : '#c23b3b') : isDark ? '#39ab7b' : '#1b7a54'
    const textColor = isDark ? '#aeb8c7' : '#4a5565'
    const gridBorder = isDark ? 'rgba(235,240,248,0.08)' : 'rgba(18,24,32,0.08)'

    return {
      tooltip: {
        trigger: 'axis',
        backgroundColor: isDark ? '#181f2a' : '#ffffff',
        borderColor: gridBorder,
        textStyle: { color: isDark ? '#edf1f7' : '#121820', fontSize: 13 },
        formatter: (params: unknown) => {
          const arr = params as { dataIndex: number }[]
          if (!arr?.length) return ''
          const pt = pts[arr[0].dataIndex]
          if (!pt) return ''
          return `${pt.time}<br/>场内现价：<b>${pt.price.toFixed(3)}</b><br/>涨跌幅：<b>${fmtPct(pt.pct)}</b>`
        },
      },
      grid: { left: 10, right: 20, top: 20, bottom: 24, containLabel: true },
      xAxis: {
        type: 'category',
        data: pts.map((p) => p.time),
        axisLine: { lineStyle: { color: gridBorder } },
        axisLabel: { color: textColor, fontSize: 11 },
      },
      yAxis: {
        type: 'value',
        scale: true,
        splitLine: { lineStyle: { color: gridBorder, type: 'dashed' } },
        axisLabel: { color: textColor, fontSize: 11, formatter: (v: number) => v.toFixed(3) },
      },
      series: [
        {
          type: 'line',
          data: pts.map((p) => p.price),
          showSymbol: false,
          lineStyle: { width: 2, color: lineColor },
          areaStyle: {
            color: {
              type: 'linear',
              x: 0,
              y: 0,
              x2: 0,
              y2: 1,
              colorStops: [
                { offset: 0, color: latestPct >= 0 ? 'rgba(194,59,59,0.16)' : 'rgba(27,122,84,0.16)' },
                { offset: 1, color: 'rgba(0,0,0,0)' },
              ],
            },
          },
          markLine: prevClose
            ? {
                silent: true,
                symbol: 'none',
                lineStyle: { type: 'dashed', color: textColor, width: 1 },
                label: { formatter: `昨收 ${prevClose.toFixed(3)}`, color: textColor, fontSize: 11 },
                data: [{ yAxis: prevClose }],
              }
            : undefined,
        },
      ],
    }
  }, [minuteData, isDark])

  if (loading && !data) {
    return (
      <div className="surface-panel p-8 text-center text-sm" style={{ color: 'var(--text-muted)' }}>
        正在直连实时场内 ETF 行情源...
      </div>
    )
  }

  return (
    <div className="space-y-5">
      {/* Intraday Alert Strip (No duplicated top-header trading window card!) */}
      {data && data.alerts.length > 0 && (
        <section className="surface-panel p-4 space-y-1.5" style={{ borderLeft: '3px solid var(--warn)' }}>
          <div className="text-sm font-semibold flex items-center gap-1.5">
            <AlertCircle size={15} style={{ color: 'var(--warn)' }} />
            盘中机会与观察池触发提醒
          </div>
          {data.alerts.map((a, idx) => (
            <div key={idx} className="text-sm" style={{ color: 'var(--text-secondary)' }}>
              <strong style={{ color: 'var(--text-primary)' }}>{a.fund_name}</strong>：{a.text}
            </div>
          ))}
        </section>
      )}

      {/* Intraday Minute Chart with integrated 20s auto-sync control */}
      <section className="surface-panel p-5">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
          <div>
            <h2 className="text-base font-semibold m-0 flex items-center gap-2">
              <Activity size={16} style={{ color: 'var(--accent)' }} />
              实时分时曲线：{selectedName || '点击下方任意标的切换'}
            </h2>
            <p className="text-xs mt-1 mb-0" style={{ color: 'var(--text-muted)' }}>
              分时图与下方行情表每 20 秒同步自动刷新（点顶部「同步行情」可立即强制刷新）
            </p>
          </div>
          <div className="flex items-center gap-4">
            <label
              className="inline-flex items-center gap-1.5 text-xs cursor-pointer select-none"
              style={{ color: 'var(--text-secondary)' }}
            >
              <input
                type="checkbox"
                checked={autoRefresh}
                onChange={(e) => {
                  setAutoRefresh(e.target.checked)
                  setCountdown(20)
                }}
              />
              <span className="num">自动盯盘 ({autoRefresh ? `${countdown}s` : '暂停'})</span>
            </label>
            <div className="text-right">
              <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                今日组合估算盈亏
              </div>
              <div
                className="num text-base font-semibold"
                style={{ color: toneColor(data?.summary.today_est_profit || 0) }}
              >
                {fmtMoney(data?.summary.today_est_profit || 0, true)} ({fmtPct(data?.summary.today_est_pct || 0)})
              </div>
            </div>
          </div>
        </div>
        {minuteLoading ? (
          <div className="h-[245px] flex items-center justify-center text-sm" style={{ color: 'var(--text-muted)' }}>
            正在加载实时分时曲线...
          </div>
        ) : minuteData && minuteData.points.length > 0 ? (
          <EChartBox option={minuteOption} height={245} />
        ) : (
          <div className="h-[245px] flex items-center justify-center text-sm" style={{ color: 'var(--text-muted)' }}>
            当前非交易时段或该标的暂无分钟分时数据
          </div>
        )}
      </section>

      {/* Holding Live Watchlist Table */}
      <section className="surface-panel p-5">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-base font-semibold m-0">已持有支付宝 ETF 实时盯盘</h2>
          <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
            点击任意行切换上方分时曲线
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="text-sm" style={{ color: 'var(--text-muted)', borderBottom: '1px solid var(--border-hairline)' }}>
                <th className="py-2.5 pr-3 font-medium whitespace-nowrap">支付宝场外基金</th>
                <th className="py-2.5 px-3 font-medium whitespace-nowrap">映射场内 ETF</th>
                <th className="py-2.5 px-3 font-medium text-right whitespace-nowrap">场内现价 / 涨跌</th>
                <th className="py-2.5 px-3 font-medium text-right whitespace-nowrap">预估今日盈亏</th>
                <th className="py-2.5 px-3 font-medium whitespace-nowrap">3年水温</th>
                <th className="py-2.5 pl-3 font-medium whitespace-nowrap">盘中提醒</th>
              </tr>
            </thead>
            <tbody>
              {data?.items.map((item) => {
                const isSelected = selectedSymbol === item.etf_symbol && !!item.etf_symbol
                const colors = signalToneColors(item.signal_tone)
                const q = item.live_quote
                return (
                  <tr
                    key={item.fund_code}
                    onClick={() => {
                      if (!item.etf_symbol) return
                      setSelectedSymbol(item.etf_symbol)
                      setSelectedName(`${item.fund_name}（对应 ${item.etf_name}）`)
                      loadMinute(item.etf_symbol, false)
                    }}
                    className={`table-row text-sm ${item.etf_symbol ? 'cursor-pointer' : ''}`}
                    style={isSelected ? { backgroundColor: 'var(--accent-soft)' } : undefined}
                  >
                    <td className="py-3 pr-3 whitespace-nowrap">
                      <div className="font-medium">{item.fund_name}</div>
                      <div className="num text-xs" style={{ color: 'var(--text-muted)' }}>
                        {item.fund_code} · 持仓 {fmtMoney(item.current_amount)}
                      </div>
                    </td>
                    <td className="py-3 px-3 whitespace-nowrap">
                      <div>{item.etf_name}</div>
                      <div className="num text-xs" style={{ color: 'var(--text-muted)' }}>
                        {item.etf_code || '未关联'} {q ? `· 成交 ${q.turnover_yi}亿` : ''}
                      </div>
                    </td>
                    <td className="py-3 px-3 text-right num whitespace-nowrap">
                      <div className="font-medium">{q ? q.price.toFixed(3) : '--'}</div>
                      <div className="text-xs font-medium" style={{ color: toneColor(q ? q.change_pct : 0) }}>
                        {q ? fmtPct(q.change_pct) : '--'}
                      </div>
                    </td>
                    <td className="py-3 px-3 text-right num whitespace-nowrap">
                      <div className="font-semibold" style={{ color: toneColor(item.today_est_profit) }}>
                        {fmtMoney(item.today_est_profit, true)}
                      </div>
                      <div className="text-xs" style={{ color: toneColor(item.today_est_pct) }}>
                        {fmtPct(item.today_est_pct)}
                      </div>
                    </td>
                    <td className="py-3 px-3 whitespace-nowrap">
                      <div className="num text-xs mb-0.5" style={{ color: 'var(--text-secondary)' }}>
                        {item.temperature !== null ? `${item.temperature}°` : '待确认'}
                      </div>
                      <span
                        className="inline-block px-2 py-0.5 rounded text-xs font-medium"
                        style={{ color: colors.fg, backgroundColor: colors.bg }}
                      >
                        {item.signal_label}
                      </span>
                    </td>
                    <td className="py-3 pl-3 text-xs" style={{ color: 'var(--text-secondary)', maxWidth: 260 }}>
                      {item.mapping_status === 'unmapped' ? (
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation()
                            onNavigate('plan')
                          }}
                          className="btn-secondary px-2 py-1 text-xs"
                        >
                          去绑定对应 ETF
                        </button>
                      ) : item.alert_text ? (
                        <span style={{ color: item.alert_tone === 'risk' ? 'var(--up)' : 'var(--accent)', fontWeight: 500 }}>
                          {item.alert_text}
                        </span>
                      ) : item.is_qdii ? (
                        <span>QDII 场外按净值申购无场内溢价</span>
                      ) : (
                        <span>波动正常，14:30 后复核即可</span>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* Sniper Observation Pool (NEW V3: Track unowned ETFs waiting for dips) */}
      <section className="surface-panel p-5 space-y-4">
        <div>
          <h2 className="text-base font-semibold m-0 flex items-center gap-2">
            <Crosshair size={16} style={{ color: 'var(--accent)' }} />
            自选蹲坑观察池（盯还没买、想等低位或放量再上车的 ETF）
          </h2>
          <p className="text-xs mt-1 mb-0" style={{ color: 'var(--text-secondary)' }}>
            添加想蹲守的支付宝场外 ETF，一旦跌破你设的 3 年水温线或出现大资金放量异动，立刻亮灯提示上车。
          </p>
        </div>

        <form onSubmit={handleAddSniper} className="grid grid-cols-1 sm:grid-cols-12 gap-2.5 items-end">
          <div className="sm:col-span-6 relative">
            <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
              搜索任意支付宝基金加入观察池
            </label>
            <div className="relative">
              <Search
                size={14}
                className="absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
                style={{ color: 'var(--text-muted)' }}
              />
              <input
                type="text"
                value={sniperQuery}
                onChange={(e) => {
                  setSniperQuery(e.target.value)
                  setSniperSelected(null)
                }}
                placeholder="输入代码或名称，如 机器人、科创50、证券、018344..."
                className="input-field w-full pl-9 text-sm"
              />
            </div>
            {sniperCandidates.length > 0 && (
              <div
                className="absolute z-30 left-0 right-0 mt-1 rounded-xl overflow-hidden max-h-48 overflow-y-auto"
                style={{
                  backgroundColor: 'var(--bg-surface)',
                  border: '1px solid var(--border-strong)',
                  boxShadow: 'var(--shadow-popover)',
                }}
              >
                {sniperCandidates.map((c) => (
                  <button
                    key={c.fund_code}
                    type="button"
                    onClick={() => {
                      setSniperSelected(c)
                      setSniperQuery(`${c.fund_code} ${c.fund_name}`)
                      setSniperCandidates([])
                    }}
                    className="w-full px-3 py-2 text-left text-xs flex justify-between border-0 bg-transparent cursor-pointer table-row"
                    style={{ color: 'var(--text-primary)' }}
                  >
                    <span className="truncate">
                      <strong className="num mr-1.5">{c.fund_code}</strong>
                      {c.fund_name}
                    </span>
                    <span style={{ color: 'var(--text-muted)' }}>{c.etf_code ? `ETF ${c.etf_code}` : '待绑定'}</span>
                  </button>
                ))}
              </div>
            )}
          </div>
          <div className="sm:col-span-2">
            <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
              水温低于 (°)
            </label>
            <input
              type="number"
              value={sniperTempBelow}
              onChange={(e) => setSniperTempBelow(e.target.value)}
              className="input-field w-full num text-sm"
            />
          </div>
          <div className="sm:col-span-2">
            <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
              或放量达 (倍)
            </label>
            <input
              type="number"
              step="0.1"
              value={sniperVolRatio}
              onChange={(e) => setSniperVolRatio(e.target.value)}
              className="input-field w-full num text-sm"
            />
          </div>
          <div className="sm:col-span-2">
            <button type="submit" className="btn-primary w-full py-2 text-xs inline-flex items-center justify-center gap-1 h-[39px]">
              <Plus size={14} />
              加入蹲坑
            </button>
          </div>
        </form>

        {data && data.sniper_targets.length > 0 ? (
          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="text-xs" style={{ color: 'var(--text-muted)', borderBottom: '1px solid var(--border-hairline)' }}>
                  <th className="py-2 pr-3 font-medium whitespace-nowrap">蹲坑标的</th>
                  <th className="py-2 px-3 font-medium text-right whitespace-nowrap">实时涨跌</th>
                  <th className="py-2 px-3 font-medium text-right whitespace-nowrap">当前3年水温 / 目标</th>
                  <th className="py-2 px-3 font-medium text-right whitespace-nowrap">折算量比 / 目标</th>
                  <th className="py-2 px-3 font-medium whitespace-nowrap">触发状态</th>
                  <th className="py-2 pl-3 font-medium text-right whitespace-nowrap">操作</th>
                </tr>
              </thead>
              <tbody>
                {data.sniper_targets.map((t) => (
                  <tr
                    key={t.fund_code}
                    onClick={() => {
                      if (!t.etf_symbol) return
                      setSelectedSymbol(t.etf_symbol)
                      setSelectedName(`[蹲坑] ${t.fund_name}（对应 ${t.etf_name}）`)
                      loadMinute(t.etf_symbol, false)
                    }}
                    className={`table-row text-sm ${t.etf_symbol ? 'cursor-pointer' : ''}`}
                  >
                    <td className="py-2.5 pr-3 whitespace-nowrap">
                      <div className="font-medium">{t.fund_name}</div>
                      <div className="num text-xs" style={{ color: 'var(--text-muted)' }}>
                        {t.fund_code} → ETF {t.etf_code || '未关联'}
                      </div>
                    </td>
                    <td
                      className="py-2.5 px-3 text-right num whitespace-nowrap"
                      style={{ color: toneColor(t.live_quote?.change_pct || 0) }}
                    >
                      {t.live_quote ? fmtPct(t.live_quote.change_pct) : '--'}
                    </td>
                    <td className="py-2.5 px-3 text-right num whitespace-nowrap">
                      {t.temperature !== null ? `${t.temperature}°` : '--'} / ≤{t.target_temp_below}°
                    </td>
                    <td className="py-2.5 px-3 text-right num whitespace-nowrap">
                      {t.volume_ratio}x / ≥{t.target_vol_ratio}x
                    </td>
                    <td className="py-2.5 px-3 whitespace-nowrap">
                      <span
                        className="px-2 py-0.5 rounded text-xs font-medium"
                        style={{
                          color: t.triggered ? 'var(--accent)' : 'var(--text-secondary)',
                          backgroundColor: t.triggered ? 'var(--accent-soft)' : 'var(--bg-subtle)',
                        }}
                      >
                        {t.trigger_reason}
                      </span>
                    </td>
                    <td className="py-2.5 pl-3 text-right whitespace-nowrap">
                      <button
                        type="button"
                        onClick={(e) => {
                          e.stopPropagation()
                          handleDeleteSniper(t.fund_code)
                        }}
                        className="btn-secondary p-1.5"
                        style={{ color: 'var(--up)' }}
                        title="移出观察池"
                      >
                        <Trash2 size={13} />
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div className="text-xs py-2" style={{ color: 'var(--text-muted)' }}>
            观察池为空。可以在上方搜索添加，或去「全场资金雷达」看到心仪低位赛道一键加入蹲坑。
          </div>
        )}
      </section>
    </div>
  )
}
