import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import type { EChartsOption } from 'echarts'
import { RefreshCw, Clock, AlertCircle, Activity } from 'lucide-react'
import { api, fmtMoney, fmtPct, signalToneColors, toneColor } from '../api'
import type { MinuteSeries, ThemeMode, WatchlistData } from '../types'
import { EChartBox } from './EChartBox'

interface Props {
  theme: ThemeMode
}

export function WatchlistPage({ theme }: Props) {
  const [data, setData] = useState<WatchlistData | null>(null)
  const [loading, setLoading] = useState(true)
  const [autoRefresh, setAutoRefresh] = useState(true)
  const [countdown, setCountdown] = useState(20)
  const [selectedSymbol, setSelectedSymbol] = useState<string>('')
  const [selectedName, setSelectedName] = useState<string>('')
  const [minuteData, setMinuteData] = useState<MinuteSeries | null>(null)
  const [minuteLoading, setMinuteLoading] = useState(false)

  const initializedRef = useRef(false)

  const loadWatchlist = useCallback(async (force = false) => {
    try {
      const res = await api.getWatchlist(force)
      setData(res)
      if (res.items.length > 0 && !initializedRef.current) {
        const firstMapped = res.items.find((it) => it.etf_symbol)
        if (firstMapped) {
          initializedRef.current = true
          setSelectedSymbol(firstMapped.etf_symbol)
          setSelectedName(`${firstMapped.fund_name}（对应 ${firstMapped.etf_name}）`)
        }
      }
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadWatchlist(false)
  }, [loadWatchlist])

  // Auto-refresh polling every 20s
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

  // Load minute intraday curve when symbol changes
  useEffect(() => {
    if (!selectedSymbol) return
    let active = true
    setMinuteLoading(true)
    api
      .getEtfMinute(selectedSymbol)
      .then((res) => {
        if (active) setMinuteData(res)
      })
      .finally(() => {
        if (active) setMinuteLoading(false)
      })
    return () => {
      active = false
    }
  }, [selectedSymbol])

  const isDark = theme === 'dark'
  const minuteOption: EChartsOption = useMemo(() => {
    const pts = minuteData?.points || []
    const prevClose = minuteData?.prev_close || 0
    const latestPct = pts.length > 0 ? pts[pts.length - 1].pct : 0
    const lineColor =
      latestPct >= 0 ? (isDark ? '#e26464' : '#c23b3b') : isDark ? '#39ab7b' : '#1b7a54'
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
          smooth: false,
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
        正在连接实时场内 ETF 行情源...
      </div>
    )
  }

  return (
    <div className="space-y-5">
      {/* Top Decision Window & Polling Control */}
      <section className="surface-panel p-5 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-start gap-3">
          <Clock
            size={20}
            className="mt-0.5 shrink-0"
            style={{ color: data?.trading_window.is_decision_window ? 'var(--up)' : 'var(--accent)' }}
          />
          <div>
            <div className="font-semibold text-base">{data?.trading_window.title}</div>
            <div className="text-sm mt-0.5" style={{ color: 'var(--text-secondary)' }}>
              {data?.trading_window.countdown_text} · 通过绑定底层场内 ETF 实时价格估算支付宝场外联接当日涨跌
            </div>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <label className="inline-flex items-center gap-2 text-sm cursor-pointer select-none" style={{ color: 'var(--text-secondary)' }}>
            <input
              type="checkbox"
              checked={autoRefresh}
              onChange={(e) => {
                setAutoRefresh(e.target.checked)
                setCountdown(20)
              }}
            />
            <span className="num">自动盯盘 ({autoRefresh ? `${countdown}s` : '已暂停'})</span>
          </label>
          <button
            type="button"
            onClick={() => {
              setCountdown(20)
              loadWatchlist(true)
            }}
            className="btn-secondary px-3.5 py-1.5 text-sm inline-flex items-center gap-1.5"
          >
            <RefreshCw size={14} />
            立即刷新
          </button>
        </div>
      </section>

      {/* Intraday Alert Strip */}
      {data && data.alerts.length > 0 && (
        <section className="surface-panel p-4 space-y-2" style={{ borderLeft: '3px solid var(--warn)' }}>
          <div className="text-sm font-semibold flex items-center gap-1.5">
            <AlertCircle size={15} style={{ color: 'var(--warn)' }} />
            盘中机会与过热异动提醒
          </div>
          {data.alerts.map((a, idx) => (
            <div key={idx} className="text-sm" style={{ color: 'var(--text-secondary)' }}>
              <strong style={{ color: 'var(--text-primary)' }}>{a.fund_name}</strong>：{a.text}
            </div>
          ))}
        </section>
      )}

      {/* Intraday Minute Chart */}
      <section className="surface-panel p-5">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
          <div>
            <h2 className="text-base font-semibold m-0 flex items-center gap-2">
              <Activity size={16} style={{ color: 'var(--accent)' }} />
              分时走势参考：{selectedName || '请选择下方持仓'}
            </h2>
            <p className="text-xs mt-1 mb-0" style={{ color: 'var(--text-muted)' }}>
              点击下方任意支付宝持仓行即可切换对应场内 ETF 实时分时图
            </p>
          </div>
          <div className="text-right">
            <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
              今日组合总估算盈亏
            </div>
            <div
              className="num text-lg font-semibold"
              style={{ color: toneColor(data?.summary.today_est_profit || 0) }}
            >
              {fmtMoney(data?.summary.today_est_profit || 0, true)} ({fmtPct(data?.summary.today_est_pct || 0)})
            </div>
          </div>
        </div>
        {minuteLoading ? (
          <div className="h-[250px] flex items-center justify-center text-sm" style={{ color: 'var(--text-muted)' }}>
            正在加载分时曲线...
          </div>
        ) : minuteData && minuteData.points.length > 0 ? (
          <EChartBox option={minuteOption} height={250} />
        ) : (
          <div className="h-[250px] flex items-center justify-center text-sm" style={{ color: 'var(--text-muted)' }}>
            当前非交易时段或该标的暂无分钟数据
          </div>
        )}
      </section>

      {/* Live Watchlist Table */}
      <section className="surface-panel p-5">
        <div className="flex items-center justify-between mb-3">
          <h2 className="text-base font-semibold m-0">持仓实时监控列表</h2>
          <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
            联接基金仓位约 95%，已按系数换算场外参考涨跌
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
                <th className="py-2.5 px-3 font-medium whitespace-nowrap">近3年水温</th>
                <th className="py-2.5 pl-3 font-medium whitespace-nowrap">盘中提醒</th>
              </tr>
            </thead>
            <tbody>
              {data?.items.map((item) => {
                const isSelected = selectedSymbol === item.etf_symbol
                const colors = signalToneColors(item.signal_tone)
                const q = item.live_quote
                return (
                  <tr
                    key={item.fund_code}
                    onClick={() => {
                      if (!item.etf_symbol) return
                      setSelectedSymbol(item.etf_symbol)
                      setSelectedName(`${item.fund_name}（对应 ${item.etf_name}）`)
                    }}
                    className={`table-row text-sm ${item.etf_symbol ? 'cursor-pointer' : ''}`}
                    style={isSelected && item.etf_symbol ? { backgroundColor: 'var(--accent-soft)' } : undefined}
                  >
                    <td className="py-3 pr-3">
                      <div className="font-medium">{item.fund_name}</div>
                      <div className="num text-xs" style={{ color: 'var(--text-muted)' }}>
                        {item.fund_code} · 持仓 {fmtMoney(item.current_amount)}
                      </div>
                    </td>
                    <td className="py-3 px-3 whitespace-nowrap">
                      <div>{item.etf_name}</div>
                      <div className="num text-xs" style={{ color: 'var(--text-muted)' }}>
                        {item.etf_code} {q ? `· 成交 ${q.turnover_yi}亿` : ''}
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
                      <div className="num text-xs mb-1" style={{ color: 'var(--text-secondary)' }}>
                        {item.temperature !== null ? `水温 ${item.temperature}°` : '待确认关联'}
                      </div>
                      <span
                        className="inline-block px-2 py-0.5 rounded text-xs font-medium"
                        style={{ color: colors.fg, backgroundColor: colors.bg }}
                      >
                        {item.signal_label}
                      </span>
                    </td>
                    <td className="py-3 pl-3 text-xs" style={{ color: 'var(--text-secondary)', maxWidth: 250 }}>
                      {item.alert_text ? (
                        <span style={{ color: item.alert_tone === 'risk' ? 'var(--up)' : 'var(--accent)', fontWeight: 500 }}>
                          {item.alert_text}
                        </span>
                      ) : item.is_qdii ? (
                        <span>QDII 场外按净值申购无场内高溢价，但受美港股隔夜与汇率影响</span>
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
    </div>
  )
}
