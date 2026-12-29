import { useEffect, useState } from 'react'
import { Sparkles, ShieldAlert, KeyRound, CheckCircle2, XCircle, SearchCheck, BellRing, Send } from 'lucide-react'
import { api, fmtPct } from '../api'
import type {
  AIConfigView,
  AIPreset,
  DashboardData,
  NotifyChannelDef,
  NotifyConfigView,
  SectorHotItem,
} from '../types'
import { MarkdownBox } from './MarkdownBox'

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

  // V5 Mobile Webhook Push Config (14:35 Daily Alert)
  const [notifyConfig, setNotifyConfig] = useState<NotifyConfigView | null>(null)
  const [notifyChannels, setNotifyChannels] = useState<Record<string, NotifyChannelDef>>({})
  const [notifyEnabled, setNotifyEnabled] = useState(false)
  const [notifyChannel, setNotifyChannel] = useState('feishu')
  const [notifyUrl, setNotifyUrl] = useState('')
  const [notifyTime, setNotifyTime] = useState('14:35')
  const [savingNotify, setSavingNotify] = useState(false)
  const [sendingNotify, setSendingNotify] = useState(false)
  const [notifyResult, setNotifyResult] = useState<{ ok: boolean; message: string } | null>(null)

  useEffect(() => {
    api.getAIConfig().then((res) => {
      setConfig(res.config)
      setPresets(res.presets)
      setProvider(res.config.provider || 'deepseek')
      setBaseUrl(res.config.base_url || 'https://api.deepseek.com/v1')
      setModel(res.config.model || 'deepseek-chat')
    })
    api.getNotifyConfig().then((res) => {
      setNotifyConfig(res.config)
      setNotifyChannels(res.channels)
      setNotifyEnabled(res.config.enabled)
      setNotifyChannel(res.config.channel || 'feishu')
      setNotifyTime(res.config.push_time || '14:35')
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

  const handleSaveNotify = async (e: React.FormEvent) => {
    e.preventDefault()
    setSavingNotify(true)
    setNotifyResult(null)
    try {
      await api.saveNotifyConfig({
        enabled: notifyEnabled,
        channel: notifyChannel,
        webhook_url: notifyUrl,
        push_time: notifyTime,
      })
      const refreshed = await api.getNotifyConfig()
      setNotifyConfig(refreshed.config)
      setNotifyUrl('')
      setNotifyResult({ ok: true, message: '手机推送设置已保存到本机，交易日到点自动发今日操作单。' })
    } catch (err) {
      setNotifyResult({ ok: false, message: `保存失败：${String(err)}` })
    } finally {
      setSavingNotify(false)
    }
  }

  const handleTestNotify = async () => {
    setSendingNotify(true)
    setNotifyResult(null)
    try {
      const res = await api.testNotify(notifyConfig?.version)
      setNotifyResult(res)
    } catch (err) {
      setNotifyResult({ ok: false, message: `测试已中止：${String(err)}` })
      api.getNotifyConfig().then((r) => setNotifyConfig(r.config))
    } finally {
      setSendingNotify(false)
    }
  }

  const handleSendNow = async () => {
    setSendingNotify(true)
    setNotifyResult(null)
    try {
      const res = await api.sendNotifyNow(notifyConfig?.version)
      setNotifyResult(res)
    } catch (err) {
      setNotifyResult({ ok: false, message: `推送已中止：${String(err)}` })
      api.getNotifyConfig().then((r) => setNotifyConfig(r.config))
    } finally {
      setSendingNotify(false)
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
                className="p-4 rounded-xl"
                style={{
                  backgroundColor: 'var(--bg-elevated)',
                  border: '1px solid var(--border-hairline)',
                  color: 'var(--text-primary)',
                }}
              >
                <MarkdownBox content={verifyResult.content} />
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
              className="mt-4 p-4 rounded-xl"
              style={{
                backgroundColor: 'var(--bg-elevated)',
                border: '1px solid var(--border-hairline)',
                color: 'var(--text-primary)',
              }}
            >
              <MarkdownBox content={reviewOutput.content} />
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
              className="mt-4 p-4 rounded-xl"
              style={{
                backgroundColor: 'var(--bg-elevated)',
                border: '1px solid var(--border-hairline)',
                color: 'var(--text-primary)',
              }}
            >
              <MarkdownBox content={challengeOutput.content} />
            </div>
          )}
        </section>
      </div>

      {/* Right 5 cols: Multi-Provider API Configuration + V5 Mobile Webhook Push */}
      <div className="lg:col-span-5 space-y-6">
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

        {/* V5: Weekday 14:35 Mobile Webhook Push */}
        <section className="surface-panel p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-base font-semibold m-0 flex items-center gap-2">
              <BellRing size={16} style={{ color: 'var(--accent)' }} />
              14:35 手机尾盘定时推送
            </h2>
            <span
              className="text-xs px-2 py-0.5 rounded font-medium"
              style={{
                color: notifyConfig?.enabled ? 'var(--accent)' : 'var(--text-muted)',
                backgroundColor: notifyConfig?.enabled ? 'var(--accent-soft)' : 'var(--bg-subtle)',
              }}
            >
              {notifyConfig?.enabled ? `每日 ${notifyConfig.push_time} 启用` : '未开启'}
            </span>
          </div>

          <p className="text-xs m-0 leading-relaxed" style={{ color: 'var(--text-secondary)' }}>
            解决「电脑看软件、手机支付宝下单」的割裂：绑定飞书 / 企微 / 钉钉 / 微信 Server酱 / Bark，交易日尾盘自动把今日操作单与亏损回本提醒推到手机。
          </p>

          <form onSubmit={handleSaveNotify} className="space-y-3">
            <label className="inline-flex items-center gap-2 text-xs font-medium cursor-pointer">
              <input
                type="checkbox"
                checked={notifyEnabled}
                onChange={(e) => setNotifyEnabled(e.target.checked)}
              />
              开启交易日自动推送（桌面端运行期间每日自动触发 1 次）
            </label>

            <div className="grid grid-cols-2 gap-2.5">
              <div>
                <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                  推送通道
                </label>
                <select
                  value={notifyChannel}
                  onChange={(e) => setNotifyChannel(e.target.value)}
                  className="input-field w-full text-sm"
                >
                  {Object.entries(notifyChannels).map(([k, v]) => (
                    <option key={k} value={k}>
                      {v.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                  推送时间（交易日）
                </label>
                <input
                  type="time"
                  value={notifyTime}
                  onChange={(e) => setNotifyTime(e.target.value)}
                  className="input-field w-full num text-sm"
                  required
                />
              </div>
            </div>

            <div>
              <label className="block text-xs mb-1" style={{ color: 'var(--text-muted)' }}>
                Webhook 地址 {notifyConfig?.has_webhook ? `（已保存：${notifyConfig.webhook_masked}，留空保持不变）` : ''}
              </label>
              <input
                type="url"
                value={notifyUrl}
                onChange={(e) => setNotifyUrl(e.target.value)}
                placeholder={notifyChannels[notifyChannel]?.hint || 'https://...'}
                className="input-field w-full text-sm"
              />
            </div>

            {(() => {
              const notifyDirty =
                notifyUrl.trim() !== '' ||
                notifyChannel !== (notifyConfig?.channel || 'feishu') ||
                notifyTime !== (notifyConfig?.push_time || '14:35') ||
                notifyEnabled !== Boolean(notifyConfig?.enabled)
              const canSend = Boolean(notifyConfig?.has_webhook) && !notifyDirty && !sendingNotify
              return (
                <div className="space-y-2 pt-1">
                  <div className="text-[11px]" style={{ color: notifyDirty ? 'var(--warn)' : 'var(--text-muted)' }}>
                    {notifyDirty
                      ? '检测到未保存修改：请先点击「保存推送配置」后再测试或发送，避免误发旧地址。'
                      : notifyConfig?.has_webhook
                        ? `当前接收地址：${notifyConfig.webhook_masked}`
                        : '尚未保存 Webhook 地址'}
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <button type="submit" disabled={savingNotify} className="btn-primary px-3.5 py-2 text-xs flex-1">
                      {savingNotify ? '保存中...' : '保存推送配置'}
                    </button>
                    <button
                      type="button"
                      onClick={handleTestNotify}
                      disabled={!canSend}
                      className="btn-secondary px-3 py-2 text-xs disabled:opacity-50"
                    >
                      测试连通
                    </button>
                    <button
                      type="button"
                      onClick={handleSendNow}
                      disabled={!canSend}
                      className="btn-secondary px-3 py-2 text-xs inline-flex items-center gap-1 disabled:opacity-50"
                    >
                      <Send size={12} />
                      立刻发操作单
                    </button>
                  </div>
                </div>
              )
            })()}
          </form>

          {notifyResult && (
            <div
              className="p-3 rounded-lg text-xs flex items-start gap-2"
              style={{
                backgroundColor: notifyResult.ok ? 'var(--accent-soft)' : 'var(--up-soft)',
                color: notifyResult.ok ? 'var(--accent)' : 'var(--up)',
              }}
            >
              {notifyResult.ok ? (
                <CheckCircle2 size={15} className="shrink-0 mt-0.5" />
              ) : (
                <XCircle size={15} className="shrink-0 mt-0.5" />
              )}
              <span>{notifyResult.message}</span>
            </div>
          )}
        </section>
      </div>
    </div>
  )
}
