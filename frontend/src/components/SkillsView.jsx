import { AnimatePresence, motion } from 'motion/react'
import { useState } from 'react'
import skillsMonographImg from '../assets/media/skills-monograph.jpg'
import skillsShelfVideo from '../assets/media/skills-shelf.mp4'
import skillsShelfPoster from '../assets/media/skills-shelf-poster.jpg'
import AmbientVideoHero from './AmbientVideoHero.jsx'
import { BookmarkIcon, RefreshIcon } from './Icons.jsx'

export default function SkillsView({ skills, onReload, reloading }) {
  const [selectedName, setSelectedName] = useState(null)
  const active = skills.find((s) => s.name === selectedName) || skills[0] || null

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-6xl px-4 sm:px-8 py-6 sm:py-8 space-y-8">
        {/* Ambient Library Shelf Video Hero */}
        <AmbientVideoHero
          videoSrc={skillsShelfVideo}
          posterSrc={skillsShelfPoster}
          alt="Warm wooden library bookshelves lined with hardcover monographs"
          label="Reference shelves · 720p"
          scrim="archive"
          contentClassName="px-6 py-8 sm:px-10 sm:py-12"
        >
          <div className="max-w-2xl space-y-3.5 text-paper">
            <p className="font-mono text-xs text-paper/80">
              Hot-reloaded behavior · skills/&lt;name&gt;/SKILL.md
            </p>
            <h1 className="font-serif text-3xl sm:text-5xl font-medium leading-tight">
              Skills <em className="italic font-normal text-paper/90">monograph</em>
            </h1>
            <p className="text-sm text-paper/85 leading-relaxed">
              A Skill is a plain Markdown folder that customizes how the assistant answers—its tone,
              how many passages it reads, which collection it prefers, and how the final answer is
              formatted. Save an edit on disk and hit reload—no server restart required.
            </p>
            <div className="pt-1">
              <button
                type="button"
                onClick={onReload}
                disabled={reloading}
                className="inline-flex items-center gap-2 rounded-md bg-paper px-4 py-2 text-xs font-semibold text-ink hover:bg-stone disabled:opacity-50 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-paper"
              >
                <RefreshIcon className={`h-3.5 w-3.5 ${reloading ? 'animate-spin' : ''}`} />
                {reloading ? 'Reloading skills…' : 'Reload skills now'}
              </button>
            </div>
          </div>
        </AmbientVideoHero>

        {/* Two-Column Editorial Dossier */}
        {skills.length === 0 ? (
          <div className="rounded-xl border border-dashed border-rule-strong bg-sheet p-12 text-center text-sm text-ink-muted">
            No skills discovered in <code className="font-mono">skills/</code>.
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
            {/* Numbered Index Column + Tactile Monograph Accent */}
            <nav aria-label="Available skills" className="lg:col-span-4 space-y-5">
              <div className="space-y-2">
                <div className="pb-2 border-b border-rule font-mono text-xs text-ink-muted">
                  {skills.length} installed personas
                </div>
                <div className="divide-y divide-rule border-b border-rule">
                  {skills.map((s, idx) => {
                    const isActive = active?.name === s.name
                    return (
                      <button
                        key={s.name}
                        type="button"
                        onClick={() => setSelectedName(s.name)}
                        className={`flex w-full items-start gap-3.5 py-3.5 px-2.5 -mx-2.5 text-left rounded-md transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest ${
                          isActive
                            ? 'bg-sheet border-l-2 border-l-forest shadow-xs'
                            : 'hover:bg-stone/60'
                        }`}
                      >
                        <span className="font-mono text-xs text-ink-muted tabular-nums pt-0.5">
                          {String(idx + 1).padStart(2, '0')}
                        </span>
                        <div className="min-w-0 flex-1">
                          <div className="flex items-center justify-between gap-2">
                            <span
                              className={`font-mono text-xs font-semibold truncate ${
                                isActive ? 'text-forest' : 'text-ink'
                              }`}
                            >
                              {s.name}
                            </span>
                            <span className="font-mono text-xs text-ink-muted shrink-0">
                              k={s.retrieval?.top_k || 5}
                            </span>
                          </div>
                          <p className="mt-1 text-xs text-ink-muted line-clamp-2 leading-relaxed">
                            {s.description}
                          </p>
                        </div>
                      </button>
                    )
                  })}
                </div>
              </div>

              <figure className="space-y-2 hidden lg:block">
                <div className="overflow-hidden rounded-xl border border-rule bg-stone aspect-[4/3]">
                  <img
                    src={skillsMonographImg}
                    alt="Stacked matte forest-green and cream monographs with a terracotta ribbon bookmark"
                    loading="lazy"
                    className="h-full w-full object-cover object-center"
                  />
                </div>
                <figcaption className="text-xs text-ink-muted leading-relaxed">
                  Skills are routed automatically from your question keywords—or selected manually
                  in the Reading Desk bar.
                </figcaption>
              </figure>
            </nav>

            {/* Live Dossier Reader */}
            <div className="lg:col-span-8">
              <AnimatePresence mode="wait">
                {active && (
                  <motion.article
                    key={active.name}
                    initial={{ opacity: 0, y: 10 }}
                    animate={{ opacity: 1, y: 0 }}
                    exit={{ opacity: 0, y: -6 }}
                    transition={{ duration: 0.22 }}
                    className="rounded-xl border border-rule bg-sheet p-6 sm:p-7 space-y-6 shadow-xs"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-4 border-b border-rule pb-5">
                      <div className="space-y-1.5">
                        <div className="inline-flex items-center gap-1.5 font-mono text-xs text-terracotta">
                          <BookmarkIcon className="h-3.5 w-3.5" />
                          Active dossier
                        </div>
                        <h2 className="font-serif text-3xl font-medium text-ink">{active.name}</h2>
                        <p className="text-sm text-ink-secondary max-w-2xl leading-relaxed">
                          {active.description}
                        </p>
                      </div>
                    </div>

                    {/* Retrieval Overrides Strip */}
                    <div className="grid grid-cols-2 gap-4 sm:grid-cols-3 border-b border-rule pb-5">
                      <div>
                        <div className="text-xs text-ink-muted">Passages read (top-K)</div>
                        <div className="mt-0.5 font-mono text-sm font-semibold text-ink">
                          {active.retrieval?.top_k || 5} chunks
                        </div>
                      </div>
                      <div>
                        <div className="text-xs text-ink-muted">Target collection</div>
                        <div className="mt-0.5 font-mono text-sm font-semibold text-cobalt">
                          {active.retrieval?.collection || 'inherits query'}
                        </div>
                      </div>
                      <div>
                        <div className="text-xs text-ink-muted">Min evidence score</div>
                        <div className="mt-0.5 font-mono text-sm font-semibold text-forest">
                          {active.retrieval?.min_evidence_score ?? 'default'}
                        </div>
                      </div>
                    </div>

                    {/* Keywords */}
                    {active.keywords?.length > 0 && (
                      <div className="space-y-2">
                        <h3 className="text-xs font-semibold text-ink-secondary">
                          Auto-selection keywords
                        </h3>
                        <div className="flex flex-wrap gap-1.5">
                          {active.keywords.map((kw) => (
                            <span
                              key={kw}
                              className="rounded border border-rule bg-paper px-2 py-0.5 font-mono text-xs text-ink-secondary"
                            >
                              {kw}
                            </span>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* System Prompt */}
                    {active.system_prompt && (
                      <div className="space-y-2">
                        <h3 className="text-xs font-semibold text-ink-secondary">System prompt</h3>
                        <pre className="whitespace-pre-wrap break-words rounded-lg bg-ink p-4 font-mono text-xs leading-relaxed text-paper">
                          {active.system_prompt}
                        </pre>
                      </div>
                    )}

                    {/* Output Format */}
                    {active.output_format && (
                      <div className="space-y-2">
                        <h3 className="text-xs font-semibold text-ink-secondary">
                          Output format template
                        </h3>
                        <pre className="whitespace-pre-wrap break-words rounded-lg border border-rule bg-paper p-4 font-mono text-xs leading-relaxed text-ink">
                          {active.output_format}
                        </pre>
                      </div>
                    )}

                    {/* References */}
                    {active.references?.length > 0 && (
                      <div className="border-t border-rule pt-4 text-xs text-ink-muted">
                        <span className="font-semibold text-ink-secondary">Reference files:</span>{' '}
                        <span className="font-mono">{active.references.join(', ')}</span>
                      </div>
                    )}
                  </motion.article>
                )}
              </AnimatePresence>
            </div>
          </div>
        )}

        {/* Companion Skill Note */}
        <section className="rounded-xl border border-cobalt/25 bg-cobalt-soft/60 p-5 sm:p-6 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
          <div className="space-y-1 max-w-3xl">
            <h2 className="font-serif text-lg font-medium text-ink">
              Companion skill for external AI agents
            </h2>
            <p className="text-xs leading-relaxed text-ink-secondary">
              The companion file at{' '}
              <code className="rounded bg-sheet px-1.5 py-0.5 font-mono text-cobalt border border-rule">
                companion_skill/rag-mcp-assistant/SKILL.md
              </code>{' '}
              teaches Claude Desktop, Cursor, and custom MCP agents when to call{' '}
              <code className="font-mono">search_documents</code> versus{' '}
              <code className="font-mono">ask</code>, how to preserve exact citations, and when to
              refuse.
            </p>
          </div>
        </section>
      </div>
    </div>
  )
}
