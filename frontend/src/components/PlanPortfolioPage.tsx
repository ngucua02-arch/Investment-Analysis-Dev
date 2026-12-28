import { useEffect, useMemo, useState } from 'react'
import type { EChartsOption } from 'echarts'
import { Plus, Trash2, Layers, Sliders, Search, CheckCircle2, RotateCcw, Pencil, AlertTriangle } from 'lucide-react'
import { api, fmtMoney, fmtPct, toneColor } from '../api'
import type { CatalogItem, DashboardData, EnrichedHolding, PlanConfig, ThemeMode } from '../types'
import { EChartBox } from './EChartBox'
import { HelpTip } from './HelpTip'

interface Props {
  data: DashboardData
  theme: ThemeMode
  onReload: (refresh?: boolean) => void
}

const CATEGORIES = ['A股宽基', '红利稳健', '海外QDII', '行业主题', '黄金商品', '固收债基', '混合/待确认']

export function PlanPortfolioPage({ data, theme, onReload }: Props) {
  const [searchQuery, setSearchQuery] = useState('')
  const [catalogItems, setCatalogItems] = useState<CatalogItem[]>([])
  const [templates, setTemplates] = useState<
    Record<string, { name: string; desc: string; weights: Record<string, number> }>
  >({})
  const [selectedFund, setSelectedFund] = useState<CatalogItem | null>(null)
  const [costAmount, setCostAmount] = useState('10000')
  const [currentAmount, setCurrentAmount] = useState('10500')
  const [targetWeight, setTargetWeight] = useState('15')
  const [stopProfit, setStopProfit] = useState('25')
  const [savingHolding, setSavingHolding] = useState(false)
  const [statusMsg, setStatusMsg] = useState('')

  // Inline Edit Modal state
  const [editing, setEditing] = useState<EnrichedHolding | null>(null)
  const [editForm, setEditForm] = useState({
    fund_name: '',
    category: 'A股宽基',
    share_class: 'A',
    etf_code: '',
    cost_amount: '0',
    current_amount: '0',
    target_weight: '15',
    stop_profit_pct: '25',
  })
  const [savingEdit, setSavingEdit] = useState(false)

  // Quick transaction inline state
  const [txFundCode, setTxFundCode] = useState('')
  const [txType, setTxType] = useState<'buy' | 'sell'>('buy')
  const [txAmount, setTxAmount] = useState('1000')
  const [txDate, setTxDate] = useState(() => new Date().toISOString().slice(0, 10))

  // Top holdings penetration drawer
  const [penCode, setPenCode] = useState<string | null>(null)
  const [penLoading, setPenLoading] = useState(false)
  const [penRows, setPenRows] = useState<
    { stock_code: string; stock_name: string; weight_pct: number; quarter: string }[]
  >([])

  // Plan config form
  const [planForm, setPlanForm] = useState<PlanConfig>(data.plan_config)
  const [savingPlan, setSavingPlan] = useState(false)

  useEffect(() => {
    setPlanForm(data.plan_config)
  }, [data.plan_config])

  useEffect(() => {
    const timer = window.setTimeout(() => {
      api.searchCatalog(searchQuery).then((res) => {
        setCatalogItems(res.items)
        if (res.templates) setTemplates(res.templates)
      })
    }, 200)
    return () => window.clearTimeout(timer)
  }, [searchQuery])

  const openEditModal = (h: EnrichedHolding) => {
    setTxFundCode('')
    setEditing(h)
    setEditForm({
      fund_name: h.fund_name,
      category: h.category,
      share_class: h.share_class,
      etf_code: h.etf_code || '',
      cost_amount: String(h.cost_amount),
      current_amount: String(h.current_amount),
      target_weight: String(h.target_weight),
      stop_profit_pct: String(h.stop_profit_pct),
    })
  }

  const handleSaveEdit = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!editing) return
    setSavingEdit(true)
    try {
      const diff: Record<string, unknown> = { expected_version: editing.version }
      if (editForm.fund_name.trim() !== editing.fund_name) diff.fund_name = editForm.fund_name.trim()
      if (editForm.category !== editing.category) diff.category = editForm.category
      if (editForm.share_class !== editing.share_class) diff.share_class = editForm.share_class
      if (editForm.etf_code.trim() !== (editing.etf_code || '')) diff.etf_code = editForm.etf_code.trim()
      if (Number(editForm.cost_amount) !== editing.cost_amount) diff.cost_amount = Number(editForm.cost_amount) || 0
      if (Number(editForm.current_amount) !== editing.current_amount) diff.current_amount = Number(editForm.current_amount) || 0
      if (Number(editForm.target_weight) !== editing.target_weight) diff.target_weight = Number(editForm.target_weight) || 0
      if (Number(editForm.stop_profit_pct) !== editing.stop_profit_pct) diff.stop_profit_pct = Number(editForm.stop_profit_pct) || 25

      await api.patchHolding(editing.fund_code, diff)
      setStatusMsg(`已更新 ${editing.fund_code} 的持仓与关联 ETF 设置`)
      setEditing(null)
      onReload(true)
    } catch (err) {
      setStatusMsg(`更新失败（如刚记过账请重新打开编辑）：${String(err)}`)
      onReload(false)
    } finally {
      setSavingEdit(false)
    }
  }

  const handleSaveHolding = async (e: React.FormEvent) => {
    e.preventDefault()
    const code = selectedFund?.fund_code || searchQuery.trim().slice(0, 6)
    if (!/^\d{6}$/.test(code)) {
      setStatusMsg('请输入或从下拉列表中选择正确的 6 位支付宝基金代码')
      return
    }
    setSavingHolding(true)
    setStatusMsg('')
    try {
      await api.upsertHolding({
        fund_code: code,
        fund_name: selectedFund?.fund_name,
        category: selectedFund?.category,
        share_class: selectedFund?.share_class,
        etf_code: selectedFund?.etf_code,
        etf_market: selectedFund?.etf_market,
        etf_name: selectedFund?.etf_name,
        index_code: selectedFund?.index_code,
        index_name: selectedFund?.index_name,
        is_qdii: selectedFund?.is_qdii,
        cost_amount: Number(costAmount) || 0,
        current_amount: Number(currentAmount) || 0,
        target_weight: Number(targetWeight) || 15,
        stop_profit_pct: Number(stopProfit) || 25,
      })
      setStatusMsg(`已保存持仓 ${code}，正在直连更新近 3 年行情与定投清单...`)
      setSelectedFund(null)
      setSearchQuery('')
      onReload(true)
    } catch (err) {
      setStatusMsg(`保存失败：${String(err)}`)
    } finally {
      setSavingHolding(false)
    }
  }

  const handleDeleteHolding = async (code: string) => {
    await api.deleteHolding(code)
    onReload(false)
  }

  const handleViewPenetration = async (code: string) => {
    if (penCode === code) {
      setPenCode(null)
      return
    }
    setPenCode(code)
    setPenLoading(true)
    try {
      const res = await api.getPenetration(code)
      setPenRows(res.top_holdings)
    } finally {
      setPenLoading(false)
    }
  }

  const handleAddTx = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!txFundCode) return
    await api.addTransaction({
      fund_code: txFundCode,
      tx_date: txDate,
      tx_type: txType,
      amount: Number(txAmount) || 0,
    })
    setTxFundCode('')
    setStatusMsg('已记录交易流水并自动更新持仓、7天赎回费提醒与真实 XIRR')
    onReload(false)
  }

  const handleSavePlan = async (e: React.FormEvent) => {
    e.preventDefault()
    setSavingPlan(true)
    try {
      await api.updatePlanConfig(planForm)
      setStatusMsg('复利计划参数已更新，本期操作清单已重新计算')
      onReload(false)
    } finally {
      setSavingPlan(false)
    }
  }

  const handleApplyTemplate = async (key: string) => {
    await api.applyTemplate(key)
    setStatusMsg(`已按「${templates[key]?.name || key}」模板自动重算各持仓目标仓位`)
    onReload(false)
  }

  const isDark = theme === 'dark'
  const corrOption: EChartsOption = useMemo(() => {
    const { labels, matrix } = data.correlation
    const shortNames = labels.map((l) =>
      l.name
        .replace(/^(易方达|华泰柏瑞|广发|华夏|华安|鹏扬|南方|天弘|博时|招商|国泰)/, '')
        .replace(/ETF联接[ACE]?|联接[ACE]?|中债|指数[ACE]?/g, '')
        .slice(0, 7),
    )
    const points: [number, number, number][] = []
    matrix.forEach((row, i) => {
      row.forEach((v, j) => {
        points.push([j, i, v])
      })
    })
    const textColor = isDark ? '#aeb8c7' : '#4a5565'
    return {
      tooltip: {
        position: 'top',
        backgroundColor: isDark ? '#181f2a' : '#ffffff',
        textStyle: { color: isDark ? '#edf1f7' : '#121820', fontSize: 12 },
        formatter: (p: unknown) => {
          const item = p as { value: [number, number, number] }
          const [x, y, val] = item.value
          return `${shortNames[y]} × ${shortNames[x]}<br/>相关性：<b>${val}</b>`
        },
      },
      grid: { top: 10, left: 78, right: 16, bottom: 54 },
      xAxis: {
        type: 'category',
        data: shortNames,
        axisLabel: { color: textColor, fontSize: 11, rotate: 24 },
        axisLine: { show: false },
        axisTick: { show: false },
      },
      yAxis: {
        type: 'category',
        data: shortNames,
        axisLabel: { color: textColor, fontSize: 11 },
        axisLine: { show: false },
        axisTick: { show: false },
      },
      visualMap: {
        min: -0.4,
        max: 1,
        show: false,
        inRange: {
          color: isDark
            ? ['#1b4d3e', '#1e293b', '#8f5f2f', '#a63c3c']
            : ['#d7efe6', '#f2f2ec', '#f0cf9b', '#d97a7a'],
        },
      },
      series: [
        {
          type: 'heatmap',
          data: points,
          label: { show: true, color: isDark ? '#edf1f7' : '#121820', fontSize: 11 },
        },
      ],
    }
  }, [data.correlation, isDark])

  return (
    <div className="space-y-6">
      {statusMsg && (
        <div
          className="surface-panel px-4 py-3 text-sm flex items-center gap-2"
          style={{ borderLeft: '3px solid var(--accent)', color: 'var(--text-primary)' }}
        >
          <CheckCircle2 size={15} style={{ color: 'var(--accent)' }} />
          <span>{statusMsg}</span>
        </div>
      )}

      {/* Section 1: Add Alipay Off-Market ETF Holding (Full 20,000+ CN Fund Search) */}
      <section className="surface-panel p-6">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          <div>
            <h2 className="text-base font-semibold m-0">30 秒极速录入支付宝场外基金（覆盖全市场 2 万+ 公募基金）</h2>
            <p className="text-xs mt-1 mb-0" style={{ color: 'var(--text-secondary)' }}>
              输入任意 6 位基金代码（如 021533、110020）或名称/拼音，自动识别官方全称与 A/C 类；若系统未匹配到对应场内 ETF，绝不乱匹配，可点击编辑手动绑定。
            </p>
          </div>
          {data.holdings.length === 0 && (
            <button
              type="button"
              onClick={async () => {
                await api.loadDemo()
                onReload(true)
              }}
              className="btn-secondary px-3 py-1.5 text-xs inline-flex items-center gap-1.5"
            >
              <RotateCcw size={13} />
              恢复新手示例组合
            </button>
          )}
        </div>

        <form onSubmit={handleSaveHolding} className="space-y-4">
          <div className="relative">
            <label className="block text-xs mb-1.5" style={{ color: 'var(--text-muted)' }}>
              搜索支付宝基金代码或关键词
            </label>
            <div className="relative">
              <Search
                size={15}
                className="absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none"
                style={{ color: 'var(--text-muted)' }}
              />
              <input
                type="text"
                value={searchQuery}
                onChange={(e) => {
                  setSearchQuery(e.target.value)
                  setSelectedFund(null)
                }}
                placeholder="例如：021533、110020、半导体设备、红利低波、纳指、黄金..."
                className="input-field w-full pl-9"
              />
            </div>

            {searchQuery.trim() && !selectedFund && catalogItems.length > 0 && (
              <div
                className="mt-1.5 rounded-xl overflow-hidden max-h-60 overflow-y-auto"
                style={{
                  backgroundColor: 'var(--bg-surface)',
                  border: '1px solid var(--border-strong)',
                  boxShadow: 'var(--shadow-popover)',
                }}
              >
                {catalogItems.slice(0, 10).map((c) => (
                  <button
                    key={c.fund_code}
                    type="button"
                    onClick={() => {
                      setSelectedFund(c)
                      setSearchQuery(`${c.fund_code} ${c.fund_name}`)
                    }}
                    className="w-full px-3.5 py-2.5 text-left text-sm flex items-center justify-between gap-3 cursor-pointer border-0 bg-transparent table-row"
                    style={{ color: 'var(--text-primary)' }}
                  >
                    <div className="min-w-0 truncate">
                      <span className="num font-semibold mr-2">{c.fund_code}</span>
                      <span>{c.fund_name}</span>
                    </div>
                    <span className="text-xs shrink-0" style={{ color: c.etf_code ? 'var(--text-muted)' : 'var(--warn)' }}>
                      {c.etf_code ? `${c.category} → ETF ${c.etf_code}` : `${c.category} · 待手动关联ETF`}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>

          <div className="grid grid-cols-2 lg:grid-cols-5 gap-3 items-end">
            <div>
              <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                累计投入成本 (元)
              </label>
              <input
                type="number"
                step="0.01"
                value={costAmount}
                onChange={(e) => setCostAmount(e.target.value)}
                className="input-field w-full num"
                required
              />
            </div>
            <div>
              <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                支付宝当前市值 (元)
              </label>
              <input
                type="number"
                step="0.01"
                value={currentAmount}
                onChange={(e) => setCurrentAmount(e.target.value)}
                className="input-field w-full num"
                required
              />
            </div>
            <div>
              <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                目标仓位占比 (%)
              </label>
              <input
                type="number"
                step="1"
                value={targetWeight}
                onChange={(e) => setTargetWeight(e.target.value)}
                className="input-field w-full num"
              />
            </div>
            <div>
              <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                止盈提醒线 (%)
              </label>
              <input
                type="number"
                step="1"
                value={stopProfit}
                onChange={(e) => setStopProfit(e.target.value)}
                className="input-field w-full num"
              />
            </div>
            <button
              type="submit"
              disabled={savingHolding}
              className="btn-primary px-4 py-2 text-sm inline-flex items-center justify-center gap-1.5 h-[39px]"
            >
              <Plus size={15} />
              {savingHolding ? '保存中...' : '保存持仓'}
            </button>
          </div>
        </form>
      </section>

      {/* Section 2: Current Holdings Table */}
      <section className="surface-panel p-6">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <h2 className="text-base font-semibold m-0">当前支付宝持仓清单（{data.holdings.length} 只）</h2>
          <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
            点「编辑」随时修正金额或手动绑定场内 ETF 代码；点「记一笔」提升 XIRR 与 7 天赎回费检测精度
          </span>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="text-sm" style={{ color: 'var(--text-muted)', borderBottom: '1px solid var(--border-hairline)' }}>
                <th className="py-2.5 pr-3 font-medium whitespace-nowrap">基金与底层映射</th>
                <th className="py-2.5 px-3 font-medium text-right whitespace-nowrap">市值 / 成本</th>
                <th className="py-2.5 px-3 font-medium text-right whitespace-nowrap">累计盈亏 / XIRR</th>
                <th className="py-2.5 px-3 font-medium text-right whitespace-nowrap">占比 / 目标</th>
                <th className="py-2.5 px-3 font-medium text-right whitespace-nowrap">
                  风险平价
                  <HelpTip text="按各只基金的波动率倒数算出的参考配比：波动越小的稳健资产权重越高，波动越大的行业基权重越低，帮助你平滑组合大跌风险。" />
                </th>
                <th className="py-2.5 pl-3 font-medium text-right whitespace-nowrap">操作</th>
              </tr>
            </thead>
            <tbody>
              {data.holdings.map((h) => {
                const rpW = data.correlation.risk_parity_weights[h.fund_code]
                const isUnmapped = h.mapping_status === 'unmapped'
                return (
                  <tr key={h.fund_code} className="table-row text-sm">
                    <td className="py-3 pr-3">
                      <div className="font-medium flex flex-wrap items-center gap-1.5">
                        <span>{h.fund_name}</span>
                        <span className="text-xs" style={{ color: 'var(--text-muted)' }}>
                          ({h.share_class}类)
                        </span>
                        {h.has_7d_fee_risk && (
                          <span
                            className="text-xs px-1.5 py-0.5 rounded"
                            style={{ color: 'var(--warn)', backgroundColor: 'var(--warn-soft)' }}
                            title="最近 7 天内有买入记录，赎回该部分份额支付宝会收 1.5% 惩罚费"
                          >
                            7天赎回费期
                          </span>
                        )}
                      </div>
                      <div className="num text-xs mt-0.5" style={{ color: isUnmapped ? 'var(--warn)' : 'var(--text-muted)' }}>
                        {h.fund_code} · {h.category} →{' '}
                        {isUnmapped ? (
                          <span className="inline-flex items-center gap-1 font-medium">
                            <AlertTriangle size={11} />
                            未关联场内 ETF（请点右侧编辑绑定）
                          </span>
                        ) : (
                          `场内 ${h.etf_code} (${h.etf_name})`
                        )}
                      </div>
                    </td>
                    <td className="py-3 px-3 text-right num whitespace-nowrap">
                      <div className="font-medium">{fmtMoney(h.current_amount)}</div>
                      <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                        成本 {fmtMoney(h.cost_amount)}
                      </div>
                    </td>
                    <td className="py-3 px-3 text-right num whitespace-nowrap">
                      <div className="font-medium" style={{ color: toneColor(h.profit) }}>
                        {fmtMoney(h.profit, true)} ({fmtPct(h.profit_pct)})
                      </div>
                      <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                        XIRR {h.xirr_pct !== null ? `${h.xirr_pct > 0 ? '+' : ''}${h.xirr_pct}%` : '--'}
                      </div>
                    </td>
                    <td className="py-3 px-3 text-right num whitespace-nowrap">
                      <span>{h.weight_pct}%</span>
                      <span style={{ color: 'var(--text-muted)' }}> / {h.target_weight}%</span>
                    </td>
                    <td className="py-3 px-3 text-right num whitespace-nowrap" style={{ color: 'var(--text-secondary)' }}>
                      {rpW !== undefined ? `${rpW}%` : '--'}
                    </td>
                    <td className="py-3 pl-3 text-right whitespace-nowrap space-x-1.5">
                      <button
                        type="button"
                        onClick={() => openEditModal(h)}
                        className="btn-secondary px-2.5 py-1 text-xs inline-flex items-center gap-1"
                      >
                        <Pencil size={12} />
                        编辑
                      </button>
                      <button
                        type="button"
                        onClick={() => handleViewPenetration(h.fund_code)}
                        className="btn-secondary px-2.5 py-1 text-xs inline-flex items-center gap-1"
                      >
                        <Layers size={12} />
                        穿透
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setEditing(null)
                          setTxFundCode(txFundCode === h.fund_code ? '' : h.fund_code)
                        }}
                        className="btn-secondary px-2.5 py-1 text-xs"
                      >
                        记一笔
                      </button>
                      <button
                        type="button"
                        onClick={() => handleDeleteHolding(h.fund_code)}
                        title="删除持仓"
                        className="btn-secondary p-1.5 text-xs align-middle"
                        style={{ color: 'var(--up)' }}
                      >
                        <Trash2 size={13} />
                      </button>
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>

        {/* Inline Edit Holding Panel */}
        {editing && (
          <form
            onSubmit={handleSaveEdit}
            className="mt-4 p-5 rounded-xl space-y-3.5"
            style={{ backgroundColor: 'var(--bg-elevated)', border: '1px solid var(--accent)' }}
          >
            <div className="flex items-center justify-between">
              <div className="text-sm font-semibold">
                编辑持仓与关联 ETF：{editing.fund_code}
              </div>
              <button
                type="button"
                onClick={() => setEditing(null)}
                className="text-xs bg-transparent border-0 cursor-pointer"
                style={{ color: 'var(--text-muted)' }}
              >
                取消
              </button>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <div className="sm:col-span-2">
                <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                  基金名称
                </label>
                <input
                  type="text"
                  value={editForm.fund_name}
                  onChange={(e) => setEditForm({ ...editForm, fund_name: e.target.value })}
                  className="input-field w-full"
                  required
                />
              </div>
              <div>
                <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                  资产大类
                </label>
                <select
                  value={editForm.category}
                  onChange={(e) => setEditForm({ ...editForm, category: e.target.value })}
                  className="input-field w-full"
                >
                  {CATEGORIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                  对应场内 ETF 代码（6位，如 159516）
                </label>
                <input
                  type="text"
                  maxLength={6}
                  value={editForm.etf_code}
                  onChange={(e) => setEditForm({ ...editForm, etf_code: e.target.value })}
                  placeholder="留空则标记待确认"
                  className="input-field w-full num"
                />
              </div>
              <div>
                <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                  投入成本 (元)
                </label>
                <input
                  type="number"
                  step="0.01"
                  value={editForm.cost_amount}
                  onChange={(e) => setEditForm({ ...editForm, cost_amount: e.target.value })}
                  className="input-field w-full num"
                />
              </div>
              <div>
                <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                  当前市值 (元)
                </label>
                <input
                  type="number"
                  step="0.01"
                  value={editForm.current_amount}
                  onChange={(e) => setEditForm({ ...editForm, current_amount: e.target.value })}
                  className="input-field w-full num"
                />
              </div>
              <div>
                <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                  目标占比 (%)
                </label>
                <input
                  type="number"
                  step="0.5"
                  value={editForm.target_weight}
                  onChange={(e) => setEditForm({ ...editForm, target_weight: e.target.value })}
                  className="input-field w-full num"
                />
              </div>
              <div>
                <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                  止盈提醒线 (%)
                </label>
                <input
                  type="number"
                  step="1"
                  value={editForm.stop_profit_pct}
                  onChange={(e) => setEditForm({ ...editForm, stop_profit_pct: e.target.value })}
                  className="input-field w-full num"
                />
              </div>
            </div>
            <div className="flex justify-end gap-2">
              <button type="button" onClick={() => setEditing(null)} className="btn-secondary px-4 py-1.5 text-sm">
                取消
              </button>
              <button type="submit" disabled={savingEdit} className="btn-primary px-4 py-1.5 text-sm">
                {savingEdit ? '保存中...' : '保存修改'}
              </button>
            </div>
          </form>
        )}

        {/* Inline Quick Transaction Form */}
        {txFundCode && (
          <form
            onSubmit={handleAddTx}
            className="mt-4 p-4 rounded-xl flex flex-wrap items-end gap-3"
            style={{ backgroundColor: 'var(--bg-subtle)' }}
          >
            <div className="text-sm font-medium w-full">
              记录交易流水：{txFundCode}（自动同步成本、市值、7天赎回费状态与真实 XIRR）
            </div>
            <div>
              <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                方向
              </label>
              <select
                value={txType}
                onChange={(e) => setTxType(e.target.value as 'buy' | 'sell')}
                className="input-field"
              >
                <option value="buy">定投 / 申购买入</option>
                <option value="sell">止盈 / 赎回卖出</option>
              </select>
            </div>
            <div>
              <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                金额 (元)
              </label>
              <input
                type="number"
                value={txAmount}
                onChange={(e) => setTxAmount(e.target.value)}
                className="input-field num w-32"
                required
              />
            </div>
            <div>
              <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                交易日期
              </label>
              <input
                type="date"
                value={txDate}
                onChange={(e) => setTxDate(e.target.value)}
                className="input-field num"
                required
              />
            </div>
            <button type="submit" className="btn-primary px-4 py-2 text-sm">
              确认记账
            </button>
          </form>
        )}

        {/* Top Holdings Penetration Panel */}
        {penCode && (
          <div
            className="mt-4 p-4 rounded-xl"
            style={{ backgroundColor: 'var(--bg-elevated)', border: '1px solid var(--border-hairline)' }}
          >
            <div className="flex items-center justify-between mb-2">
              <div className="text-sm font-semibold">底层前十大股票穿透（基金代码 {penCode}）</div>
              <button
                type="button"
                onClick={() => setPenCode(null)}
                className="text-xs bg-transparent border-0 cursor-pointer"
                style={{ color: 'var(--text-muted)' }}
              >
                收起
              </button>
            </div>
            {penLoading ? (
              <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                正在直连抓取最新季报重仓股...
              </div>
            ) : penRows.length === 0 ? (
              <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                该基金为联接基金/黄金/债基或暂未披露股票明细（联接基金底层主要持有对应场内 ETF 份额）。
              </div>
            ) : (
              <div className="grid grid-cols-2 sm:grid-cols-5 gap-2">
                {penRows.map((r) => (
                  <div key={r.stock_code} className="surface-subtle px-3 py-2 text-xs">
                    <div className="font-medium truncate">{r.stock_name}</div>
                    <div className="num mt-0.5" style={{ color: 'var(--text-muted)' }}>
                      {r.stock_code} · {r.weight_pct}%
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </section>

      {/* Section 3: Compounding Plan Templates + Budget Parameters + Correlation Heatmap */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="surface-panel p-6 space-y-5">
          <div>
            <h2 className="text-base font-semibold m-0 flex items-center gap-2">
              <Sliders size={16} style={{ color: 'var(--accent)' }} />
              智能定投 & 经典资产配置模板
            </h2>
            <p className="text-xs mt-1 mb-0" style={{ color: 'var(--text-secondary)' }}>
              系统已内置预算不超支校准与高波动行业仓位上限护栏，防止新手追高或重仓单一赛道。
            </p>
          </div>

          <div className="grid grid-cols-1 gap-2.5">
            {Object.entries(templates).map(([key, tpl]) => {
              const active = planForm.template_key === key
              return (
                <div
                  key={key}
                  className="p-3.5 rounded-xl flex items-center justify-between gap-3"
                  style={{
                    border: active ? '1px solid var(--accent)' : '1px solid var(--border-hairline)',
                    backgroundColor: active ? 'var(--accent-soft)' : 'var(--bg-elevated)',
                  }}
                >
                  <div>
                    <div className="text-sm font-semibold">{tpl.name}</div>
                    <div className="text-xs mt-0.5" style={{ color: 'var(--text-secondary)' }}>
                      {tpl.desc}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => handleApplyTemplate(key)}
                    className="btn-secondary px-3 py-1.5 text-xs shrink-0"
                  >
                    一键套用
                  </button>
                </div>
              )
            })}
          </div>

          <form
            onSubmit={handleSavePlan}
            className="grid grid-cols-2 gap-3 pt-2"
            style={{ borderTop: '1px solid var(--border-hairline)' }}
          >
            <div>
              <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                每期定投预算 (元)
              </label>
              <input
                type="number"
                step="100"
                value={planForm.dca_budget}
                onChange={(e) => setPlanForm({ ...planForm, dca_budget: Number(e.target.value) })}
                className="input-field w-full num"
              />
            </div>
            <div>
              <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                单行业仓位护栏 (%)
              </label>
              <input
                type="number"
                step="1"
                value={planForm.max_sector_weight_pct ?? 15}
                onChange={(e) => setPlanForm({ ...planForm, max_sector_weight_pct: Number(e.target.value) })}
                className="input-field w-full num"
              />
            </div>
            <div>
              <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                低位适度多投倍数 (如 1.4)
              </label>
              <input
                type="number"
                step="0.1"
                value={planForm.valuation_boost_low}
                onChange={(e) => setPlanForm({ ...planForm, valuation_boost_low: Number(e.target.value) })}
                className="input-field w-full num"
              />
            </div>
            <div>
              <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                默认止盈线 (%)
              </label>
              <input
                type="number"
                step="1"
                value={planForm.stop_profit_pct}
                onChange={(e) => setPlanForm({ ...planForm, stop_profit_pct: Number(e.target.value) })}
                className="input-field w-full num"
              />
            </div>
            <div className="col-span-2">
              <button type="submit" disabled={savingPlan} className="btn-primary w-full py-2 text-sm">
                {savingPlan ? '保存并重算中...' : '保存定投参数并刷新操作清单'}
              </button>
            </div>
          </form>
        </div>

        {/* Correlation Matrix Heatmap */}
        <div className="surface-panel p-6">
          <h2 className="text-base font-semibold m-0">持仓相关性热力图（越接近 0 越抗跌）</h2>
          <p className="text-xs mt-1 mb-3" style={{ color: 'var(--text-secondary)' }}>
            数值接近 1 表示两只基金同涨同跌；配置低相关或负相关资产（如黄金、国债、海外）能大幅平滑回撤。
          </p>
          {data.correlation.matrix.length >= 2 ? (
            <EChartBox option={corrOption} height={310} />
          ) : (
            <div className="h-[310px] flex items-center justify-center text-sm" style={{ color: 'var(--text-muted)' }}>
              添加至少 2 只已关联场内 ETF 的持仓后自动生成相关性热力图
            </div>
          )}
        </div>
      </section>
    </div>
  )
}
