import { useCallback, useEffect, useMemo, useState } from 'react'
import type { EChartsOption } from 'echarts'
import { Radar, Flame, Gauge, Crosshair, Check } from 'lucide-react'
import { api, fmtPct, signalToneColors, toneColor } from '../api'
import type { NavTab, RadarData, SectorHotItem, ThemeMode } from '../types'
import { EChartBox } from './EChartBox'
import { HelpTip } from './HelpTip'

interface Props {
  theme: ThemeMode
  refreshTick: number
  onNavigate: (tab: NavTab) => void
}

type BoardSort = 'volume' | 'momentum' | 'dip'

export function RadarPage({ theme, refreshTick, onNavigate }: Props) {
  const [data, setData] = useState<RadarData | null>(null)
  const [loading, setLoading] = useState(true)
  const [sortMode, setSortMode] = useState<BoardSort>('volume')
  const [addedCodes, setAddedCodes] = useState<Record<string, boolean>>({})

  const loadRadar = useCallback(async (refresh = false) => {
    setLoading(true)
    try {
      const res = await api.getRadar(refresh)
      setData(res)
      if (res.existing_sniper_codes) {
        const init: Record<string, boolean> = {}
        res.existing_sniper_codes.forEach((c) => {
          init[c] = true
        })
        setAddedCodes(init)
      }
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    loadRadar(refreshTick > 0)
  }, [loadRadar, refreshTick])

  const sortedSectors = useMemo(() => {
    const list = [...(data?.sector_board || [])]
    if (sortMode === 'volume') {
      return list.sort((a, b) => b.volume_ratio - a.volume_ratio)
    }
    if (sortMode === 'momentum') {
      return list.sort((a, b) => b.return_5d_pct - a.return_5d_pct)
    }
    return list.sort((a, b) => (a.temperature ?? 999) - (b.temperature ?? 999))
  }, [data?.sector_board, sortMode])

  const handleQuickSniper = async (row: SectorHotItem) => {
    await api.upsertWatchlistTarget({
      fund_code: row.alipay_code,
      fund_name: row.alipay_name,
      category: row.sector.includes('宽基') ? 'A股宽基' : row.sector.includes('黄金') ? '黄金商品' : '行业主题',
      etf_code: row.etf_code,
      etf_market: row.symbol.slice(0, 2),
      etf_name: row.name,
      target_temp_below: 35,
      target_vol_ratio: 1.5,
      preserve_existing: true,
    })
    setAddedCodes((prev) => ({ ...prev, [row.alipay_code]: true }))
  }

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
      legend: { top: 0, right: 0, textStyle: { color: textColor, fontSize: 12 } },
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
        正在扫描全场 18 大赛道 ETF 放量动量、股债性价比 ERP 与国家队宽基资金流...
      </div>
    )
  }

  const sm = data?.smart_money
  const erp = data?.erp
  const smColors = signalToneColors(sm?.verdict_tone || 'neutral')
  const erpColors = signalToneColors(erp?.tone || 'neutral')

  return (
    <div className="space-y-6">
      {/* 1. Macro ERP Stock-vs-Bond大周期温度计 (NEW V3) */}
      {erp && (
        <section className="surface-panel p-6">
          <div className="flex flex-wrap items-start justify-between gap-4">
            <div className="space-y-1.5 max-w-3xl">
              <div className="flex flex-wrap items-center gap-2">
                <Gauge size={18} style={{ color: 'var(--accent)' }} />
                <h2 className="text-base font-semibold m-0">
                  全市场大周期温度计：股票比国债划算度（ERP）
                  <HelpTip text="股票比国债划算度（ERP）= (1 ÷ 沪深300市盈率) - 10年期国债收益率。数值越高（如 >5%），说明买股票长期比存国债多赚得多，通常处于历史大底区间。" />
                </h2>
                <span
                  className="px-2.5 py-0.5 rounded-md text-xs font-semibold"
                  style={{ color: erpColors.fg, backgroundColor: erpColors.bg }}
                >
                  {erp.zone}
                </span>
              </div>
              <p className="text-sm m-0" style={{ color: 'var(--text-secondary)' }}>
                {erp.advice}
              </p>
            </div>

            {erp.available && (
              <div className="grid grid-cols-3 gap-3 shrink-0 num text-right">
                <div className="surface-subtle px-3 py-2">
                  <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                    股票比国债多赚
                  </div>
                  <div className="text-lg font-semibold mt-0.5" style={{ color: erpColors.fg }}>
                    {erp.erp_pct}%
                  </div>
                </div>
                <div className="surface-subtle px-3 py-2">
                  <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                    沪深300 PE / 股息
                  </div>
                  <div className="text-sm font-semibold mt-1">
                    {erp.csi300_pe} / {erp.csi300_div_yield_pct}%
                  </div>
                </div>
                <div className="surface-subtle px-3 py-2">
                  <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                    10年国债基准
                  </div>
                  <div className="text-sm font-semibold mt-1">{erp.bond_10y_yield_pct}%</div>
                </div>
              </div>
            )}
          </div>
          <div className="text-xs mt-3" style={{ color: 'var(--text-muted)' }}>
            中证官方估值日期：{erp.pe_date || '--'} · 债券基准：{erp.bond_source}
          </div>
        </section>
      )}

      {/* 2. Full-Market 18-Sector ETF Smart-Money Hotboard (NEW V3) */}
      <section className="surface-panel p-6">
        <div className="flex flex-wrap items-center justify-between gap-3 pb-4" style={{ borderBottom: '1px solid var(--border-hairline)' }}>
          <div>
            <h2 className="text-base font-semibold m-0 flex items-center gap-2">
              <Flame size={17} style={{ color: 'var(--accent)' }} />
              全场 18 大热门赛道主力放量与轮动榜（附支付宝场外代码）
            </h2>
            <p className="text-xs mt-1 mb-0" style={{ color: 'var(--text-secondary)' }}>
              盘中放量倍数已按当日开盘时间进度折算；看到低位或主力放量主线，可直接一键加入「蹲坑观察池」。
            </p>
          </div>

          <div className="inline-flex rounded-lg p-0.5" style={{ backgroundColor: 'var(--bg-subtle)' }}>
            {(
              [
                ['volume', '资金放量主攻榜'],
                ['momentum', '5日强势轮动榜'],
                ['dip', '3年低位蹲坑榜'],
              ] as const
            ).map(([k, lb]) => (
              <button
                key={k}
                type="button"
                onClick={() => setSortMode(k)}
                className="px-3 py-1.5 text-xs font-medium rounded-md border-0 cursor-pointer"
                style={{
                  backgroundColor: sortMode === k ? 'var(--bg-surface)' : 'transparent',
                  color: sortMode === k ? 'var(--accent)' : 'var(--text-secondary)',
                  boxShadow: sortMode === k ? 'var(--shadow-subtle)' : 'none',
                }}
              >
                {lb}
              </button>
            ))}
          </div>
        </div>

        <div className="overflow-x-auto mt-3">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="text-xs" style={{ color: 'var(--text-muted)', borderBottom: '1px solid var(--border-hairline)' }}>
                <th className="py-2 pr-2 font-medium whitespace-nowrap">赛道与场内 ETF</th>
                <th className="py-2 px-2 font-medium whitespace-nowrap">支付宝场外代码</th>
                <th className="py-2 px-2 font-medium text-right whitespace-nowrap">今日 / 5日 / 20日</th>
                <th className="py-2 px-2 font-medium text-right whitespace-nowrap">预计量比</th>
                <th className="py-2 px-2 font-medium text-right whitespace-nowrap">3年水温</th>
                <th className="py-2 px-2 font-medium whitespace-nowrap">主线标签</th>
                <th className="py-2 pl-2 font-medium text-right whitespace-nowrap">蹲坑</th>
              </tr>
            </thead>
            <tbody>
              {sortedSectors.map((row) => {
                const c = signalToneColors(row.tone)
                const isAdded = addedCodes[row.alipay_code]
                return (
                  <tr key={row.etf_code} className="table-row text-xs">
                    <td className="py-2 pr-2">
                      <div className="font-medium text-sm whitespace-nowrap">{row.sector}</div>
                      <div className="num text-[11px] whitespace-nowrap" style={{ color: 'var(--text-muted)' }}>
                        {row.etf_code} {row.name}
                      </div>
                    </td>
                    <td className="py-2 px-2">
                      <div className="font-medium truncate max-w-[170px]" title={row.alipay_name}>
                        {row.alipay_name}
                      </div>
                      <div className="num text-[11px]" style={{ color: 'var(--accent)' }}>
                        {row.alipay_code}
                      </div>
                    </td>
                    <td className="py-2 px-2 text-right num whitespace-nowrap">
                      <span style={{ color: toneColor(row.change_1d_pct), fontWeight: 600 }}>
                        {fmtPct(row.change_1d_pct)}
                      </span>
                      <span style={{ color: 'var(--text-muted)' }}> / </span>
                      <span style={{ color: toneColor(row.return_5d_pct) }}>{fmtPct(row.return_5d_pct)}</span>
                      <span style={{ color: 'var(--text-muted)' }}> / </span>
                      <span style={{ color: toneColor(row.return_20d_pct) }}>{fmtPct(row.return_20d_pct)}</span>
                    </td>
                    <td
                      className="py-2 px-2 text-right num font-semibold whitespace-nowrap text-sm"
                      style={{ color: row.volume_ratio >= 1.4 ? 'var(--accent)' : 'var(--text-primary)' }}
                    >
                      {row.volume_ratio}x
                    </td>
                    <td className="py-2 px-2 text-right num whitespace-nowrap text-sm">
                      {row.temperature !== null ? `${row.temperature}°` : '待同步'}
                    </td>
                    <td className="py-2 px-2 whitespace-nowrap">
                      <span
                        className="px-2 py-0.5 rounded text-[11px] font-medium"
                        style={{ color: c.fg, backgroundColor: c.bg }}
                      >
                        {row.tag}
                      </span>
                    </td>
                    <td className="py-2 pl-2 text-right whitespace-nowrap">
                      {isAdded ? (
                        <button
                          type="button"
                          onClick={() => onNavigate('watchlist')}
                          className="btn-secondary px-2 py-1 text-xs inline-flex items-center gap-1"
                          style={{ color: 'var(--accent)' }}
                        >
                          <Check size={11} />
                          已加
                        </button>
                      ) : (
                        <button
                          type="button"
                          onClick={() => handleQuickSniper(row)}
                          className="btn-secondary px-2.5 py-1 text-xs inline-flex items-center gap-1"
                        >
                          <Crosshair size={12} />
                          加蹲坑
                        </button>
                      )}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </section>

      {/* 3. National Team 6 Broad ETFs Radar (with Fixed Intraday Volume Projection!) */}
      {sm && (
        <section className="surface-panel p-6">
          <div className="flex flex-wrap items-start justify-between gap-4 pb-4" style={{ borderBottom: '1px solid var(--border-hairline)' }}>
            <div className="space-y-1.5 max-w-3xl">
              <div className="flex flex-wrap items-center gap-2.5">
                <Radar size={18} style={{ color: 'var(--accent)' }} />
                <h2 className="text-base font-semibold m-0">主力 / 国家队宽基入场时机雷达</h2>
                <span
                  className="px-2.5 py-0.5 rounded-md text-xs font-semibold"
                  style={{ color: smColors.fg, backgroundColor: smColors.bg }}
                >
                  信号分 {sm.radar_score} / 100
                </span>
              </div>
              <div className="text-sm font-semibold pt-0.5" style={{ color: smColors.fg }}>
                {sm.verdict}
              </div>
              <p className="text-sm m-0" style={{ color: 'var(--text-secondary)' }}>
                {sm.explanation}
              </p>
            </div>
          </div>

          <div className="grid grid-cols-2 lg:grid-cols-4 gap-4 py-4" style={{ borderBottom: '1px solid var(--border-hairline)' }}>
            <div>
              <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                {sm.is_intraday_projected ? `六大宽基预估全天成交 (进度${sm.intraday_progress_pct}%)` : '六大宽基全天总成交额'}
              </div>
              <div className="num text-lg font-semibold mt-1">{sm.basket_projected_turnover_yi} 亿元</div>
              <div className="num text-xs mt-0.5" style={{ color: 'var(--text-secondary)' }}>
                已成交 {sm.basket_turnover_yi}亿 · 20日均 {sm.basket_avg_turnover_yi}亿
              </div>
            </div>
            <div>
              <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                折算整体放量倍数
              </div>
              <div
                className="num text-lg font-semibold mt-1"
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
              <div className="num text-lg font-semibold mt-1" style={{ color: toneColor(sm.super_5d_net_yi) }}>
                {sm.super_5d_net_yi > 0 ? '+' : ''}
                {sm.super_5d_net_yi} 亿
              </div>
              <div className="text-xs mt-0.5" style={{ color: 'var(--text-secondary)' }}>
                统计日 {sm.latest_flow_date || '--'}
              </div>
            </div>
            <div>
              <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                核心宽基平均 3 年水温
              </div>
              <div className="num text-lg font-semibold mt-1">
                {sm.avg_broad_temperature !== null ? `${sm.avg_broad_temperature}°` : '待同步'}
              </div>
              <div className="text-xs mt-0.5" style={{ color: 'var(--text-secondary)' }}>
                &lt;40° 低位放量胜率最高
              </div>
            </div>
          </div>

          <div className="overflow-x-auto mt-3">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="text-sm" style={{ color: 'var(--text-muted)', borderBottom: '1px solid var(--border-hairline)' }}>
                  <th className="py-2.5 pr-3 font-medium whitespace-nowrap">核心宽基 ETF</th>
                  <th className="py-2.5 px-3 font-medium whitespace-nowrap">市场角色</th>
                  <th className="py-2.5 px-3 font-medium text-right whitespace-nowrap">最新价 / 涨跌</th>
                  <th className="py-2.5 px-3 font-medium text-right whitespace-nowrap">预估全天 / 20日均</th>
                  <th className="py-2.5 px-3 font-medium text-right whitespace-nowrap">折算放量</th>
                  <th className="py-2.5 px-3 font-medium text-right whitespace-nowrap">近5日放量</th>
                  <th className="py-2.5 pl-3 font-medium whitespace-nowrap">大资金状态灯</th>
                </tr>
              </thead>
              <tbody>
                {sm.broad_etfs.map((b) => {
                  const c = signalToneColors(b.tone)
                  return (
                    <tr key={b.etf_code} className="table-row text-sm">
                      <td className="py-3 pr-3 whitespace-nowrap">
                        <div className="font-medium">{b.name}</div>
                        <div className="num text-xs" style={{ color: 'var(--text-muted)' }}>
                          {b.etf_code} · 3年水温 {b.temperature !== null ? `${b.temperature}°` : '待同步'}
                        </div>
                      </td>
                      <td className="py-3 px-3 text-xs whitespace-nowrap" style={{ color: 'var(--text-secondary)' }}>
                        {b.role}
                      </td>
                      <td className="py-3 px-3 text-right num whitespace-nowrap">
                        <div>{b.price.toFixed(3)}</div>
                        <div className="text-xs" style={{ color: toneColor(b.change_pct) }}>
                          {fmtPct(b.change_pct)}
                        </div>
                      </td>
                      <td className="py-3 px-3 text-right num whitespace-nowrap">
                        {b.projected_turnover_yi}亿 / {b.avg_turnover_20d_yi}亿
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
        </section>
      )}

      {/* 4. Market Super-Large Order Flow Chart */}
      {sm && sm.market_flow_history.length > 0 && (
        <section className="surface-panel p-5">
          <div className="flex items-center justify-between mb-2">
            <h2 className="text-base font-semibold m-0">近 15 日全市场超大单与主力资金净流向</h2>
            <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
              红柱为净流入，绿柱为净流出（个人持仓体检请回「持仓与计划」点单只全景查看）
            </span>
          </div>
          <EChartBox option={flowChartOption} height={240} />
        </section>
      )}
    </div>
  )
}
