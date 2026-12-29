import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useState } from 'react'
import { CheckIcon, CopyIcon, XIcon } from './Icons.jsx'

export default function SlideDrawer({ drawer, onClose }) {
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    if (!drawer) return
    const onKey = (e) => {
      if (e.key === 'Escape') onClose()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [drawer, onClose])

  const copyContent = async () => {
    if (!drawer) return
    try {
      await navigator.clipboard.writeText(drawer.content || '')
      setCopied(true)
      setTimeout(() => setCopied(false), 1600)
    } catch {
      // clipboard unavailable
    }
  }

  return (
    <AnimatePresence>
      {drawer && (
        <div className="fixed inset-0 z-50 flex justify-end">
          <motion.button
            type="button"
            aria-label="Close detail drawer"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            transition={{ duration: 0.2 }}
            onClick={onClose}
            className="absolute inset-0 bg-ink/35 backdrop-blur-[2px] border-0 p-0 focus-visible:outline-none"
          />
          <motion.aside
            role="dialog"
            aria-modal="true"
            aria-label={drawer.title}
            initial={{ x: '100%' }}
            animate={{ x: 0 }}
            exit={{ x: '100%' }}
            transition={{ type: 'spring', damping: 32, stiffness: 320 }}
            className="relative z-10 flex h-full w-full max-w-xl flex-col border-l border-rule bg-paper shadow-2xl"
          >
            <div className="flex items-start justify-between gap-4 border-b border-rule bg-sheet px-6 py-5">
              <div className="min-w-0">
                {drawer.eyebrow && (
                  <p className="font-mono text-xs text-terracotta mb-1">{drawer.eyebrow}</p>
                )}
                <h3 className="font-serif text-xl font-medium text-ink leading-snug truncate">
                  {drawer.title}
                </h3>
                <p className="mt-1 text-xs text-ink-muted">{drawer.meta}</p>
              </div>
              <div className="flex items-center gap-1.5 shrink-0">
                <button
                  type="button"
                  onClick={copyContent}
                  className="inline-flex items-center gap-1.5 rounded-md border border-rule bg-paper px-2.5 py-1.5 text-xs font-medium text-ink-secondary hover:border-rule-strong hover:text-ink transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
                >
                  {copied ? (
                    <CheckIcon className="h-3.5 w-3.5 text-forest" />
                  ) : (
                    <CopyIcon className="h-3.5 w-3.5" />
                  )}
                  {copied ? 'Copied' : 'Copy'}
                </button>
                <button
                  type="button"
                  onClick={onClose}
                  className="rounded-md p-1.5 text-ink-muted hover:bg-stone hover:text-ink transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
                  aria-label="Close panel"
                >
                  <XIcon className="h-4 w-4" />
                </button>
              </div>
            </div>

            <div className="flex-1 overflow-y-auto px-6 py-5 space-y-5">
              {drawer.badges?.length > 0 && (
                <div className="flex flex-wrap gap-2">
                  {drawer.badges.map((b, idx) => (
                    <span
                      key={idx}
                      className={`rounded-md border px-2.5 py-1 font-mono text-xs font-medium ${
                        b.tone === 'ok'
                          ? 'border-forest/25 bg-forest-soft text-forest'
                          : b.tone === 'warn'
                          ? 'border-terracotta/30 bg-terracotta-soft text-terracotta'
                          : b.tone === 'cobalt'
                          ? 'border-cobalt/25 bg-cobalt-soft text-cobalt'
                          : 'border-rule bg-sheet text-ink-secondary'
                      }`}
                    >
                      {b.label}
                    </span>
                  ))}
                </div>
              )}

              {drawer.scores?.length > 0 && (
                <div className="grid grid-cols-2 gap-3 rounded-lg border border-rule bg-sheet p-4 sm:grid-cols-3">
                  {drawer.scores.map((s) => (
                    <div key={s.label}>
                      <div className="text-xs text-ink-muted">{s.label}</div>
                      <div className="mt-0.5 font-mono text-sm font-semibold tabular-nums text-ink">
                        {s.value}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              <div className="rounded-lg border border-rule bg-sheet p-5">
                <pre className="whitespace-pre-wrap break-words font-mono text-xs leading-relaxed text-ink">
                  {drawer.content}
                </pre>
              </div>

              {drawer.footer && (
                <p className="border-t border-rule pt-3 font-mono text-xs text-ink-muted">
                  {drawer.footer}
                </p>
              )}
            </div>
          </motion.aside>
        </div>
      )}
    </AnimatePresence>
  )
}
