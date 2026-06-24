import { useState, useEffect, useCallback } from 'react'
import './App.css'
import { API } from './utils'
import UploadSection from './components/UploadSection'
import DuplicateBanner from './components/DuplicateBanner'
import JobCard from './components/JobCard'
import ResultsPanel from './components/ResultsPanel'

export default function App() {
  const [jobs, setJobs] = useState([])
  const [selectedJobId, setSelectedJobId] = useState(null)
  const [highlightedJobId, setHighlightedJobId] = useState(null)
  const [duplicate, setDuplicate] = useState(null)
  const [filterStatus, setFilterStatus] = useState('')

  const fetchJobs = useCallback(async () => {
    const url = filterStatus ? `${API}/jobs?status=${filterStatus}` : `${API}/jobs`
    const res = await fetch(url)
    if (res.ok) setJobs(await res.json())
  }, [filterStatus])

  useEffect(() => {
    fetchJobs()
    const id = setInterval(fetchJobs, 5000)
    return () => clearInterval(id)
  }, [fetchJobs])

  const flash = (jobId) => {
    setHighlightedJobId(jobId)
    setTimeout(() => setHighlightedJobId(null), 4000)
  }

  const handleJobCreated = (jobId) => { setDuplicate(null); fetchJobs(); flash(jobId) }
  const handleDuplicate = (existing) => { setDuplicate(existing); flash(existing.job_id) }
  const handleReprocess = (newJobId) => { setDuplicate(null); fetchJobs(); flash(newJobId) }

  return (
    <div className="app">
      <header className="app-header">
        <div className="app-header__inner">
          <div className="app-header__brand">
            <span className="app-header__logo">⚡</span>
            <span className="app-header__title">Transaction Pipeline</span>
          </div>
          <span className="app-header__sub">AI-powered CSV processing</span>
        </div>
      </header>

      <main className="app-main">
        <section className="card">
          <h2 className="section-title">Upload CSV</h2>
          <UploadSection onJobCreated={handleJobCreated} onDuplicate={handleDuplicate} />
          {duplicate && (
            <DuplicateBanner
              existing={duplicate}
              onReprocess={handleReprocess}
              onDismiss={() => setDuplicate(null)}
            />
          )}
        </section>

        <section className="card">
          <div className="jobs-header">
            <h2 className="section-title" style={{ margin: 0 }}>Jobs</h2>
            <select
              className="filter-select"
              value={filterStatus}
              onChange={(e) => setFilterStatus(e.target.value)}
            >
              <option value="">All statuses</option>
              {['pending', 'processing', 'completed', 'failed'].map(s => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </div>

          {jobs.length === 0
            ? <p className="empty-state">No jobs yet. Upload a CSV to get started.</p>
            : jobs.map(j => (
              <JobCard
                key={j.job_id}
                job={j}
                onSelect={setSelectedJobId}
                highlighted={highlightedJobId === j.job_id}
              />
            ))
          }
        </section>
      </main>

      {selectedJobId && (
        <ResultsPanel jobId={selectedJobId} onClose={() => setSelectedJobId(null)} />
      )}
    </div>
  )
}
