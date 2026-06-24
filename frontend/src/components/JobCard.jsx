import { useRef, useEffect } from 'react'
import StatusBadge from './StatusBadge'
import { fmt } from '../utils'

export default function JobCard({ job, onSelect, highlighted }) {
  const ref = useRef(null)

  useEffect(() => {
    if (highlighted && ref.current)
      ref.current.scrollIntoView({ behavior: 'smooth', block: 'center' })
  }, [highlighted])

  return (
    <div
      ref={ref}
      className={`job-card ${highlighted ? 'job-card--highlighted' : ''}`}
      onClick={() => onSelect(job.job_id)}
    >
      <div className="job-card__row">
        <span className="job-card__filename">{job.filename}</span>
        <StatusBadge status={job.status} />
      </div>
      <div className="job-card__meta">
        {fmt(job.created_at)} · {job.row_count_raw ?? '—'} rows
      </div>
    </div>
  )
}
