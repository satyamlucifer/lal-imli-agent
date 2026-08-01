import { useQuery } from '@tanstack/react-query'
import { Database, RefreshCw } from 'lucide-react'
import { getContext, type ContextEntry } from '../api/client'

const CATEGORY_BADGE: Record<string, string> = {
  metric:      'badge-purple',
  entity:      'badge-success',
  known_issue: 'badge-danger',
  table:       'badge-warning',
}

function EntryRow({ entry }: { entry: ContextEntry }) {
  return (
    <div style={{
      display: 'grid',
      gridTemplateColumns: '200px 100px 1fr 60px',
      gap: 12,
      padding: '14px 0',
      borderBottom: '1px solid var(--border-subtle)',
      alignItems: 'start',
      fontSize: 13,
    }}>
      <span style={{ fontFamily: 'var(--font-mono)', color: 'var(--accent-secondary)', wordBreak: 'break-all' }}>
        {entry.key}
      </span>
      <span className={`badge ${CATEGORY_BADGE[entry.category] ?? 'badge-purple'}`}>
        {entry.category}
      </span>
      <span style={{ color: 'var(--text-secondary)', lineHeight: 1.6 }}>{entry.value}</span>
      <span style={{ color: 'var(--text-muted)', textAlign: 'right' }}>v{entry.version}</span>
    </div>
  )
}

export default function ContextPage() {
  const { data, isLoading, refetch, isFetching } = useQuery({
    queryKey: ['context'],
    queryFn: getContext,
  })

  return (
    <div>
      <h1 className="section-title">Context Layer</h1>
      <p className="section-subtitle">
        Living business definitions, metric formulas, and known issues maintained by the Context Agent.
      </p>

      <div className="card">
        <div className="card-header">
          <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            <span className="card-title">All Entries</span>
            {data && (
              <span className="badge badge-purple">{data.length} entries</span>
            )}
          </div>
          <button
            id="refresh-context-btn"
            className="btn btn-secondary"
            onClick={() => refetch()}
            disabled={isFetching}
            style={{ fontSize: 13, padding: '7px 14px' }}
          >
            <RefreshCw size={14} style={{ animation: isFetching ? 'spin 1s linear infinite' : 'none' }} />
            Refresh
          </button>
        </div>

        {/* Column headers */}
        <div style={{
          display: 'grid',
          gridTemplateColumns: '200px 100px 1fr 60px',
          gap: 12,
          padding: '8px 0 12px',
          borderBottom: '1px solid var(--border-default)',
        }}>
          {['Key', 'Category', 'Value', 'Ver'].map(h => (
            <span key={h} className="label" style={{ marginBottom: 0 }}>{h}</span>
          ))}
        </div>

        {isLoading && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 16, paddingTop: 16 }}>
            {Array.from({ length: 6 }).map((_, i) => (
              <div key={i} className="skeleton" style={{ height: 20 }} />
            ))}
          </div>
        )}

        {data?.map(entry => <EntryRow key={entry.key} entry={entry} />)}

        {!isLoading && (!data || data.length === 0) && (
          <div className="empty-state">
            <Database size={48} />
            <p>No context entries yet. Run the Instrumentation Agent to populate.</p>
          </div>
        )}
      </div>
    </div>
  )
}
