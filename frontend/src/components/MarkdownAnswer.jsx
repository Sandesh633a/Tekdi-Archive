import { Fragment } from 'react'

function renderInline(text, citeByLabel, onCiteClick, keyPrefix) {
  const parts = String(text || '').split(
    /(\[[^\]\n]+,\s*p\.\d+\]|\*\*[^*]+\*\*|`[^`]+`|\*[^*\n]+\*)/g,
  )
  return parts.map((part, i) => {
    const key = `${keyPrefix}-${i}`
    if (/^\[[^\]\n]+,\s*p\.\d+\]$/.test(part)) {
      const cit = citeByLabel[part]
      if (cit?.chunk_id) {
        return (
          <button
            key={key}
            type="button"
            onClick={() => onCiteClick(cit.chunk_id)}
            title={`Inspect source chunk from ${cit.source_file}, page ${cit.page}`}
            className="mx-0.5 inline-flex items-baseline rounded border border-terracotta/30 bg-terracotta-soft px-1.5 py-0.5 font-mono text-xs font-medium text-terracotta hover:border-terracotta hover:bg-terracotta hover:text-sheet transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-terracotta"
          >
            {part}
          </button>
        )
      }
      return (
        <span
          key={key}
          className="mx-0.5 inline-flex items-baseline rounded bg-stone px-1.5 py-0.5 font-mono text-xs text-ink-secondary"
        >
          {part}
        </span>
      )
    }
    if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
      return (
        <strong key={key} className="font-semibold text-ink">
          {part.slice(2, -2)}
        </strong>
      )
    }
    if (part.startsWith('`') && part.endsWith('`') && part.length > 2) {
      return (
        <code
          key={key}
          className="rounded border border-rule bg-stone px-1.5 py-0.5 font-mono text-xs text-cobalt"
        >
          {part.slice(1, -1)}
        </code>
      )
    }
    if (part.startsWith('*') && part.endsWith('*') && part.length > 2) {
      return (
        <em key={key} className="italic text-ink-secondary">
          {part.slice(1, -1)}
        </em>
      )
    }
    return <Fragment key={key}>{part}</Fragment>
  })
}

export default function MarkdownAnswer({ text, citations = [], onCiteClick }) {
  const citeByLabel = {}
  citations.forEach((c) => {
    citeByLabel[c.citation] = c
  })

  const lines = String(text || '').split('\n')
  const blocks = []
  let listItems = []
  let ordered = false
  let tableRows = []
  let codeLines = null

  const flushList = (idx) => {
    if (!listItems.length) return
    const Tag = ordered ? 'ol' : 'ul'
    blocks.push(
      <Tag
        key={`list-${idx}`}
        className={`${ordered ? 'list-decimal' : 'list-disc'} space-y-1.5 pl-5 text-sm leading-relaxed text-ink`}
      >
        {listItems.map((item, j) => (
          <li key={j}>{renderInline(item, citeByLabel, onCiteClick, `li-${idx}-${j}`)}</li>
        ))}
      </Tag>,
    )
    listItems = []
  }

  const flushTable = (idx) => {
    if (!tableRows.length) return
    const parseRow = (row) => {
      const cleaned = row.trim().replace(/^\|/, '').replace(/\|$/, '')
      return cleaned.split('|').map((c) => c.trim())
    }
    const header = parseRow(tableRows[0])
    const body = tableRows
      .slice(1)
      .filter((r) => !parseRow(r).every((c) => /^:?-{2,}:?$/.test(c)))
      .map(parseRow)

    blocks.push(
      <div key={`tbl-${idx}`} className="my-3 overflow-x-auto rounded-lg border border-rule bg-sheet">
        <table className="w-full border-collapse text-left text-xs">
          <thead className="border-b border-rule bg-stone/70 text-ink-secondary">
            <tr>
              {header.map((h, hi) => (
                <th key={hi} className="px-3.5 py-2.5 font-semibold">
                  {renderInline(h, citeByLabel, onCiteClick, `th-${idx}-${hi}`)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {body.map((row, ri) => (
              <tr key={ri} className="border-b border-rule last:border-0 hover:bg-paper">
                {row.map((cell, ci) => (
                  <td key={ci} className="px-3.5 py-2.5 text-ink">
                    {renderInline(cell, citeByLabel, onCiteClick, `td-${idx}-${ri}-${ci}`)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>,
    )
    tableRows = []
  }

  lines.forEach((line, i) => {
    const trimmed = line.trim()

    if (trimmed.startsWith('```')) {
      flushList(i)
      flushTable(i)
      if (codeLines === null) {
        codeLines = []
      } else {
        blocks.push(
          <pre
            key={`code-${i}`}
            className="my-2.5 overflow-x-auto rounded-lg border border-rule bg-ink p-4 font-mono text-xs leading-relaxed text-paper"
          >
            {codeLines.join('\n')}
          </pre>,
        )
        codeLines = null
      }
      return
    }

    if (codeLines !== null) {
      codeLines.push(line)
      return
    }

    if (trimmed.startsWith('|') && trimmed.endsWith('|')) {
      flushList(i)
      tableRows.push(trimmed)
      return
    }
    flushTable(i)

    const headingMatch = trimmed.match(/^(#{1,4})\s+(.+)$/)
    if (headingMatch) {
      flushList(i)
      const level = headingMatch[1].length
      const cls =
        level === 1
          ? 'font-serif text-xl font-medium text-ink pt-3 pb-1 border-b border-rule'
          : level === 2
          ? 'font-serif text-lg font-medium text-ink pt-3'
          : 'font-serif text-base font-medium text-forest pt-3'
      blocks.push(
        <div key={`h-${i}`} className={cls}>
          {renderInline(headingMatch[2], citeByLabel, onCiteClick, `h-${i}`)}
        </div>,
      )
      return
    }

    if (trimmed.startsWith('- ') || trimmed.startsWith('* ')) {
      if (listItems.length && ordered) flushList(i)
      ordered = false
      listItems.push(trimmed.slice(2))
      return
    }

    const olMatch = trimmed.match(/^\d+\.\s+(.+)$/)
    if (olMatch) {
      if (listItems.length && !ordered) flushList(i)
      ordered = true
      listItems.push(olMatch[1])
      return
    }

    if (!trimmed) {
      flushList(i)
      return
    }

    flushList(i)
    blocks.push(
      <p key={`p-${i}`} className="text-sm leading-relaxed text-ink">
        {renderInline(trimmed, citeByLabel, onCiteClick, `p-${i}`)}
      </p>,
    )
  })

  if (codeLines !== null) {
    blocks.push(
      <pre
        key="code-end"
        className="my-2.5 overflow-x-auto rounded-lg border border-rule bg-ink p-4 font-mono text-xs leading-relaxed text-paper"
      >
        {codeLines.join('\n')}
      </pre>,
    )
  }
  flushList('end')
  flushTable('end')

  return <div className="space-y-2">{blocks}</div>
}
