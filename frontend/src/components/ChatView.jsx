import { AnimatePresence, motion } from 'motion/react'
import { useEffect, useRef, useState } from 'react'
import archivePapersPoster from '../assets/media/archive-papers-poster.jpg'
import heroArchiveImg from '../assets/media/hero-archive.jpg'
import mcpNetworkImg from '../assets/media/mcp-network.jpg'
import readingRoomVideo from '../assets/media/reading-room-archive.mp4'
import readingRoomPoster from '../assets/media/reading-room-archive-poster.jpg'
import searchMagnifierImg from '../assets/media/search-magnifier.jpg'
import skillsShelfPoster from '../assets/media/skills-shelf-poster.jpg'
import stepNotesImg from '../assets/media/step-notes.jpg'
import stepSpinesImg from '../assets/media/step-spines.jpg'
import AmbientVideoHero from './AmbientVideoHero.jsx'
import {
  AlertTriangleIcon,
  ArrowRightIcon,
  ArrowUpIcon,
  ArrowUpRightIcon,
  FileTextIcon,
  PlusIcon,
  ShieldCheckIcon,
  SlidersIcon,
  StopIcon,
  ThumbsDownIcon,
  ThumbsUpIcon,
} from './Icons.jsx'
import MarkdownAnswer from './MarkdownAnswer.jsx'

const SAMPLE_QUESTIONS = [
  {
    index: '01',
    skill: 'policy-qa',
    label: 'Annual leave entitlement & carry-forward table',
    q: 'What is the annual entitlement and maximum carry forward for Earned Leave?',
  },
  {
    index: '02',
    skill: 'tech-spec-explainer',
    label: 'Default chunking, overlap & RRF smoothing values',
    q: 'What are the default chunk_size, chunk_overlap, and rrf_k values in the technical spec?',
  },
  {
    index: '03',
    skill: 'executive-summariser',
    label: 'H1 2026 platform budget & MCP rollout date',
    q: 'Give an executive summary of the H1 2026 knowledge platform budget and MCP rollout date.',
  },
  {
    index: '04',
    skill: 'refusal-test',
    label: 'Verify honest refusal on out-of-scope policy',
    q: 'What is the company cryptocurrency bonus stipend and pet insurance coverage?',
  },
]

const HOW_IT_WORKS = [
  {
    step: '01',
    title: 'Upload real documents',
    summary:
      'Drop PDFs, Word specs, Markdown guides, HTML pages, or TXT notes. Each file is parsed cleanly with table extraction and SHA-256 deduplication so re-uploads never create clutter.',
    cta: 'Open archive',
    tab: 'documents',
    img: archivePapersPoster,
    alt: 'Hands flipping through thick tabbed document stacks on a work desk',
  },
  {
    step: '02',
    title: 'Search by meaning & exact words',
    summary:
      'Every question runs semantic search and keyword search (BM25) at the same time, merges rankings with Reciprocal Rank Fusion, and reranks the strongest passages to the top.',
    cta: 'Test retrieval lab',
    tab: 'search',
    img: stepNotesImg,
    alt: 'Overhead wooden study desk with open reference books, ruler, and handwritten notes',
  },
  {
    step: '03',
    title: 'Get cited answers — or a clear refusal',
    summary:
      'Answers quote exact filenames and page numbers you can click to verify. When your documents do not contain enough evidence, the assistant refuses instead of guessing.',
    cta: 'See verified benchmarks',
    tab: 'mcp',
    img: heroArchiveImg,
    alt: 'Sunlit research reading desk with stacked forest-green monographs and paper',
  },
]

const EXPLORE_SPACES = [
  {
    tab: 'search',
    eyebrow: 'Diagnostics',
    title: 'Retrieval Lab',
    desc: 'Compare Dense, Hybrid (BM25 + RRF), and Rerank scores side by side before spending LLM tokens.',
    img: searchMagnifierImg,
    alt: 'Brass magnifying glass and eyeglasses resting over printed charts and reports',
  },
  {
    tab: 'skills',
    eyebrow: 'Personas',
    title: 'Skills Monograph',
    desc: 'Edit plain SKILL.md folders to change tone, citations, top-K, and format live without a restart.',
    img: skillsShelfPoster,
    alt: 'Warm wooden library bookshelves lined with hardcover volumes',
  },
  {
    tab: 'mcp',
    eyebrow: 'External Agents',
    title: 'MCP Server & Eval',
    desc: 'Connect Claude Desktop, Cursor, or VS Code to this same knowledge base over stdio or HTTP.',
    img: mcpNetworkImg,
    alt: 'Intersecting sunlit limestone arches representing connected knowledge channels',
  },
]

export default function ChatView({
  health,
  collections,
  skills,
  collection,
  setCollection,
  skill,
  setSkill,
  mode,
  setMode,
  topK,
  setTopK,
  filterSource,
  setFilterSource,
  filterDateFrom,
  setFilterDateFrom,
  filterDateTo,
  setFilterDateTo,
  messages,
  sending,
  onSend,
  onStop,
  onNewChat,
  onOpenCitation,
  onSubmitFeedback,
  onNavigate,
}) {
  const [draft, setDraft] = useState('')
  const [controlsOpen, setControlsOpen] = useState(false)
  const [downNoteFor, setDownNoteFor] = useState(null)
  const [downNoteText, setDownNoteText] = useState('')
  const textareaRef = useRef(null)
  const composerRef = useRef(null)
  const endRef = useRef(null)

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages])

  useEffect(() => {
    const el = textareaRef.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`
  }, [draft])

  const hasFilters = Boolean(filterSource.trim() || filterDateFrom || filterDateTo)

  const submitDraft = (text) => {
    const q = (text ?? draft).trim()
    if (!q || sending) return
    setDraft('')
    onSend(q)
  }

  const focusComposer = () => {
    composerRef.current?.scrollIntoView({ behavior: 'smooth', block: 'center' })
    setTimeout(() => textareaRef.current?.focus(), 250)
  }

  const sendDownFeedback = async (msg) => {
    await onSubmitFeedback(msg, 'down', downNoteText.trim())
    setDownNoteFor(null)
    setDownNoteText('')
  }

  const clearFilters = () => {
    setFilterSource('')
    setFilterDateFrom('')
    setFilterDateTo('')
  }

  return (
    <div className="flex h-full min-h-0 flex-col">
      {/* Compact Reading-Desk Control Bar */}
      <div className="border-b border-rule bg-sheet/90 backdrop-blur-sm px-4 sm:px-8 py-2.5">
        <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2.5">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <label className="inline-flex items-center gap-1.5 rounded-md border border-rule bg-paper px-2.5 py-1 text-ink-secondary">
              <span className="text-ink-muted">Collection</span>
              <select
                value={collection}
                onChange={(e) => setCollection(e.target.value)}
                aria-label="Select collection"
                className="bg-transparent font-medium text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest rounded"
              >
                <option value="all">All</option>
                {collections.map((c) => (
                  <option key={c.name} value={c.name}>
                    {c.name} ({c.document_count})
                  </option>
                ))}
              </select>
            </label>

            <label className="inline-flex items-center gap-1.5 rounded-md border border-rule bg-paper px-2.5 py-1 text-ink-secondary">
              <span className="text-ink-muted">Skill</span>
              <select
                value={skill}
                onChange={(e) => setSkill(e.target.value)}
                aria-label="Select skill persona"
                className="bg-transparent font-medium text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest rounded"
              >
                <option value="auto">Auto-select</option>
                <option value="none">Default</option>
                {skills.map((s) => (
                  <option key={s.name} value={s.name}>
                    {s.name}
                  </option>
                ))}
              </select>
            </label>

            <button
              type="button"
              onClick={() => setControlsOpen((v) => !v)}
              aria-expanded={controlsOpen}
              className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest ${
                controlsOpen || hasFilters
                  ? 'border-forest/40 bg-forest-soft text-forest'
                  : 'border-rule bg-paper text-ink-secondary hover:border-rule-strong hover:text-ink'
              }`}
            >
              <SlidersIcon className="h-3.5 w-3.5" />
              Settings
              <span className="font-mono text-ink-muted">k={topK}</span>
              {hasFilters && <span className="h-1.5 w-1.5 rounded-full bg-terracotta" />}
            </button>
          </div>

          <div className="flex items-center gap-2">
            {messages.length > 0 && (
              <button
                type="button"
                onClick={onNewChat}
                className="inline-flex items-center gap-1.5 rounded-md border border-rule bg-paper px-2.5 py-1 text-xs font-medium text-ink-secondary hover:border-rule-strong hover:text-ink transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
              >
                <PlusIcon className="h-3.5 w-3.5" />
                New session
              </button>
            )}
          </div>
        </div>

        {/* Expandable Retrieval & Metadata Filters Panel */}
        <AnimatePresence>
          {controlsOpen && (
            <motion.div
              initial={{ opacity: 0, height: 0 }}
              animate={{ opacity: 1, height: 'auto' }}
              exit={{ opacity: 0, height: 0 }}
              transition={{ duration: 0.2, ease: 'easeOut' }}
              className="overflow-hidden"
            >
              <div className="mx-auto mt-3 grid max-w-6xl grid-cols-1 gap-3 border-t border-rule pt-3 sm:grid-cols-2 lg:grid-cols-5">
                <label className="space-y-1 text-xs">
                  <span className="text-ink-muted">Search method</span>
                  <select
                    value={mode}
                    onChange={(e) => setMode(e.target.value)}
                    className="w-full rounded-md border border-rule bg-paper px-2.5 py-1.5 text-xs text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
                  >
                    <option value="hybrid_rerank">Hybrid (RRF) + Rerank</option>
                    <option value="hybrid">Hybrid (BM25 + Dense)</option>
                    <option value="dense">Baseline Dense-only</option>
                  </select>
                </label>

                <label className="space-y-1 text-xs">
                  <div className="flex justify-between">
                    <span className="text-ink-muted">Passages to read (K)</span>
                    <span className="font-mono font-medium text-ink tabular-nums">{topK}</span>
                  </div>
                  <input
                    type="range"
                    min="1"
                    max="12"
                    value={topK}
                    onChange={(e) => setTopK(Number(e.target.value))}
                    className="w-full accent-forest mt-1.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest rounded"
                  />
                </label>

                <label className="space-y-1 text-xs">
                  <span className="text-ink-muted">Filter by filename</span>
                  <input
                    type="text"
                    value={filterSource}
                    onChange={(e) => setFilterSource(e.target.value)}
                    placeholder="e.g. policy.pdf"
                    className="w-full rounded-md border border-rule bg-paper px-2.5 py-1.5 text-xs text-ink placeholder:text-ink-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
                  />
                </label>

                <label className="space-y-1 text-xs">
                  <span className="text-ink-muted">Ingested from</span>
                  <input
                    type="date"
                    value={filterDateFrom}
                    onChange={(e) => setFilterDateFrom(e.target.value)}
                    className="w-full rounded-md border border-rule bg-paper px-2.5 py-1.5 text-xs text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
                  />
                </label>

                <div className="flex items-end gap-2">
                  <label className="flex-1 space-y-1 text-xs">
                    <span className="text-ink-muted">Ingested to</span>
                    <input
                      type="date"
                      value={filterDateTo}
                      onChange={(e) => setFilterDateTo(e.target.value)}
                      className="w-full rounded-md border border-rule bg-paper px-2.5 py-1.5 text-xs text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
                    />
                  </label>
                  {hasFilters && (
                    <button
                      type="button"
                      onClick={clearFilters}
                      className="rounded-md border border-rule bg-stone px-2.5 py-1.5 text-xs font-medium text-ink-secondary hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
                    >
                      Clear
                    </button>
                  )}
                </div>
              </div>
            </motion.div>
          )}
        </AnimatePresence>
      </div>

      {/* Scrollable Reading Surface */}
      <div className="flex-1 overflow-y-auto">
        {messages.length === 0 ? (
          <div className="mx-auto max-w-6xl px-4 sm:px-8 py-6 sm:py-8 space-y-12">
            {/* Cinematic Full-Bleed Video Background Hero */}
            <AmbientVideoHero
              videoSrc={readingRoomVideo}
              posterSrc={readingRoomPoster}
              alt="Floor-to-ceiling archival library shelves lined with cloth- and leather-bound volumes"
              label="Archive film · 720p"
              scrim="archive"
              contentClassName="px-6 py-10 sm:px-10 sm:py-14 lg:px-12 lg:py-16"
            >
              <motion.div
                initial={{ opacity: 0, y: 14 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.45, ease: 'easeOut' }}
                className="max-w-2xl space-y-5"
              >
                <div className="inline-flex items-center gap-2 rounded-full border border-paper/25 bg-ink/45 px-3 py-1 backdrop-blur-sm">
                  <span className="h-1.5 w-1.5 rounded-full bg-terracotta" />
                  <span className="font-mono text-xs text-paper/90">
                    Internal knowledge desk · Verified citations
                  </span>
                </div>

                <h1 className="font-serif text-4xl sm:text-5xl lg:text-[3.4rem] font-medium tracking-tight text-paper leading-[1.06] drop-shadow-sm">
                  Answers anchored to{' '}
                  <em className="italic font-normal text-paper/90">exact pages</em>, never guessed.
                </h1>

                <p className="max-w-xl text-sm sm:text-base leading-relaxed text-paper/85">
                  Ask plain-English questions across your PDFs, Word specs, Markdown playbooks, HTML
                  roadmaps, and notes. Every response links directly to the source page—or honestly
                  refuses when the documents stay silent.
                </p>

                <div className="flex flex-wrap items-center gap-3 pt-1">
                  <button
                    type="button"
                    onClick={focusComposer}
                    className="inline-flex items-center gap-2 rounded-md bg-paper px-5 py-2.5 text-xs font-semibold text-ink shadow-sm hover:bg-stone transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-paper focus-visible:ring-offset-2 focus-visible:ring-offset-ink"
                  >
                    Ask a question
                    <ArrowRightIcon className="h-3.5 w-3.5" />
                  </button>
                  <button
                    type="button"
                    onClick={() => onNavigate('documents')}
                    className="inline-flex items-center gap-2 rounded-md border border-paper/35 bg-ink/40 px-4 py-2.5 text-xs font-medium text-paper backdrop-blur-sm hover:bg-ink/70 hover:border-paper/60 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-paper"
                  >
                    Upload documents
                    <ArrowUpRightIcon className="h-3.5 w-3.5" />
                  </button>
                </div>

                {/* Live Editorial Metrics Strip over subtle hairline */}
                <div className="flex flex-wrap items-center gap-x-8 gap-y-3 border-t border-paper/20 pt-5 mt-2">
                  <div>
                    <div className="font-serif text-2xl sm:text-3xl font-medium text-paper tabular-nums leading-none">
                      {health ? health.documents_count : '—'}
                    </div>
                    <div className="mt-1 text-xs text-paper/70">Indexed files</div>
                  </div>
                  <div className="h-8 w-px bg-paper/20 hidden sm:block" aria-hidden="true" />
                  <div>
                    <div className="font-serif text-2xl sm:text-3xl font-medium text-paper tabular-nums leading-none">
                      {health ? health.collections_count : '—'}
                    </div>
                    <div className="mt-1 text-xs text-paper/70">Collections</div>
                  </div>
                  <div className="h-8 w-px bg-paper/20 hidden sm:block" aria-hidden="true" />
                  <div>
                    <div className="font-serif text-2xl sm:text-3xl font-medium text-paper tabular-nums leading-none">
                      {health ? health.skills_count : '—'}
                    </div>
                    <div className="mt-1 text-xs text-paper/70">Live skills</div>
                  </div>
                  <div className="h-8 w-px bg-paper/20 hidden sm:block" aria-hidden="true" />
                  <div>
                    <div className="font-mono text-sm font-medium text-paper leading-tight">
                      {health ? health.llm_provider : 'connecting'}
                    </div>
                    <div className="mt-1 text-xs text-paper/70">Active model</div>
                  </div>
                </div>
              </motion.div>
            </AmbientVideoHero>

            {/* Elevated Archival Prompt Composer */}
            <motion.section
              ref={composerRef}
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.4, delay: 0.08, ease: 'easeOut' }}
              className="rounded-xl border border-rule-strong bg-sheet p-2.5 shadow-editorial -mt-4 relative z-20 mx-0 sm:mx-4"
            >
              <form
                onSubmit={(e) => {
                  e.preventDefault()
                  submitDraft()
                }}
                className="flex flex-col gap-2"
              >
                <label htmlFor="reading-desk-prompt" className="sr-only">
                  Ask a question across your indexed documents
                </label>
                <textarea
                  id="reading-desk-prompt"
                  ref={textareaRef}
                  rows={2}
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === 'Enter' && !e.shiftKey) {
                      e.preventDefault()
                      submitDraft()
                    }
                  }}
                  placeholder="Ask anything about your indexed documents… (e.g. What is the carry-forward limit for Earned Leave?)"
                  className="w-full resize-none bg-transparent px-3 pt-2.5 pb-1 text-sm sm:text-base text-ink placeholder:text-ink-muted focus-visible:outline-none"
                />
                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-rule px-3 pt-2 pb-1">
                  <div className="flex flex-wrap items-center gap-2 text-xs text-ink-muted">
                    <span>
                      Search: <strong className="font-mono font-medium text-ink">{mode}</strong>
                    </span>
                    <span aria-hidden="true">·</span>
                    <span>Enter to ask, Shift+Enter for new line</span>
                  </div>
                  <button
                    type="submit"
                    disabled={!draft.trim() || sending}
                    className="inline-flex items-center gap-1.5 rounded-md bg-forest px-4 py-2 text-xs font-semibold text-sheet hover:bg-forest-hover disabled:opacity-40 disabled:cursor-not-allowed transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest focus-visible:ring-offset-2"
                  >
                    Ask archive
                    <ArrowUpIcon className="h-3.5 w-3.5" />
                  </button>
                </div>
              </form>
            </motion.section>

            {/* Guided Inquiries — Split with tactile library photograph */}
            <section className="grid grid-cols-1 gap-8 lg:grid-cols-12 lg:items-start">
              <div className="lg:col-span-7 space-y-3">
                <div className="flex items-end justify-between border-b border-rule pb-2.5">
                  <div>
                    <p className="font-mono text-xs text-terracotta">Try it right away</p>
                    <h2 className="font-serif text-2xl font-medium text-ink">Suggested inquiries</h2>
                  </div>
                  <span className="font-mono text-xs text-ink-muted">4 sample probes</span>
                </div>
                <div className="divide-y divide-rule border-b border-rule">
                  {SAMPLE_QUESTIONS.map((item) => (
                    <button
                      key={item.index}
                      type="button"
                      onClick={() => submitDraft(item.q)}
                      className="group flex w-full items-start justify-between gap-4 py-4 text-left transition-colors hover:bg-stone/65 px-2.5 -mx-2.5 rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
                    >
                      <div className="flex items-baseline gap-4 min-w-0">
                        <span className="font-mono text-xs text-ink-muted tabular-nums shrink-0">
                          {item.index}
                        </span>
                        <div className="min-w-0">
                          <div className="text-sm font-semibold text-ink group-hover:text-forest transition-colors">
                            {item.label}
                          </div>
                          <p className="mt-0.5 text-xs text-ink-secondary line-clamp-1">{item.q}</p>
                        </div>
                      </div>
                      <div className="flex items-center gap-3 shrink-0 pt-0.5">
                        <span className="hidden sm:inline font-mono text-xs text-terracotta">
                          {item.skill}
                        </span>
                        <ArrowUpRightIcon className="h-4 w-4 text-ink-muted transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5 group-hover:text-forest" />
                      </div>
                    </button>
                  ))}
                </div>
              </div>

              <figure className="lg:col-span-5 space-y-2.5">
                <div className="overflow-hidden rounded-xl border border-rule bg-stone aspect-[16/10] shadow-sm">
                  <img
                    src={stepSpinesImg}
                    alt="Hand gently tracing along spines of reference books on a wooden library shelf"
                    loading="lazy"
                    className="h-full w-full object-cover object-center transition-transform duration-500 hover:scale-[1.03]"
                  />
                </div>
                <figcaption className="text-xs leading-relaxed text-ink-secondary px-1">
                  <strong className="text-ink">Zero guesswork.</strong> Question #04 intentionally asks
                  about a policy that does not exist—watch the evidence gate decline gracefully instead
                  of fabricating an answer.
                </figcaption>
              </figure>
            </section>

            {/* Plain-English Visual 3-Step Pipeline */}
            <section className="space-y-6 border-t border-rule pt-10">
              <div className="max-w-2xl space-y-1.5">
                <p className="font-mono text-xs text-forest">How it works</p>
                <h2 className="font-serif text-3xl font-medium text-ink leading-tight">
                  From raw folder to{' '}
                  <em className="italic font-normal text-forest">verifiable answer</em> in three steps.
                </h2>
                <p className="text-sm text-ink-secondary">
                  No hidden black box—every stage is transparent, measurable, and inspectable in this app.
                </p>
              </div>

              <div className="grid grid-cols-1 gap-6 md:grid-cols-3">
                {HOW_IT_WORKS.map((item) => (
                  <article
                    key={item.step}
                    className="group flex flex-col overflow-hidden rounded-xl border border-rule bg-sheet transition-shadow hover:shadow-editorial"
                  >
                    <div className="relative overflow-hidden bg-stone aspect-[16/10]">
                      <img
                        src={item.img}
                        alt={item.alt}
                        loading="lazy"
                        className="h-full w-full object-cover object-center transition-transform duration-500 group-hover:scale-[1.04]"
                      />
                      <span className="absolute left-3 top-3 rounded bg-ink/80 px-2 py-0.5 font-mono text-xs font-medium text-paper backdrop-blur-sm">
                        Step {item.step}
                      </span>
                    </div>
                    <div className="flex flex-1 flex-col p-5 space-y-2.5">
                      <h3 className="font-serif text-xl font-medium text-ink">{item.title}</h3>
                      <p className="text-xs leading-relaxed text-ink-secondary flex-1">
                        {item.summary}
                      </p>
                      <button
                        type="button"
                        onClick={() => onNavigate(item.tab)}
                        className="inline-flex items-center gap-1 pt-2 text-xs font-semibold text-forest hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest rounded self-start"
                      >
                        {item.cta}
                        <ArrowRightIcon className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </article>
                ))}
              </div>
            </section>

            {/* Editorial Media Strip — Jump to Key Workspaces */}
            <section className="space-y-5 border-t border-rule pt-10 pb-4">
              <div className="flex flex-wrap items-end justify-between gap-2">
                <div>
                  <p className="font-mono text-xs text-cobalt">Explore workspaces</p>
                  <h2 className="font-serif text-2xl font-medium text-ink">
                    Built for clarity, inspection, and team reuse
                  </h2>
                </div>
                <button
                  type="button"
                  onClick={() => onNavigate('observability')}
                  className="text-xs font-medium text-ink-secondary hover:text-forest underline underline-offset-4 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest rounded"
                >
                  View live query traces
                </button>
              </div>

              <div className="grid grid-cols-1 gap-5 md:grid-cols-3">
                {EXPLORE_SPACES.map((space) => (
                  <button
                    key={space.tab}
                    type="button"
                    onClick={() => onNavigate(space.tab)}
                    className="group relative overflow-hidden rounded-xl border border-rule bg-ink text-left aspect-[16/10] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest focus-visible:ring-offset-2"
                  >
                    <img
                      src={space.img}
                      alt={space.alt}
                      loading="lazy"
                      className="h-full w-full object-cover object-center transition-transform duration-500 group-hover:scale-105 opacity-85"
                    />
                    <div className="absolute inset-0 bg-gradient-to-t from-ink/90 via-ink/45 to-transparent" />
                    <div className="absolute inset-x-0 bottom-0 p-5 text-paper space-y-1">
                      <span className="font-mono text-xs text-paper/75">{space.eyebrow}</span>
                      <div className="flex items-center justify-between gap-2">
                        <h3 className="font-serif text-xl font-medium">{space.title}</h3>
                        <ArrowUpRightIcon className="h-4 w-4 text-paper/80 transition-transform group-hover:translate-x-0.5 group-hover:-translate-y-0.5" />
                      </div>
                      <p className="text-xs leading-relaxed text-paper/80 line-clamp-2">
                        {space.desc}
                      </p>
                    </div>
                  </button>
                ))}
              </div>
            </section>
          </div>
        ) : (
          /* Active Conversation Reading Column */
          <div className="mx-auto max-w-4xl px-4 sm:px-8 py-8 space-y-8">
            {messages.map((m) => (
              <motion.article
                key={m.id}
                initial={{ opacity: 0, y: 10 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.25, ease: 'easeOut' }}
              >
                {m.role === 'user' ? (
                  <div className="flex justify-end">
                    <div className="max-w-2xl border-r-2 border-forest pr-4 py-1 text-right">
                      <div className="font-mono text-xs text-ink-muted mb-1">Inquiry</div>
                      <p className="font-serif text-xl sm:text-2xl font-normal leading-snug text-ink">
                        {m.content}
                      </p>
                    </div>
                  </div>
                ) : (
                  <div
                    className={`rounded-xl border px-5 sm:px-6 py-5 shadow-xs ${
                      m.isError
                        ? 'border-danger/30 bg-danger-soft'
                        : m.refused
                        ? 'border-terracotta/40 border-l-4 border-l-terracotta bg-terracotta-soft/60'
                        : 'border-rule bg-sheet'
                    }`}
                  >
                    {/* Response Metadata Strip */}
                    {m.meta && (
                      <div className="mb-3 flex flex-wrap items-center gap-2 border-b border-rule pb-2.5 text-xs">
                        <span
                          className={`inline-flex items-center gap-1 rounded border px-2 py-0.5 font-medium ${
                            m.meta.refused
                              ? 'border-terracotta/30 bg-terracotta-soft text-terracotta'
                              : 'border-forest/25 bg-forest-soft text-forest'
                          }`}
                        >
                          {m.meta.refused ? (
                            <AlertTriangleIcon className="h-3.5 w-3.5" />
                          ) : (
                            <ShieldCheckIcon className="h-3.5 w-3.5" />
                          )}
                          {m.meta.refused ? 'Refused — no evidence' : 'Grounded'}
                        </span>
                        <span className="font-mono text-cobalt">{m.meta.skill_used}</span>
                        <span className="text-rule-strong" aria-hidden="true">·</span>
                        <span className="text-ink-muted">{m.meta.collection}</span>
                        <span className="text-rule-strong" aria-hidden="true">·</span>
                        <span className="font-mono text-ink-muted">{m.meta.provider}</span>
                      </div>
                    )}

                    {/* Follow-up query rewrite trace */}
                    {m.meta?.rewritten_query && m.meta.rewritten_query !== m.question && (
                      <div className="mb-3 rounded-md border border-rule bg-paper px-3 py-2 text-xs text-ink-secondary">
                        <span className="font-medium text-ink">Rewritten follow-up:</span>{' '}
                        <code className="font-mono text-cobalt">{m.meta.rewritten_query}</code>
                      </div>
                    )}

                    {/* Body */}
                    {m.done ? (
                      <MarkdownAnswer
                        text={m.content}
                        citations={m.citations}
                        onCiteClick={onOpenCitation}
                      />
                    ) : (
                      <div className="text-sm leading-relaxed text-ink whitespace-pre-wrap streaming-cursor">
                        {m.content || 'Searching hybrid index and reranking passages'}
                      </div>
                    )}

                    {/* Clickable Source Marginalia */}
                    {m.done && m.citations?.length > 0 && (
                      <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-rule pt-3">
                        <span className="inline-flex items-center gap-1.5 text-xs font-medium text-ink-muted">
                          <FileTextIcon className="h-3.5 w-3.5" />
                          Cited sources
                        </span>
                        {m.citations.map((cit) => (
                          <button
                            key={cit.chunk_id}
                            type="button"
                            onClick={() => onOpenCitation(cit.chunk_id)}
                            className="inline-flex items-center gap-1.5 rounded border border-rule bg-paper px-2 py-1 font-mono text-xs text-ink-secondary hover:border-terracotta hover:text-terracotta transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-terracotta"
                          >
                            {cit.citation}
                            <span className="text-ink-muted tabular-nums">
                              {Number(cit.score).toFixed(2)}
                            </span>
                          </button>
                        ))}
                      </div>
                    )}

                    {/* Telemetry & Feedback Row */}
                    {m.done && m.stats && (
                      <div className="mt-3 space-y-2 border-t border-rule pt-3">
                        <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ink-muted">
                          <span className="font-mono tabular-nums">
                            TTFT {m.stats.ttft_ms} ms · {m.stats.latency_ms} ms total ·{' '}
                            {m.stats.input_tokens}/{m.stats.output_tokens} tok · $
                            {Number(m.stats.estimated_cost_usd).toFixed(6)}
                          </span>
                          <div className="flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => onSubmitFeedback(m, 'up', '')}
                              aria-label="Mark answer helpful"
                              className={`rounded border p-1.5 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest ${
                                m.feedback === 'up'
                                  ? 'border-forest bg-forest-soft text-forest'
                                  : 'border-rule bg-paper text-ink-muted hover:text-forest'
                              }`}
                            >
                              <ThumbsUpIcon className="h-3.5 w-3.5" />
                            </button>
                            <button
                              type="button"
                              onClick={() => {
                                setDownNoteFor(downNoteFor === m.id ? null : m.id)
                                setDownNoteText('')
                              }}
                              aria-label="Report issue with answer"
                              className={`rounded border p-1.5 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-terracotta ${
                                m.feedback === 'down'
                                  ? 'border-terracotta bg-terracotta-soft text-terracotta'
                                  : 'border-rule bg-paper text-ink-muted hover:text-terracotta'
                              }`}
                            >
                              <ThumbsDownIcon className="h-3.5 w-3.5" />
                            </button>
                          </div>
                        </div>

                        <AnimatePresence>
                          {downNoteFor === m.id && (
                            <motion.div
                              initial={{ opacity: 0, height: 0 }}
                              animate={{ opacity: 1, height: 'auto' }}
                              exit={{ opacity: 0, height: 0 }}
                              className="overflow-hidden"
                            >
                              <div className="flex flex-wrap items-center gap-2 rounded-md border border-rule bg-paper p-2.5">
                                <input
                                  type="text"
                                  value={downNoteText}
                                  onChange={(e) => setDownNoteText(e.target.value)}
                                  onKeyDown={(e) => e.key === 'Enter' && sendDownFeedback(m)}
                                  placeholder="Optional note: what was missing or inaccurate?"
                                  className="flex-1 min-w-[180px] rounded border border-rule bg-sheet px-2.5 py-1.5 text-xs text-ink placeholder:text-ink-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-terracotta"
                                />
                                <button
                                  type="button"
                                  onClick={() => sendDownFeedback(m)}
                                  className="rounded bg-terracotta px-3 py-1.5 text-xs font-semibold text-sheet hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-terracotta"
                                >
                                  Submit note
                                </button>
                                <button
                                  type="button"
                                  onClick={() => setDownNoteFor(null)}
                                  className="px-2 py-1 text-xs text-ink-muted hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest rounded"
                                >
                                  Cancel
                                </button>
                              </div>
                            </motion.div>
                          )}
                        </AnimatePresence>
                      </div>
                    )}
                  </div>
                )}
              </motion.article>
            ))}
            <div ref={endRef} />
          </div>
        )}
      </div>

      {/* Sticky Bottom Composer during Active Chat */}
      {messages.length > 0 && (
        <div className="border-t border-rule bg-sheet/95 backdrop-blur-sm px-4 sm:px-8 py-3">
          <form
            onSubmit={(e) => {
              e.preventDefault()
              submitDraft()
            }}
            className="mx-auto flex max-w-4xl items-end gap-2.5 rounded-xl border border-rule-strong bg-paper p-2 shadow-xs"
          >
            <label htmlFor="follow-up-prompt" className="sr-only">
              Ask a follow-up question
            </label>
            <textarea
              id="follow-up-prompt"
              ref={textareaRef}
              rows={1}
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey) {
                  e.preventDefault()
                  submitDraft()
                }
              }}
              placeholder="Ask a follow-up question… (Enter to send, Shift+Enter for newline)"
              className="flex-1 resize-none bg-transparent px-2 py-1.5 text-sm text-ink placeholder:text-ink-muted focus-visible:outline-none"
            />
            {sending ? (
              <button
                type="button"
                onClick={onStop}
                className="inline-flex items-center gap-1.5 rounded-md bg-ink px-3.5 py-2 text-xs font-semibold text-paper hover:opacity-90 transition-opacity focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ink"
              >
                <StopIcon className="h-3.5 w-3.5" />
                Stop
              </button>
            ) : (
              <button
                type="submit"
                disabled={!draft.trim()}
                className="inline-flex items-center gap-1.5 rounded-md bg-forest px-3.5 py-2 text-xs font-semibold text-sheet hover:bg-forest-hover disabled:opacity-40 disabled:cursor-not-allowed transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
              >
                Send
                <ArrowUpIcon className="h-3.5 w-3.5" />
              </button>
            )}
          </form>
        </div>
      )}
    </div>
  )
}
