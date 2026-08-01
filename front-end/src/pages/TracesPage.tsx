import { useQuery } from '@tanstack/react-query'
import { Activity, ExternalLink, RefreshCw } from 'lucide-react'
import { listTraces } from '../api/client'

export default function TracesPage() {
  const { data, isLoading, refetch, isFetching } = useQuery({
    queryKey: ['traces'],
    queryFn: () => listTraces(30),
    refetchInterval: 15_000,
  })

  const traces: { id: string; name: string; timestamp: string }[] = data?.data ?? []

  return (
    <div>
      <h1 className="section-title">Agent Traces</h1>
      <p className="section-subtitle">
        Full observability into every agent run — what each agent did, why, and based on what context.
        Powered by Langfuse.
      </p>

      <div className="card">
        <div className="card-header">
          <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
            <span className="card-title">Recent Runs</span>
            {traces.length > 0 && <span className="badge badge-purple">{traces.length}</span>}
          </div>
          <button
            id="refresh-traces-btn"
            className="btn btn-secondary"
            onClick={() => refetch()}
            disabled={isFetching}
            style={{ fontSize: 13, padding: '7px 14px' }}
          >
            <RefreshCw size={14} style={{ animation: isFetching ? 'spin 1s linear infinite' : 'none' }} />
            Refresh
          </button>
        </div>

        {isLoading && (
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            {Array.from({ length: 5 }).map((_, i) => (
              <div key={i} className="skeleton" style={{ height: 52, borderRadius: 8 }} />
            ))}
          </div>
        )}

        {traces.map(trace => (
          <div
            key={trace.id}
            style={{
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              padding: '14px 0',
              borderBottom: '1px solid var(--border-subtle)',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
              <span className="status-dot success" />
              <div>
                <p style={{ fontSize: 14, fontWeight: 500 }}>{trace.name}</p>
                <p style={{ fontSize: 12, color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>
                  {trace.id}
                </p>
              </div>
            </div>
            <div style={{ display: 'flex', gap: 12, alignItems: 'center' }}>
              <span style={{ fontSize: 12, color: 'var(--text-muted)' }}>
                {new Date(trace.timestamp).toLocaleString()}
              </span>
              <a
                href={`https://cloud.langfuse.com/trace/${trace.id}`}
                target="_blank"
                rel="noreferrer"
                className="btn btn-secondary"
                style={{ fontSize: 12, padding: '5px 10px' }}
              >
                <ExternalLink size={12} /> Open
              </a>
            </div>
          </div>
        ))}

        {!isLoading && traces.length === 0 && (
          <div className="empty-state">
            <Activity size={48} />
            <p>No traces yet. Run an agent to see traces here.</p>
            <p style={{ fontSize: 12 }}>Make sure Langfuse keys are configured in your .env</p>
          </div>
        )}
      </div>
    </div>
  )
}
