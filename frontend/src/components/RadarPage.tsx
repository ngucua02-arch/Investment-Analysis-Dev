import { useCallback, useEffect, useMemo, useState } from 'react'
import type { EChartsOption } from 'echarts'
import { Radar, RefreshCw, Info, Compass } from 'lucide-react'
import { api, fmtPct, signalToneColors, toneColor } from '../api'
import type { RadarData, ThemeMode } from '../types'
import { EChartBox } from './EChartBox'

interface Props {
  theme: ThemeMode
}

export function RadarPage({ theme }: Props) {
  const [data, setData] = useState<RadarData | null>(null)
  const [loading, setLoading] = useState(true)

  const loadRadar = useCallback(async (refresh = false) => {
    setLoading(true)
    try {
      const res = await api.getRadar(refresh)
      setData(res)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadRadar(false)
  }, [loadRadar])

  const isDark = theme === 'dark'
  const flowChartOption: EChartsOption = useMemo(() => {
    const hist = data?.smart_money.market_flow_history || []
    const textColor = isDark ? '#aeb8c7' : '#4a5565'
    const gridBorder = isDark ? 'rgba(235,240,248,0.08)' : 'rgba(18,24,32,0.08)'
    return {
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: isDark ? '#181f2a' : '#ffffff',
        borderColor: gridBorder,
        textStyle: { color: isDark ? '#edf1f7' : '#121820', fontSize: 13 },
      },
      legend: {
        top: 0,
        right: 0,
        textStyle: { color: textColor, fontSize: 12 },
      },
      grid: { left: 10, right: 16, top: 34, bottom: 22, containLabel: true },
      xAxis: {
        type: 'category',
        data: hist.map((h) => h.date.slice(5)),
        axisLine: { lineStyle: { color: gridBorder } },
        axisLabel: { color: textColor, fontSize: 11 },
      },
      yAxis: {
        type: 'value',
        name: '亿元',
        nameTextStyle: { color: textColor, fontSize: 11 },
        splitLine: { lineStyle: { color: gridBorder, type: 'dashed' } },
        axisLabel: { color: textColor, fontSize: 11 },
      },
      series: [
        {
          name: '超大单净流入',
          type: 'bar',
          barMaxWidth: 14,
          data: hist.map((h) => ({
            value: h.super_net_yi,
            itemStyle: {
              color:
                h.super_net_yi >= 0
                  ? isDark
                    ? '#e26464'
                    : '#c23b3b'
                  : isDark
                    ? '#39ab7b'
                    : '#1b7a54',
              borderRadius: h.super_net_yi >= 0 ? [3, 3, 0, 0] : [0, 0, 3, 3],
            },
          })),
        },
        {
          name: '主力总净流入',
          type: 'line',
          smooth: true,
          symbolSize: 5,
          lineStyle: { width: 2, color: isDark ? '#cfa968' : '#0f5c45' },
          itemStyle: { color: isDark ? '#cfa968' : '#0f5c45' },
          data: hist.map((h) => h.main_net_yi),
        },
      ],
    }
  }, [data, isDark])

  if (loading && !data) {
    return (
      <div className="surface-panel p-8 text-center text-sm" style={{ color: 'var(--text-muted)' }}>
        正在扫描六大核心宽基 ETF 放量异动与全市场超大单资金流...
      </div>
    )
  }

  const sm = data?.smart_money
  const smColors = signalToneColors(sm?.verdict_tone || 'neutral')

  return (
    <div className="space-y-6">
      {/* National Team / Smart Money Hero Panel */}
      {sm && (
        <section className="surface-panel p-6">
          <div className="flex flex-wrap items-start justify-between gap-4 pb-5" style={{ borderBottom: '1px solid var(--border-hairline)' }}>
            <div className="space-y-1.5 max-w-3xl">
              <div className="flex flex-wrap items-center gap-2.5">
                <Radar size={18} style={{ color: 'var(--accent)' }} />
                <h2 className="text-lg font-semibold m-0">主力 / 国家队宽基入场时机雷达</h2>
                <span
                  className="px-2.5 py-0.5 rounded-md text-xs font-semibold"
                  style={{ color: smColors.fg, backgroundColor: smColors.bg }}
                >
                  综合信号分 {sm.radar_score} / 100
                </span>
              </div>
              <div className="text-base font-semibold pt-1" style={{ color: smColors.fg }}>
                {sm.verdict}
              </div>
              <p className="text-sm m-0" style={{ color: 'var(--text-secondary)' }}>
                {sm.explanation}
              </p>
            </div>
            <button
              type="button"
              onClick={() => loadRadar(true)}
              disabled={loading}
              className="btn-secondary px-3.5 py-2 text-sm inline-flex items-center gap-1.5"
            >
              <RefreshCw size={14} />
              重新扫描盘面
            </button>
          </div>

          {/* Key Smart-Money Metrics */}
          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 py-5" style={{ borderBottom: '1px solid var(--border-hairline)' }}>
            <div>
              <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                六大宽基今日总成交额
              </div>
              <div className="num text-xl font-semibold mt-1">{sm.basket_turnover_yi} 亿元</div>
              <div className="num text-xs mt-0.5" style={{ color: 'var(--text-secondary)' }}>
                20日均额 {sm.basket_avg_turnover_yi} 亿
              </div>
            </div>
            <div>
              <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                宽基整体放量倍数
              </div>
              <div
                className="num text-xl font-semibold mt-1"
                style={{ color: sm.basket_volume_ratio >= 1.5 ? 'var(--accent)' : 'var(--text-primary)' }}
              >
                {sm.basket_volume_ratio}x
              </div>
              <div className="text-xs mt-0.5" style={{ color: 'var(--text-secondary)' }}>
                &gt;1.6x 且下跌常为护盘吸筹
              </div>
            </div>
            <div>
              <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                近5日全市场超大单净流
              </div>
              <div className="num text-xl font-semibold mt-1" style={{ color: toneColor(sm.super_5d_net_yi) }}>
                {sm.super_5d_net_yi > 0 ? '+' : ''}
                {sm.super_5d_net_yi} 亿
              </div>
              <div className="text-xs mt-0.5" style={{ color: 'var(--text-secondary)' }}>
                最新统计日 {sm.latest_flow_date || '--'}
              </div>
            </div>
            <div>
              <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                核心宽基平均估值温度
              </div>
              <div className="num text-xl font-semibold mt-1">{sm.avg_broad_temperature}°</div>
              <div className="text-xs mt-0.5" style={{ color: 'var(--text-secondary)' }}>
                &lt;40° 低位放量胜率最高
              </div>
            </div>
          </div>

          {/* Six Broad ETFs Monitoring Table */}
          <div className="overflow-x-auto mt-4">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="text-sm" style={{ color: 'var(--text-muted)', borderBottom: '1px solid var(--border-hairline)' }}>
                  <th className="py-2.5 pr-3 font-medium whitespace-nowrap">核心宽基 ETF</th>
                  <th className="py-2.5 px-3 font-medium whitespace-nowrap">市场角色</th>
                  <th className="py-2.5 px-3 font-medium text-right whitespace-nowrap">最新价 / 涨跌</th>
                  <th className="py-2.5 px-3 font-medium text-right whitespace-nowrap">今日成交 / 20日均</th>
                  <th className="py-2.5 px-3 font-medium text-right whitespace-nowrap">放量倍数</th>
                  <th className="py-2.5 px-3 font-medium text-right whitespace-nowrap">近5日放量</th>
                  <th className="py-2.5 pl-3 font-medium whitespace-nowrap">大资金状态灯</th>
                </tr>
              </thead>
              <tbody>
                {sm.broad_etfs.map((b) => {
                  const c = signalToneColors(b.tone)
                  return (
                    <tr key={b.etf_code} className="table-row text-sm">
                      <td className="py-3 pr-3">
                        <div className="font-medium">{b.name}</div>
                        <div className="num text-xs" style={{ color: 'var(--text-muted)' }}>
                          {b.etf_code} · 温度 {b.temperature}°
                        </div>
                      </td>
                      <td className="py-3 px-3 text-xs" style={{ color: 'var(--text-secondary)' }}>
                        {b.role}
                      </td>
                      <td className="py-3 px-3 text-right num whitespace-nowrap">
                        <div>{b.price.toFixed(3)}</div>
                        <div className="text-xs" style={{ color: toneColor(b.change_pct) }}>
                          {fmtPct(b.change_pct)}
                        </div>
                      </td>
                      <td className="py-3 px-3 text-right num whitespace-nowrap">
                        {b.turnover_yi}亿 / {b.avg_turnover_20d_yi}亿
                      </td>
                      <td
                        className="py-3 px-3 text-right num font-semibold whitespace-nowrap"
                        style={{ color: b.volume_ratio >= 1.5 ? 'var(--accent)' : 'var(--text-primary)' }}
                      >
                        {b.volume_ratio}x
                      </td>
                      <td className="py-3 px-3 text-right num whitespace-nowrap">{b.recent_5d_surge_days} 天</td>
                      <td className="py-3 pl-3 whitespace-nowrap">
                        <span
                          className="inline-block px-2.5 py-0.5 rounded-md text-xs font-medium"
                          style={{ color: c.fg, backgroundColor: c.bg }}
                        >
                          {b.status}
                        </span>
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>

          <div className="mt-4 flex items-start gap-2 text-xs" style={{ color: 'var(--text-muted)' }}>
            <Info size={14} className="shrink-0 mt-0.5" />
            <span>{sm.methodology_note}</span>
          </div>
        </section>
      )}

      {/* Market Super-Large Order Flow Chart */}
      {sm && sm.market_flow_history.length > 0 && (
        <section className="surface-panel p-5">
          <div className="flex items-center justify-between mb-2">
            <h2 className="text-base font-semibold m-0">近 15 日全市场超大单与主力资金净流向</h2>
            <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
              红柱为资金净流入，绿柱为资金净流出
            </span>
          </div>
          <EChartBox option={flowChartOption} height={250} />
        </section>
      )}

      {/* Beginner 3-Lamp Holding Timing Matrix */}
      <section className="surface-panel p-6">
        <div className="flex items-center gap-2 mb-1">
          <Compass size={18} style={{ color: 'var(--accent)' }} />
          <h2 className="text-base font-semibold m-0">小白 3 盏灯 · 你的持仓时机深度体检</h2>
        </div>
        <p className="text-sm mt-0 mb-5" style={{ color: 'var(--text-secondary)' }}>
          不懂 PE/均线没关系：温度越低越便宜、距年内高点回撤越深安全边际越高、时机分越高越适合定投加码。
        </p>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          {data?.holding_signals.map((hs) => {
            const m = hs.metrics
            const toneColors = signalToneColors(m.signal_tone)
            return (
              <div
                key={hs.fund_code}
                className="p-4 rounded-xl"
                style={{ border: '1px solid var(--border-hairline)', backgroundColor: 'var(--bg-elevated)' }}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="font-semibold text-sm">{hs.fund_name}</div>
                    <div className="num text-xs mt-0.5" style={{ color: 'var(--text-muted)' }}>
                      {hs.fund_code} · {hs.category} · 对应 ETF {hs.etf_code}
                    </div>
                  </div>
                  <span
                    className="px-2.5 py-0.5 rounded-md text-xs font-semibold shrink-0"
                    style={{ color: toneColors.fg, backgroundColor: toneColors.bg }}
                  >
                    {m.signal_label}
                  </span>
                </div>

                {/* Valuation temperature meter */}
                <div className="mt-3.5">
                  <div className="flex justify-between text-xs mb-1">
                    <span style={{ color: 'var(--text-muted)' }}>近3年水温（{m.temp_zone}）</span>
                    <span className="num font-semibold">
                      {m.temperature !== null ? `${m.temperature}° / 100°` : '待确认关联'}
                    </span>
                  </div>
                  <div className="h-2 rounded-full overflow-hidden" style={{ backgroundColor: 'var(--bg-subtle)' }}>
                    <div
                      className="h-full rounded-full"
                      style={{
                        width: m.temperature !== null ? `${Math.min(100, Math.max(4, m.temperature))}%` : '0%',
                        backgroundColor:
                          (m.temperature ?? 50) < 35
                            ? 'var(--accent)'
                            : (m.temperature ?? 50) < 68
                              ? 'var(--info)'
                              : 'var(--up)',
                      }}
                    />
                  </div>
                </div>

                <div className="grid grid-cols-3 gap-2 mt-3.5 text-xs">
                  <div className="surface-subtle px-2.5 py-2">
                    <div style={{ color: 'var(--text-muted)' }}>时机综合分</div>
                    <div className="num text-sm font-semibold mt-0.5">
                      {m.timing_score !== null ? `${m.timing_score} 分` : '--'}
                    </div>
                  </div>
                  <div className="surface-subtle px-2.5 py-2">
                    <div style={{ color: 'var(--text-muted)' }}>距年内高点</div>
                    <div className="num text-sm font-semibold mt-0.5" style={{ color: toneColor(m.drawdown_1y_pct) }}>
                      {m.drawdown_1y_pct}%
                    </div>
                  </div>
                  <div className="surface-subtle px-2.5 py-2">
                    <div style={{ color: 'var(--text-muted)' }}>半年线乖离</div>
                    <div className="num text-sm font-semibold mt-0.5" style={{ color: toneColor(m.ma120_bias_pct) }}>
                      {fmtPct(m.ma120_bias_pct)}
                    </div>
                  </div>
                </div>

                <p className="text-xs mt-3 mb-0 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                  {m.beginner_advice}
                </p>
              </div>
            )
          })}
        </div>
      </section>
    </div>
  )
}
