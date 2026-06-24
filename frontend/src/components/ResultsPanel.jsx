import { useState, useEffect, useRef, useCallback } from 'react'
import StatusBadge from './StatusBadge'
import { API } from '../utils'

function Stat({ label, value }) {
  return (
    <div className="stat">
      <div className="stat__label">{label}</div>
      <div className="stat__value">{value}</div>
    </div>
  )
}

function PanelHeader({ title, onClose }) {
  return (
    <div className="panel-header">
      <span className="panel-header__title">{title}</span>
      <button className="panel-header__close" onClick={onClose}>✕</button>
    </div>
  )
}

const COLS = ['txn_id', 'date', 'merchant', 'amount', 'currency', 'status', 'category', 'anomaly']

export default function ResultsPanel({ jobId, onClose }) {
  const [data, setData] = useState(null)
  const [status, setStatus] = useState(null)
  const [loading, setLoading] = useState(true)
  const [tab, setTab] = useState('transactions')
  const pollRef = useRef(null)

  const fetchStatus = useCallback(async () => {
    const res = await fetch(`${API}/jobs/${jobId}/status`)
    const d = await res.json()
    setStatus(d)
    if (d.status === 'completed') {
      clearInterval(pollRef.current)
      const r = await fetch(`${API}/jobs/${jobId}/results`)
      setData(await r.json())
      setLoading(false)
    } else if (d.status === 'failed') {
      clearInterval(pollRef.current)
      setLoading(false)
    }
  }, [jobId])

  useEffect(() => {
    fetchStatus()
    pollRef.current = setInterval(fetchStatus, 3000)
    return () => clearInterval(pollRef.current)
  }, [fetchStatus])

  const content = loading ? (
    <div className="panel" onClick={e => e.stopPropagation()}>
      <PanelHeader onClose={onClose} title="Processing…" />
      <div className="panel__loading">
        <div className="spinner" />
        <p>Status: <StatusBadge status={status?.status ?? 'pending'} /></p>
        <p className="panel__loading-hint">Polling every 3 s</p>
      </div>
    </div>
  ) : status?.status === 'failed' ? (
    <div className="panel" onClick={e => e.stopPropagation()}>
      <PanelHeader onClose={onClose} title="Job Failed" />
      <div className="panel__error">{status.error_message ?? 'Unknown error'}</div>
    </div>
  ) : (() => {
    const { transactions = [], anomalies = [], category_spend = [], summary } = data ?? {}
    const rows = tab === 'transactions' ? transactions : anomalies
    return (
      <div className="panel" onClick={e => e.stopPropagation()}>
        <PanelHeader onClose={onClose} title={status?.filename ?? 'Results'} />

        {summary && (
          <div className="panel__summary">
            <div className="panel__stats">
              <Stat label="INR Spend" value={`₹${summary.total_spend_inr?.toLocaleString()}`} />
              <Stat label="USD Spend" value={`$${summary.total_spend_usd?.toLocaleString()}`} />
              <Stat label="Anomalies" value={summary.anomaly_count} />
              <Stat label="Risk" value={<StatusBadge status={summary.risk_level} />} />
            </div>
            <p className="panel__narrative">{summary.narrative}</p>
          </div>
        )}

        {category_spend.length > 0 && (
          <div className="panel__categories">
            <div className="section-label">Spend by Category</div>
            <div className="category-chips">
              {category_spend.map((c) => (
                <div key={c.category} className="category-chip">
                  <strong>{c.category}</strong>
                  <span>
                    {c.total_inr > 0 && `₹${c.total_inr.toLocaleString()}`}
                    {c.total_inr > 0 && c.total_usd > 0 && ' · '}
                    {c.total_usd > 0 && `$${c.total_usd.toLocaleString()}`}
                    {' · '}{c.transaction_count} txns
                  </span>
                </div>
              ))}
            </div>
          </div>
        )}

        <div className="tabs">
          {[['transactions', `All (${transactions.length})`], ['anomalies', `Anomalies (${anomalies.length})`]].map(([key, label]) => (
            <button key={key} className={`tab ${tab === key ? 'tab--active' : ''}`} onClick={() => setTab(key)}>
              {label}
            </button>
          ))}
        </div>

        <div className="table-wrap">
          <table className="data-table">
            <thead>
              <tr>{COLS.map(h => <th key={h}>{h}</th>)}</tr>
            </thead>
            <tbody>
              {rows.map((t) => (
                <tr key={t.id} className={t.is_anomaly ? 'row--anomaly' : ''}>
                  <td>{t.txn_id ?? '—'}</td>
                  <td>{t.date}</td>
                  <td>{t.merchant}</td>
                  <td>{t.amount?.toLocaleString()}</td>
                  <td>{t.currency}</td>
                  <td><StatusBadge status={t.status?.toLowerCase()} /></td>
                  <td>{t.llm_category ?? t.category}</td>
                  <td>{t.is_anomaly ? <span className="anomaly-flag" title={t.anomaly_reason}>⚠ yes</span> : '—'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    )
  })()

  return (
    <div className="modal-overlay" onClick={onClose}>
      {content}
    </div>
  )
}
