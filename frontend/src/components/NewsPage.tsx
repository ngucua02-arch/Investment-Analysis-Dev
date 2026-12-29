import { useCallback, useEffect, useState } from 'react'
import { Newspaper, RefreshCw, Sparkles, Filter } from 'lucide-react'
import { api } from '../api'
import type { NewsResponse } from '../types'
import { MarkdownBox } from './MarkdownBox'

export function NewsPage() {
  const [data, setData] = useState<NewsResponse | null>(null)
  const [loading, setLoading] = useState(true)
  const [sentiment, setSentiment] = useState<'all' | 'bullish' | 'bearish'>('all')
  const [onlyPortfolio, setOnlyPortfolio] = useState(false)
  const [aiNotes, setAiNotes] = useState<Record<string, string>>({})
  const [interpretingId, setInterpretingId] = useState<string | null>(null)

  const loadNews = useCallback(
    async (refresh = false) => {
      setLoading(true)
      try {
        const res = await api.getNews(sentiment, onlyPortfolio, refresh)
        setData(res)
      } finally {
        setLoading(false)
      }
    },
    [sentiment, onlyPortfolio],
  )

  useEffect(() => {
    loadNews(false)
  }, [loadNews])

  const handleInterpret = async (id: string, title: string, content: string) => {
    setInterpretingId(id)
    try {
      const res = await api.interpretNews({ title, content })
      setAiNotes((prev) => ({ ...prev, [id]: res.content }))
    } catch (err) {
      setAiNotes((prev) => ({ ...prev, [id]: `解读失败：${String(err)}` }))
    } finally {
      setInterpretingId(null)
    }
  }

  return (
    <div className="space-y-5">
      {/* Filter & Sentiment Header */}
      <section className="surface-panel p-5 flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-base font-semibold m-0 flex items-center gap-2">
            <Newspaper size={17} style={{ color: 'var(--accent)' }} />
            实时利好 / 利空财经资讯流（防噪音降噪版）
          </h2>
          <p className="text-xs mt-1 mb-0" style={{ color: 'var(--text-secondary)' }}>
            自动识别利好/利空关键词并匹配你的持仓板块；切记支付宝场外基金持有 &lt;7 天赎回收 1.5% 费率，勿被单条快讯情绪带偏。
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          {/* Segmented control for sentiment filter */}
          <div className="inline-flex rounded-lg p-0.5" style={{ backgroundColor: 'var(--bg-subtle)' }}>
            {(
              [
                ['all', `全部 (${data?.counts.total ?? 0})`],
                ['bullish', `利好 (${data?.counts.bullish ?? 0})`],
                ['bearish', `利空 (${data?.counts.bearish ?? 0})`],
              ] as const
            ).map(([val, label]) => (
              <button
                key={val}
                type="button"
                onClick={() => setSentiment(val)}
                className="px-3 py-1.5 text-xs font-medium rounded-md border-0 cursor-pointer"
                style={{
                  backgroundColor: sentiment === val ? 'var(--bg-surface)' : 'transparent',
                  color:
                    sentiment === val
                      ? val === 'bullish'
                        ? 'var(--up)'
                        : val === 'bearish'
                          ? 'var(--down)'
                          : 'var(--text-primary)'
                      : 'var(--text-secondary)',
                  boxShadow: sentiment === val ? 'var(--shadow-subtle)' : 'none',
                }}
              >
                {label}
              </button>
            ))}
          </div>

          <label
            className="inline-flex items-center gap-1.5 text-sm cursor-pointer select-none"
            style={{ color: 'var(--text-secondary)' }}
          >
            <input
              type="checkbox"
              checked={onlyPortfolio}
              onChange={(e) => setOnlyPortfolio(e.target.checked)}
            />
            <Filter size={13} />
            仅看与我持仓相关
          </label>

          <button
            type="button"
            onClick={() => loadNews(true)}
            disabled={loading}
            className="btn-secondary px-3 py-1.5 text-sm inline-flex items-center gap-1.5"
          >
            <RefreshCw size={14} />
            刷新快讯
          </button>
        </div>
      </section>

      {/* News List */}
      <section className="surface-panel divide-y" style={{ borderColor: 'var(--border-hairline)' }}>
        {loading && !data ? (
          <div className="p-8 text-center text-sm" style={{ color: 'var(--text-muted)' }}>
            正在拉取财联社 / 东方财富实时财经快讯...
          </div>
        ) : data && data.items.length === 0 ? (
          <div className="p-8 text-center text-sm" style={{ color: 'var(--text-muted)' }}>
            当前筛选条件下暂无快讯，可关闭「仅看与我持仓相关」或切回「全部」查看。
          </div>
        ) : (
          data?.items.map((item) => {
            const sentColor =
              item.sentiment === 'bullish'
                ? 'var(--up)'
                : item.sentiment === 'bearish'
                  ? 'var(--down)'
                  : 'var(--text-muted)'
            const sentBg =
              item.sentiment === 'bullish'
                ? 'var(--up-soft)'
                : item.sentiment === 'bearish'
                  ? 'var(--down-soft)'
                  : 'var(--bg-subtle)'

            return (
              <article
                key={item.id}
                className="p-5"
                style={{ borderBottom: '1px solid var(--border-hairline)' }}
              >
                <div className="flex flex-wrap items-center justify-between gap-2 mb-2">
                  <div className="flex flex-wrap items-center gap-2 text-xs">
                    <span
                      className="px-2 py-0.5 rounded font-semibold"
                      style={{ color: sentColor, backgroundColor: sentBg }}
                    >
                      {item.sentiment_label}
                    </span>
                    <span className="num" style={{ color: 'var(--text-muted)' }}>
                      {item.published_at}
                    </span>
                    <span style={{ color: 'var(--text-muted)' }}>· {item.source}</span>
                    {item.relates_to_portfolio && (
                      <span
                        className="px-2 py-0.5 rounded font-medium"
                        style={{ color: 'var(--accent)', backgroundColor: 'var(--accent-soft)' }}
                      >
                        关联持仓：{item.categories.join(' / ')}
                      </span>
                    )}
                    {!item.relates_to_portfolio && (
                      <span style={{ color: 'var(--text-muted)' }}>· {item.categories.join(' / ')}</span>
                    )}
                  </div>

                  <button
                    type="button"
                    onClick={() => handleInterpret(item.id, item.title, item.content)}
                    disabled={interpretingId === item.id}
                    className="btn-secondary px-2.5 py-1 text-xs inline-flex items-center gap-1"
                  >
                    <Sparkles size={12} style={{ color: 'var(--accent)' }} />
                    {interpretingId === item.id ? 'AI 解读中...' : 'AI 白话解读'}
                  </button>
                </div>

                <h3 className="text-sm font-semibold m-0 mb-1.5 leading-snug">{item.title}</h3>
                <p
                  className="text-sm m-0 leading-relaxed"
                  style={{ color: 'var(--text-secondary)', maxWidth: '78ch' }}
                >
                  {item.content}
                </p>

                {item.hit_keywords.length > 0 && (
                  <div className="text-xs mt-2" style={{ color: 'var(--text-muted)' }}>
                    信号触发词：{item.hit_keywords.join('、')}
                  </div>
                )}

                {aiNotes[item.id] && (
                  <div
                    className="mt-3 p-3.5 rounded-lg"
                    style={{
                      backgroundColor: 'var(--accent-soft)',
                      borderLeft: '3px solid var(--accent)',
                      color: 'var(--text-primary)',
                    }}
                  >
                    <MarkdownBox content={aiNotes[item.id]} />
                  </div>
                )}
              </article>
            )
          })
        )}
      </section>
    </div>
  )
}
