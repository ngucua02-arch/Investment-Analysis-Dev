import { useMemo } from 'react'
import type { EChartsOption } from 'echarts'
import { ArrowRight, ShieldCheck, AlertTriangle, Sparkles, Trash2 } from 'lucide-react'
import { api, fmtMoney, fmtPct, signalToneColors, toneColor } from '../api'
import type { DashboardData, NavTab, ThemeMode } from '../types'
import { EChartBox } from './EChartBox'

interface Props {
  data: DashboardData
  theme: ThemeMode
  onNavigate: (tab: NavTab) => void
  onReload: (refresh?: boolean) => void
}

export function OverviewPage({ data, theme, onNavigate, onReload }: Props) {
  const { summary, category_breakdown, holdings, action_plan, correlation } = data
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

  const tempBarOption: EChartsOption = useMemo(() => {
    const sorted = [...holdings].sort((a, b) => a.metrics.temperature - b.metrics.temperature)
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
          const zone = v < 35 ? '便宜区' : v < 68 ? '合理区' : '偏热区'
          return `${arr[0].name}<br/>估值温度：<b>${v}°</b>（${zone}）`
        },
      },
      grid: { left: 10, right: 26, top: 14, bottom: 20, containLabel: true },
      xAxis: {
        type: 'value',
        min: 0,
        max: 100,
        splitLine: { lineStyle: { color: gridBorder, type: 'dashed' } },
        axisLabel: { color: textColor, fontSize: 11, formatter: '{value}°' },
      },
      yAxis: {
        type: 'category',
        data: sorted.map((h) =>
          h.fund_name
            .replace(/^(易方达|华泰柏瑞|广发|华夏|华安|鹏扬|南方|天弘|博时|招商|国泰)/, '')
            .replace(/ETF联接[AC]?|联接[AC]?|中债/g, '')
            .trim(),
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
            const t = h.metrics.temperature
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
            return {
              value: t,
              itemStyle: { color, borderRadius: [0, 6, 6, 0] },
            }
          }),
          label: {
            show: true,
            position: 'right',
            formatter: '{c}°',
            color: textColor,
            fontSize: 11,
          },
        },
      ],
    }
  }, [holdings, isDark, textColor, gridBorder])

  const handleClearDemo = async () => {
    await api.clearDemo()
    onReload(false)
    onNavigate('plan')
  }

  return (
    <div className="space-y-6">
      {summary.has_demo_data && (
        <div
          className="surface-panel px-5 py-3.5 flex flex-wrap items-center justify-between gap-3"
          style={{ borderLeft: '3px solid var(--accent)' }}
        >
          <div className="text-sm" style={{ color: 'var(--text-secondary)' }}>
            当前展示的是<strong style={{ color: 'var(--text-primary)' }}>新手示范组合（含 6 大类支付宝热门场外 ETF 真实实时行情）</strong>，方便你立即体验全套功能。随时可一键清空并录入你自己的支付宝持仓。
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
          <div className="text-sm" style={{ color: 'var(--text-muted)' }}>
            累计盈亏 / 真实年化 XIRR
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
            <span className="num">
              XIRR {summary.xirr_pct !== null ? `${summary.xirr_pct > 0 ? '+' : ''}${summary.xirr_pct}%` : '待补流水'}
            </span>
          </div>
        </div>

        <div className="surface-panel p-5">
          <div className="text-sm" style={{ color: 'var(--text-muted)' }}>
            今日盘中参考估算盈亏
          </div>
          <div
            className="num text-2xl font-semibold mt-1.5 tracking-tight"
            style={{ color: toneColor(summary.today_est_profit) }}
          >
            {fmtMoney(summary.today_est_profit, true)}
          </div>
          <div className="text-sm mt-2 flex items-center justify-between" style={{ color: 'var(--text-secondary)' }}>
            <span className="num" style={{ color: toneColor(summary.today_est_pct) }}>
              估算 {fmtPct(summary.today_est_pct)}
            </span>
            <button
              type="button"
              onClick={() => onNavigate('watchlist')}
              className="text-sm font-medium inline-flex items-center gap-1 cursor-pointer bg-transparent border-0 p-0"
              style={{ color: 'var(--accent)' }}
            >
              去盯盘 <ArrowRight size={13} />
            </button>
          </div>
        </div>

        <div className="surface-panel p-5">
          <div className="text-sm" style={{ color: 'var(--text-muted)' }}>
            组合健康度与估值水温
          </div>
          <div className="flex items-baseline gap-2 mt-1.5">
            <span className="num text-2xl font-semibold tracking-tight">{summary.health_score}</span>
            <span className="text-sm" style={{ color: 'var(--text-muted)' }}>
              / 100 分
            </span>
          </div>
          <div className="text-sm mt-2 flex items-center justify-between" style={{ color: 'var(--text-secondary)' }}>
            <span className="num">平均温度 {summary.avg_temperature}°</span>
            <span className="num">近1年最大回撤 {summary.weighted_max_drawdown_pct}%</span>
          </div>
        </div>
      </section>

      {/* Main Action Card: Next Alipay DCA Checklist */}
      <section className="surface-panel p-6">
        <div className="flex flex-wrap items-start justify-between gap-4 pb-4" style={{ borderBottom: '1px solid var(--border-hairline)' }}>
          <div>
            <h2 className="text-base font-semibold m-0">本期支付宝操作清单（按估值低位与目标仓位自动计算）</h2>
            <p className="text-sm mt-1 mb-0" style={{ color: 'var(--text-secondary)' }}>
              {action_plan.summary}
            </p>
          </div>
          <button
            type="button"
            onClick={() => onNavigate('plan')}
            className="btn-primary px-4 py-2 text-sm inline-flex items-center gap-1.5"
          >
            调整预算与配比 <ArrowRight size={14} />
          </button>
        </div>

        {action_plan.items.length === 0 ? (
          <div className="py-8 text-center text-sm" style={{ color: 'var(--text-muted)' }}>
            还没有持仓记录，前往「持仓与复利计划」添加你在支付宝买的场外 ETF 吧。
          </div>
        ) : (
          <div className="overflow-x-auto mt-3">
            <table className="w-full text-left border-collapse">
              <thead>
                <tr className="text-sm" style={{ color: 'var(--text-muted)', borderBottom: '1px solid var(--border-hairline)' }}>
                  <th className="py-2.5 pr-4 font-medium">基金名称</th>
                  <th className="py-2.5 px-3 font-medium">当前 / 目标占比</th>
                  <th className="py-2.5 px-3 font-medium">估值温度</th>
                  <th className="py-2.5 px-3 font-medium">建议动作</th>
                  <th className="py-2.5 px-3 font-medium text-right">本期建议投入</th>
                  <th className="py-2.5 pl-4 font-medium">给小白的白话理由</th>
                </tr>
              </thead>
              <tbody>
                {action_plan.items.map((item) => {
                  const isStop = item.action.includes('止盈') || item.action.includes('过热')
                  const isBoost = item.action.includes('加倍') || item.action.includes('低估')
                  const tone = isStop ? 'risk' : isBoost ? 'opportunity' : 'neutral'
                  const colors = signalToneColors(tone)
                  return (
                    <tr key={item.fund_code} className="table-row text-sm">
                      <td className="py-3 pr-4">
                        <div className="font-medium">{item.fund_name}</div>
                        <div className="num text-xs" style={{ color: 'var(--text-muted)' }}>
                          {item.fund_code} · {item.category}
                        </div>
                      </td>
                      <td className="py-3 px-3 num whitespace-nowrap">
                        {item.current_weight_pct}% / {item.target_weight_pct}%
                      </td>
                      <td className="py-3 px-3 num whitespace-nowrap">{item.temperature}°</td>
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
                      <td className="py-3 pl-4 text-sm" style={{ color: 'var(--text-secondary)', maxWidth: 340 }}>
                        {item.reason}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>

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
            <EChartBox option={pieOption} height={260} />
          ) : (
            <div className="h-[260px] flex items-center justify-center text-sm" style={{ color: 'var(--text-muted)' }}>
              暂无持仓分布数据
            </div>
          )}
        </div>

        <div className="surface-panel p-5">
          <div className="flex items-center justify-between mb-2">
            <h2 className="text-base font-semibold m-0">持仓估值温度对比（越低越便宜）</h2>
            <button
              type="button"
              onClick={() => onNavigate('radar')}
              className="text-xs font-medium cursor-pointer bg-transparent border-0 p-0"
              style={{ color: 'var(--accent)' }}
            >
              查看主力与时机雷达 →
            </button>
          </div>
          {holdings.length > 0 ? (
            <EChartBox option={tempBarOption} height={260} />
          ) : (
            <div className="h-[260px] flex items-center justify-center text-sm" style={{ color: 'var(--text-muted)' }}>
              暂无估值温度数据
            </div>
          )}
        </div>
      </section>

      {/* Risk & Alipay Discipline Reminders */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="surface-panel p-5">
          <div className="flex items-center gap-2 mb-3">
            <AlertTriangle size={16} style={{ color: 'var(--warn)' }} />
            <h2 className="text-base font-semibold m-0">组合重叠与风控体检</h2>
          </div>
          {correlation.high_overlap_warnings.length > 0 ? (
            <ul className="m-0 pl-4 space-y-2 text-sm" style={{ color: 'var(--text-secondary)' }}>
              {correlation.high_overlap_warnings.map((w, i) => (
                <li key={i}>{w}</li>
              ))}
            </ul>
          ) : (
            <div className="flex items-start gap-2.5 text-sm" style={{ color: 'var(--text-secondary)' }}>
              <ShieldCheck size={17} className="shrink-0 mt-0.5" style={{ color: 'var(--accent)' }} />
              <span>当前持仓之间相关性控制良好，未发现严重同向扎堆风险。</span>
            </div>
          )}
        </div>

        <div className="surface-panel p-5">
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2">
              <Sparkles size={16} style={{ color: 'var(--accent)' }} />
              <h2 className="text-base font-semibold m-0">支付宝场外 ETF 复利铁律</h2>
            </div>
            <button
              type="button"
              onClick={() => onNavigate('ai')}
              className="text-xs font-medium cursor-pointer bg-transparent border-0 p-0"
              style={{ color: 'var(--accent)' }}
            >
              打开 AI 复盘副驾 →
            </button>
          </div>
          <ul className="m-0 pl-4 space-y-1.5 text-sm" style={{ color: 'var(--text-secondary)' }}>
            <li>每天 15:00 截止下单，建议在 14:30–14:55 尾盘决策窗口结合实时盯盘再操作。</li>
            <li>场外基金持有不满 7 天赎回会收 1.5% 惩罚费，切忌看一条新闻就频繁进出。</li>
            <li>长期持有（&gt;1 年）优先选 A 类份额省去 C 类销售服务费；短期波段再考虑 C 类。</li>
          </ul>
        </div>
      </section>
    </div>
  )
}
