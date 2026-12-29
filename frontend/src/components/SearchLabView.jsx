import { motion } from 'motion/react'
import { useState } from 'react'
import * as api from '../api.js'
import deskNotesVideo from '../assets/media/desk-notes.mp4'
import stepNotesImg from '../assets/media/step-notes.jpg'
import AmbientVideoHero from './AmbientVideoHero.jsx'
import { LayersIcon, SearchIcon } from './Icons.jsx'

const MODES = [
  {
    id: 'dense',
    label: 'Dense only',
    desc: 'Semantic meaning match via vector cosine similarity',
    plain: 'Finds paragraphs that mean something similar even if exact wording differs.',
  },
  {
    id: 'hybrid',
    label: 'Hybrid (RRF)',
    desc: 'Combines exact keyword search (BM25) + meaning search',
    plain: 'Catches exact numbers, policy codes, and acronyms alongside concepts.',
  },
  {
    id: 'hybrid_rerank',
    label: 'Hybrid + rerank',
    desc: 'Fused results re-scored with a calibrated relevance pass',
    plain: 'Promotes the best evidence to #1 and gates out weak matches before answering.',
  },
]

export default function SearchLabView({ collections, onOpenChunk, showToast }) {
  const [query, setQuery] = useState('')
  const [collection, setCollection] = useState('all')
  const [topK, setTopK] = useState(5)
  const [sourceFilter, setSourceFilter] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [compareAll, setCompareAll] = useState(true)
  const [activeMode, setActiveMode] = useState('hybrid_rerank')
  const [loading, setLoading] = useState(false)
  const [resultsByMode, setResultsByMode] = useState(null)
  const [ranQuery, setRanQuery] = useState('')

  const runSearch = async (rawQuery) => {
    const q = (rawQuery ?? query).trim()
    if (!q) return
    setLoading(true)
    setRanQuery(q)

    const filters =
      sourceFilter.trim() || dateFrom
        ? {
            source: sourceFilter.trim() || null,
            date_from: dateFrom || null,
          }
        : null

    try {
      const targetModes = compareAll ? MODES.map((m) => m.id) : [activeMode]
      const responses = await Promise.all(
        targetModes.map((m) =>
          api.searchDocuments({
            query: q,
            collection,
            top_k: Number(topK),
            mode: m,
            filters,
          }),
        ),
      )
      const map = {}
      responses.forEach((res) => {
        map[res.mode] = res.results || []
      })
      setResultsByMode(map)
    } catch (err) {
      showToast?.(err.message, 'error')
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-6xl px-4 sm:px-8 py-6 sm:py-8 space-y-8">
        {/* Ambient Video Header */}
        <AmbientVideoHero
          videoSrc={deskNotesVideo}
          posterSrc={stepNotesImg}
          alt="Overhead study desk with open books, ruler, and handwritten indexing notes"
          label="Research desk · 720p"
          scrim="forest"
          contentClassName="px-6 py-8 sm:px-10 sm:py-10"
        >
          <div className="max-w-2xl space-y-3">
            <p className="font-mono text-xs text-paper/80">Retrieval lab · POST /api/search</p>
            <h1 className="font-serif text-3xl sm:text-4xl font-medium text-paper leading-tight">
              Inspect <em className="italic font-normal text-paper/90">ranking scores</em> before the
              model writes a word.
            </h1>
            <p className="text-sm text-paper/85 leading-relaxed">
              Test how each search strategy finds passages across your documents—zero LLM tokens
              spent. Click any sample probe below to compare all three engines side by side.
            </p>
            <div className="flex flex-wrap gap-2 pt-2 text-xs">
              {['Earned Leave carry forward', 'P1 acknowledgement SLA', 'rrf_k default value'].map(
                (sample) => (
                  <button
                    key={sample}
                    type="button"
                    onClick={() => {
                      setQuery(sample)
                      runSearch(sample)
                    }}
                    className="rounded-md border border-paper/35 bg-ink/50 px-3 py-1.5 font-medium text-paper backdrop-blur-sm hover:bg-paper hover:text-ink transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-paper"
                  >
                    {sample}
                  </button>
                ),
              )}
            </div>
          </div>
        </AmbientVideoHero>

        {/* Plain-English 3-Mode Legend */}
        <section className="grid grid-cols-1 gap-4 md:grid-cols-3">
          {MODES.map((m, idx) => (
            <div
              key={m.id}
              className="rounded-lg border border-rule bg-sheet p-4 space-y-1.5"
            >
              <div className="flex items-center gap-2">
                <span className="font-mono text-xs text-terracotta">0{idx + 1}</span>
                <h2 className="font-serif text-lg font-medium text-ink">{m.label}</h2>
              </div>
              <p className="text-xs leading-relaxed text-ink-secondary">{m.plain}</p>
            </div>
          ))}
        </section>

        {/* Search Form */}
        <form
          onSubmit={(e) => {
            e.preventDefault()
            runSearch()
          }}
          className="rounded-xl border border-rule-strong bg-sheet p-4 sm:p-5 space-y-4 shadow-xs"
        >
          <div className="flex flex-col sm:flex-row gap-2.5">
            <div className="relative flex-1">
              <SearchIcon className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-ink-muted" />
              <label htmlFor="retrieval-lab-query" className="sr-only">
                Retrieval search query
              </label>
              <input
                id="retrieval-lab-query"
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Type a question or keyword to inspect chunk ranks and scores…"
                className="w-full rounded-md border border-rule bg-paper py-2.5 pl-9 pr-3 text-sm text-ink placeholder:text-ink-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
              />
            </div>
            <button
              type="submit"
              disabled={loading || !query.trim()}
              className="rounded-md bg-forest px-5 py-2.5 text-sm font-semibold text-sheet hover:bg-forest-hover disabled:opacity-45 disabled:cursor-not-allowed transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
            >
              {loading ? 'Searching…' : 'Run search'}
            </button>
          </div>

          <div className="grid grid-cols-1 gap-3 border-t border-rule pt-4 sm:grid-cols-2 lg:grid-cols-5 items-end">
            <label className="space-y-1 text-xs">
              <span className="text-ink-muted">Collection</span>
              <select
                value={collection}
                onChange={(e) => setCollection(e.target.value)}
                className="w-full rounded-md border border-rule bg-paper px-2.5 py-1.5 text-xs text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
              >
                <option value="all">All collections</option>
                {collections.map((c) => (
                  <option key={c.name} value={c.name}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1 text-xs">
              <span className="text-ink-muted">Filename contains</span>
              <input
                type="text"
                value={sourceFilter}
                onChange={(e) => setSourceFilter(e.target.value)}
                placeholder="e.g. policy"
                className="w-full rounded-md border border-rule bg-paper px-2.5 py-1.5 text-xs text-ink placeholder:text-ink-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
              />
            </label>

            <label className="space-y-1 text-xs">
              <span className="text-ink-muted">Ingested from</span>
              <input
                type="date"
                value={dateFrom}
                onChange={(e) => setDateFrom(e.target.value)}
                className="w-full rounded-md border border-rule bg-paper px-2.5 py-1.5 text-xs text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
              />
            </label>

            <label className="space-y-1 text-xs">
              <div className="flex justify-between">
                <span className="text-ink-muted">Top-K results</span>
                <span className="font-mono font-semibold text-ink">{topK}</span>
              </div>
              <input
                type="range"
                min="1"
                max="10"
                value={topK}
                onChange={(e) => setTopK(Number(e.target.value))}
                className="w-full accent-forest focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest rounded"
              />
            </label>

            <label className="inline-flex items-center gap-2 rounded-md border border-rule bg-paper px-3 py-1.5 text-xs font-medium text-ink">
              <input
                type="checkbox"
                checked={compareAll}
                onChange={(e) => setCompareAll(e.target.checked)}
                className="accent-forest rounded focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
              />
              Compare all 3 modes
            </label>
          </div>

          {!compareAll && (
            <div className="flex flex-wrap gap-2">
              {MODES.map((m) => (
                <button
                  key={m.id}
                  type="button"
                  onClick={() => setActiveMode(m.id)}
                  className={`rounded-md border px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest ${
                    activeMode === m.id
                      ? 'border-forest bg-forest text-sheet'
                      : 'border-rule bg-paper text-ink-secondary hover:text-ink'
                  }`}
                >
                  {m.label}
                </button>
              ))}
            </div>
          )}
        </form>

        {/* Results Grid */}
        {!resultsByMode ? (
          <div className="rounded-xl border border-dashed border-rule-strong bg-sheet/70 px-6 py-14 text-center space-y-2.5">
            <div className="mx-auto grid h-11 w-11 place-items-center rounded-full border border-rule bg-paper text-forest">
              <LayersIcon className="h-5 w-5" />
            </div>
            <h2 className="font-serif text-xl font-medium text-ink">Ready to compare search ranks</h2>
            <p className="text-xs text-ink-muted max-w-md mx-auto leading-relaxed">
              Enter a query above or tap one of the quick probes in the banner to inspect exact dense
              cosine, BM25 lexical, RRF fusion, and rerank scores side by side.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-muted">
              <span>
                Results for <strong className="text-ink">&ldquo;{ranQuery}&rdquo;</strong>
              </span>
              <span className="font-mono">Click any passage to read full text</span>
            </div>

            <div className={`grid grid-cols-1 gap-5 ${compareAll ? 'lg:grid-cols-3' : 'max-w-3xl'}`}>
              {MODES.filter((m) => resultsByMode[m.id] !== undefined).map((m) => {
                const rows = resultsByMode[m.id] || []
                return (
                  <motion.section
                    key={m.id}
                    initial={{ opacity: 0, y: 12 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ duration: 0.28 }}
                    className="flex flex-col rounded-xl border border-rule bg-sheet overflow-hidden shadow-xs"
                  >
                    <div className="border-b border-rule bg-stone/65 px-4 py-3.5">
                      <div className="flex items-center justify-between gap-2">
                        <h3 className="font-serif text-base font-medium text-ink">{m.label}</h3>
                        <span className="font-mono text-xs text-ink-muted">{rows.length} hits</span>
                      </div>
                      <p className="text-xs text-ink-muted mt-0.5">{m.desc}</p>
                    </div>

                    <div className="divide-y divide-rule flex-1">
                      {rows.length === 0 ? (
                        <p className="p-5 text-xs text-ink-muted">
                          No passages matched the active filters.
                        </p>
                      ) : (
                        rows.map((ch, idx) => {
                          const barPct =
                            m.id === 'hybrid'
                              ? Math.min(100, (ch.final_score / 0.017) * 100)
                              : Math.min(100, Math.max(4, ch.final_score * 100))
                          return (
                            <button
                              key={ch.chunk_id}
                              type="button"
                              onClick={() => onOpenChunk(ch)}
                              className="w-full p-4 text-left hover:bg-paper transition-colors space-y-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-forest"
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className="font-mono text-xs font-medium text-terracotta truncate">
                                  #{idx + 1} {ch.citation}
                                </span>
                                <span className="font-mono text-xs font-semibold tabular-nums text-ink shrink-0">
                                  {m.id === 'hybrid'
                                    ? ch.final_score.toFixed(5)
                                    : ch.final_score.toFixed(3)}
                                </span>
                              </div>
                              <div className="h-1.5 w-full overflow-hidden rounded-full bg-stone">
                                <div
                                  className="h-full rounded-full bg-forest transition-[width] duration-300"
                                  style={{ width: `${barPct}%` }}
                                />
                              </div>
                              <div className="text-xs font-medium text-ink-secondary truncate">
                                {ch.section_heading}
                              </div>
                              <p className="text-xs leading-relaxed text-ink-muted line-clamp-3">
                                {ch.content}
                              </p>
                              <div className="flex flex-wrap gap-x-3 gap-y-1 font-mono text-xs text-ink-muted tabular-nums">
                                <span>d={ch.dense_score.toFixed(2)}</span>
                                <span>bm25={ch.bm25_score.toFixed(2)}</span>
                                {ch.rrf_score > 0 && <span>rrf={ch.rrf_score.toFixed(4)}</span>}
                                {ch.rerank_score > 0 && (
                                  <span className="text-forest">re={ch.rerank_score.toFixed(3)}</span>
                                )}
                              </div>
                            </button>
                          )
                        })
                      )}
                    </div>
                  </motion.section>
                )
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  )
}
