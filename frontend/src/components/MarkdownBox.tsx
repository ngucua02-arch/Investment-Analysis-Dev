import React from 'react'

interface Props {
  content: string
  className?: string
}

function renderInline(text: string): React.ReactNode[] {
  // Parse **bold** and `code` inline safely without dangerouslySetInnerHTML
  const tokens = text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g)
  return tokens.map((tok, i) => {
    if (tok.startsWith('**') && tok.endsWith('**') && tok.length > 4) {
      return (
        <strong key={i} className="font-semibold" style={{ color: 'var(--text-primary)' }}>
          {renderInline(tok.slice(2, -2))}
        </strong>
      )
    }
    if (tok.startsWith('`') && tok.endsWith('`') && tok.length > 2) {
      return (
        <code
          key={i}
          className="px-1.5 py-0.5 rounded text-xs num"
          style={{ backgroundColor: 'var(--bg-muted)', color: 'var(--text-primary)' }}
        >
          {tok.slice(1, -1)}
        </code>
      )
    }
    return <React.Fragment key={i}>{tok}</React.Fragment>
  })
}

export function MarkdownBox({ content, className = '' }: Props) {
  const lines = (content || '').replace(/\r\n/g, '\n').split('\n')
  const blocks: React.ReactNode[] = []
  let listItems: string[] = []
  let listOrdered = false

  const flushList = (keySeed: number) => {
    if (listItems.length === 0) return
    const items = [...listItems]
    listItems = []
    if (listOrdered) {
      blocks.push(
        <ol key={`ol-${keySeed}`} className="list-decimal pl-5 my-1.5 space-y-1 text-sm leading-relaxed">
          {items.map((it, idx) => (
            <li key={idx}>{renderInline(it)}</li>
          ))}
        </ol>,
      )
    } else {
      blocks.push(
        <ul key={`ul-${keySeed}`} className="list-disc pl-5 my-1.5 space-y-1 text-sm leading-relaxed">
          {items.map((it, idx) => (
            <li key={idx}>{renderInline(it)}</li>
          ))}
        </ul>,
      )
    }
  }

  lines.forEach((raw, idx) => {
    const line = raw.trim()
    if (!line) {
      flushList(idx)
      return
    }
    if (line.startsWith('### ') || line.startsWith('## ')) {
      flushList(idx)
      const heading = line.replace(/^#{2,3}\s+/, '')
      blocks.push(
        <div
          key={`h-${idx}`}
          className="text-sm font-semibold mt-2 first:mt-0 mb-1"
          style={{ color: 'var(--text-primary)' }}
        >
          {renderInline(heading)}
        </div>,
      )
      return
    }
    if (line.startsWith('> ')) {
      flushList(idx)
      blocks.push(
        <div
          key={`q-${idx}`}
          className="mt-2 px-3 py-2 rounded-lg text-xs leading-relaxed"
          style={{
            backgroundColor: 'var(--bg-subtle)',
            borderLeft: '3px solid var(--accent)',
            color: 'var(--text-secondary)',
          }}
        >
          {renderInline(line.slice(2))}
        </div>,
      )
      return
    }
    const ulMatch = line.match(/^[-*•]\s+(.*)$/)
    if (ulMatch) {
      if (listItems.length > 0 && listOrdered) flushList(idx)
      listOrdered = false
      listItems.push(ulMatch[1])
      return
    }
    const olMatch = line.match(/^\d+\.\s+(.*)$/)
    if (olMatch) {
      if (listItems.length > 0 && !listOrdered) flushList(idx)
      listOrdered = true
      listItems.push(olMatch[1])
      return
    }
    flushList(idx)
    blocks.push(
      <p key={`p-${idx}`} className="text-sm my-1 leading-relaxed">
        {renderInline(line)}
      </p>,
    )
  })
  flushList(lines.length)

  return <div className={`space-y-1 ${className}`}>{blocks}</div>
}
