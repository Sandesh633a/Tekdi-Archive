import { useState } from 'react'
import searchMagnifierImg from '../assets/media/search-magnifier.jpg'
import { DownloadIcon, RefreshIcon, ThumbsDownIcon, ThumbsUpIcon } from './Icons.jsx'

export default function ObservabilityView({ traces, feedback, onInspectTrace, onRefresh }) {
  const [traceFilter, setTraceFilter] = useState('all')
  const [fbFilter, setFbFilter] = useState('all')

  const filteredTraces = traces.filter((t) => {
    if (traceFilter === 'grounded') return !t.refused
    if (traceFilter === 'refused') return t.refused
    return true
  })

  const fbItems = (feedback.items || []).filter((f) => {
    if (fbFilter === 'all') return true
    return f.rating === fbFilter
  })

  const avgLatency =
    traces.length > 0
      ? (traces.reduce((acc, t) => acc + Number(t.latency_ms || 0), 0) / traces.length).toFixed(1)
      : '0.0'
  const refusedCount = traces.filter((t) => t.refused).length
  const totalCost = traces.reduce((acc, t) => acc + Number(t.estimated_cost_usd || 0), 0)

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-6xl px-4 sm:px-8 py-6 sm:py-8 space-y-8">
        {/* Editorial Photographic Header */}
        <section className="grid grid-cols-1 overflow-hidden rounded-xl border border-rule bg-sheet lg:grid-cols-12 shadow-xs">
          <div className="lg:col-span-7 p-6 sm:p-8 flex flex-col justify-center space-y-4">
            <div className="space-y-1.5">
              <p className="font-mono text-xs text-forest">Observability · traces &amp; feedback</p>
              <h1 className="font-serif text-3xl sm:text-4xl font-medium text-ink leading-tight">
                Query <em className="italic font-normal text-terracotta">ledger</em>
              </h1>
              <p className="text-sm text-ink-secondary max-w-xl leading-relaxed">
                Every question leaves a complete audit trail—which passages were retrieved, how fast
                the first word arrived, how many tokens were spent, and whether the user marked the
                answer helpful.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-2.5 pt-1">
              <a
                href="/api/feedback/export"
                className="inline-flex items-center gap-1.5 rounded-md border border-rule bg-paper px-3.5 py-2 text-xs font-medium text-ink hover:border-rule-strong transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
              >
                <DownloadIcon className="h-3.5 w-3.5" />
                Export feedback JSON
              </a>
              <button
                type="button"
                onClick={onRefresh}
                className="inline-flex items-center gap-1.5 rounded-md bg-forest px-3.5 py-2 text-xs font-semibold text-sheet hover:bg-forest-hover transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
              >
                <RefreshIcon className="h-3.5 w-3.5" />
                Refresh ledger
              </button>
            </div>
          </div>
          <div className="lg:col-span-5 min-h-[190px] bg-stone overflow-hidden">
            <img
              src={searchMagnifierImg}
              alt="Brass magnifying glass and eyeglasses resting over printed charts and audit sheets"
              loading="lazy"
              className="h-full w-full object-cover object-center"
            />
          </div>
        </section>

        {/* Single Hairline-Divided Editorial Metrics Ribbon */}
        <section className="grid grid-cols-2 divide-y sm:divide-y-0 sm:divide-x divide-rule rounded-xl border border-rule bg-sheet lg:grid-cols-4 shadow-xs">
          <div className="p-5 sm:p-6">
            <div className="text-xs text-ink-muted">Recorded traces</div>
            <div className="mt-1 font-serif text-4xl font-medium tabular-nums text-ink">
              {traces.length}
            </div>
            <div className="mt-1 font-mono text-xs text-ink-muted">
              {refusedCount} safely refused
            </div>
          </div>
          <div className="p-5 sm:p-6">
            <div className="text-xs text-ink-muted">Average response time</div>
            <div className="mt-1 font-serif text-4xl font-medium tabular-nums text-forest">
              {avgLatency}
              <span className="ml-1 font-mono text-sm text-ink-muted">ms</span>
            </div>
            <div className="mt-1 font-mono text-xs text-ink-muted">Goal: p95 under 8,000 ms</div>
          </div>
          <div className="p-5 sm:p-6">
            <div className="text-xs text-ink-muted">Estimated cost</div>
            <div className="mt-1 font-serif text-3xl sm:text-4xl font-medium tabular-nums text-ink">
              ${totalCost.toFixed(5)}
            </div>
            <div className="mt-1 font-mono text-xs text-ink-muted">Across recent queries</div>
          </div>
          <div className="p-5 sm:p-6">
            <div className="text-xs text-ink-muted">Reader feedback</div>
            <div className="mt-1 flex items-baseline gap-3 font-serif text-4xl font-medium tabular-nums">
              <span className="text-forest">{feedback.summary?.thumbs_up || 0}</span>
              <span className="text-rule-strong text-2xl">/</span>
              <span className="text-terracotta">{feedback.summary?.thumbs_down || 0}</span>
            </div>
            <div className="mt-1 font-mono text-xs text-ink-muted">
              Helpful / flagged ({feedback.summary?.total || 0} total)
            </div>
          </div>
        </section>

        {/* Plain-English Glossary Line */}
        <div className="flex flex-wrap gap-x-6 gap-y-2 rounded-lg border border-rule bg-stone/50 px-4 py-2.5 text-xs text-ink-secondary">
          <span>
            <strong className="text-ink">Grounded:</strong> Answer backed by retrieved document chunks.
          </span>
          <span>
            <strong className="text-ink">Refused:</strong> Declined because evidence fell below threshold.
          </span>
          <span>
            <strong className="text-ink">TTFT:</strong> Time to first streamed word (inside trace drawer).
          </span>
        </div>

        {/* Traces Ledger */}
        <section className="rounded-xl border border-rule bg-sheet overflow-hidden shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-rule px-5 py-4">
            <div>
              <h2 className="font-serif text-xl font-medium text-ink">Recent query traces</h2>
              <p className="text-xs text-ink-muted">
                Click any row to open the full chunk scores and prompt autopsy
              </p>
            </div>
            <div className="flex gap-1 rounded-md border border-rule bg-paper p-0.5 text-xs">
              {['all', 'grounded', 'refused'].map((f) => (
                <button
                  key={f}
                  type="button"
                  onClick={() => setTraceFilter(f)}
                  className={`rounded px-2.5 py-1 font-medium capitalize transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest ${
                    traceFilter === f
                      ? 'bg-sheet text-ink shadow-xs'
                      : 'text-ink-muted hover:text-ink'
                  }`}
                >
                  {f}
                </button>
              ))}
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-rule bg-stone/50 text-ink-secondary">
                  <th className="px-5 py-3 font-semibold">Question</th>
                  <th className="px-3 py-3 font-semibold">Skill</th>
                  <th className="px-3 py-3 font-semibold">Mode</th>
                  <th className="px-3 py-3 font-semibold">Status</th>
                  <th className="px-3 py-3 font-semibold text-right">Latency</th>
                  <th className="px-3 py-3 font-semibold text-right">Tokens (in/out)</th>
                  <th className="px-5 py-3 font-semibold text-right">Cost ($)</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-rule">
                {filteredTraces.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-5 py-10 text-center text-ink-muted">
                      No traces found for this filter.
                    </td>
                  </tr>
                ) : (
                  filteredTraces.map((t) => (
                    <tr
                      key={t.trace_id}
                      onClick={() => onInspectTrace(t.trace_id)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault()
                          onInspectTrace(t.trace_id)
                        }
                      }}
                      tabIndex={0}
                      className="cursor-pointer hover:bg-paper transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-forest"
                    >
                      <td className="px-5 py-3 max-w-xs truncate font-medium text-ink">
                        {t.question}
                      </td>
                      <td className="px-3 py-3 font-mono text-cobalt">{t.skill_used}</td>
                      <td className="px-3 py-3 font-mono text-ink-secondary">{t.mode}</td>
                      <td className="px-3 py-3">
                        <span
                          className={`rounded border px-2 py-0.5 text-xs font-medium ${
                            t.refused
                              ? 'border-terracotta/30 bg-terracotta-soft text-terracotta'
                              : 'border-forest/25 bg-forest-soft text-forest'
                          }`}
                        >
                          {t.refused ? 'Refused' : 'Grounded'}
                        </span>
                      </td>
                      <td className="px-3 py-3 text-right font-mono tabular-nums">
                        {t.latency_ms} ms
                      </td>
                      <td className="px-3 py-3 text-right font-mono tabular-nums text-ink-muted">
                        {t.input_tokens} / {t.output_tokens}
                      </td>
                      <td className="px-5 py-3 text-right font-mono tabular-nums text-ink-muted">
                        ${Number(t.estimated_cost_usd).toFixed(6)}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>

        {/* Feedback Review Queue */}
        <section className="rounded-xl border border-rule bg-sheet overflow-hidden shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-rule px-5 py-4">
            <h2 className="font-serif text-xl font-medium text-ink">Feedback review queue</h2>
            <div className="flex gap-1 rounded-md border border-rule bg-paper p-0.5 text-xs">
              {['all', 'up', 'down'].map((f) => (
                <button
                  key={f}
                  type="button"
                  onClick={() => setFbFilter(f)}
                  className={`rounded px-2.5 py-1 font-medium capitalize transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest ${
                    fbFilter === f
                      ? 'bg-sheet text-ink shadow-xs'
                      : 'text-ink-muted hover:text-ink'
                  }`}
                >
                  {f}
                </button>
              ))}
            </div>
          </div>

          <div className="divide-y divide-rule">
            {fbItems.length === 0 ? (
              <p className="px-5 py-8 text-center text-xs text-ink-muted">
                No feedback saved yet. Rate any Reading Desk answer with thumbs up or down.
              </p>
            ) : (
              fbItems.map((f) => (
                <div
                  key={f.feedback_id}
                  className="flex flex-wrap items-start justify-between gap-3 px-5 py-4"
                >
                  <div className="flex items-start gap-3 min-w-0">
                    <span
                      className={`mt-0.5 grid h-7 w-7 shrink-0 place-items-center rounded-md border ${
                        f.rating === 'up'
                          ? 'border-forest/25 bg-forest-soft text-forest'
                          : 'border-terracotta/30 bg-terracotta-soft text-terracotta'
                      }`}
                    >
                      {f.rating === 'up' ? (
                        <ThumbsUpIcon className="h-3.5 w-3.5" />
                      ) : (
                        <ThumbsDownIcon className="h-3.5 w-3.5" />
                      )}
                    </span>
                    <div className="min-w-0">
                      <div className="text-sm font-medium text-ink">
                        {f.question || f.trace_id}
                      </div>
                      <div className="mt-0.5 font-mono text-xs text-ink-muted">
                        {f.skill_used || 'default'} · {f.collection || 'all'}
                      </div>
                      {f.comment && (
                        <p className="mt-2 rounded border border-rule bg-paper px-3 py-1.5 text-xs text-ink-secondary">
                          {f.comment}
                        </p>
                      )}
                    </div>
                  </div>
                  <span className="font-mono text-xs text-ink-muted tabular-nums">
                    {String(f.created_at || '').slice(0, 19).replace('T', ' ')}
                  </span>
                </div>
              ))
            )}
          </div>
        </section>
      </div>
    </div>
  )
}
