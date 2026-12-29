import { motion } from 'motion/react'
import { useRef, useState } from 'react'
import archivePapersVideo from '../assets/media/archive-papers.mp4'
import archivePapersPoster from '../assets/media/archive-papers-poster.jpg'
import corpusDocumentsImg from '../assets/media/corpus-documents.jpg'
import AmbientVideoHero from './AmbientVideoHero.jsx'
import {
  CheckIcon,
  PlusIcon,
  RefreshIcon,
  SearchIcon,
  TrashIcon,
  UploadIcon,
} from './Icons.jsx'

const STAGES = ['uploading', 'hashing', 'parsing', 'chunking', 'embedding', 'indexing', 'done']

const FORMAT_SPECS = [
  { key: 'pdf', label: 'PDF', note: 'Reading order & tables' },
  { key: 'docx', label: 'DOCX', note: 'Headings & paragraphs' },
  { key: 'md', label: 'MD', note: 'Sections & tables' },
  { key: 'html', label: 'HTML', note: 'Clean prose extraction' },
  { key: 'txt', label: 'TXT', note: 'UTF-8 plain text' },
]

export default function DocumentsView({
  collections,
  documents,
  onUpload,
  ingestProgress,
  ingestNotice,
  onCreateCollection,
  onDeleteCollection,
  onDeleteDocument,
  onRefresh,
}) {
  const [uploadCol, setUploadCol] = useState('default')
  const [dragActive, setDragActive] = useState(false)
  const [newColName, setNewColName] = useState('')
  const [newColDesc, setNewColDesc] = useState('')
  const [docSearch, setDocSearch] = useState('')
  const [docColFilter, setDocColFilter] = useState('all')
  const [confirmDocId, setConfirmDocId] = useState(null)
  const [confirmColName, setConfirmColName] = useState(null)
  const fileInputRef = useRef(null)

  const filteredDocs = documents.filter((d) => {
    if (docColFilter !== 'all' && d.collection !== docColFilter) return false
    if (docSearch.trim() && !d.source_file.toLowerCase().includes(docSearch.trim().toLowerCase())) {
      return false
    }
    return true
  })

  const totalPages = documents.reduce((acc, d) => acc + Number(d.page_count || 0), 0)
  const totalChunks = documents.reduce((acc, d) => acc + Number(d.chunk_count || 0), 0)

  const formatCounts = documents.reduce((acc, d) => {
    const ext = String(d.file_type || '')
      .toLowerCase()
      .replace(/^\./, '')
    const normalized = ext === 'markdown' ? 'md' : ext === 'htm' ? 'html' : ext
    acc[normalized] = (acc[normalized] || 0) + 1
    return acc
  }, {})

  const handleFile = (file) => {
    if (!file) return
    onUpload(file, uploadCol.trim() || 'default')
    if (fileInputRef.current) fileInputRef.current.value = ''
  }

  const submitCollection = async (e) => {
    e.preventDefault()
    if (!newColName.trim()) return
    await onCreateCollection(newColName.trim(), newColDesc.trim())
    setNewColName('')
    setNewColDesc('')
  }

  const activeStageIdx = ingestProgress ? STAGES.indexOf(ingestProgress.stage) : -1

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-6xl px-4 sm:px-8 py-6 sm:py-8 space-y-8">
        {/* Ambient Video Banner with Live Corpus Counts */}
        <AmbientVideoHero
          videoSrc={archivePapersVideo}
          posterSrc={archivePapersPoster}
          alt="Archivist flipping through thick tabbed document stacks on a work table"
          label="Document desk · 720p"
          scrim="bottom"
          contentClassName="px-6 py-8 sm:px-10 sm:py-12"
        >
          <div className="flex flex-wrap items-end justify-between gap-6 text-paper">
            <div className="max-w-xl space-y-2.5">
              <p className="font-mono text-xs text-paper/80">Incremental index · SHA-256 deduplication</p>
              <h1 className="font-serif text-3xl sm:text-5xl font-medium leading-tight">
                Corpus archive
              </h1>
              <p className="text-sm text-paper/85 leading-relaxed">
                Upload company policies, engineering specs, and notes once. Re-uploading an unchanged
                file skips extra work; edited files cleanly replace old chunks.
              </p>
            </div>
            <div className="flex flex-wrap items-center gap-6 sm:gap-8 text-xs pb-1">
              <div>
                <div className="font-serif text-3xl sm:text-4xl leading-none tabular-nums">
                  {documents.length}
                </div>
                <div className="mt-1 text-paper/80">Documents</div>
              </div>
              <div>
                <div className="font-serif text-3xl sm:text-4xl leading-none tabular-nums">
                  {totalPages}
                </div>
                <div className="mt-1 text-paper/80">Pages</div>
              </div>
              <div>
                <div className="font-serif text-3xl sm:text-4xl leading-none tabular-nums">
                  {totalChunks}
                </div>
                <div className="mt-1 text-paper/80">Chunks</div>
              </div>
            </div>
          </div>
        </AmbientVideoHero>

        {/* Live Supported Format Strip */}
        <section className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
          {FORMAT_SPECS.map((fmt) => (
            <div
              key={fmt.key}
              className="rounded-lg border border-rule bg-sheet px-4 py-3 flex flex-col justify-between"
            >
              <div className="flex items-center justify-between">
                <span className="font-mono text-xs font-semibold text-ink">{fmt.label}</span>
                <span className="font-mono text-xs text-forest tabular-nums">
                  {formatCounts[fmt.key] || 0}
                </span>
              </div>
              <span className="mt-1 text-xs text-ink-muted">{fmt.note}</span>
            </div>
          ))}
          <button
            type="button"
            onClick={onRefresh}
            className="rounded-lg border border-rule bg-stone/60 px-4 py-3 flex flex-col items-start justify-center gap-1 text-left hover:border-forest hover:bg-forest-soft/50 transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
          >
            <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-forest">
              <RefreshIcon className="h-3.5 w-3.5" />
              Refresh ledger
            </span>
            <span className="text-xs text-ink-muted">Sync live counts</span>
          </button>
        </section>

        {/* Upload Dropzone + Collections Split */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <section className="lg:col-span-7 rounded-xl border border-rule bg-sheet p-5 sm:p-6 space-y-4 shadow-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="font-serif text-xl font-medium text-ink">Ingest a document</h2>
                <p className="text-xs text-ink-muted">
                  Live streaming progress shows every step from hashing to vector indexing.
                </p>
              </div>
              <label className="inline-flex items-center gap-2 text-xs text-ink-muted">
                <span>Collection</span>
                <input
                  type="text"
                  list="archive-collections"
                  value={uploadCol}
                  onChange={(e) => setUploadCol(e.target.value)}
                  placeholder="default"
                  className="w-36 rounded-md border border-rule bg-paper px-2.5 py-1 text-xs font-medium text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
                />
                <datalist id="archive-collections">
                  {collections.map((c) => (
                    <option key={c.name} value={c.name} />
                  ))}
                </datalist>
              </label>
            </div>

            <div
              onDragOver={(e) => {
                e.preventDefault()
                setDragActive(true)
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={(e) => {
                e.preventDefault()
                setDragActive(false)
                handleFile(e.dataTransfer.files?.[0])
              }}
            >
              <input
                ref={fileInputRef}
                id="document-upload-input"
                type="file"
                accept=".pdf,.docx,.md,.markdown,.html,.htm,.txt"
                className="sr-only"
                onChange={(e) => handleFile(e.target.files?.[0])}
              />
              <button
                type="button"
                onClick={() => fileInputRef.current?.click()}
                className={`flex w-full flex-col items-center justify-center rounded-lg border-2 border-dashed px-6 py-10 text-center transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest focus-visible:ring-offset-2 ${
                  dragActive
                    ? 'border-forest bg-forest-soft'
                    : 'border-rule-strong bg-paper hover:border-forest hover:bg-forest-soft/40'
                }`}
              >
                <div className="mb-3 grid h-11 w-11 place-items-center rounded-md border border-rule bg-sheet text-forest">
                  <UploadIcon className="h-5 w-5" />
                </div>
                <span className="text-sm font-semibold text-ink">
                  Drop a file here, or{' '}
                  <span className="text-forest underline underline-offset-2">browse disk</span>
                </span>
                <span className="mt-1 font-mono text-xs text-ink-muted">
                  PDF · DOCX · MD · HTML · TXT
                </span>
              </button>
            </div>

            {ingestProgress && (
              <div className="space-y-2.5 rounded-md border border-rule bg-paper p-3.5">
                <div className="flex items-center justify-between text-xs">
                  <span className="font-medium text-ink capitalize">{ingestProgress.stage}</span>
                  <span className="font-mono text-ink-muted tabular-nums">
                    {ingestProgress.progress}%
                  </span>
                </div>
                <div className="h-1.5 overflow-hidden rounded-full bg-stone">
                  <div
                    className="h-full rounded-full bg-forest transition-[width] duration-300"
                    style={{ width: `${ingestProgress.progress}%` }}
                  />
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {STAGES.map((st, idx) => (
                    <span
                      key={st}
                      className={`inline-flex items-center gap-1 rounded px-2 py-0.5 font-mono text-xs ${
                        idx <= activeStageIdx
                          ? 'bg-forest-soft text-forest'
                          : 'border border-rule bg-sheet text-ink-muted'
                      }`}
                    >
                      {idx < activeStageIdx && <CheckIcon className="h-3 w-3" />}
                      {st}
                    </span>
                  ))}
                </div>
              </div>
            )}

            {ingestNotice && (
              <motion.div
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                className={`rounded-md border px-3.5 py-2.5 text-xs font-medium ${
                  ingestNotice.isError
                    ? 'border-danger/30 bg-danger-soft text-danger'
                    : 'border-forest/25 bg-forest-soft text-forest'
                }`}
              >
                {ingestNotice.text}
              </motion.div>
            )}
          </section>

          {/* Named Collections + Editorial Binder Photograph */}
          <section className="lg:col-span-5 flex flex-col gap-5">
            <div className="overflow-hidden rounded-xl border border-rule bg-stone aspect-[16/7] hidden sm:block">
              <img
                src={corpusDocumentsImg}
                alt="Overhead flat-lay of linen-bound archival folders and technical binders"
                loading="lazy"
                className="h-full w-full object-cover object-center"
              />
            </div>

            <div className="rounded-xl border border-rule bg-sheet p-5 sm:p-6 space-y-4 flex-1 shadow-xs">
              <div className="flex items-center justify-between">
                <h2 className="font-serif text-xl font-medium text-ink">Collections</h2>
                <span className="font-mono text-xs text-ink-muted">
                  {collections.length} namespaces
                </span>
              </div>

              <form onSubmit={submitCollection} className="space-y-2">
                <div className="flex gap-2">
                  <input
                    type="text"
                    value={newColName}
                    onChange={(e) => setNewColName(e.target.value)}
                    placeholder="New collection name"
                    required
                    className="flex-1 rounded-md border border-rule bg-paper px-3 py-1.5 text-xs text-ink placeholder:text-ink-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
                  />
                  <button
                    type="submit"
                    className="inline-flex items-center gap-1 rounded-md bg-forest px-3 py-1.5 text-xs font-semibold text-sheet hover:bg-forest-hover transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
                  >
                    <PlusIcon className="h-3.5 w-3.5" />
                    Add
                  </button>
                </div>
                <input
                  type="text"
                  value={newColDesc}
                  onChange={(e) => setNewColDesc(e.target.value)}
                  placeholder="Optional description (e.g. HR policies)"
                  className="w-full rounded-md border border-rule bg-paper px-3 py-1.5 text-xs text-ink placeholder:text-ink-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
                />
              </form>

              <div className="divide-y divide-rule border-t border-rule max-h-52 overflow-y-auto">
                {collections.map((c) => (
                  <div key={c.name} className="flex items-center justify-between gap-2 py-2.5">
                    <div className="min-w-0">
                      <div className="font-mono text-xs font-semibold text-ink">{c.name}</div>
                      <div className="text-xs text-ink-muted truncate">
                        {c.document_count} docs · {c.chunk_count} chunks
                        {c.description ? ` · ${c.description}` : ''}
                      </div>
                    </div>
                    {c.name === 'default' ? (
                      <span className="font-mono text-xs text-ink-muted">core</span>
                    ) : confirmColName === c.name ? (
                      <div className="flex items-center gap-1 shrink-0">
                        <button
                          type="button"
                          onClick={() => {
                            onDeleteCollection(c.name)
                            setConfirmColName(null)
                          }}
                          className="rounded bg-danger px-2 py-1 text-xs font-medium text-sheet focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-danger"
                        >
                          Confirm
                        </button>
                        <button
                          type="button"
                          onClick={() => setConfirmColName(null)}
                          className="rounded px-1.5 py-1 text-xs text-ink-muted hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
                        >
                          No
                        </button>
                      </div>
                    ) : (
                      <button
                        type="button"
                        onClick={() => setConfirmColName(c.name)}
                        className="rounded px-2 py-1 text-xs font-medium text-danger hover:bg-danger-soft transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-danger"
                      >
                        Remove
                      </button>
                    )}
                  </div>
                ))}
              </div>
            </div>
          </section>
        </div>

        {/* Typographic Document Ledger */}
        <section className="rounded-xl border border-rule bg-sheet overflow-hidden shadow-xs">
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-rule px-5 py-4">
            <h2 className="font-serif text-xl font-medium text-ink">
              Indexed ledger{' '}
              <span className="font-mono text-xs text-ink-muted">({filteredDocs.length})</span>
            </h2>
            <div className="flex flex-wrap items-center gap-2">
              <div className="relative">
                <SearchIcon className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-ink-muted" />
                <input
                  type="text"
                  value={docSearch}
                  onChange={(e) => setDocSearch(e.target.value)}
                  placeholder="Filter filenames…"
                  className="rounded-md border border-rule bg-paper py-1.5 pl-8 pr-3 text-xs text-ink placeholder:text-ink-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
                />
              </div>
              <select
                value={docColFilter}
                onChange={(e) => setDocColFilter(e.target.value)}
                aria-label="Filter documents by collection"
                className="rounded-md border border-rule bg-paper px-2.5 py-1.5 text-xs text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
              >
                <option value="all">All collections</option>
                {collections.map((c) => (
                  <option key={c.name} value={c.name}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-rule bg-stone/50 text-ink-secondary">
                  <th className="px-5 py-3 font-semibold">Source file</th>
                  <th className="px-3 py-3 font-semibold">Format</th>
                  <th className="px-3 py-3 font-semibold">Collection</th>
                  <th className="px-3 py-3 font-semibold text-right">Pages</th>
                  <th className="px-3 py-3 font-semibold text-right">Chunks</th>
                  <th className="px-3 py-3 font-semibold">Ingest date</th>
                  <th className="px-5 py-3 font-semibold text-right">Action</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-rule">
                {filteredDocs.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="px-5 py-10 text-center text-ink-muted">
                      No matching documents indexed yet.
                    </td>
                  </tr>
                ) : (
                  filteredDocs.map((d) => (
                    <tr key={d.doc_id} className="hover:bg-paper transition-colors">
                      <td className="px-5 py-3 font-medium text-ink">{d.source_file}</td>
                      <td className="px-3 py-3">
                        <span className="rounded bg-stone px-1.5 py-0.5 font-mono text-xs text-ink-secondary">
                          {d.file_type}
                        </span>
                      </td>
                      <td className="px-3 py-3 font-mono text-cobalt">{d.collection}</td>
                      <td className="px-3 py-3 text-right font-mono tabular-nums">{d.page_count}</td>
                      <td className="px-3 py-3 text-right font-mono tabular-nums">{d.chunk_count}</td>
                      <td className="px-3 py-3 font-mono text-ink-muted tabular-nums">
                        {d.ingest_date}
                      </td>
                      <td className="px-5 py-3 text-right">
                        {confirmDocId === d.doc_id ? (
                          <span className="inline-flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => {
                                onDeleteDocument(d.doc_id)
                                setConfirmDocId(null)
                              }}
                              className="rounded bg-danger px-2 py-1 text-xs font-medium text-sheet focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-danger"
                            >
                              Delete
                            </button>
                            <button
                              type="button"
                              onClick={() => setConfirmDocId(null)}
                              className="px-1.5 py-1 text-xs text-ink-muted hover:text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest rounded"
                            >
                              Cancel
                            </button>
                          </span>
                        ) : (
                          <button
                            type="button"
                            onClick={() => setConfirmDocId(d.doc_id)}
                            className="inline-flex items-center gap-1 rounded px-2 py-1 font-medium text-danger hover:bg-danger-soft transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-danger"
                          >
                            <TrashIcon className="h-3.5 w-3.5" />
                            Delete
                          </button>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  )
}
