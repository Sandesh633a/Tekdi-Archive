import { AnimatePresence, MotionConfig, motion } from 'motion/react'
import { useCallback, useEffect, useRef, useState } from 'react'
import * as api from './api.js'
import ChatView from './components/ChatView.jsx'
import DocumentsView from './components/DocumentsView.jsx'
import McpEvalView from './components/McpEvalView.jsx'
import ObservabilityView from './components/ObservabilityView.jsx'
import SearchLabView from './components/SearchLabView.jsx'
import SkillsView from './components/SkillsView.jsx'
import SlideDrawer from './components/SlideDrawer.jsx'
import Toast from './components/Toast.jsx'
import {
  ActivityIcon,
  BookOpenIcon,
  BookmarkIcon,
  BrandMark,
  FileTextIcon,
  MenuIcon,
  RefreshIcon,
  SearchIcon,
  TerminalIcon,
  XIcon,
} from './components/Icons.jsx'

const NAV_ITEMS = [
  { id: 'chat', label: 'Reading desk', icon: BookOpenIcon },
  { id: 'search', label: 'Retrieval lab', icon: SearchIcon },
  { id: 'documents', label: 'Archive', icon: FileTextIcon },
  { id: 'skills', label: 'Skills', icon: BookmarkIcon },
  { id: 'observability', label: 'Traces', icon: ActivityIcon },
  { id: 'mcp', label: 'MCP & eval', icon: TerminalIcon },
]

const VALID_TABS = new Set(NAV_ITEMS.map((item) => item.id))

function readInitialTab() {
  const hash = window.location.hash.replace(/^#/, '').trim().toLowerCase()
  return VALID_TABS.has(hash) ? hash : 'chat'
}

export default function App() {
  const [tab, setTab] = useState(readInitialTab)
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  // Live backend state
  const [health, setHealth] = useState(null)
  const [backendError, setBackendError] = useState('')
  const [collections, setCollections] = useState([])
  const [skills, setSkills] = useState([])
  const [documents, setDocuments] = useState([])
  const [traces, setTraces] = useState([])
  const [feedback, setFeedback] = useState({
    summary: { total: 0, thumbs_up: 0, thumbs_down: 0 },
    items: [],
  })
  const [mcpData, setMcpData] = useState(null)
  const [evalData, setEvalData] = useState(null)
  const [configSummary, setConfigSummary] = useState(null)

  // Reading Desk retrieval settings
  const [collection, setCollection] = useState('all')
  const [skill, setSkill] = useState('auto')
  const [mode, setMode] = useState('hybrid_rerank')
  const [topK, setTopK] = useState(5)
  const [filterSource, setFilterSource] = useState('')
  const [filterDateFrom, setFilterDateFrom] = useState('')
  const [filterDateTo, setFilterDateTo] = useState('')

  // Chat state
  const [messages, setMessages] = useState([])
  const [sending, setSending] = useState(false)
  const [conversationId, setConversationId] = useState(null)
  const [chunkScores, setChunkScores] = useState({})
  const abortRef = useRef(null)

  // Upload & reload state
  const [ingestProgress, setIngestProgress] = useState(null)
  const [ingestNotice, setIngestNotice] = useState(null)
  const [reloadingSkills, setReloadingSkills] = useState(false)

  // Drawer & Toast
  const [drawer, setDrawer] = useState(null)
  const [toast, setToast] = useState(null)
  const toastTimerRef = useRef(null)

  const showToast = useCallback((message, type = 'success') => {
    setToast({ message, type })
    if (toastTimerRef.current) clearTimeout(toastTimerRef.current)
    toastTimerRef.current = setTimeout(() => setToast(null), 3200)
  }, [])

  const loadCore = useCallback(async () => {
    try {
      const [h, cols, sks] = await Promise.all([
        api.getHealth(),
        api.getCollections(),
        api.getSkills(),
      ])
      setHealth(h)
      setCollections(cols)
      setSkills(sks)
      setBackendError('')
    } catch (err) {
      setBackendError(err.message || 'Cannot reach FastAPI backend on port 8000.')
    }
  }, [])

  const loadDocsTab = useCallback(async () => {
    try {
      const [cols, docs] = await Promise.all([api.getCollections(), api.getDocuments()])
      setCollections(cols)
      setDocuments(docs)
    } catch (err) {
      showToast(err.message, 'error')
    }
  }, [showToast])

  const loadObsTab = useCallback(async () => {
    try {
      const [tr, fb] = await Promise.all([api.getTraces(), api.getFeedback()])
      setTraces(tr)
      setFeedback(fb)
    } catch (err) {
      showToast(err.message, 'error')
    }
  }, [showToast])

  const loadMcpTab = useCallback(async () => {
    try {
      const [m, ev, cfg] = await Promise.all([
        api.getMcpSnippets(),
        api.getEvalLatest(),
        api.getConfigSummary(),
      ])
      setMcpData(m)
      setEvalData(ev)
      setConfigSummary(cfg)
    } catch (err) {
      showToast(err.message, 'error')
    }
  }, [showToast])

  // Initial load + URL hash sync
  useEffect(() => {
    let active = true
    const boot = async () => {
      try {
        const [h, cols, sks] = await Promise.all([
          api.getHealth(),
          api.getCollections(),
          api.getSkills(),
        ])
        if (!active) return
        setHealth(h)
        setCollections(cols)
        setSkills(sks)
        setBackendError('')
      } catch (err) {
        if (!active) return
        setBackendError(err.message || 'Cannot reach FastAPI backend on port 8000.')
      }
    }
    boot()

    const initialTab = readInitialTab()
    if (initialTab === 'documents') loadDocsTab()
    else if (initialTab === 'observability') loadObsTab()
    else if (initialTab === 'mcp') loadMcpTab()

    const onHashChange = () => {
      const next = readInitialTab()
      setTab(next)
      if (next === 'documents') loadDocsTab()
      else if (next === 'observability') loadObsTab()
      else if (next === 'mcp') loadMcpTab()
    }
    window.addEventListener('hashchange', onHashChange)
    return () => {
      active = false
      window.removeEventListener('hashchange', onHashChange)
      if (toastTimerRef.current) clearTimeout(toastTimerRef.current)
      abortRef.current?.abort()
    }
  }, [loadDocsTab, loadObsTab, loadMcpTab])

  const navigate = useCallback(
    (nextTab) => {
      if (!VALID_TABS.has(nextTab)) return
      setTab(nextTab)
      setMobileMenuOpen(false)
      if (window.location.hash !== `#${nextTab}`) {
        window.location.hash = `#${nextTab}`
      }
      if (nextTab === 'documents') loadDocsTab()
      else if (nextTab === 'skills') {
        api.getSkills().then(setSkills).catch((e) => showToast(e.message, 'error'))
      } else if (nextTab === 'observability') loadObsTab()
      else if (nextTab === 'mcp') loadMcpTab()
    },
    [loadDocsTab, loadObsTab, loadMcpTab, showToast],
  )

  const handleStopStream = () => {
    abortRef.current?.abort()
    abortRef.current = null
    setSending(false)
    setMessages((prev) =>
      prev.map((m) => (m.role === 'assistant' && !m.done ? { ...m, done: true } : m)),
    )
  }

  const handleNewChat = () => {
    abortRef.current?.abort()
    abortRef.current = null
    setSending(false)
    setConversationId(null)
    setMessages([])
  }

  const handleSendQuestion = async (q) => {
    setSending(true)
    const history = messages
      .filter((m) => m.role === 'user' || (m.role === 'assistant' && m.done && !m.isError))
      .slice(-6)
      .map((m) => ({ role: m.role, content: m.content }))

    const stamp = Date.now()
    const userMsg = { id: `${stamp}-u`, role: 'user', content: q }
    const botId = `${stamp}-a`
    const botMsg = {
      id: botId,
      role: 'assistant',
      question: q,
      content: '',
      done: false,
      meta: null,
      citations: [],
      stats: null,
      refused: false,
      isError: false,
      feedback: null,
    }
    setMessages((prev) => [...prev, userMsg, botMsg])

    const hasFilters = filterSource.trim() || filterDateFrom || filterDateTo
    const filters = hasFilters
      ? {
          source: filterSource.trim() || null,
          date_from: filterDateFrom || null,
          date_to: filterDateTo || null,
        }
      : null

    const controller = new AbortController()
    abortRef.current = controller

    try {
      await api.streamChat(
        {
          question: q,
          collection,
          skill,
          top_k: Number(topK),
          mode,
          filters,
          conversation_id: conversationId,
          history,
        },
        {
          signal: controller.signal,
          onMeta: (meta) => {
            setConversationId(meta.conversation_id)
            setMessages((prev) =>
              prev.map((m) => (m.id === botId ? { ...m, meta, refused: meta.refused } : m)),
            )
          },
          onToken: (delta) => {
            setMessages((prev) =>
              prev.map((m) => (m.id === botId ? { ...m, content: m.content + delta } : m)),
            )
          },
          onDone: (data) => {
            const scoreMap = {}
            ;(data.retrieved_chunks || []).forEach((ch) => {
              scoreMap[ch.chunk_id] = ch
            })
            setChunkScores((prev) => ({ ...prev, ...scoreMap }))
            setMessages((prev) =>
              prev.map((m) =>
                m.id === botId
                  ? {
                      ...m,
                      content: data.answer,
                      done: true,
                      refused: data.refused,
                      citations: data.citations || [],
                      stats: data,
                    }
                  : m,
              ),
            )
          },
          onError: (errText) => {
            setMessages((prev) =>
              prev.map((m) =>
                m.id === botId
                  ? { ...m, content: `Error: ${errText}`, done: true, isError: true }
                  : m,
              ),
            )
            showToast(errText, 'error')
          },
        },
      )
    } catch (err) {
      if (err.name !== 'AbortError') {
        setMessages((prev) =>
          prev.map((m) =>
            m.id === botId
              ? { ...m, content: `Request failed: ${err.message}`, done: true, isError: true }
              : m,
          ),
        )
        showToast(err.message, 'error')
      }
    } finally {
      abortRef.current = null
      setSending(false)
    }
  }

  const openChunkObject = (ch) => {
    const scores = []
    if (ch.final_score !== undefined) scores.push({ label: 'Final score', value: ch.final_score })
    if (ch.dense_score !== undefined) scores.push({ label: 'Dense cosine', value: ch.dense_score })
    if (ch.bm25_score !== undefined) scores.push({ label: 'BM25 lexical', value: ch.bm25_score })
    if (ch.rrf_score !== undefined) scores.push({ label: 'RRF fused', value: ch.rrf_score })
    if (ch.rerank_score !== undefined) scores.push({ label: 'Rerank', value: ch.rerank_score })

    setDrawer({
      eyebrow: 'Source passage',
      title: `${ch.source_file} · p.${ch.page}`,
      meta: `${ch.collection} · ${ch.section_heading} · ingested ${ch.ingest_date}`,
      badges: [
        { label: ch.collection, tone: 'cobalt' },
        ...(ch.has_table ? [{ label: 'Contains table', tone: 'warn' }] : []),
      ],
      scores,
      content: ch.content,
      footer: `Chunk ID: ${ch.chunk_id}${ch.token_estimate ? ` · ~${ch.token_estimate} tokens` : ''}`,
    })
  }

  const handleOpenCitation = async (chunkId) => {
    try {
      const ch = await api.getChunk(chunkId)
      const cached = chunkScores[chunkId] || {}
      openChunkObject({ ...ch, ...cached })
    } catch (err) {
      showToast(err.message, 'error')
    }
  }

  const handleInspectTrace = async (traceId) => {
    try {
      const tr = await api.getTraceDetail(traceId)
      const chunkLines = (tr.retrieved_chunks || [])
        .map(
          (c, i) =>
            `#${i + 1} ${c.citation} [${c.section_heading}]\n   dense=${c.dense_score}  bm25=${c.bm25_score}  rrf=${c.rrf_score}  rerank=${c.rerank_score}  final=${c.final_score}`,
        )
        .join('\n\n')
      setDrawer({
        eyebrow: 'Query trace autopsy',
        title: `Trace · ${tr.skill_used}`,
        meta: `${tr.mode} · ${tr.latency_ms} ms · ${tr.input_tokens}/${tr.output_tokens} tok`,
        badges: [
          { label: tr.refused ? 'Refused' : 'Grounded', tone: tr.refused ? 'warn' : 'ok' },
          { label: `${tr.provider} / ${tr.model}`, tone: 'cobalt' },
          { label: tr.collection || 'all' },
        ],
        scores: [
          { label: 'Total latency', value: `${tr.latency_ms} ms` },
          { label: 'TTFT', value: `${tr.ttft_ms} ms` },
          { label: 'Est. cost', value: `$${Number(tr.estimated_cost_usd).toFixed(6)}` },
        ],
        content:
          `Question:\n${tr.question}\n\n` +
          `Rewritten query:\n${tr.rewritten_query || tr.question}\n\n` +
          `Skill routing:\n${tr.skill_reason}\n\n` +
          `Retrieved passages:\n${chunkLines || 'None'}\n\n` +
          `Prompt preview:\n${tr.prompt_preview || ''}`,
        footer: `Trace ID: ${tr.trace_id}`,
      })
    } catch (err) {
      showToast(err.message, 'error')
    }
  }

  const handleFeedback = async (msg, rating, comment) => {
    try {
      await api.submitFeedback({
        trace_id: msg.stats.trace_id,
        rating,
        comment: comment || '',
        question: msg.question,
        answer: msg.content,
        skill_used: msg.meta?.skill_used || '',
        collection: msg.meta?.collection || '',
      })
      setMessages((prev) => prev.map((m) => (m.id === msg.id ? { ...m, feedback: rating } : m)))
      showToast(
        rating === 'up' ? 'Marked helpful — saved to feedback queue' : 'Issue logged for review',
      )
    } catch (err) {
      showToast(err.message, 'error')
    }
  }

  const handleUpload = async (file, targetCol) => {
    setIngestNotice(null)
    setIngestProgress({ stage: 'uploading', progress: 5, filename: file.name })
    try {
      await api.streamIngest(file, targetCol, {
        onProgress: (p) => setIngestProgress(p),
        onDone: (res) => {
          setIngestProgress({ stage: 'done', progress: 100, filename: file.name })
          const isErr = res.status === 'error'
          setIngestNotice({
            isError: isErr,
            text: `[${String(res.status).toUpperCase()}] ${res.source_file}: ${res.message}`,
          })
          showToast(`${res.source_file} (${res.status})`, isErr ? 'error' : 'success')
          loadCore()
          loadDocsTab()
        },
        onError: (errText) => {
          setIngestProgress(null)
          setIngestNotice({ isError: true, text: errText })
          showToast(errText, 'error')
        },
      })
    } catch (err) {
      setIngestProgress(null)
      setIngestNotice({ isError: true, text: err.message })
      showToast(err.message, 'error')
    }
  }

  const handleCreateCollection = async (name, description) => {
    try {
      await api.createCollection(name, description)
      showToast(`Collection "${name}" ready`)
      loadCore()
    } catch (err) {
      showToast(err.message, 'error')
    }
  }

  const handleDeleteCollection = async (name) => {
    try {
      await api.deleteCollection(name)
      if (collection === name) setCollection('all')
      showToast(`Removed collection "${name}"`)
      loadCore()
      loadDocsTab()
    } catch (err) {
      showToast(err.message, 'error')
    }
  }

  const handleDeleteDocument = async (docId) => {
    try {
      await api.deleteDocument(docId)
      showToast('Document removed from index')
      loadCore()
      loadDocsTab()
    } catch (err) {
      showToast(err.message, 'error')
    }
  }

  const handleReloadSkills = async () => {
    setReloadingSkills(true)
    try {
      const res = await api.reloadSkills()
      await loadCore()
      showToast(`Reloaded ${res.count} skill(s)`)
    } catch (err) {
      showToast(err.message, 'error')
    } finally {
      setReloadingSkills(false)
    }
  }

  return (
    <MotionConfig reducedMotion="user">
      <div className="flex h-screen flex-col overflow-hidden bg-paper text-ink">
        {/* Editorial Top Masthead */}
        <header className="relative z-30 shrink-0 border-b border-rule bg-sheet">
          <div className="mx-auto flex max-w-6xl items-center justify-between gap-4 px-4 sm:px-8 h-16">
            {/* Brand */}
            <button
              type="button"
              onClick={() => navigate('chat')}
              className="flex items-center gap-2.5 text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest rounded-md pr-1"
            >
              <BrandMark className="h-7 w-7 shrink-0" />
              <div className="leading-none">
                <div className="font-serif text-lg font-medium tracking-tight text-ink">
                  Tekdi Archive
                </div>
                <div className="mt-0.5 font-mono text-xs text-ink-muted hidden sm:block">
                  RAG · Skills · MCP
                </div>
              </div>
            </button>

            {/* Desktop Hairline Navigation */}
            <nav aria-label="Primary navigation" className="hidden lg:flex items-center gap-1 h-full">
              {NAV_ITEMS.map((item) => {
                const Icon = item.icon
                const active = tab === item.id
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => navigate(item.id)}
                    aria-current={active ? 'page' : undefined}
                    className={`relative flex h-full items-center gap-1.5 px-3 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-forest ${
                      active ? 'text-forest' : 'text-ink-secondary hover:text-ink'
                    }`}
                  >
                    <Icon className="h-3.5 w-3.5 shrink-0" />
                    <span>{item.label}</span>
                    {active && (
                      <motion.span
                        layoutId="nav-active-rule"
                        transition={{ type: 'spring', stiffness: 450, damping: 36 }}
                        className="absolute bottom-0 left-2 right-2 h-0.5 bg-forest"
                      />
                    )}
                  </button>
                )
              })}
            </nav>

            {/* Status Indicator + Mobile Menu Toggle */}
            <div className="flex items-center gap-2.5">
              <div className="hidden sm:flex items-center gap-2 rounded-md border border-rule bg-paper px-2.5 py-1 text-xs">
                <span
                  className={`h-2 w-2 rounded-full ${
                    backendError ? 'bg-danger' : health ? 'bg-forest' : 'bg-terracotta'
                  }`}
                />
                <span className="font-mono text-ink-secondary">
                  {backendError
                    ? 'offline'
                    : health
                    ? `${health.documents_count} docs · ${health.skills_count} skills`
                    : 'syncing…'}
                </span>
                <button
                  type="button"
                  onClick={loadCore}
                  aria-label="Refresh backend status"
                  className="text-ink-muted hover:text-ink transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest rounded"
                >
                  <RefreshIcon className="h-3 w-3" />
                </button>
              </div>

              <button
                type="button"
                onClick={() => setMobileMenuOpen((v) => !v)}
                aria-expanded={mobileMenuOpen}
                aria-label="Toggle navigation menu"
                className="inline-flex lg:hidden rounded-md border border-rule bg-paper p-2 text-ink hover:bg-stone focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
              >
                {mobileMenuOpen ? <XIcon className="h-4 w-4" /> : <MenuIcon className="h-4 w-4" />}
              </button>
            </div>
          </div>

          {/* Mobile Navigation Drawer */}
          <AnimatePresence>
            {mobileMenuOpen && (
              <motion.nav
                initial={{ opacity: 0, height: 0 }}
                animate={{ opacity: 1, height: 'auto' }}
                exit={{ opacity: 0, height: 0 }}
                transition={{ duration: 0.2 }}
                aria-label="Mobile navigation"
                className="overflow-hidden border-t border-rule bg-sheet lg:hidden"
              >
                <div className="grid grid-cols-2 gap-1 p-3 sm:grid-cols-3">
                  {NAV_ITEMS.map((item) => {
                    const Icon = item.icon
                    const active = tab === item.id
                    return (
                      <button
                        key={item.id}
                        type="button"
                        onClick={() => navigate(item.id)}
                        className={`flex items-center gap-2 rounded-md px-3 py-2.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest ${
                          active
                            ? 'bg-forest-soft text-forest'
                            : 'text-ink-secondary hover:bg-stone hover:text-ink'
                        }`}
                      >
                        <Icon className="h-4 w-4 shrink-0" />
                        {item.label}
                      </button>
                    )
                  })}
                </div>
              </motion.nav>
            )}
          </AnimatePresence>
        </header>

        {/* Backend Offline Notice */}
        {backendError && (
          <div className="shrink-0 border-b border-terracotta/30 bg-terracotta-soft px-4 sm:px-8 py-2 text-xs text-ink">
            <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-2">
              <span>
                <strong className="text-terracotta">API unreachable:</strong> Start FastAPI with{' '}
                <code className="rounded bg-sheet px-1.5 py-0.5 font-mono border border-rule">
                  uvicorn app.api.main:app --host 127.0.0.1 --port 8000
                </code>
              </span>
              <button
                type="button"
                onClick={loadCore}
                className="rounded bg-terracotta px-3 py-1 text-xs font-semibold text-sheet hover:opacity-90 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-terracotta"
              >
                Retry
              </button>
            </div>
          </div>
        )}

        {/* Active View Surface */}
        <main className="min-h-0 flex-1 overflow-hidden">
          <AnimatePresence mode="wait">
            <motion.div
              key={tab}
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              transition={{ duration: 0.16 }}
              className="h-full"
            >
              {tab === 'chat' && (
                <ChatView
                  health={health}
                  collections={collections}
                  skills={skills}
                  collection={collection}
                  setCollection={setCollection}
                  skill={skill}
                  setSkill={setSkill}
                  mode={mode}
                  setMode={setMode}
                  topK={topK}
                  setTopK={setTopK}
                  filterSource={filterSource}
                  setFilterSource={setFilterSource}
                  filterDateFrom={filterDateFrom}
                  setFilterDateFrom={setFilterDateFrom}
                  filterDateTo={filterDateTo}
                  setFilterDateTo={setFilterDateTo}
                  messages={messages}
                  sending={sending}
                  onSend={handleSendQuestion}
                  onStop={handleStopStream}
                  onNewChat={handleNewChat}
                  onOpenCitation={handleOpenCitation}
                  onSubmitFeedback={handleFeedback}
                  onNavigate={navigate}
                />
              )}
              {tab === 'search' && (
                <SearchLabView
                  collections={collections}
                  onOpenChunk={openChunkObject}
                  showToast={showToast}
                />
              )}
              {tab === 'documents' && (
                <DocumentsView
                  collections={collections}
                  documents={documents}
                  onUpload={handleUpload}
                  ingestProgress={ingestProgress}
                  ingestNotice={ingestNotice}
                  onCreateCollection={handleCreateCollection}
                  onDeleteCollection={handleDeleteCollection}
                  onDeleteDocument={handleDeleteDocument}
                  onRefresh={loadDocsTab}
                />
              )}
              {tab === 'skills' && (
                <SkillsView
                  skills={skills}
                  onReload={handleReloadSkills}
                  reloading={reloadingSkills}
                />
              )}
              {tab === 'observability' && (
                <ObservabilityView
                  traces={traces}
                  feedback={feedback}
                  onInspectTrace={handleInspectTrace}
                  onRefresh={loadObsTab}
                />
              )}
              {tab === 'mcp' && (
                <McpEvalView
                  mcpData={mcpData}
                  evalData={evalData}
                  configSummary={configSummary}
                  onCopyToast={showToast}
                />
              )}
            </motion.div>
          </AnimatePresence>
        </main>

        <SlideDrawer drawer={drawer} onClose={() => setDrawer(null)} />
        <Toast toast={toast} onDismiss={() => setToast(null)} />
      </div>
    </MotionConfig>
  )
}
