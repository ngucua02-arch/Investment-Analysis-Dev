import { useEffect, useState } from 'react'
import { Sparkles, ShieldAlert, KeyRound, CheckCircle2, XCircle, SearchCheck } from 'lucide-react'
import { api, fmtPct } from '../api'
import type { AIConfigView, AIPreset, DashboardData, SectorHotItem } from '../types'

interface Props {
  data: DashboardData
}

export function AICopilotPage({ data }: Props) {
  const [config, setConfig] = useState<AIConfigView | null>(null)
  const [presets, setPresets] = useState<Record<string, AIPreset>>({})
  const [provider, setProvider] = useState('deepseek')
  const [baseUrl, setBaseUrl] = useState('https://api.deepseek.com/v1')
  const [model, setModel] = useState('deepseek-chat')
  const [apiKey, setApiKey] = useState('')
  const [saving, setSaving] = useState(false)
  const [testResult, setTestResult] = useState<{ ok: boolean; message: string } | null>(null)
  const [testing, setTesting] = useState(false)

  // V3 Influencer / Broker Opinion Verifier
  const [opinionText, setOpinionText] = useState('')
  const [verifyLoading, setVerifyLoading] = useState(false)
  const [verifyResult, setVerifyResult] = useState<{
    mode: string
    matched_sectors: SectorHotItem[]
    content: string
  } | null>(null)

  // Copilot action states
  const [reviewLoading, setReviewLoading] = useState(false)
  const [reviewOutput, setReviewOutput] = useState<{ mode: string; content: string } | null>(null)

  const [challengeCode, setChallengeCode] = useState(data.holdings[0]?.fund_code || '')
  const [challengeAction, setChallengeAction] = useState<'buy' | 'sell'>('buy')
  const [challengeAmount, setChallengeAmount] = useState('5000')
  const [challengeLoading, setChallengeLoading] = useState(false)
  const [challengeOutput, setChallengeOutput] = useState<{ mode: string; content: string } | null>(null)

  useEffect(() => {
    api.getAIConfig().then((res) => {
      setConfig(res.config)
      setPresets(res.presets)
      setProvider(res.config.provider || 'deepseek')
      setBaseUrl(res.config.base_url || 'https://api.deepseek.com/v1')
      setModel(res.config.model || 'deepseek-chat')
    })
  }, [])

  useEffect(() => {
    if (!challengeCode && data.holdings.length > 0) {
      setChallengeCode(data.holdings[0].fund_code)
    }
  }, [data.holdings, challengeCode])

  const handleSelectProvider = (p: string) => {
    setProvider(p)
    const preset = presets[p]
    if (preset) {
      if (preset.base_url) setBaseUrl(preset.base_url)
      if (preset.default_model) setModel(preset.default_model)
    }
    setTestResult(null)
  }

  const handleSaveConfig = async (e: React.FormEvent) => {
    e.preventDefault()
    setSaving(true)
    setTestResult(null)
    try {
      await api.saveAIConfig({ provider, base_url: baseUrl, model, api_key: apiKey })
      const refreshed = await api.getAIConfig()
      setConfig(refreshed.config)
      setApiKey('')
      setTestResult({ ok: true, message: '配置已安全保存至本地 SQLite 数据库。' })
    } catch (err) {
      setTestResult({ ok: false, message: `保存失败：${String(err)}` })
    } finally {
      setSaving(false)
    }
  }

  const handleTest = async () => {
    setTesting(true)
    try {
      const res = await api.testAI()
      setTestResult(res)
    } finally {
      setTesting(false)
    }
  }

  const handleVerifyOpinion = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!opinionText.trim()) return
    setVerifyLoading(true)
    try {
      const res = await api.verifyOpinion(opinionText)
      setVerifyResult(res)
    } finally {
      setVerifyLoading(false)
    }
  }

  const handleGenerateReview = async () => {
    setReviewLoading(true)
    try {
      const res = await api.generateAIReview()
      setReviewOutput(res)
    } finally {
      setReviewLoading(false)
    }
  }

  const handleChallenge = async (e: React.FormEvent) => {
    e.preventDefault()
    if (!challengeCode) return
    setChallengeLoading(true)
    try {
      const res = await api.runRiskChallenge({
        fund_code: challengeCode,
        action: challengeAction,
        amount: Number(challengeAmount) || 1000,
      })
      setChallengeOutput(res)
    } finally {
      setChallengeLoading(false)
    }
  }

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
      {/* Left 7 cols: Opinion Verifier + Review + Risk Challenge */}
      <div className="lg:col-span-7 space-y-6">
        {/* NEW V3: Influencer / Broker Opinion AI Fact-Checker */}
        <section className="surface-panel p-6 space-y-3.5">
          <div>
            <h2 className="text-base font-semibold m-0 flex items-center gap-2">
              <SearchCheck size={17} style={{ color: 'var(--accent)' }} />
              大V / 投行研报观点 AI 验真器（防高位接盘照妖镜）
            </h2>
            <p className="text-xs mt-1 mb-0" style={{ color: 'var(--text-secondary)' }}>
              看到高收益大博主晒单、公众号推荐或投行研报？把文字粘贴进来，立刻用本机真实 3 年水温与主力折算放量帮你验真排雷（免 API Key 即可跑客观数据照妖镜）。
            </p>
          </div>

          <form onSubmit={handleVerifyOpinion} className="space-y-3">
            <textarea
              rows={4}
              value={opinionText}
              onChange={(e) => setOpinionText(e.target.value)}
              placeholder="粘贴大博主观点、实盘调仓或研报摘要，例如：某某大V说半导体设备和机器人开启主升浪，同时红利低波稳稳收息，建议重仓上车..."
              className="input-field w-full resize-y text-sm"
              required
            />
            <button type="submit" disabled={verifyLoading} className="btn-primary px-4 py-2 text-sm">
              {verifyLoading ? '交叉验真中...' : '立刻客观验真排雷'}
            </button>
          </form>

          {verifyResult && (
            <div className="space-y-3 pt-1">
              {verifyResult.matched_sectors.length > 0 && (
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
                  {verifyResult.matched_sectors.map((m) => {
                    const isHot = m.temperature !== null && m.temperature >= 75
                    return (
                      <div
                        key={m.etf_code}
                        className="p-3 rounded-lg text-xs"
                        style={{
                          backgroundColor: isHot ? 'var(--up-soft)' : 'var(--bg-subtle)',
                          border: isHot ? '1px solid var(--up)' : '1px solid var(--border-hairline)',
                        }}
                      >
                        <div className="flex justify-between font-semibold">
                          <span>
                            {m.sector}（支付宝 {m.alipay_code}）
                          </span>
                          <span style={{ color: isHot ? 'var(--up)' : 'var(--accent)' }}>{m.risk_flag}</span>
                        </div>
                        <div className="num mt-1" style={{ color: 'var(--text-secondary)' }}>
                          3年水温 {m.temperature ?? '--'}° · 5日 {fmtPct(m.return_5d_pct)} · 放量 {m.volume_ratio}x
                        </div>
                      </div>
                    )
                  })}
                </div>
              )}
              <div
                className="p-4 rounded-xl text-sm whitespace-pre-wrap leading-relaxed"
                style={{
                  backgroundColor: 'var(--bg-elevated)',
                  border: '1px solid var(--border-hairline)',
                  color: 'var(--text-primary)',
                }}
              >
                {verifyResult.content}
              </div>
            </div>
          )}
        </section>

        {/* Portfolio Review */}
        <section className="surface-panel p-6">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <h2 className="text-base font-semibold m-0 flex items-center gap-2">
                <Sparkles size={17} style={{ color: 'var(--accent)' }} />
                一键组合复盘与风控备忘
              </h2>
              <p className="text-xs mt-1 mb-0" style={{ color: 'var(--text-secondary)' }}>
                综合持仓盈亏、3 年水温、主力雷达与本期定投计划生成 1 分钟可读复盘（未填 API Key 输出免费规则版）。
              </p>
            </div>
            <button
              type="button"
              onClick={handleGenerateReview}
              disabled={reviewLoading}
              className="btn-secondary px-4 py-2 text-sm"
            >
              {reviewLoading ? '生成中...' : '生成组合复盘'}
            </button>
          </div>

          {reviewOutput && (
            <div
              className="mt-4 p-4 rounded-xl text-sm whitespace-pre-wrap leading-relaxed"
              style={{
                backgroundColor: 'var(--bg-elevated)',
                border: '1px solid var(--border-hairline)',
                color: 'var(--text-primary)',
              }}
            >
              {reviewOutput.content}
            </div>
          )}
        </section>

        {/* Devil's Advocate Risk Challenge */}
        <section className="surface-panel p-6">
          <h2 className="text-base font-semibold m-0 flex items-center gap-2">
            <ShieldAlert size={17} style={{ color: 'var(--warn)' }} />
            大额加仓 / 止盈前反方风控体检
          </h2>
          <p className="text-xs mt-1 mb-4" style={{ color: 'var(--text-secondary)' }}>
            准备临时加一笔大钱或赎回前，让风控总监先给你泼一盆冷水、排查潜在亏钱路径。
          </p>

          <form onSubmit={handleChallenge} className="grid grid-cols-1 sm:grid-cols-4 gap-3 items-end">
            <div className="sm:col-span-2">
              <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                选择拟操作的支付宝基金
              </label>
              <select
                value={challengeCode}
                onChange={(e) => setChallengeCode(e.target.value)}
                className="input-field w-full"
              >
                {data.holdings.map((h) => (
                  <option key={h.fund_code} value={h.fund_code}>
                    {h.fund_name} ({h.fund_code})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                计划方向
              </label>
              <select
                value={challengeAction}
                onChange={(e) => setChallengeAction(e.target.value as 'buy' | 'sell')}
                className="input-field w-full"
              >
                <option value="buy">大额加仓买入</option>
                <option value="sell">止盈 / 赎回卖出</option>
              </select>
            </div>
            <div>
              <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                计划金额 (元)
              </label>
              <input
                type="number"
                value={challengeAmount}
                onChange={(e) => setChallengeAmount(e.target.value)}
                className="input-field w-full num"
                required
              />
            </div>
            <div className="sm:col-span-4">
              <button
                type="submit"
                disabled={challengeLoading || !challengeCode}
                className="btn-secondary px-4 py-2 text-sm"
              >
                {challengeLoading ? '风控体检分析中...' : '运行反方风险体检'}
              </button>
            </div>
          </form>

          {challengeOutput && (
            <div
              className="mt-4 p-4 rounded-xl text-sm whitespace-pre-wrap leading-relaxed"
              style={{
                backgroundColor: 'var(--bg-elevated)',
                border: '1px solid var(--border-hairline)',
                color: 'var(--text-primary)',
              }}
            >
              {challengeOutput.content}
            </div>
          )}
        </section>
      </div>

      {/* Right 5 cols: Multi-Provider API Configuration */}
      <div className="lg:col-span-5">
        <section className="surface-panel p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold m-0 flex items-center gap-2">
              <KeyRound size={16} style={{ color: 'var(--accent)' }} />
              大模型 API 接口配置
            </h2>
            <span
              className="text-xs px-2 py-0.5 rounded font-medium"
              style={{
                color: config?.enabled ? 'var(--accent)' : 'var(--text-muted)',
                backgroundColor: config?.enabled ? 'var(--accent-soft)' : 'var(--bg-subtle)',
              }}
            >
              {config?.enabled ? '已启用大模型' : '未配置（规则模式）'}
            </span>
          </div>

          <p className="text-xs m-0 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
            预留统一 API 接入标准，支持 DeepSeek、Google Gemini、OpenAI、硅基流动、本地 Ollama 及任意 OpenAI 兼容接口。密钥仅保存在你的本机数据库中。
          </p>

          <form onSubmit={handleSaveConfig} className="space-y-3.5">
            <div>
              <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                模型服务商预设
              </label>
              <select
                value={provider}
                onChange={(e) => handleSelectProvider(e.target.value)}
                className="input-field w-full"
              >
                {Object.entries(presets).map(([k, v]) => (
                  <option key={k} value={k}>
                    {v.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                API Base URL
              </label>
              <input
                type="text"
                value={baseUrl}
                onChange={(e) => setBaseUrl(e.target.value)}
                placeholder="https://api.deepseek.com/v1"
                className="input-field w-full text-sm"
                required
              />
            </div>

            <div>
              <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                模型名称 (Model)
              </label>
              <input
                type="text"
                value={model}
                onChange={(e) => setModel(e.target.value)}
                placeholder="deepseek-chat / gemini-2.5-flash / gpt-4o-mini"
                className="input-field w-full text-sm"
                required
              />
            </div>

            <div>
              <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                API Key {config?.has_api_key ? `（已保存：${config.api_key_masked}，留空保持不变）` : ''}
              </label>
              <input
                type="password"
                value={apiKey}
                onChange={(e) => setApiKey(e.target.value)}
                placeholder={provider === 'ollama' ? '本地 Ollama 可留空' : 'sk-...'}
                className="input-field w-full text-sm"
              />
            </div>

            <div className="flex items-center gap-2.5 pt-1">
              <button type="submit" disabled={saving} className="btn-primary px-4 py-2 text-sm flex-1">
                {saving ? '保存中...' : '保存配置'}
              </button>
              <button
                type="button"
                onClick={handleTest}
                disabled={testing}
                className="btn-secondary px-4 py-2 text-sm"
              >
                {testing ? '测试中...' : '测试连通'}
              </button>
            </div>
          </form>

          {testResult && (
            <div
              className="p-3 rounded-lg text-xs flex items-start gap-2"
              style={{
                backgroundColor: testResult.ok ? 'var(--accent-soft)' : 'var(--up-soft)',
                color: testResult.ok ? 'var(--accent)' : 'var(--up)',
              }}
            >
              {testResult.ok ? (
                <CheckCircle2 size={15} className="shrink-0 mt-0.5" />
              ) : (
                <XCircle size={15} className="shrink-0 mt-0.5" />
              )}
              <span>{testResult.message}</span>
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
