import { useEffect, useMemo, useState } from 'react'
import type { EChartsOption } from 'echarts'
import {
  Plus,
  Trash2,
  Sliders,
  Search,
  CheckCircle2,
  RotateCcw,
  Pencil,
  AlertTriangle,
  Eye,
  Undo2,
  RefreshCw,
  ImageUp,
  LineChart,
  Calculator,
} from 'lucide-react'
import { api, fmtMoney, fmtPct, signalToneColors, toneColor } from '../api'
import type {
  BacktestResult,
  CatalogItem,
  DashboardData,
  EnrichedHolding,
  HoldingDetail,
  PlanConfig,
  ThemeMode,
} from '../types'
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
  const [inputMode, setInputMode] = useState<'shares' | 'profit' | 'cost'>('shares')
  const [sharesInput, setSharesInput] = useState('')
  const [costNavInput, setCostNavInput] = useState('')
  const [ocrExactCost, setOcrExactCost] = useState<number | null>(null)
  const [costAmount, setCostAmount] = useState('')
  const [currentAmount, setCurrentAmount] = useState('')
  const [profitAmount, setProfitAmount] = useState('')
  const [targetWeight, setTargetWeight] = useState('15')
  const [stopProfit, setStopProfit] = useState(String(data.plan_config.stop_profit_pct || 25))
  const [savingHolding, setSavingHolding] = useState(false)
  const [syncingNav, setSyncingNav] = useState(false)
  const [ocrLoading, setOcrLoading] = useState(false)
  const [showRebalancePrompt, setShowRebalancePrompt] = useState(false)
  const [statusMsg, setStatusMsg] = useState('')

  // Single-holding Panoramic Detail Drawer + Interactive Recovery Simulator (V5)
  const [detailCode, setDetailCode] = useState<string | null>(null)
  const [detailLoading, setDetailLoading] = useState(false)
  const [detailData, setDetailData] = useState<HoldingDetail | null>(null)
  const [customAddAmt, setCustomAddAmt] = useState('2000')

  // V5 Historical 3Y Strategy Backtest Sandbox
  const [backtest, setBacktest] = useState<BacktestResult | null>(null)
  const [backtestLoading, setBacktestLoading] = useState(false)

  // Inline Edit Modal state (with precise shares & cost_nav!)
  const [editing, setEditing] = useState<EnrichedHolding | null>(null)
  const [editInitialCostNav, setEditInitialCostNav] = useState('')
  const [editForm, setEditForm] = useState({
    fund_name: '',
    category: 'A股宽基',
    share_class: 'A',
    etf_code: '',
    shares: '',
    cost_nav: '',
    cost_amount: '0',
    current_amount: '0',
    target_weight: '15',
    stop_profit_pct: '25',
  })
  const [savingEdit, setSavingEdit] = useState(false)

  // Quick transaction inline state (with V3 sync_holding mode!)
  const [txFundCode, setTxFundCode] = useState('')
  const [txType, setTxType] = useState<'buy' | 'sell'>('buy')
  const [txAmount, setTxAmount] = useState('1000')
  const [txDate, setTxDate] = useState(() => new Date().toISOString().slice(0, 10))
  const [txSyncHolding, setTxSyncHolding] = useState(true)

  // Plan config form
  const [planForm, setPlanForm] = useState<PlanConfig>(data.plan_config)
  const [savingPlan, setSavingPlan] = useState(false)

  useEffect(() => {
    setPlanForm(data.plan_config)
    setStopProfit(String(data.plan_config.stop_profit_pct || 25))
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

  const loadDetail = async (code: string) => {
    setDetailCode(code)
    setDetailLoading(true)
    try {
      const res = await api.getHoldingDetail(code)
      setDetailData(res)
    } finally {
      setDetailLoading(false)
    }
  }

  const openEditModal = (h: EnrichedHolding) => {
    setTxFundCode('')
    setEditing(h)
    const derivedCostNav =
      h.cost_nav && h.cost_nav > 0
        ? h.cost_nav
        : h.shares > 0 && h.cost_amount > 0
          ? Number((h.cost_amount / h.shares).toFixed(4))
          : 0
    const initCostNavStr = derivedCostNav > 0 ? String(derivedCostNav) : ''
    setEditInitialCostNav(initCostNavStr)
    setEditForm({
      fund_name: h.fund_name,
      category: h.category,
      share_class: h.share_class,
      etf_code: h.etf_code || '',
      shares: h.shares > 0 ? String(h.shares) : '',
      cost_nav: initCostNavStr,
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
      const shNum = Number(editForm.shares)
      const cnNum = Number(editForm.cost_nav)
      if (editForm.shares.trim() !== '' && Number.isFinite(shNum) && shNum >= 0 && shNum !== editing.shares) {
        diff.shares = shNum
      }
      // Only send cost_nav if the user actually edited the cost_nav field from its initial value!
      if (
        editForm.cost_nav.trim() !== '' &&
        editForm.cost_nav.trim() !== editInitialCostNav &&
        Number.isFinite(cnNum) &&
        cnNum >= 0
      ) {
        diff.cost_nav = cnNum
      }
      if (Number(editForm.cost_amount) !== editing.cost_amount) diff.cost_amount = Number(editForm.cost_amount) || 0
      if (Number(editForm.current_amount) !== editing.current_amount) diff.current_amount = Number(editForm.current_amount) || 0
      if (Number(editForm.target_weight) !== editing.target_weight) diff.target_weight = Number(editForm.target_weight) || 0
      if (Number(editForm.stop_profit_pct) !== editing.stop_profit_pct) diff.stop_profit_pct = Number(editForm.stop_profit_pct) || 25

      await api.patchHolding(editing.fund_code, diff)
      setStatusMsg(`已更新 ${editing.fund_code} 的持仓份额、成本价与关联设置`)
      setEditing(null)
      onReload(true)
      if (detailCode === editing.fund_code) loadDetail(editing.fund_code)
    } catch (err) {
      setStatusMsg(`更新失败（如刚记过账请重新打开编辑）：${String(err)}`)
      onReload(false)
    } finally {
      setSavingEdit(false)
    }
  }

  const handleUploadScreenshot = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    setOcrLoading(true)
    setStatusMsg('正在用本机 Windows 中文 OCR 识别支付宝截图...')
    try {
      const dataUrl = await new Promise<string>((resolve, reject) => {
        const reader = new FileReader()
        reader.onload = () => resolve(String(reader.result || ''))
        reader.onerror = () => reject(new Error('读取图片失败'))
        reader.readAsDataURL(file)
      })
      const res = await api.parseScreenshot(dataUrl)
      const p = res.parsed
      if (res.resolved) {
        setSelectedFund(res.resolved)
        setSearchQuery(`${res.resolved.fund_code} ${res.resolved.fund_name}`)
      } else if (p.fund_code) {
        setSearchQuery(p.fund_code)
      }
      if (p.shares !== null) setSharesInput(String(p.shares))
      if (p.cost_nav !== null) setCostNavInput(String(p.cost_nav))
      if (p.current_amount !== null) setCurrentAmount(String(p.current_amount))
      if (p.profit_amount !== null) setProfitAmount(String(p.profit_amount))
      if (p.cost_amount !== null) {
        setCostAmount(String(p.cost_amount))
        // Preserve exact OCR cost_amount (= current_amount - profit_amount) so 4-decimal cost_nav rounding doesn't drift!
        setOcrExactCost(p.cost_amount)
      } else {
        setOcrExactCost(null)
      }
      if (p.shares !== null && p.cost_nav !== null) {
        setInputMode('shares')
      } else if (p.current_amount !== null && p.profit_amount !== null) {
        setInputMode('profit')
      }
      const notes = p.reconciled_notes?.length ? `（${p.reconciled_notes.join('；')}）` : ''
      setStatusMsg(
        p.fund_code
          ? `截图识别成功！已自动填入 ${p.fund_code} 的份额/成本价/市值${notes}，核对无误后点击「保存持仓」即可。`
          : '已识别截图中的金额与净值，请先在上方搜索框选定对应 6 位基金代码后保存。',
      )
    } catch (err) {
      setStatusMsg(`截图识别失败：${String(err)}`)
    } finally {
      setOcrLoading(false)
    }
  }

  const handleSaveHolding = async (e: React.FormEvent) => {
    e.preventDefault()
    const code = selectedFund?.fund_code || searchQuery.trim().slice(0, 6)
    if (!/^\d{6}$/.test(code)) {
      setStatusMsg('请输入或从下拉列表中选择正确的 6 位支付宝基金代码')
      return
    }
    const shVal = Number(sharesInput) || 0
    const cnVal = Number(costNavInput) || 0
    const currNum = Number(currentAmount) || 0
    let derivedCost = 0
    if (inputMode === 'shares') {
      if (shVal <= 0 || cnVal <= 0) {
        setStatusMsg('请填写正确的支付宝「持有份额」与「持仓成本价」')
        return
      }
      derivedCost = ocrExactCost !== null ? ocrExactCost : Number((shVal * cnVal).toFixed(2))
    } else if (inputMode === 'profit') {
      if (currNum <= 0) {
        setStatusMsg('请填写支付宝「持有金额」')
        return
      }
      derivedCost = Math.max(0, Number((currNum - (Number(profitAmount) || 0)).toFixed(2)))
    } else {
      derivedCost = Number(costAmount) || 0
      if (currNum <= 0 && derivedCost <= 0) {
        setStatusMsg('请填写投入成本与当前市值')
        return
      }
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
        cost_amount: derivedCost,
        current_amount: currNum,
        shares: inputMode === 'shares' ? shVal : 0,
        cost_nav: inputMode === 'shares' ? cnVal : 0,
        target_weight: Number(targetWeight) || 15,
        stop_profit_pct: Number(stopProfit) || 25,
      })
      setStatusMsg(`已精准保存持仓 ${code}（投入成本 ¥${derivedCost.toLocaleString()}），已同步最新官方净值与亏损回本测算。`)
      setSelectedFund(null)
      setSearchQuery('')
      setSharesInput('')
      setCostNavInput('')
      setOcrExactCost(null)
      setCurrentAmount('')
      setProfitAmount('')
      setCostAmount('')
      setShowRebalancePrompt(true)
      onReload(true)
    } catch (err) {
      setStatusMsg(`保存失败：${String(err)}`)
    } finally {
      setSavingHolding(false)
    }
  }

  const handleRunBacktest = async () => {
    setBacktestLoading(true)
    try {
      const res = await api.getBacktest(planForm.dca_budget, planForm.stop_profit_pct)
      setBacktest(res)
    } finally {
      setBacktestLoading(false)
    }
  }

  const handleSyncOfficialNav = async () => {
    setSyncingNav(true)
    try {
      const res = await api.syncHoldingsNav()
      if (res.checked_count === 0) {
        setStatusMsg('当前暂无真实持仓需要同步官方净值（示例组合不参与净值滚算）')
      } else if (res.synced_count > 0) {
        setStatusMsg(
          `已同步 ${res.synced_count} 只持仓的最新官方净值并滚算市值` +
            (res.failed_count > 0 ? `（另有 ${res.failed_count} 只拉取失败，稍后可重试）` : ''),
        )
      } else if (res.failed_count > 0 && res.fetched_count === 0) {
        setStatusMsg(`官方净值拉取失败（${res.failed_count} 只未获取到净值），请检查网络后重试`)
      } else {
        setStatusMsg(
          `全部 ${res.fetched_count} 只持仓的官方净值均已是最新，无需更新` +
            (res.failed_count > 0 ? `（${res.failed_count} 只拉取失败）` : ''),
        )
      }
      onReload(false)
    } catch (err) {
      setStatusMsg(`官方净值同步失败：${String(err)}`)
    } finally {
      setSyncingNav(false)
    }
  }

  const handleDeleteHolding = async (code: string) => {
    await api.deleteHolding(code)
    if (detailCode === code) {
      setDetailCode(null)
      setDetailData(null)
    }
    onReload(false)
  }

  const handleAddTx = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!txFundCode) return
    await api.addTransaction({
      fund_code: txFundCode,
      tx_date: txDate,
      tx_type: txType,
      amount: Number(txAmount) || 0,
      sync_holding: txSyncHolding,
    })
    const code = txFundCode
    setTxFundCode('')
    setStatusMsg(
      txSyncHolding
        ? '已记账并按比例精确更新持仓成本、市值与真实 XIRR'
        : '已补录历史流水（未重复修改当前持仓金额），XIRR 已重算',
    )
    onReload(false)
    if (detailCode === code) loadDetail(code)
  }

  const handleDeleteTx = async (txId: number, rollback: boolean) => {
    await api.deleteTransaction(txId, rollback)
    setStatusMsg(rollback ? '已撤销流水并同步回滚持仓金额' : '已删除流水记录')
    onReload(false)
    if (detailCode) loadDetail(detailCode)
  }

  const handleSavePlan = async (e: React.FormEvent) => {
    e.preventDefault()
    setSavingPlan(true)
    try {
      await api.updatePlanConfig(planForm)
      setStatusMsg('复利计划参数已更新，本期买入/止盈清单已重算')
      onReload(false)
    } finally {
      setSavingPlan(false)
    }
  }

  const handleApplyTemplate = async (key: string) => {
    await api.applyTemplate(key)
    setStatusMsg(`已按「${templates[key]?.name || key}」模板重算各持仓目标占比`)
    onReload(false)
  }

  const isDark = theme === 'dark'

  const detailChartOption: EChartsOption = useMemo(() => {
    const pts = detailData?.price_series || []
    const costPx = detailData?.est_cost_price
    const stopPx = detailData?.est_stop_price
    const textColor = isDark ? '#aeb8c7' : '#4a5565'
    const gridBorder = isDark ? 'rgba(235,240,248,0.08)' : 'rgba(18,24,32,0.08)'
    const markLines: { yAxis: number; name: string; lineStyle: { color: string; type: 'dashed' } }[] = []
    if (costPx) {
      markLines.push({ yAxis: costPx, name: `估算成本线 ${costPx}`, lineStyle: { color: '#629fd4', type: 'dashed' } })
    }
    if (stopPx) {
      markLines.push({ yAxis: stopPx, name: `止盈目标线 ${stopPx}`, lineStyle: { color: '#e26464', type: 'dashed' } })
    }
    return {
      tooltip: {
        trigger: 'axis',
        backgroundColor: isDark ? '#181f2a' : '#ffffff',
        borderColor: gridBorder,
        textStyle: { color: isDark ? '#edf1f7' : '#121820', fontSize: 12 },
      },
      grid: { left: 10, right: 24, top: 24, bottom: 24, containLabel: true },
      xAxis: {
        type: 'category',
        data: pts.map((p) => p.date),
        axisLine: { lineStyle: { color: gridBorder } },
        axisLabel: { color: textColor, fontSize: 11 },
      },
      yAxis: {
        type: 'value',
        scale: true,
        splitLine: { lineStyle: { color: gridBorder, type: 'dashed' } },
        axisLabel: { color: textColor, fontSize: 11 },
      },
      series: [
        {
          name: '关联ETF走势',
          type: 'line',
          data: pts.map((p) => p.close),
          showSymbol: false,
          lineStyle: { width: 2, color: isDark ? '#cfa968' : '#0f5c45' },
          markLine: markLines.length
            ? {
                silent: true,
                symbol: 'none',
                label: { formatter: '{b}', color: textColor, fontSize: 11 },
                data: markLines,
              }
            : undefined,
        },
      ],
    }
  }, [detailData, isDark])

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
      row.forEach((v, j) => points.push([j, i, v]))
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
      series: [{ type: 'heatmap', data: points, label: { show: true, color: isDark ? '#edf1f7' : '#121820', fontSize: 11 } }],
    }
  }, [data.correlation, isDark])

  const backtestChartOption: EChartsOption = useMemo(() => {
    const pts = backtest?.curve || []
    const textColor = isDark ? '#aeb8c7' : '#4a5565'
    const gridBorder = isDark ? 'rgba(235,240,248,0.08)' : 'rgba(18,24,32,0.08)'
    return {
      tooltip: {
        trigger: 'axis',
        backgroundColor: isDark ? '#181f2a' : '#ffffff',
        borderColor: gridBorder,
        textStyle: { color: isDark ? '#edf1f7' : '#121820', fontSize: 12 },
        valueFormatter: (v) => `${Number(v) >= 0 ? '+' : ''}${v}%`,
      },
      legend: { top: 0, right: 0, textStyle: { color: textColor, fontSize: 12 } },
      grid: { left: 10, right: 20, top: 34, bottom: 24, containLabel: true },
      xAxis: {
        type: 'category',
        data: pts.map((p) => p.date),
        axisLine: { lineStyle: { color: gridBorder } },
        axisLabel: { color: textColor, fontSize: 11 },
      },
      yAxis: {
        type: 'value',
        splitLine: { lineStyle: { color: gridBorder, type: 'dashed' } },
        axisLabel: { color: textColor, fontSize: 11, formatter: '{value}%' },
      },
      series: [
        {
          name: '普通定期定投',
          type: 'line',
          showSymbol: false,
          lineStyle: { width: 1.8, type: 'dashed', color: isDark ? '#94a3b8' : '#64748b' },
          data: pts.map((p) => p.plain_ret_pct),
        },
        {
          name: '3年水温加权定投',
          type: 'line',
          showSymbol: false,
          lineStyle: { width: 2.2, color: isDark ? '#629fd4' : '#255d8f' },
          data: pts.map((p) => p.temp_ret_pct),
        },
        {
          name: '水温定投 + 达标止盈',
          type: 'line',
          showSymbol: false,
          lineStyle: { width: 2.5, color: isDark ? '#cfa968' : '#0f5c45' },
          data: pts.map((p) => p.rebal_ret_pct),
        },
      ],
    }
  }, [backtest, isDark])

  return (
    <div className="space-y-6">
      {statusMsg && (
        <div
          className="surface-panel px-4 py-3 text-sm flex flex-wrap items-center justify-between gap-2"
          style={{ borderLeft: '3px solid var(--accent)', color: 'var(--text-primary)' }}
        >
          <div className="flex items-center gap-2">
            <CheckCircle2 size={15} style={{ color: 'var(--accent)' }} />
            <span>{statusMsg}</span>
          </div>
          {showRebalancePrompt && data.holdings.length >= 2 && (
            <button
              type="button"
              onClick={async () => {
                await api.applyRiskProfile(data.plan_config.risk_profile || 'balanced')
                setShowRebalancePrompt(false)
                setStatusMsg('已按当前风险画像自动分配全部持仓的目标占比与止盈线')
                onReload(false)
              }}
              className="btn-secondary px-3 py-1 text-xs"
            >
              一键按风险画像分配目标占比
            </button>
          )}
        </div>
      )}

      {/* Section 1: Add Alipay Holding with Screenshot OCR + Precise Shares/CostNav */}
      <section className="surface-panel p-6">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          <div>
            <h2 className="text-base font-semibold m-0">精准录入支付宝场外基金（支持截图一键识别 · 覆盖 2 万+ 基金）</h2>
            <p className="text-xs mt-1 mb-0" style={{ color: 'var(--text-secondary)' }}>
              可直接上传支付宝「资产详情」截图免手输，或照抄支付宝的「持有份额 + 持仓成本价」精确到分。
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <label
              className="btn-secondary px-3 py-1.5 text-xs inline-flex items-center gap-1.5 cursor-pointer"
              style={{ borderColor: 'var(--accent)', color: 'var(--accent)' }}
            >
              <ImageUp size={13} />
              {ocrLoading ? '正在识别截图...' : '上传支付宝截图一键识别'}
              <input
                type="file"
                accept="image/png,image/jpeg,image/webp"
                onChange={handleUploadScreenshot}
                disabled={ocrLoading}
                className="hidden"
              />
            </label>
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

            {/* Instant mapping preview bar (eliminates post-save surprise) */}
            {selectedFund && (
              <div
                className="mt-2 px-3.5 py-2 rounded-lg text-xs flex flex-wrap items-center justify-between gap-2"
                style={{
                  backgroundColor: selectedFund.etf_code ? 'var(--accent-soft)' : 'var(--warn-soft)',
                  color: selectedFund.etf_code ? 'var(--accent)' : 'var(--warn)',
                }}
              >
                <span>
                  已识别：<strong>{selectedFund.fund_name}</strong>（{selectedFund.share_class}类 · {selectedFund.category}）
                  {selectedFund.etf_code
                    ? ` → 将自动关联场内 ${selectedFund.etf_code} ${selectedFund.etf_name}`
                    : ' → 暂无自动匹配的场内 ETF（保存后可点「编辑」手动绑定）'}
                </span>
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="inline-flex flex-wrap rounded-lg p-0.5 gap-0.5" style={{ backgroundColor: 'var(--bg-subtle)' }}>
              <button
                type="button"
                onClick={() => setInputMode('shares')}
                className="px-2.5 py-1 rounded-md border-0 cursor-pointer font-medium"
                style={{
                  backgroundColor: inputMode === 'shares' ? 'var(--bg-surface)' : 'transparent',
                  color: inputMode === 'shares' ? 'var(--accent)' : 'var(--text-secondary)',
                }}
              >
                填「持有份额 + 持仓成本价」（最精准·匹配支付宝详情）
              </button>
              <button
                type="button"
                onClick={() => setInputMode('profit')}
                className="px-2.5 py-1 rounded-md border-0 cursor-pointer font-medium"
                style={{
                  backgroundColor: inputMode === 'profit' ? 'var(--bg-surface)' : 'transparent',
                  color: inputMode === 'profit' ? 'var(--accent)' : 'var(--text-secondary)',
                }}
              >
                填「持有金额 + 持有收益」
              </button>
              <button
                type="button"
                onClick={() => setInputMode('cost')}
                className="px-2.5 py-1 rounded-md border-0 cursor-pointer font-medium"
                style={{
                  backgroundColor: inputMode === 'cost' ? 'var(--bg-surface)' : 'transparent',
                  color: inputMode === 'cost' ? 'var(--accent)' : 'var(--text-secondary)',
                }}
              >
                填投入成本 + 市值
              </button>
            </div>
            {inputMode === 'shares' && (Number(sharesInput) || 0) > 0 && (Number(costNavInput) || 0) > 0 && (
              <span className="num" style={{ color: 'var(--text-muted)' }}>
                精确投入成本：{fmtMoney((Number(sharesInput) || 0) * (Number(costNavInput) || 0))}
              </span>
            )}
            {inputMode === 'profit' && (Number(currentAmount) || 0) > 0 && (
              <span className="num" style={{ color: 'var(--text-muted)' }}>
                自动反算投入成本：{fmtMoney(Math.max(0, (Number(currentAmount) || 0) - (Number(profitAmount) || 0)))}
              </span>
            )}
          </div>

          <div className="grid grid-cols-2 lg:grid-cols-6 gap-3 items-end">
            {inputMode === 'shares' ? (
              <>
                <div>
                  <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                    持有份额（照抄支付宝）
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    value={sharesInput}
                    onChange={(e) => {
                      setSharesInput(e.target.value)
                      setOcrExactCost(null)
                    }}
                    placeholder="如 2064.82"
                    className="input-field w-full num"
                    required
                  />
                </div>
                <div>
                  <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                    持仓成本价（照抄支付宝）
                  </label>
                  <input
                    type="number"
                    step="0.0001"
                    value={costNavInput}
                    onChange={(e) => {
                      setCostNavInput(e.target.value)
                      setOcrExactCost(null)
                    }}
                    placeholder="如 2.6319"
                    className="input-field w-full num"
                    required
                  />
                </div>
                <div>
                  <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                    持有金额（留空自动按净值算）
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    value={currentAmount}
                    onChange={(e) => setCurrentAmount(e.target.value)}
                    placeholder="如 4845.51（可留空）"
                    className="input-field w-full num"
                  />
                </div>
              </>
            ) : inputMode === 'profit' ? (
              <>
                <div className="lg:col-span-2">
                  <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                    支付宝持有金额 (元)
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    value={currentAmount}
                    onChange={(e) => setCurrentAmount(e.target.value)}
                    placeholder="如 4845.51"
                    className="input-field w-full num"
                    required
                  />
                </div>
                <div>
                  <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                    持有收益 (元，亏填负数)
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    value={profitAmount}
                    onChange={(e) => setProfitAmount(e.target.value)}
                    placeholder="如 -588.81"
                    className="input-field w-full num"
                    required
                  />
                </div>
              </>
            ) : (
              <>
                <div className="lg:col-span-2">
                  <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                    支付宝当前市值 (元)
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    value={currentAmount}
                    onChange={(e) => setCurrentAmount(e.target.value)}
                    placeholder="如 4845.51"
                    className="input-field w-full num"
                    required
                  />
                </div>
                <div>
                  <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                    累计投入成本 (元)
                  </label>
                  <input
                    type="number"
                    step="0.01"
                    value={costAmount}
                    onChange={(e) => setCostAmount(e.target.value)}
                    placeholder="如 5434.32"
                    className="input-field w-full num"
                    required
                  />
                </div>
              </>
            )}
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

      {/* Section 2: Holdings Table (Compact 1440px-friendly) + Panoramic Detail + Recovery Simulator */}
      <section className="surface-panel p-6">
        <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
          <div>
            <h2 className="text-base font-semibold m-0">当前支付宝持仓清单（{data.holdings.length} 只）</h2>
            <p className="text-xs mt-1 mb-0" style={{ color: 'var(--text-muted)' }}>
              真实持仓会自动按公募每日官方净值滚算最新市值；亏损基金点「全景」可用补仓回本测算器。
            </p>
          </div>
          <button
            type="button"
            onClick={handleSyncOfficialNav}
            disabled={syncingNav}
            className="btn-secondary px-3 py-1.5 text-xs inline-flex items-center gap-1.5"
          >
            <RefreshCw size={12} className={syncingNav ? 'animate-spin' : ''} />
            {syncingNav ? '同步官方净值中...' : '同步最新官方净值'}
          </button>
        </div>

        <div className="overflow-x-auto">
          <table className="w-full text-left border-collapse">
            <thead>
              <tr className="text-xs" style={{ color: 'var(--text-muted)', borderBottom: '1px solid var(--border-hairline)' }}>
                <th className="py-2 pr-2 font-medium whitespace-nowrap">基金与底层映射</th>
                <th className="py-2 px-2 font-medium text-right whitespace-nowrap">市值 / 成本与净值</th>
                <th className="py-2 px-2 font-medium text-right whitespace-nowrap">盈亏 / 实际年化</th>
                <th className="py-2 px-2 font-medium text-right whitespace-nowrap">占比 / 目标</th>
                <th className="py-2 px-2 font-medium text-right whitespace-nowrap">
                  波动建议
                  <HelpTip text="按历史波动大小自动算出的稳健参考比例：波动小的压舱基金权重高，暴涨暴跌的行业基金权重低。" />
                </th>
                <th className="py-2 pl-2 font-medium text-right whitespace-nowrap">操作</th>
              </tr>
            </thead>
            <tbody>
              {data.holdings.map((h) => {
                const rpW = data.correlation.risk_parity_weights[h.fund_code]
                const isUnmapped = h.mapping_status === 'unmapped'
                return (
                  <tr key={h.fund_code} className="table-row text-xs">
                    <td className="py-2.5 pr-2">
                      <div className="font-medium text-sm flex flex-wrap items-center gap-1">
                        <span className="truncate max-w-[200px]" title={h.fund_name}>
                          {h.fund_name}
                        </span>
                        <span className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                          ({h.share_class})
                        </span>
                        {h.has_7d_fee_risk && (
                          <span
                            className="text-[11px] px-1.5 py-0.5 rounded"
                            style={{ color: 'var(--warn)', backgroundColor: 'var(--warn-soft)' }}
                          >
                            7天费期
                          </span>
                        )}
                      </div>
                      <div className="num text-[11px] mt-0.5" style={{ color: isUnmapped ? 'var(--warn)' : 'var(--text-muted)' }}>
                        {h.fund_code} · {h.category} →{' '}
                        {isUnmapped ? (
                          <span className="inline-flex items-center gap-1 font-medium">
                            <AlertTriangle size={11} />
                            未关联ETF
                          </span>
                        ) : (
                          `ETF ${h.etf_code}`
                        )}
                      </div>
                    </td>
                    <td className="py-2.5 px-2 text-right num whitespace-nowrap">
                      <div className="font-medium text-sm">{fmtMoney(h.current_amount)}</div>
                      <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                        成本 {fmtMoney(h.cost_amount)}
                        {h.cost_nav && h.cost_nav > 0 ? ` · 成本价 ${h.cost_nav}` : ''}
                        {h.nav_date ? ` · 净值 ${h.nav_date.slice(5)}` : ''}
                      </div>
                    </td>
                    <td className="py-2.5 px-2 text-right num whitespace-nowrap">
                      <div className="font-medium text-sm" style={{ color: toneColor(h.profit) }}>
                        {fmtMoney(h.profit, true)} ({fmtPct(h.profit_pct)})
                      </div>
                      <div className="text-[11px]" style={{ color: 'var(--text-muted)' }}>
                        {h.xirr_pct !== null ? `年化 ${h.xirr_pct > 0 ? '+' : ''}${h.xirr_pct}%` : '待补流水'}
                      </div>
                    </td>
                    <td className="py-2.5 px-2 text-right num whitespace-nowrap text-sm">
                      <span>{h.weight_pct}%</span>
                      <span style={{ color: 'var(--text-muted)' }}> / {h.target_weight}%</span>
                    </td>
                    <td className="py-2.5 px-2 text-right num whitespace-nowrap text-sm" style={{ color: 'var(--text-secondary)' }}>
                      {rpW !== undefined ? `${rpW}%` : '--'}
                    </td>
                    <td className="py-2.5 pl-2 text-right whitespace-nowrap space-x-1">
                      <button
                        type="button"
                        onClick={() => (detailCode === h.fund_code ? setDetailCode(null) : loadDetail(h.fund_code))}
                        className="btn-secondary px-2 py-1 text-xs inline-flex items-center gap-1"
                        style={detailCode === h.fund_code ? { borderColor: 'var(--accent)', color: 'var(--accent)' } : undefined}
                      >
                        <Eye size={11} />
                        全景
                      </button>
                      <button
                        type="button"
                        onClick={() => openEditModal(h)}
                        className="btn-secondary px-2 py-1 text-xs inline-flex items-center gap-1"
                      >
                        <Pencil size={11} />
                        编辑
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setEditing(null)
                          setTxFundCode(txFundCode === h.fund_code ? '' : h.fund_code)
                        }}
                        className="btn-secondary px-2 py-1 text-xs"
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

        {/* Panoramic Single-Holding Card (NEW V3: 3Y Chart + Cost/Stop Lines + History Tx + Penetration) */}
        {detailCode && (
          <div
            className="mt-5 p-5 rounded-xl space-y-5"
            style={{ backgroundColor: 'var(--bg-elevated)', border: '1px solid var(--accent)' }}
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h3 className="text-base font-semibold m-0">
                  单只持仓全景体检：{detailData?.holding.fund_name || detailCode}
                </h3>
                {detailData && (
                  <div className="text-xs mt-1" style={{ color: 'var(--text-secondary)' }}>
                    3年水温 {detailData.holding.metrics.temperature ?? '待确认'}° · 距止盈目标线（+{detailData.holding.stop_profit_pct}%）还差{' '}
                    <strong className="num">
                      {Math.max(0, detailData.holding.stop_profit_pct - detailData.holding.profit_pct).toFixed(1)}%
                    </strong>
                    {' · '}
                    {detailData.holding.metrics.beginner_advice}
                  </div>
                )}
              </div>
              <button
                type="button"
                onClick={() => setDetailCode(null)}
                className="btn-secondary px-3 py-1 text-xs"
              >
                收起全景
              </button>
            </div>

            {detailLoading ? (
              <div className="text-sm py-6 text-center" style={{ color: 'var(--text-muted)' }}>
                正在加载近 3 年走势、重仓穿透与历史交易流水...
              </div>
            ) : detailData ? (
              <>
                {/* V5 Interactive Recovery & Averaging-Down Calculator when underwater */}
                {detailData.holding.profit < 0 && detailData.holding.current_amount > 0 && (() => {
                  const dh = detailData.holding
                  const recItem = data.recovery_plan?.items.find((r) => r.fund_code === dh.fund_code)
                  const addAmt = Math.max(0, Number(customAddAmt) || 0)
                  const baseRise = ((dh.cost_amount / dh.current_amount - 1) * 100)
                  const newCost = dh.cost_amount + addAmt
                  const newCurr = dh.current_amount + addAmt
                  const newRise = ((newCost / newCurr - 1) * 100)
                  const newLossPct = ((newCurr / newCost - 1) * 100)
                  const effNav = dh.nav_price && dh.nav_price > 0 ? dh.nav_price : dh.shares > 0 ? dh.current_amount / dh.shares : 0
                  const newCostNav = dh.shares > 0 && effNav > 0 ? newCost / (dh.shares + addAmt / effNav) : null
                  const postW = (newCurr / Math.max(1, data.summary.total_amount + addAmt)) * 100
                  const maxCap = data.plan_config.max_sector_weight_pct ?? 15
                  const breachesCap = dh.category === '行业主题' && postW > maxCap
                  const cTone = signalToneColors(recItem?.strategy_tone || 'caution')
                  return (
                    <div
                      className="p-4 rounded-xl space-y-3"
                      style={{ backgroundColor: 'var(--bg-surface)', border: `1px solid ${cTone.fg}44` }}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="text-sm font-semibold flex items-center gap-1.5">
                          <Calculator size={15} style={{ color: cTone.fg }} />
                          科学回本补仓测算器
                          {recItem && (
                            <span
                              className="px-2 py-0.5 rounded text-xs font-semibold"
                              style={{ color: cTone.fg, backgroundColor: cTone.bg }}
                            >
                              {recItem.strategy_tag}
                            </span>
                          )}
                        </div>
                        <div className="flex items-center gap-2 text-xs">
                          <span style={{ color: 'var(--text-muted)' }}>模拟补仓金额 (元)：</span>
                          <input
                            type="number"
                            step="500"
                            min="0"
                            value={customAddAmt}
                            onChange={(e) => setCustomAddAmt(e.target.value)}
                            className="input-field w-28 py-1 text-xs num"
                          />
                        </div>
                      </div>
                      <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs num">
                        <div className="surface-subtle px-3 py-2">
                          <div style={{ color: 'var(--text-muted)' }}>死拿回本需涨</div>
                          <div className="text-sm font-semibold mt-0.5" style={{ color: 'var(--up)' }}>
                            +{baseRise.toFixed(2)}%
                          </div>
                        </div>
                        <div className="surface-subtle px-3 py-2">
                          <div style={{ color: 'var(--text-muted)' }}>补仓后回本仅需涨</div>
                          <div className="text-sm font-semibold mt-0.5" style={{ color: 'var(--accent)' }}>
                            +{newRise.toFixed(2)}%（少涨 {(baseRise - newRise).toFixed(2)}%）
                          </div>
                        </div>
                        <div className="surface-subtle px-3 py-2">
                          <div style={{ color: 'var(--text-muted)' }}>补仓后成本价 / 浮亏</div>
                          <div className="text-sm font-semibold mt-0.5">
                            {newCostNav ? newCostNav.toFixed(4) : '--'} / {newLossPct.toFixed(2)}%
                          </div>
                        </div>
                        <div className="surface-subtle px-3 py-2">
                          <div style={{ color: 'var(--text-muted)' }}>补仓后仓位占比</div>
                          <div
                            className="text-sm font-semibold mt-0.5"
                            style={{ color: breachesCap ? 'var(--up)' : 'var(--text-primary)' }}
                          >
                            {postW.toFixed(1)}%{breachesCap ? `（超 ${maxCap}% 红线！）` : '（安全）'}
                          </div>
                        </div>
                      </div>
                      {recItem && (
                        <p className="text-xs m-0 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                          {recItem.advice}
                        </p>
                      )}
                    </div>
                  )
                })()}

                {detailData.price_series.length > 0 && (
                  <div>
                    <div className="text-xs mb-1.5" style={{ color: 'var(--text-muted)' }}>
                      关联场内 ETF 近 3 年走势（蓝虚线=估算个人成本线，红虚线=止盈目标线）
                    </div>
                    <EChartBox option={detailChartOption} height={220} />
                  </div>
                )}

                <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
                  {/* Historical Transactions with Rollback Delete (FIXED V2 BUG!) */}
                  <div className="surface-subtle p-4 space-y-2.5">
                    <div className="text-sm font-semibold">
                      历史交易流水（{detailData.transactions.length} 笔，支持纠错撤销）
                    </div>
                    {detailData.transactions.length === 0 ? (
                      <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                        暂无流水记录，点击「记一笔」可补录历史定投提升 XIRR 精确度。
                      </div>
                    ) : (
                      <div className="space-y-1.5 max-h-48 overflow-y-auto">
                        {(() => {
                          const isAnchored = Boolean(detailData.holding.nav_date && (detailData.holding.nav_price || 0) > 0)
                          const latestSyncedId = detailData.transactions.reduce<number | null>(
                            (maxId, t) =>
                              t.synced_holding !== 0 && t.cost_delta != null && t.curr_delta != null
                                ? Math.max(maxId ?? -1, t.id)
                                : maxId,
                            null,
                          )
                          return detailData.transactions.map((tx) => {
                            const missingPreAnchorShares =
                              isAnchored && tx.tx_type !== 'dividend' && (!tx.shares_delta || Math.abs(tx.shares_delta) < 1e-9)
                            const canRollback =
                              tx.synced_holding !== 0 &&
                              tx.cost_delta != null &&
                              tx.curr_delta != null &&
                              !missingPreAnchorShares &&
                              tx.id === latestSyncedId
                            return (
                              <div
                                key={tx.id}
                                className="flex items-center justify-between gap-2 text-xs px-2.5 py-2 rounded-lg"
                                style={{ backgroundColor: 'var(--bg-surface)' }}
                              >
                                <div className="num flex items-center gap-1.5 flex-wrap">
                                  <span
                                    className="font-semibold"
                                    style={{ color: tx.tx_type === 'buy' ? 'var(--up)' : 'var(--down)' }}
                                  >
                                    {tx.tx_type === 'buy' ? '买入' : tx.tx_type === 'sell' ? '卖出' : '分红'}
                                  </span>
                                  <span>{tx.tx_date}</span>
                                  <span className="font-semibold">{fmtMoney(tx.amount)}</span>
                                  {tx.synced_holding === 0 && (
                                    <span
                                      className="px-1.5 py-0.5 rounded text-[10px]"
                                      style={{ backgroundColor: 'var(--bg-muted)', color: 'var(--text-muted)' }}
                                    >
                                      历史补录
                                    </span>
                                  )}
                                  {tx.synced_holding !== 0 && tx.cost_delta == null && (
                                    <span
                                      className="px-1.5 py-0.5 rounded text-[10px]"
                                      style={{ backgroundColor: 'var(--bg-muted)', color: 'var(--text-muted)' }}
                                    >
                                      旧版流水
                                    </span>
                                  )}
                                </div>
                                <div className="flex items-center gap-1.5">
                                  {canRollback && (
                                    <button
                                      type="button"
                                      onClick={() => handleDeleteTx(tx.id, true)}
                                      className="btn-secondary px-2 py-0.5 text-xs inline-flex items-center gap-1"
                                      title="撤销最新一笔同步交易并精确回滚持仓成本与现值"
                                    >
                                      <Undo2 size={11} />
                                      撤销回滚
                                    </button>
                                  )}
                                  <button
                                    type="button"
                                    onClick={() => handleDeleteTx(tx.id, false)}
                                    className="btn-secondary px-2 py-0.5 text-xs"
                                    style={{ color: 'var(--up)' }}
                                    title="仅删流水记录，不改当前市值"
                                  >
                                    仅删
                                  </button>
                                </div>
                              </div>
                            )
                          })
                        })()}
                      </div>
                    )}
                  </div>

                  {/* Top 10 Stock Penetration */}
                  <div className="surface-subtle p-4 space-y-2.5">
                    <div className="text-sm font-semibold">底层前十大股票穿透</div>
                    {detailData.top_holdings.length === 0 ? (
                      <div className="text-xs" style={{ color: 'var(--text-muted)' }}>
                        联接基金/黄金/债基主要持有目标场内 ETF 份额或债券，季报不单列个股明细。
                      </div>
                    ) : (
                      <div className="grid grid-cols-2 gap-1.5">
                        {detailData.top_holdings.map((r) => (
                          <div
                            key={r.stock_code}
                            className="px-2.5 py-1.5 rounded-lg text-xs flex justify-between"
                            style={{ backgroundColor: 'var(--bg-surface)' }}
                          >
                            <span className="truncate">{r.stock_name}</span>
                            <span className="num" style={{ color: 'var(--text-muted)' }}>
                              {r.weight_pct}%
                            </span>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </div>
              </>
            ) : null}
          </div>
        )}

        {/* Inline Edit Holding Panel */}
        {editing && (
          <form
            onSubmit={handleSaveEdit}
            className="mt-4 p-5 rounded-xl space-y-3.5"
            style={{ backgroundColor: 'var(--bg-elevated)', border: '1px solid var(--accent)' }}
          >
            <div className="flex items-center justify-between">
              <div className="text-sm font-semibold">编辑持仓与关联 ETF：{editing.fund_code}</div>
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
                  对应场内 ETF 代码（6位）
                </label>
                <input
                  type="text"
                  maxLength={6}
                  value={editForm.etf_code}
                  onChange={(e) => setEditForm({ ...editForm, etf_code: e.target.value })}
                  placeholder="如 159516，留空标待确认"
                  className="input-field w-full num"
                />
              </div>
              <div>
                <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                  持有份额（照抄支付宝）
                </label>
                <input
                  type="number"
                  step="0.01"
                  value={editForm.shares}
                  onChange={(e) => {
                    const nextShares = e.target.value
                    const sh = Number(nextShares)
                    const cn = Number(editForm.cost_nav)
                    const nav = editing?.nav_price || 0
                    setEditForm({
                      ...editForm,
                      shares: nextShares,
                      cost_amount: sh > 0 && cn > 0 ? (sh * cn).toFixed(2) : editForm.cost_amount,
                      current_amount: sh > 0 && nav > 0 ? (sh * nav).toFixed(2) : editForm.current_amount,
                    })
                  }}
                  placeholder="如 2064.82"
                  className="input-field w-full num"
                />
              </div>
              <div>
                <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                  持仓成本价（照抄支付宝）
                </label>
                <input
                  type="number"
                  step="0.0001"
                  value={editForm.cost_nav}
                  onChange={(e) => {
                    const nextCn = e.target.value
                    const sh = Number(editForm.shares)
                    const cn = Number(nextCn)
                    setEditForm({
                      ...editForm,
                      cost_nav: nextCn,
                      cost_amount: sh > 0 && cn > 0 ? (sh * cn).toFixed(2) : editForm.cost_amount,
                    })
                  }}
                  placeholder="如 2.6319"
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

        {/* Inline Quick Transaction Form (FIXED: Distinguish live trade vs historical backfill!) */}
        {txFundCode && (
          <form
            onSubmit={handleAddTx}
            className="mt-4 p-4 rounded-xl space-y-3"
            style={{ backgroundColor: 'var(--bg-subtle)' }}
          >
            <div className="text-sm font-semibold">
              记录交易流水：{txFundCode}（卖出自动按比例扣成本，确保剩余收益率准确）
            </div>
            <div className="flex flex-wrap gap-4 text-xs">
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input
                  type="radio"
                  name="txSyncMode"
                  checked={txSyncHolding}
                  onChange={() => setTxSyncHolding(true)}
                />
                <span>今日新操作（同步加减当前持仓市值与成本）</span>
              </label>
              <label className="inline-flex items-center gap-1.5 cursor-pointer">
                <input
                  type="radio"
                  name="txSyncMode"
                  checked={!txSyncHolding}
                  onChange={() => setTxSyncHolding(false)}
                />
                <span>补录历史流水（仅用于算真实 XIRR，不重复加当前市值）</span>
              </label>
            </div>
            <div className="flex flex-wrap items-end gap-3">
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
              <button type="button" onClick={() => setTxFundCode('')} className="btn-secondary px-3 py-2 text-sm">
                取消
              </button>
            </div>
          </form>
        )}
      </section>

      {/* Section 3: Plan Templates + Parameters + Correlation Heatmap */}
      <section className="grid grid-cols-1 lg:grid-cols-2 gap-5">
        <div className="surface-panel p-6 space-y-5">
          <div>
            <h2 className="text-base font-semibold m-0 flex items-center gap-2">
              <Sliders size={16} style={{ color: 'var(--accent)' }} />
              智能定投、止盈线与经典模板
            </h2>
            <p className="text-xs mt-1 mb-0" style={{ color: 'var(--text-secondary)' }}>
              预算严格不超支，固收债基作为压舱石不按股票泡沫停投，高波动行业严守单仓上限。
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
                目标止盈线 (%)
              </label>
              <input
                type="number"
                step="1"
                value={planForm.stop_profit_pct}
                onChange={(e) => setPlanForm({ ...planForm, stop_profit_pct: Number(e.target.value) })}
                className="input-field w-full num"
              />
            </div>
            <div>
              <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                移动回撤止盈阈值 (%)
              </label>
              <input
                type="number"
                step="1"
                value={planForm.trailing_stop_pct ?? 8}
                onChange={(e) => setPlanForm({ ...planForm, trailing_stop_pct: Number(e.target.value) })}
                className="input-field w-full num"
              />
            </div>
            <div className="col-span-2">
              <button type="submit" disabled={savingPlan} className="btn-primary w-full py-2 text-sm">
                {savingPlan ? '保存并重算中...' : '保存计划并刷新买入/卖出清单'}
              </button>
            </div>
          </form>
        </div>

        <div className="surface-panel p-6">
          <h2 className="text-base font-semibold m-0">持仓相关性热力图（越接近 0 越抗跌）</h2>
          <p className="text-xs mt-1 mb-3" style={{ color: 'var(--text-secondary)' }}>
            数值接近 1 表示两只基金同涨同跌；配置低相关或负相关资产（黄金、国债、海外）能显著平滑回撤。
          </p>
          {data.correlation.matrix.length >= 2 ? (
            <EChartBox option={corrOption} height={320} />
          ) : (
            <div className="h-[320px] flex items-center justify-center text-sm" style={{ color: 'var(--text-muted)' }}>
              添加至少 2 只已关联场内 ETF 的持仓后自动生成相关性热力图
            </div>
          )}
        </div>
      </section>

      {/* V5 Section 4: Near-3-Year Real Historical Strategy Backtest Sandbox */}
      <section className="surface-panel p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-base font-semibold m-0 flex items-center gap-2">
              <LineChart size={17} style={{ color: 'var(--accent)' }} />
              近 3 年历史策略回测验证（眼见为实：水温法到底管不管用？）
            </h2>
            <p className="text-xs mt-1 mb-0" style={{ color: 'var(--text-secondary)' }}>
              用你当前持仓的真实近 3 年前复权日 K，无未来函数对比「普通无脑定投 vs 3年水温加权定投 vs 水温定投+达标止盈」。
            </p>
          </div>
          <button
            type="button"
            onClick={handleRunBacktest}
            disabled={backtestLoading}
            className="btn-primary px-4 py-2 text-xs inline-flex items-center gap-1.5"
          >
            <LineChart size={13} />
            {backtestLoading ? '正在跑 3 年真实历史回测...' : backtest ? '重新跑回测' : '一键运行 3 年历史回测'}
          </button>
        </div>

        {backtest && !backtest.available && (
          <div className="text-xs surface-subtle p-4" style={{ color: 'var(--text-secondary)' }}>
            {backtest.reason}
          </div>
        )}

        {backtest && backtest.available && (
          <div className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
              {backtest.strategies.map((st) => (
                <div
                  key={st.key}
                  className="surface-subtle p-4 space-y-1.5"
                  style={st.key === 'rebal_dca' ? { border: '1px solid var(--accent)' } : undefined}
                >
                  <div className="text-xs font-semibold">{st.name}</div>
                  <div className="num text-xl font-semibold" style={{ color: toneColor(st.total_return_pct) }}>
                    {fmtPct(st.total_return_pct)}
                  </div>
                  <div className="num text-xs flex justify-between" style={{ color: 'var(--text-secondary)' }}>
                    <span>投入 {fmtMoney(st.total_invested)}</span>
                    <span>终值 {fmtMoney(st.final_value)}</span>
                  </div>
                  <div className="num text-xs flex justify-between" style={{ color: 'var(--text-muted)' }}>
                    <span>最大回撤 {st.max_drawdown_pct}%</span>
                    <span>留存现金 {fmtMoney(st.ending_cash)}</span>
                  </div>
                </div>
              ))}
            </div>

            <EChartBox option={backtestChartOption} height={260} />

            {backtest.verdict && (
              <p className="text-xs m-0 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
                {backtest.verdict}
              </p>
            )}
          </div>
        )}
      </section>
    </div>
  )
}
