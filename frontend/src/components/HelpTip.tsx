import { useState } from 'react'
import { HelpCircle } from 'lucide-react'

interface Props {
  text: string
  label?: string
}

export function HelpTip({ text, label }: Props) {
  const [open, setOpen] = useState(false)

  return (
    <span
      className="relative inline-flex items-center align-middle ml-1"
      onMouseEnter={() => setOpen(true)}
      onMouseLeave={() => setOpen(false)}
    >
      <button
        type="button"
        onClick={(e) => {
          e.stopPropagation()
          setOpen((v) => !v)
        }}
        aria-label={label || '名词解释'}
        className="inline-flex items-center justify-center p-0 border-0 bg-transparent cursor-pointer"
        style={{ color: 'var(--text-muted)' }}
      >
        <HelpCircle size={13} className="pointer-events-none" />
      </button>
      {open && (
        <span
          role="tooltip"
          className="absolute z-40 left-1/2 -translate-x-1/2 bottom-full mb-2 w-60 p-2.5 rounded-lg text-xs font-normal leading-relaxed whitespace-normal text-left"
          style={{
            backgroundColor: 'var(--bg-surface)',
            color: 'var(--text-primary)',
            border: '1px solid var(--border-strong)',
            boxShadow: 'var(--shadow-popover)',
          }}
        >
          {text}
        </span>
      )}
    </span>
  )
}
