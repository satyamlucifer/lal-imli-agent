import { useState } from 'react'
import { useMutation } from '@tanstack/react-query'
import { Cpu, Play, ExternalLink, ChevronDown, ChevronUp } from 'lucide-react'
import { runInstrumentation, type FeatureSpec, type InstrumentationResult } from '../api/client'

const PLACEHOLDER_SPEC: FeatureSpec = {
  title: 'Express Checkout',
  description: `A streamlined checkout flow that pre-fills payment details for returning users.
Users can complete a visa application payment in one tap without re-entering card details.
The feature is available for users who have previously completed a payment on Atlys.`,
  raw_event_samples: [
    {
      event: 'express_checkout_initiated',
      applicant_id: 'usr_abc123',
      destination_code: 'AE',
      device: 'ios',
      prefill_available: true,
      timestamp: '2026-07-15T10:23:01Z',
    },
    {
      event: 'express_checkout_completed',
      applicant_id: 'usr_abc123',
      destination_code: 'AE',
      device: 'ios',
      payment_method: 'saved_card',
      amount_usd: 89.0,
      timestamp: '2026-07-15T10:23:18Z',
    },
  ],
}

export default function InstrumentationPage() {
  const [spec, setSpec] = useState<FeatureSpec>(PLACEHOLDER_SPEC)
  const [showDDL, setShowDDL] = useState(false)

  const mutation = useMutation({
    mutationFn: runInstrumentation,
  })

  const result = mutation.data as InstrumentationResult | undefined

  return (
    <div>
      <h1 className="section-title">Instrumentation Agent</h1>
      <p className="section-subtitle">
        Describe a new feature and the agent will design &amp; deploy an optimised ClickHouse schema.
      </p>

      <div className="grid-2" style={{ marginBottom: 24 }}>
        {/* ── Input form ── */}
        <div className="card">
          <div className="card-header">
            <span className="card-title">Feature Spec</span>
          </div>

          <div className="form-group">
            <label className="label">Feature Title</label>
            <input
              id="feature-title"
              className="input"
              value={spec.title}
              onChange={e => setSpec(s => ({ ...s, title: e.target.value }))}
              placeholder="e.g. Express Checkout"
            />
          </div>

          <div className="form-group">
            <label className="label">Description</label>
            <textarea
              id="feature-description"
              className="textarea"
              style={{ minHeight: 140 }}
              value={spec.description}
              onChange={e => setSpec(s => ({ ...s, description: e.target.value }))}
              placeholder="Full feature spec…"
            />
          </div>

          <div className="form-group">
            <label className="label">Raw Event Samples (JSON)</label>
            <textarea
              id="feature-events"
              className="textarea"
              style={{ minHeight: 160 }}
              value={JSON.stringify(spec.raw_event_samples, null, 2)}
              onChange={e => {
                try {
                  setSpec(s => ({ ...s, raw_event_samples: JSON.parse(e.target.value) }))
                } catch {}
              }}
            />
          </div>

          <button
            id="run-instrumentation-btn"
            className="btn btn-primary"
            onClick={() => mutation.mutate(spec)}
            disabled={mutation.isPending || !spec.title}
          >
            <Play size={15} />
            {mutation.isPending ? 'Running agent…' : 'Run Instrumentation Agent'}
          </button>
        </div>

        {/* ── Result ── */}
        <div className="card">
          <div className="card-header">
            <span className="card-title">Agent Output</span>
            {result && (
              <span className={`badge badge-${result.status === 'success' ? 'success' : 'danger'}`}>
                <span className={`status-dot ${result.status}`} />
                {result.status}
              </span>
            )}
          </div>

          {mutation.isPending && (
            <div style={{ display: 'flex', flexDirection: 'column', gap: 12 }}>
              {[80, 60, 90, 50].map((w, i) => (
                <div key={i} className="skeleton" style={{ height: 18, width: `${w}%` }} />
              ))}
            </div>
          )}

          {mutation.isError && (
            <div className="empty-state">
              <Cpu size={40} />
              <p>Agent encountered an error. Check the console.</p>
            </div>
          )}

          {result?.schema && (
            <div>
              <p style={{ fontSize: 13, color: 'var(--text-secondary)', marginBottom: 16 }}>
                {result.schema.rationale}
              </p>

              <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap', marginBottom: 16 }}>
                <span className="badge badge-purple">Table: {result.schema.table_name}</span>
                <span className="badge badge-purple">ORDER BY: {result.schema.ordering_key.join(', ')}</span>
                {result.schema.partition_by && (
                  <span className="badge badge-warning">PARTITION: {result.schema.partition_by}</span>
                )}
              </div>

              <button
                className="btn btn-secondary"
                style={{ marginBottom: 12, fontSize: 13, padding: '7px 14px' }}
                onClick={() => setShowDDL(v => !v)}
              >
                {showDDL ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
                {showDDL ? 'Hide DDL' : 'Show DDL'}
              </button>

              {showDDL && <div className="code-block">{result.schema.ddl}</div>}

              {result.trace_url && (
                <a
                  href={result.trace_url}
                  target="_blank"
                  rel="noreferrer"
                  className="btn btn-secondary"
                  style={{ marginTop: 16, fontSize: 13, padding: '7px 14px' }}
                >
                  <ExternalLink size={14} /> View Trace
                </a>
              )}
            </div>
          )}

          {!mutation.isPending && !result && (
            <div className="empty-state">
              <Cpu size={48} />
              <p>Run the agent to see the generated schema here.</p>
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
