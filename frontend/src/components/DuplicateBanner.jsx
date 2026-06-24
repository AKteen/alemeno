import { useState } from 'react'
import { API, fmt } from '../utils'

export default function DuplicateBanner({ existing, onReprocess, onDismiss }) {
  const [loading, setLoading] = useState(false)

  const handleReprocess = async () => {
    setLoading(true)
    try {
      const res = await fetch(`${API}/jobs/${existing.job_id}/reprocess`, { method: 'POST' })
      const data = await res.json()
      if (res.ok) onReprocess(data.job_id)
    } finally { setLoading(false) }
  }

  return (
    <div className="banner banner--warning">
      <div className="banner__body">
        <strong>File already processed</strong>
        <p className="banner__sub">{existing.filename} · {fmt(existing.created_at)}</p>
      </div>
      <div className="banner__actions">
        <button className="btn btn--ghost" onClick={onDismiss}>Dismiss</button>
        <button className="btn btn--primary" onClick={handleReprocess} disabled={loading}>
          {loading ? 'Starting…' : 'Reprocess'}
        </button>
      </div>
    </div>
  )
}
