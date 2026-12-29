import { useMemo, useState } from 'react'
import type { EChartsOption } from 'echarts'
import { ArrowRight, ShieldCheck, AlertTriangle, Trash2, Info, ShieldAlert, ListChecks } from 'lucide-react'
import { api, fmtMoney, fmtPct, signalToneColors, toneColor } from '../api'
import type { DashboardData, NavTab, ThemeMode } from '../types'
import { EChartBox } from './EChartBox'
import { HelpTip } from './HelpTip'

interface Props {
  data: DashboardData
  theme: ThemeMode
  onNavigate: (tab: NavTab) => void
  onReload: (refresh?: boolean) => void
}

export function OverviewPage({ data, theme, onNavigate, onReload }: Props) {
  const {
    summary,
    data_freshness,
    category_breakdown,
    holdings,
    diagnosis,
    today_plan,
    action_plan,
    sell_plan,
    recovery_plan,
    stress_test,
    risk_profiles,
    plan_config,
    correlation,
  } = data
  const [auditCode, setAuditCode] = useState<string | null>(null)
  const [switchingProfile, setSwitchingProfile] = useState<string | null>(null)

  const isDark = theme === 'dark'
  const textColor = isDark ? '#aeb8c7' : '#4a5565'
  const gridBorder = isDark ? 'rgba(235,240,248,0.08)' : 'rgba(18,24,32,0.08)'

  const pieOption: EChartsOption = useMemo(() => {
    const palette = isDark
      ? ['#cfa968', '#5c9cd6', '#4fb388', '#d97b66', '#9a86c8', '#7fa1a8']
      : ['#0f5c45', '#255d8f', '#b67214', '#c23b3b', '#5b6b82', '#3c856c']
    return {
      tooltip: {
        trigger: 'item',
        formatter: '{b}: ¥{c} ({d}%)',
        backgroundColor: isDark ? '#181f2a' : '#ffffff',
        borderColor: gridBorder,
        textStyle: { color: isDark ? '#edf1f7' : '#121820', fontSize: 13 },
      },
      legend: {
        bottom: 0,
        icon: 'circle',
        itemWidth: 8,
        itemHeight: 8,
        textStyle: { color: textColor, fontSize: 12 },
      },
      color: palette,
      series: [
        {
          name: '资产大类',
          type: 'pie',
          radius: ['52%', '74%'],
          center: ['50%', '43%'],
          avoidLabelOverlap: true,
          itemStyle: {
            borderRadius: 4,
            borderColor: isDark ? '#141922' : '#ffffff',
            borderWidth: 2,
          },
          label: { show: false },
          data: category_breakdown.map((c) => ({ name: c.category, value: c.amount })),
        },
      ],
    }
  }, [category_breakdown, isDark, textColor, gridBorder])

  const readyHoldings = useMemo(
    () => holdings.filter((h) => h.metrics.temperature !== null),
    [holdings],
  )

  const tempBarOption: EChartsOption = useMemo(() => {
    const sorted = [...readyHoldings].sort(
      (a, b) => (a.metrics.temperature ?? 50) - (b.metrics.temperature ?? 50),
    )
    return {
      tooltip: {
        trigger: 'axis',
        axisPointer: { type: 'shadow' },
        backgroundColor: isDark ? '#181f2a' : '#ffffff',
        borderColor: gridBorder,
        textStyle: { color: isDark ? '#edf1f7' : '#121820', fontSize: 13 },
        formatter: (params: unknown) => {
          const arr = params as { name: string; value: number }[]
          if (!arr?.length) return ''
          const v = arr[0].value
          const zone = v < 35 ? '3年偏低区' : v < 68 ? '中性合理区' : '3年偏高区'
          return `${arr[0].name}<br/>3年水温：<b>${v}°</b>（${zone}）`
        },
      },
      grid: { left: 10, right: 32, top: 14, bottom: 20, containLabel: true },
      xAxis: {
        type: 'value',
        min: 0,
        max: 100,
        splitLine: { lineStyle: { color: gridBorder, type: 'dashed' } },
        axisLabel: { color: textColor, fontSize: 11, formatter: '{value}°' },
      },
      yAxis: {
        type: 'category',
        data: sorted.map(
          (h) =>
            h.fund_name
              .replace(/^(易方达|华泰柏瑞|广发|华夏|华安|鹏扬|南方|天弘|博时|招商|国泰)/, '')
              .replace(/ETF联接[ACE]?|联接[ACE]?|中债|指数[ACE]?/g, '')
              .trim() || h.fund_code,
        ),
        axisLine: { show: false },
        axisTick: { show: false },
        axisLabel: { color: textColor, fontSize: 12 },
      },
      series: [
        {
          type: 'bar',
          barWidth: 14,
          data: sorted.map((h) => {
            const t = h.metrics.temperature ?? 50
            const color =
              t < 35
                ? isDark
                  ? '#39ab7b'
                  : '#0f5c45'
                : t < 68
                  ? isDark
                    ? '#629fd4'
                    : '#255d8f'
                  : isDark
                    ? '#e26464'
                    : '#c23b3b'
            return { value: t, itemStyle: { color, borderRadius: [0, 6, 6, 0] } }
          }),
          label: { show: true, position: 'right', formatter: '{c}°', color: textColor, fontSize: 11 },
        },
      ],
    }
  }, [readyHoldings, isDark, textColor, gridBorder])

  const holdingByCode = useMemo(() => {
    const map: Record<string, (typeof holdings)[number]> = {}
    for (const h of holdings) map[h.fund_code] = h
    return map
  }, [holdings])

  const selectedAuditHolding = auditCode ? holdingByCode[auditCode] : null

  const handleClearDemo = async () => {
    await api.clearDemo()
    onReload(false)
    onNavigate('plan')
  }

  const handleSelectRiskProfile = async (key: string) => {
    setSwitchingProfile(key)
    try {
      await api.applyRiskProfile(key)
      onReload(false)
    } finally {
      setSwitchingProfile(null)
    }
  }

  return (
    <div className="space-y-6">
      {data_freshness.unmapped_count > 0 && (
        <div
          className="surface-panel px-5 py-3.5 flex flex-wrap items-center justify-between gap-3"
          style={{ borderLeft: '3px solid var(--warn)' }}
        >
          <div className="text-sm flex items-center gap-2">
            <AlertTriangle size={16} style={{ color: 'var(--warn)' }} />
            <span>
              你有 <strong>{data_freshness.unmapped_count}</strong> 只基金尚未确认关联的场内 ETF，为避免误导已暂停自动建议。
            </span>
          </div>
          <button type="button" onClick={() => onNavigate('plan')} className="btn-secondary px-3.5 py-1.5 text-sm">
            前往确认关联
          </button>
        </div>
      )}

      {summary.has_demo_data && (
        <div
          className="surface-panel px-5 py-3.5 flex flex-wrap items-center justify-between gap-3"
          style={{ borderLeft: '3px solid var(--accent)' }}
        >
          <div className="text-sm" style={{ color: 'var(--text-secondary)' }}>
            当前包含<strong style={{ color: 'var(--text-primary)' }}>新手示范组合（已同步近 3 年真实行情）</strong>，随时可一键清空并录入你的真实支付宝持仓。
          </div>
          <button
            type="button"
            onClick={handleClearDemo}
            className="btn-secondary px-3.5 py-1.5 text-sm inline-flex items-center gap-1.5"
          >
            <Trash2 size={14} />
            清空示例并录入真实持仓
          </button>
        </div>
      )}

      {/* Primary KPI Strip */}
      <section className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <div className="surface-panel p-5">
          <div className="text-sm" style={{ color: 'var(--text-muted)' }}>
            组合总资产
          </div>
          <div className="num text-2xl font-semibold mt-1.5 tracking-tight">
            {fmtMoney(summary.total_amount)}
          </div>
          <div className="text-sm mt-2 flex items-center justify-between" style={{ color: 'var(--text-secondary)' }}>
            <span>总投入成本</span>
            <span className="num">{fmtMoney(summary.total_cost)}</span>
          </div>
        </div>

        <div className="surface-panel p-5">
          <div className="text-sm flex items-center" style={{ color: 'var(--text-muted)' }}>
            <span>累计盈亏 / 实际年化</span>
            <HelpTip text="实际年化（XIRR）考虑了你每笔买入的具体时间，补录历史流水后即可算出最真实的长期复利速度。" />
          </div>
          <div
            className="num text-2xl font-semibold mt-1.5 tracking-tight"
            style={{ color: toneColor(summary.total_profit) }}
          >
            {fmtMoney(summary.total_profit, true)}
          </div>
          <div className="text-sm mt-2 flex items-center justify-between" style={{ color: 'var(--text-secondary)' }}>
            <span className="num" style={{ color: toneColor(summary.total_profit_pct) }}>
              累计 {fmtPct(summary.total_profit_pct)}
            </span>
            <span className="num text-xs">
              {summary.xirr_pct !== null
                ? `年化 ${summary.xirr_pct > 0 ? '+' : ''}${summary.xirr_pct}%`
                : '补流水后算年化'}
            </span>
          </div>
        </div>

        <div className="surface-panel p-5">
          <div className="text-sm flex items-center" style={{ color: 'var(--text-muted)' }}>
            <span>今日参考估算</span>
            <HelpTip text="支付宝每晚更新官方净值。盘中（09:30–15:00）通过关联场内 ETF 涨跌幅×0.95 提前估算；盘前或休市时自动归零，避免把昨天涨跌误当成今天。" />
          </div>
          <div
            className="num text-2xl font-semibold mt-1.5 tracking-tight"
            style={{ color: summary.today_est_is_live ? toneColor(summary.today_est_profit) : 'var(--text-muted)' }}
          >
            {summary.today_est_is_live ? fmtMoney(summary.today_est_profit, true) : '¥0.00'}
          </div>
          <div className="text-xs mt-2 flex items-center justify-between gap-2" style={{ color: 'var(--text-secondary)' }}>
            {summary.today_est_is_live ? (
              <span className="num text-sm" style={{ color: toneColor(summary.today_est_pct) }}>
                估算 {fmtPct(summary.today_est_pct)}
              </span>
            ) : (
              <span className="truncate">{summary.today_est_status_text || '盘前未开盘'}</span>
            )}
            <button
              type="button"
              onClick={() => onNavigate('watchlist')}
              className="text-xs font-medium inline-flex items-center gap-1 cursor-pointer bg-transparent border-0 p-0 shrink-0"
              style={{ color: 'var(--accent)' }}
            >
              盯盘 <ArrowRight size={12} />
            </button>
          </div>
        </div>

        <div className="surface-panel p-5">
          <div className="text-sm flex items-center" style={{ color: 'var(--text-muted)' }}>
            <span>组合体检分与 3 年水温</span>
            <HelpTip text="严格排查科技集中度、防守压舱占比、重复持仓与大跌承受力。分数低于 60 分表示结构失衡、急需分散。" />
          </div>
          <div className="flex items-baseline gap-2 mt-1.5 flex-wrap">
            <span
              className="num text-2xl font-semibold tracking-tight"
              style={{
                color: diagnosis ? signalToneColors(diagnosis.health_tone).fg : 'var(--text-primary)',
              }}
            >
              {summary.health_score}
            </span>
            <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
              / 100
            </span>
            {diagnosis && (
              <span
                className="text-xs px-2 py-0.5 rounded font-medium"
                style={{
                  color: signalToneColors(diagnosis.health_tone).fg,
                  backgroundColor: signalToneColors(diagnosis.health_tone).bg,
                }}
              >
                {diagnosis.health_grade}
              </span>
            )}
          </div>
          <div className="text-sm mt-2 flex items-center justify-between" style={{ color: 'var(--text-secondary)' }}>
            <span className="num">
              平均水温 {summary.avg_temperature !== null ? `${summary.avg_temperature}°` : '待同步'}
            </span>
            <span className="num">1年回撤 {summary.weighted_max_drawdown_pct}%</span>
          </div>
        </div>
      </section>

      {/* V4 Hero: Unified Today Action Plan + Red-Flag Diagnosis */}
      {today_plan && (
        <section
          className="surface-panel p-6 space-y-4"
          style={{
            borderLeft: `4px solid ${
              diagnosis && diagnosis.red_flags.some((f) => f.tone === 'risk') ? 'var(--up)' : 'var(--accent)'
            }`,
          }}
        >
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold m-0 flex items-center gap-2">
                <ListChecks size={18} style={{ color: 'var(--accent)' }} />
                {today_plan.headline}
              </h2>
              <p className="text-xs mt-1 mb-0" style={{ color: 'var(--text-secondary)' }}>
                {today_plan.timing_hint}
              </p>
            </div>
            {diagnosis && (
              <div className="flex flex-wrap items-center gap-2 text-xs num">
                <span className="surface-subtle px-2.5 py-1">
                  科技/高波动占比 <strong>{diagnosis.tech_high_vol_weight_pct}%</strong>
                </span>
                <span className="surface-subtle px-2.5 py-1">
                  防守压舱占比 <strong>{diagnosis.defensive_weight_pct}%</strong>
                </span>
              </div>
            )}
          </div>

          {/* Red-Flag Structural Warnings right on Screen 1 */}
          {diagnosis && diagnosis.red_flags.length > 0 && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
              {diagnosis.red_flags.map((flag, idx) => {
                const c = signalToneColors(flag.tone)
                return (
                  <div
                    key={idx}
                    className="p-3 rounded-lg text-xs space-y-1"
                    style={{ backgroundColor: c.bg, border: `1px solid ${c.fg}33` }}
                  >
                    <div className="font-semibold flex items-center gap-1.5" style={{ color: c.fg }}>
                      <AlertTriangle size={13} />
                      <span>{flag.title}</span>
                    </div>
                    <div style={{ color: 'var(--text-primary)' }}>{flag.detail}</div>
                  </div>
                )
              })}
            </div>
          )}

          {/* Ordered 1-2-3 Plain-Chinese Steps */}
          <div className="space-y-2.5">
            {today_plan.steps.map((st, idx) => {
              const c = signalToneColors(st.tone)
              return (
                <div
                  key={`${st.kind}-${idx}`}
                  className="surface-subtle p-3.5 flex flex-wrap sm:flex-nowrap items-start gap-3"
                >
                  <span
                    className="px-2 py-0.5 rounded text-xs font-semibold shrink-0 mt-0.5"
                    style={{ color: c.fg, backgroundColor: c.bg }}
                  >
                    {st.badge}
                  </span>
                  <div className="space-y-0.5 min-w-0">
                    <div className="text-sm font-semibold">{st.title}</div>
                    <div className="text-xs leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                      {st.detail}
                    </div>
                  </div>
                </div>
              )
            })}
          </div>
        </section>
      )}

      {/* Main Action Card 1: Buy / Rebalance Checklist */}
      <section className="surface-panel p-6">
        <div
          className="flex flex-wrap items-start justify-between gap-4 pb-4"
          style={{ borderBottom: '1px solid var(--border-hairline)' }}
        >
          <div>
            <h2 className="text-base font-semibold m-0">本期买入计划（按 3 年水温、目标偏离与行业护栏计算）</h2>
            <p className="text-sm mt-1 mb-0" style={{ color: 'var(--text-secondary)' }}>
              {action_plan.summary} · 点击任意「3年水温」可看计算依据
            </p>
          </div>
          <button
            type="button"
            onClick={() => onNavigate('plan')}
            className="btn-primary px-4 py-2 text-sm inline-flex items-center gap-1.5"
          >
            管理持仓与预算 <ArrowRight size={14} />
          </button>
        </div>

        <div className="overflow-x-auto mt-3">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="text-sm" style={{ color: 'var(--text-muted)', borderBottom: '1px solid var(--border-hairline)' }}>
                <th className="py-2.5 pr-4 font-medium whitespace-nowrap">基金名称</th>
                <th className="py-2.5 px-3 font-medium whitespace-nowrap">占比 / 目标</th>
                <th className="py-2.5 px-3 font-medium whitespace-nowrap">
                  3年水温
                  <HelpTip text="基于近 3 年约 750 个交易日的价格历史分位与半年线偏离综合计算（0°最低，100°最高）。固收债基作为压舱石不按股票泡沫逻辑停投。" />
                </th>
                <th className="py-2.5 px-3 font-medium whitespace-nowrap">建议动作</th>
                <th className="py-2.5 px-3 font-medium text-right whitespace-nowrap">建议投入</th>
                <th className="py-2.5 pl-4 font-medium whitespace-nowrap">白话理由</th>
              </tr>
            </thead>
            <tbody>
              {action_plan.items.map((item) => {
                const isStop = item.action.includes('止盈') || item.action.includes('高位') || item.action.includes('触顶')
                const isWarn = item.action.includes('待确认')
                const isBoost =
                  item.action.includes('多投') ||
                  item.action.includes('优先') ||
                  item.action.includes('分批') ||
                  item.action.includes('压舱')
                const tone = isWarn ? 'caution' : isStop ? 'risk' : isBoost ? 'opportunity' : 'neutral'
                const colors = signalToneColors(tone)
                return (
                  <tr key={item.fund_code} className="table-row text-sm">
                    <td className="py-3 pr-4">
                      <div className="font-medium whitespace-nowrap">{item.fund_name}</div>
                      <div className="num text-xs" style={{ color: 'var(--text-muted)' }}>
                        {item.fund_code} · {item.category}
                      </div>
                    </td>
                    <td className="py-3 px-3 num whitespace-nowrap">
                      {item.current_weight_pct}% / {item.target_weight_pct}%
                    </td>
                    <td className="py-3 px-3 num whitespace-nowrap">
                      {item.temperature !== null ? (
                        <button
                          type="button"
                          onClick={() => setAuditCode(auditCode === item.fund_code ? null : item.fund_code)}
                          className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-transparent cursor-pointer num text-sm"
                          style={{ border: '1px solid var(--border-strong)', color: 'var(--text-primary)' }}
                          title="点击查看 3 年历史区间与计算依据"
                        >
                          <span>{item.temperature}°</span>
                          <Info size={12} style={{ color: 'var(--text-muted)' }} />
                        </button>
                      ) : (
                        <span className="text-xs" style={{ color: 'var(--warn)' }}>
                          待确认
                        </span>
                      )}
                    </td>
                    <td className="py-3 px-3 whitespace-nowrap">
                      <span
                        className="inline-block px-2.5 py-0.5 rounded-md text-xs font-medium"
                        style={{ color: colors.fg, backgroundColor: colors.bg }}
                      >
                        {item.action}
                      </span>
                    </td>
                    <td className="py-3 px-3 num text-right font-semibold whitespace-nowrap">
                      {item.suggested_amount > 0 ? fmtMoney(item.suggested_amount) : '暂不买入'}
                    </td>
                    <td className="py-3 pl-4 text-sm" style={{ color: 'var(--text-secondary)', minWidth: 240 }}>
                      {item.reason}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>

        {selectedAuditHolding && (
          <div
            className="mt-4 p-4 rounded-xl text-xs space-y-2"
            style={{ backgroundColor: 'var(--bg-elevated)', border: '1px solid var(--border-strong)' }}
          >
            <div className="flex items-center justify-between">
              <div className="text-sm font-semibold">
                透明计算依据：{selectedAuditHolding.fund_name}（关联 ETF {selectedAuditHolding.etf_code} {selectedAuditHolding.etf_name}）
              </div>
              <button
                type="button"
                onClick={() => setAuditCode(null)}
                className="text-xs bg-transparent border-0 cursor-pointer"
                style={{ color: 'var(--text-muted)' }}
              >
                收起
              </button>
            </div>
            <div style={{ color: 'var(--text-secondary)' }}>
              计算标尺：{selectedAuditHolding.metrics.audit.basis_label}
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-5 gap-2.5 pt-1 num">
              <div className="surface-subtle px-3 py-2">
                <div style={{ color: 'var(--text-muted)' }}>历史统计区间</div>
                <div className="font-medium mt-0.5">
                  {selectedAuditHolding.metrics.audit.history_start} ~ {selectedAuditHolding.metrics.audit.history_end}
                </div>
              </div>
              <div className="surface-subtle px-3 py-2">
                <div style={{ color: 'var(--text-muted)' }}>3年最低价</div>
                <div className="font-medium mt-0.5">{selectedAuditHolding.metrics.audit.min_price}</div>
              </div>
              <div className="surface-subtle px-3 py-2">
                <div style={{ color: 'var(--text-muted)' }}>3年最高价</div>
                <div className="font-medium mt-0.5">{selectedAuditHolding.metrics.audit.max_price}</div>
              </div>
              <div className="surface-subtle px-3 py-2">
                <div style={{ color: 'var(--text-muted)' }}>最新价 / 历史分位</div>
                <div className="font-medium mt-0.5">
                  {selectedAuditHolding.metrics.latest_price}（{selectedAuditHolding.metrics.audit.price_percentile}%）
                </div>
              </div>
              <div className="surface-subtle px-3 py-2">
                <div style={{ color: 'var(--text-muted)' }}>偏离半年均价</div>
                <div className="font-medium mt-0.5">{fmtPct(selectedAuditHolding.metrics.ma120_bias_pct)}</div>
              </div>
            </div>
          </div>
        )}
      </section>

      {/* Main Action Card 2: Staged Sell / Take-Profit Checklist (NEW V3) */}
      <section className="surface-panel p-6">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-3">
          <div>
            <h2 className="text-base font-semibold m-0 flex items-center gap-2">
              <ShieldAlert size={16} style={{ color: sell_plan.items.length > 0 ? 'var(--up)' : 'var(--accent)' }} />
              分批止盈与卖出清单
              <HelpTip text="同时监控目标止盈线、移动回撤止盈线与单行业超配线。触发后给出具体分批卖出比例，并提醒避开持有不满 7 天（1.5% 赎回费）份额。" />
            </h2>
            <p className="text-sm mt-1 mb-0" style={{ color: 'var(--text-secondary)' }}>
              {sell_plan.summary}
            </p>
          </div>
        </div>

        {sell_plan.items.length > 0 && (
          <div className="overflow-x-auto mt-3">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="text-sm" style={{ color: 'var(--text-muted)', borderBottom: '1px solid var(--border-hairline)' }}>
                  <th className="py-2 pr-3 font-medium whitespace-nowrap">基金名称</th>
                  <th className="py-2 px-3 font-medium whitespace-nowrap">触发原因</th>
                  <th className="py-2 px-3 font-medium text-right whitespace-nowrap">当前盈亏</th>
                  <th className="py-2 px-3 font-medium text-right whitespace-nowrap">建议卖出</th>
                  <th className="py-2 pl-3 font-medium whitespace-nowrap">费率安全提示与操作建议</th>
                </tr>
              </thead>
              <tbody>
                {sell_plan.items.map((s) => (
                  <tr key={s.fund_code} className="table-row text-sm">
                    <td className="py-3 pr-3 whitespace-nowrap">
                      <div className="font-medium">{s.fund_name}</div>
                      <div className="num text-xs" style={{ color: 'var(--text-muted)' }}>
                        {s.fund_code} · 3年水温 {s.temperature ?? '--'}°
                      </div>
                    </td>
                    <td className="py-3 px-3 whitespace-nowrap">
                      <span
                        className="px-2.5 py-0.5 rounded-md text-xs font-medium"
                        style={{ color: 'var(--up)', backgroundColor: 'var(--up-soft)' }}
                      >
                        {s.trigger}
                      </span>
                    </td>
                    <td className="py-3 px-3 text-right num font-medium whitespace-nowrap" style={{ color: toneColor(s.profit_pct) }}>
                      {fmtPct(s.profit_pct)}
                    </td>
                    <td className="py-3 px-3 text-right num font-semibold whitespace-nowrap">
                      卖 {s.suggest_sell_pct}% (约 {fmtMoney(s.suggest_sell_amount)})
                    </td>
                    <td className="py-3 pl-3 text-xs space-y-1">
                      <div style={{ color: 'var(--text-secondary)' }}>{s.advice}</div>
                      <div style={{ color: s.has_7d_fee_risk ? 'var(--warn)' : 'var(--accent)', fontWeight: 500 }}>
                        {s.fee_warning}
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>

      {/* Personal Risk Profile + Crash Stress Test (NEW V3) */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="surface-panel p-5 space-y-3.5">
          <div>
            <h2 className="text-base font-semibold m-0">个人风险画像（一键定制你的护栏与止盈线）</h2>
            <p className="text-xs mt-1 mb-0" style={{ color: 'var(--text-secondary)' }}>
              切换后自动同步你的股债配比模板、止盈目标线与高波动单行业上限。
            </p>
          </div>
          <div className="grid grid-cols-3 gap-2.5">
            {Object.entries(risk_profiles || {}).map(([key, prof]) => {
              const active = plan_config.risk_profile === key
              return (
                <button
                  key={key}
                  type="button"
                  disabled={switchingProfile !== null}
                  onClick={() => handleSelectRiskProfile(key)}
                  className="p-3 rounded-xl text-left cursor-pointer"
                  style={{
                    backgroundColor: active ? 'var(--accent-soft)' : 'var(--bg-elevated)',
                    border: active ? '1px solid var(--accent)' : '1px solid var(--border-hairline)',
                    color: 'var(--text-primary)',
                  }}
                >
                  <div className="text-sm font-semibold">{prof.label}</div>
                  <div className="num text-xs mt-1" style={{ color: active ? 'var(--accent)' : 'var(--text-muted)' }}>
                    回撤容忍 ≤{prof.max_drawdown_tolerance}%
                  </div>
                  <div className="text-xs mt-1" style={{ color: 'var(--text-secondary)' }}>
                    止盈 {prof.stop_profit_pct}% · 单行业 ≤{prof.max_sector_weight_pct}%
                  </div>
                </button>
              )
            })}
          </div>
        </div>

        <div className="surface-panel p-5 space-y-3.5">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold m-0 flex items-center gap-1.5">
              <ShieldCheck size={16} style={{ color: stress_test.fits_tolerance ? 'var(--accent)' : 'var(--warn)' }} />
              组合大跌压力测试（提前知道能不能扛住）
            </h2>
          </div>
          <div className="grid grid-cols-2 gap-3">
            {stress_test.scenarios.map((sc) => (
              <div key={sc.label} className="surface-subtle px-3.5 py-2.5">
                <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                  {sc.label}
                </div>
                <div className="num text-base font-semibold mt-1" style={{ color: 'var(--down)' }}>
                  {sc.est_pct}% ({fmtMoney(sc.est_amount, true)})
                </div>
              </div>
            ))}
          </div>
          <p className="text-xs m-0 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
            {stress_test.verdict}
          </p>
          {correlation.high_overlap_warnings.length > 0 && (
            <div className="text-xs" style={{ color: 'var(--warn)' }}>
              同向扎堆提醒：{correlation.high_overlap_warnings[0]}
            </div>
          )}
        </div>
      </section>

      {/* V5: Losing-Position Scientific Recovery Clinic */}
      {recovery_plan && recovery_plan.losing_count > 0 && (
        <section
          className="surface-panel p-6 space-y-4"
          style={{ borderLeft: '4px solid var(--warn)' }}
        >
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold m-0 flex items-center gap-2">
                <ShieldCheck size={17} style={{ color: 'var(--warn)' }} />
                亏损回本诊所（{recovery_plan.losing_count} 只浮亏 · 科学解套不盲目接飞刀）
              </h2>
              <p className="text-sm mt-1 mb-0" style={{ color: 'var(--text-secondary)' }}>
                {recovery_plan.summary}
              </p>
            </div>
            <button
              type="button"
              onClick={() => onNavigate('plan')}
              className="btn-secondary px-3.5 py-1.5 text-xs inline-flex items-center gap-1"
            >
              去持仓页点「全景」用补仓测算器 <ArrowRight size={12} />
            </button>
          </div>

          <div className="space-y-3">
            {recovery_plan.items.map((item) => {
              const c = signalToneColors(item.strategy_tone)
              const sim2k = item.simulations[1] || item.simulations[0]
              return (
                <div key={item.fund_code} className="surface-subtle p-4 space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-semibold text-sm">{item.fund_name}</span>
                      <span className="num text-xs" style={{ color: 'var(--text-muted)' }}>
                        {item.fund_code} · 成本价 {item.cost_nav > 0 ? item.cost_nav : '--'} / 现净值{' '}
                        {item.nav_price > 0 ? item.nav_price : '--'}
                      </span>
                      <span
                        className="px-2 py-0.5 rounded text-xs font-semibold"
                        style={{ color: c.fg, backgroundColor: c.bg }}
                      >
                        {item.strategy_tag}
                      </span>
                    </div>
                    <div className="num text-xs flex flex-wrap items-center gap-3">
                      <span style={{ color: 'var(--down)' }}>
                        浮亏 {fmtMoney(item.loss_amount, true)} ({fmtPct(item.loss_pct)})
                      </span>
                      <span>
                        死拿需涨 <strong style={{ color: 'var(--up)' }}>+{item.need_rise_pct}%</strong> 回本
                      </span>
                      {sim2k && (
                        <span style={{ color: 'var(--text-secondary)' }}>
                          若补 ¥{sim2k.add_amount.toLocaleString()} → 仅需涨{' '}
                          <strong>+{sim2k.new_need_rise_pct}%</strong>
                          {sim2k.breaches_sector_cap ? '（超单行业红线）' : ''}
                        </span>
                      )}
                    </div>
                  </div>
                  <p className="text-xs m-0 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                    {item.advice}
                  </p>
                </div>
              )
            })}
          </div>
        </section>
      )}

      {/* Visual Analytics Row */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="surface-panel p-5">
          <div className="flex items-center justify-between mb-2">
            <h2 className="text-base font-semibold m-0">资产大类分散度</h2>
            <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
              跨市场配置是降低回撤的第一道防线
            </span>
          </div>
          {category_breakdown.length > 0 ? (
            <EChartBox option={pieOption} height={250} />
          ) : (
            <div className="h-[250px] flex items-center justify-center text-sm" style={{ color: 'var(--text-muted)' }}>
              暂无持仓分布数据
            </div>
          )}
        </div>

        <div className="surface-panel p-5">
          <div className="flex items-center justify-between mb-2">
            <h2 className="text-base font-semibold m-0">持仓 3 年水温对比（越低越便宜）</h2>
            <button
              type="button"
              onClick={() => onNavigate('radar')}
              className="text-xs font-medium cursor-pointer bg-transparent border-0 p-0"
              style={{ color: 'var(--accent)' }}
            >
              看全场资金热榜 →
            </button>
          </div>
          {readyHoldings.length > 0 ? (
            <EChartBox option={tempBarOption} height={250} />
          ) : (
            <div className="h-[250px] flex items-center justify-center text-sm" style={{ color: 'var(--text-muted)' }}>
              暂无已同步的水温数据
            </div>
          )}
        </div>
      </section>
    </div>
  )
}
