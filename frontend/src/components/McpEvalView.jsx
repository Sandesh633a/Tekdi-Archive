import { motion } from 'motion/react'
import { useState } from 'react'
import heroLibraryVideo from '../assets/media/hero-library.mp4'
import heroLibraryPoster from '../assets/media/hero-library-poster.jpg'
import mcpNetworkImg from '../assets/media/mcp-network.jpg'
import AmbientVideoHero from './AmbientVideoHero.jsx'
import { CheckIcon, CopyIcon, TerminalIcon } from './Icons.jsx'

const METRIC_GUIDES = [
  {
    key: 'correctness',
    label: 'Correctness',
    explain: 'Share of test answers containing the required verified facts.',
    bar: 'bg-forest',
  },
  {
    key: 'citation_accuracy',
    label: 'Citation accuracy',
    explain: 'How often every cited filename & page actually matches the gold source.',
    bar: 'bg-cobalt',
  },
  {
    key: 'refusal_rate',
    label: 'Refusal precision',
    explain: 'How reliably the system declines questions with no supporting evidence.',
    bar: 'bg-terracotta',
  },
]

export default function McpEvalView({ mcpData, evalData, configSummary, onCopyToast }) {
  const [activeClient, setActiveClient] = useState('claude')
  const [copiedKey, setCopiedKey] = useState(null)

  const handleCopy = async (key, text) => {
    try {
      await navigator.clipboard.writeText(text)
      setCopiedKey(key)
      onCopyToast?.('Copied snippet to clipboard')
      setTimeout(() => setCopiedKey(null), 1600)
    } catch {
      onCopyToast?.('Clipboard permission unavailable', 'error')
    }
  }

  const clientTabs = mcpData
    ? [
        {
          key: 'claude',
          label: 'Claude Desktop',
          subtitle: 'stdio transport · claude_desktop_config.json',
          code: JSON.stringify(mcpData.clients.claude_desktop, null, 2),
        },
        {
          key: 'cursor',
          label: 'Cursor',
          subtitle: 'Streamable HTTP transport · Bearer token auth',
          code: JSON.stringify(mcpData.clients.cursor_http, null, 2),
        },
        {
          key: 'vscode',
          label: 'VS Code',
          subtitle: 'stdio transport · .vscode/mcp.json',
          code: JSON.stringify(mcpData.clients.vscode_mcp, null, 2),
        },
        {
          key: 'inspector',
          label: 'MCP Inspector',
          subtitle: 'CLI interactive verification',
          code: mcpData.clients.mcp_inspector_cli,
        },
      ]
    : []

  const selectedClient = clientTabs.find((c) => c.key === activeClient) || clientTabs[0] || null
  const ablation = evalData?.available ? evalData.report.ablation || [] : []

  return (
    <div className="h-full overflow-y-auto">
      <div className="mx-auto max-w-6xl px-4 sm:px-8 py-6 sm:py-8 space-y-8">
        {/* Ambient Open-Volume Video Hero */}
        <AmbientVideoHero
          videoSrc={heroLibraryVideo}
          posterSrc={heroLibraryPoster}
          alt="Open academic reference books spread across a sunlit research table"
          label="Open volumes · 720p"
          scrim="archive"
          contentClassName="px-6 py-8 sm:px-10 sm:py-12"
        >
          <div className="max-w-2xl space-y-3.5 text-paper">
            <p className="font-mono text-xs text-paper/80">Protocol &amp; verified benchmarks</p>
            <h1 className="font-serif text-3xl sm:text-5xl font-medium leading-tight">
              MCP server &amp; <em className="italic font-normal text-paper/90">ablation bench</em>
            </h1>
            <p className="text-sm text-paper/85 leading-relaxed">
              Connect external AI assistants (Claude Desktop, Cursor, VS Code) to this exact same
              hybrid index over stdio or authenticated HTTP—backed by measurable quality benchmarks.
            </p>
            {mcpData && (
              <div className="flex flex-wrap gap-6 pt-2 font-mono text-xs text-paper/85 border-t border-paper/20">
                <span>
                  <strong className="text-paper text-base font-serif mr-1">
                    {mcpData.tools?.length || 0}
                  </strong>
                  tools
                </span>
                <span>
                  <strong className="text-paper text-base font-serif mr-1">
                    {mcpData.prompts?.length || 0}
                  </strong>
                  prompts
                </span>
                <span>
                  <strong className="text-paper text-base font-serif mr-1">
                    {mcpData.resources_count || 0}
                  </strong>
                  resources
                </span>
              </div>
            )}
          </div>
        </AmbientVideoHero>

        {/* Evaluation Ablation Section */}
        <section className="rounded-xl border border-rule bg-sheet p-5 sm:p-6 space-y-5 shadow-xs">
          <div className="flex flex-wrap items-start justify-between gap-3 border-b border-rule pb-4">
            <div>
              <h2 className="font-serif text-2xl font-medium text-ink">Evaluation ablation study</h2>
              <p className="mt-0.5 font-mono text-xs text-ink-muted">
                {evalData?.available
                  ? `${evalData.report.question_set} · ${evalData.report.total_questions} questions · k=${evalData.report.top_k} · ${evalData.report.provider}`
                  : 'Run python -m app.eval.run_eval to populate metrics'}
              </p>
            </div>
            {evalData?.available && (
              <span className="rounded border border-forest/25 bg-forest-soft px-2.5 py-1 text-xs font-medium text-forest">
                Verified benchmark
              </span>
            )}
          </div>

          {ablation.length > 0 && (
            <>
              <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
                {METRIC_GUIDES.map((metric) => (
                  <div
                    key={metric.key}
                    className="rounded-lg border border-rule bg-paper p-4 space-y-3"
                  >
                    <div>
                      <div className="text-xs font-semibold text-ink">{metric.label}</div>
                      <p className="mt-0.5 text-xs text-ink-muted leading-snug">{metric.explain}</p>
                    </div>
                    {ablation.map((row) => (
                      <div key={row.mode} className="space-y-1">
                        <div className="flex justify-between font-mono text-xs tabular-nums">
                          <span className="text-ink-secondary">{row.mode}</span>
                          <span className="font-semibold text-ink">
                            {(row[metric.key] * 100).toFixed(1)}%
                          </span>
                        </div>
                        <div className="h-2 overflow-hidden rounded-sm bg-stone">
                          <motion.div
                            initial={{ width: 0 }}
                            whileInView={{ width: `${Math.max(2, row[metric.key] * 100)}%` }}
                            viewport={{ once: true }}
                            transition={{ duration: 0.6, ease: 'easeOut' }}
                            className={`h-full rounded-sm ${metric.bar}`}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                ))}
              </div>

              <div className="overflow-x-auto">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-rule bg-stone/50 text-ink-secondary">
                      <th className="px-3 py-2.5 font-semibold">Mode</th>
                      <th className="px-2.5 py-2.5 font-semibold text-right">Recall@K</th>
                      <th className="px-2.5 py-2.5 font-semibold text-right">MRR</th>
                      <th className="px-2.5 py-2.5 font-semibold text-right">Correctness</th>
                      <th className="px-2.5 py-2.5 font-semibold text-right">Faithfulness</th>
                      <th className="px-2.5 py-2.5 font-semibold text-right">Citation acc.</th>
                      <th className="px-2.5 py-2.5 font-semibold text-right">Refusal rate</th>
                      <th className="px-2.5 py-2.5 font-semibold text-right">p50 ms</th>
                      <th className="px-2.5 py-2.5 font-semibold text-right">p95 ms</th>
                      <th className="px-3 py-2.5 font-semibold text-right">Avg cost</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-rule font-mono tabular-nums">
                    {ablation.map((r) => (
                      <tr key={r.mode} className="hover:bg-paper">
                        <td className="px-3 py-2.5 font-semibold text-ink">{r.mode}</td>
                        <td className="px-2.5 py-2.5 text-right">{r.recall_at_k.toFixed(3)}</td>
                        <td className="px-2.5 py-2.5 text-right">{r.mrr.toFixed(3)}</td>
                        <td className="px-2.5 py-2.5 text-right font-semibold text-ink">
                          {r.correctness.toFixed(3)}
                        </td>
                        <td className="px-2.5 py-2.5 text-right">{r.faithfulness.toFixed(3)}</td>
                        <td className="px-2.5 py-2.5 text-right">
                          {r.citation_accuracy.toFixed(3)}
                        </td>
                        <td className="px-2.5 py-2.5 text-right font-semibold text-forest">
                          {r.refusal_rate.toFixed(3)}
                        </td>
                        <td className="px-2.5 py-2.5 text-right text-ink-secondary">
                          {r.latency_p50_ms.toFixed(1)}
                        </td>
                        <td className="px-2.5 py-2.5 text-right text-ink-secondary">
                          {r.latency_p95_ms.toFixed(1)}
                        </td>
                        <td className="px-3 py-2.5 text-right text-ink-muted">
                          ${r.avg_cost_usd.toFixed(6)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </>
          )}
        </section>

        {/* Architectural Quick-Connect Visual Split */}
        <section className="grid grid-cols-1 gap-6 overflow-hidden rounded-xl border border-rule bg-sheet lg:grid-cols-12 shadow-xs">
          <div className="lg:col-span-5 min-h-[200px] bg-stone overflow-hidden">
            <img
              src={mcpNetworkImg}
              alt="Sunlit limestone geometric arches symbolizing interconnected AI channels"
              loading="lazy"
              className="h-full w-full object-cover object-center"
            />
          </div>
          <div className="lg:col-span-7 p-6 sm:p-8 flex flex-col justify-center space-y-4">
            <div>
              <p className="font-mono text-xs text-cobalt">30-second setup</p>
              <h2 className="font-serif text-2xl font-medium text-ink">
                Connect your editor or desktop assistant
              </h2>
            </div>
            <ol className="space-y-2.5 text-xs text-ink-secondary">
              <li className="flex items-start gap-3">
                <span className="font-mono text-forest font-semibold shrink-0">01</span>
                <span>Pick your client tab below (Claude Desktop, Cursor, VS Code, or Inspector).</span>
              </li>
              <li className="flex items-start gap-3">
                <span className="font-mono text-forest font-semibold shrink-0">02</span>
                <span>Copy the pre-filled JSON snippet into your local MCP configuration file.</span>
              </li>
              <li className="flex items-start gap-3">
                <span className="font-mono text-forest font-semibold shrink-0">03</span>
                <span>Ask questions inside your tool—citations and refusal rules stay identical.</span>
              </li>
            </ol>
          </div>
        </section>

        {/* Tabbed MCP Client Config Workstation */}
        {selectedClient && (
          <section className="rounded-xl border border-rule bg-sheet overflow-hidden shadow-xs">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-rule px-5 py-3.5 bg-stone/40">
              <div className="flex items-center gap-2 text-sm font-semibold text-ink">
                <TerminalIcon className="h-4 w-4 text-cobalt" />
                Client connection snippets
              </div>
              <div className="flex flex-wrap gap-1">
                {clientTabs.map((ct) => (
                  <button
                    key={ct.key}
                    type="button"
                    onClick={() => setActiveClient(ct.key)}
                    className={`rounded-md px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest ${
                      activeClient === ct.key
                        ? 'bg-ink text-paper'
                        : 'text-ink-secondary hover:bg-stone hover:text-ink'
                    }`}
                  >
                    {ct.label}
                  </button>
                ))}
              </div>
            </div>

            <div className="p-5 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="font-mono text-xs text-ink-muted">{selectedClient.subtitle}</p>
                <button
                  type="button"
                  onClick={() => handleCopy(selectedClient.key, selectedClient.code)}
                  className="inline-flex items-center gap-1.5 rounded-md border border-rule bg-paper px-3 py-1.5 text-xs font-medium text-ink hover:border-rule-strong transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest"
                >
                  {copiedKey === selectedClient.key ? (
                    <CheckIcon className="h-3.5 w-3.5 text-forest" />
                  ) : (
                    <CopyIcon className="h-3.5 w-3.5" />
                  )}
                  {copiedKey === selectedClient.key ? 'Copied' : 'Copy snippet'}
                </button>
              </div>
              <pre className="overflow-x-auto rounded-lg bg-ink p-4 font-mono text-xs leading-relaxed text-paper">
                {selectedClient.code}
              </pre>
            </div>
          </section>
        )}

        {/* Tool Schemas + Live Runtime Config Split */}
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          {mcpData?.tools?.length > 0 && (
            <section className="lg:col-span-7 rounded-xl border border-rule bg-sheet p-5 space-y-3 shadow-xs">
              <h2 className="font-serif text-xl font-medium text-ink">Exposed MCP tools</h2>
              <div className="divide-y divide-rule border-t border-rule">
                {mcpData.tools.map((t) => (
                  <details key={t.name} className="py-3 text-xs group">
                    <summary className="flex cursor-pointer items-center justify-between gap-2 font-medium text-ink focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-forest rounded">
                      <span className="font-mono font-semibold text-cobalt">{t.name}</span>
                      {t.name === 'ingest_document' && (
                        <span className="rounded border border-terracotta/30 bg-terracotta-soft px-2 py-0.5 text-xs text-terracotta">
                          Bearer auth
                        </span>
                      )}
                    </summary>
                    <p className="mt-2 leading-relaxed text-ink-secondary">{t.description}</p>
                    <pre className="mt-2.5 overflow-x-auto rounded-md bg-ink p-3 font-mono text-xs text-paper">
                      {JSON.stringify(t.inputSchema, null, 2)}
                    </pre>
                  </details>
                ))}
              </div>
            </section>
          )}

          {configSummary && (
            <section className="lg:col-span-5 rounded-xl border border-rule bg-sheet p-5 space-y-3 shadow-xs">
              <div className="space-y-0.5">
                <h2 className="font-serif text-xl font-medium text-ink">Runtime configuration</h2>
                <p className="font-mono text-xs text-ink-muted">GET /api/config/summary</p>
              </div>
              <dl className="divide-y divide-rule border-t border-rule text-xs">
                <div className="flex justify-between gap-3 py-2.5">
                  <dt className="text-ink-muted">Chunk size / overlap</dt>
                  <dd className="font-mono font-medium text-ink">
                    {configSummary.ingestion?.chunk_size} / {configSummary.ingestion?.chunk_overlap}
                  </dd>
                </div>
                <div className="flex justify-between gap-3 py-2.5">
                  <dt className="text-ink-muted">RRF smoothing (k)</dt>
                  <dd className="font-mono font-medium text-ink">
                    {configSummary.retrieval?.rrf_k} ({configSummary.retrieval?.dense_weight}/
                    {configSummary.retrieval?.bm25_weight})
                  </dd>
                </div>
                <div className="flex justify-between gap-3 py-2.5">
                  <dt className="text-ink-muted">Embeddings</dt>
                  <dd className="font-mono font-medium text-ink">
                    {configSummary.retrieval?.embedding_provider}
                  </dd>
                </div>
                <div className="flex justify-between gap-3 py-2.5">
                  <dt className="text-ink-muted">Reranker</dt>
                  <dd className="font-mono font-medium text-ink">
                    {configSummary.retrieval?.reranker_provider}
                  </dd>
                </div>
                <div className="flex justify-between gap-3 py-2.5">
                  <dt className="text-ink-muted">Min evidence score</dt>
                  <dd className="font-mono font-medium text-forest">
                    {configSummary.retrieval?.min_evidence_score}
                  </dd>
                </div>
                <div className="flex justify-between gap-3 py-2.5">
                  <dt className="text-ink-muted">Generator</dt>
                  <dd className="font-mono font-medium text-ink">
                    {configSummary.generation?.provider} · {configSummary.generation?.model}
                  </dd>
                </div>
                <div className="flex justify-between gap-3 py-2.5">
                  <dt className="text-ink-muted">MCP HTTP path</dt>
                  <dd className="font-mono font-medium text-cobalt">
                    {configSummary.mcp?.http_path} (auth:{' '}
                    {configSummary.mcp?.require_auth ? 'on' : 'off'})
                  </dd>
                </div>
                <div className="flex justify-between gap-3 py-2.5">
                  <dt className="text-ink-muted">Formats</dt>
                  <dd className="font-mono text-ink-secondary text-right">
                    {(configSummary.supported_extensions || []).join(' ')}
                  </dd>
                </div>
              </dl>
            </section>
          )}
        </div>
      </div>
    </div>
  )
}
