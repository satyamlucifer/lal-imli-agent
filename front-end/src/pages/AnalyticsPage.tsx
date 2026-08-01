import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { BarChart2, Send, ExternalLink } from 'lucide-react'
import { askAnalytics, type AnalyticsQuery, type Insight } from '../api/client'

const CONFIDENCE_BADGE: Record<string, string> = {
  high: 'badge-success',
  medium: 'badge-warning',
  low: 'badge-danger',
}

function InsightCard({ insight }: { insight: Insight }) {
  return (
    <div className="insight-card">
      <div style={{ display: 'flex', alignItems: 'flex-start', justifyContent: 'space-between', gap: 12 }}>
        <p className="insight-title">{insight.title}</p>
        <span className={`badge ${CONFIDENCE_BADGE[insight.confidence]}`}>{insight.confidence}</span>
      </div>
      <p className="insight-body">{insight.summary}</p>
      {insight.context_refs.length > 0 && (
        <div style={{ marginTop: 10, display: 'flex', gap: 6, flexWrap: 'wrap' }}>
          {insight.context_refs.map(ref => (
            <span key={ref} style={{ fontSize: 11, color: 'var(--text-muted)', fontFamily: 'var(--font-mono)' }}>
              #{ref}
            </span>
          ))}
        </div>
      )}
    </div>
  )
}

export default function AnalyticsPage() {
  const [query, setQuery] = useState<AnalyticsQuery>({
    question: 'Which funnel stage has the highest drop-off for mobile users in the last 30 days?',
    time_range_days: 30,
  })

  const mutation = useMutation({ mutationFn: askAnalytics })
  const result = mutation.data

  return (
    <div>
      <h1 className="section-title">Analytics Agent</h1>
      <p className="section-subtitle">
        Ask a product question. The agent generates SQL, queries ClickHouse, and returns actionable insights.
      </p>

      <div className="card" style={{ marginBottom: 24 }}>
        <div className="form-group">
          <label className="label" htmlFor="analytics-question">Your Question</label>
          <textarea
            id="analytics-question"
            className="textarea"
            style={{ minHeight: 80, fontFamily: 'var(--font-sans)', fontSize: 14 }}
            value={query.question}
            onChange={e => setQuery(q => ({ ...q, question: e.target.value }))}
            placeholder="e.g. Which funnel stage has the highest drop-off for iOS users?"
          />
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: 16 }}>
          <div>
            <label className="label" htmlFor="time-range">Time Range (days)</label>
            <input
              id="time-range"
              className="input"
              type="number"
              style={{ width: 100 }}
              value={query.time_range_days}
              min={1}
              max={365}
              onChange={e => setQuery(q => ({ ...q, time_range_days: Number(e.target.value) }))}
            />
          </div>

          <button
            id="run-analytics-btn"
            className="btn btn-primary"
            style={{ marginTop: 18 }}
            onClick={() => mutation.mutate(query)}
            disabled={mutation.isPending || !query.question}
          >
            <Send size={15} />
            {mutation.isPending ? 'Thinking…' : 'Ask the Agent'}
          </button>
        </div>
      </div>

      {/* Results */}
      {mutation.isPending && (
        <div className="card">
          <div style={{ display: 'flex', flexDirection: 'column', gap: 14 }}>
            {[70, 90, 60].map((w, i) => (
              <div key={i} className="skeleton" style={{ height: 80, width: `${w}%`, borderRadius: 8 }} />
            ))}
          </div>
        </div>
      )}

      {result?.insights && result.insights.length > 0 && (
        <div className="card">
          <div className="card-header">
            <span className="card-title">Insights</span>
            <div style={{ display: 'flex', gap: 8 }}>
              <span className={`badge badge-${result.status === 'success' ? 'success' : 'danger'}`}>
                {result.status}
              </span>
              {result.trace_url && (
                <a href={result.trace_url} target="_blank" rel="noreferrer" className="btn btn-secondary"
                  style={{ fontSize: 12, padding: '4px 10px' }}>
                  <ExternalLink size={12} /> Trace
                </a>
              )}
            </div>
          </div>
          {result.insights.map((insight, i) => (
            <InsightCard key={i} insight={insight} />
          ))}
        </div>
      )}

      {!mutation.isPending && !result && (
        <div className="empty-state">
          <BarChart2 size={48} />
          <p>Ask a question to generate product insights.</p>
        </div>
      )}
    </div>
  )
}
