import { AnimatePresence, motion } from 'motion/react'
import { AlertTriangleIcon, CheckIcon, XIcon } from './Icons.jsx'

export default function Toast({ toast, onDismiss }) {
  return (
    <AnimatePresence>
      {toast && (
        <motion.div
          key="toast"
          initial={{ opacity: 0, y: 16, scale: 0.97 }}
          animate={{ opacity: 1, y: 0, scale: 1 }}
          exit={{ opacity: 0, y: 12, scale: 0.97 }}
          transition={{ duration: 0.2, ease: 'easeOut' }}
          className="fixed bottom-5 right-5 z-50 max-w-sm"
        >
          <div
            role="status"
            className={`flex items-start gap-2.5 rounded-lg border px-4 py-3 text-xs font-medium shadow-lg ${
              toast.type === 'error'
                ? 'border-danger/25 bg-danger-soft text-danger'
                : 'border-forest/25 bg-sheet text-ink'
            }`}
          >
            {toast.type === 'error' ? (
              <AlertTriangleIcon className="mt-0.5 h-4 w-4 shrink-0 text-danger" />
            ) : (
              <CheckIcon className="mt-0.5 h-4 w-4 shrink-0 text-forest" />
            )}
            <span className="flex-1 leading-relaxed">{toast.message}</span>
            <button
              type="button"
              onClick={onDismiss}
              className="rounded p-0.5 text-ink-muted hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
              aria-label="Dismiss notification"
            >
              <XIcon className="h-3.5 w-3.5" />
            </button>
          </div>
        </motion.div>
      )}
    </AnimatePresence>
  )
}
