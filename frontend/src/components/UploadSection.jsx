import { useState, useRef } from 'react'
import { API } from '../utils'

export default function UploadSection({ onJobCreated, onDuplicate }) {
  const [dragging, setDragging] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [error, setError] = useState(null)
  const inputRef = useRef(null)

  const handleFile = async (file) => {
    if (!file?.name.endsWith('.csv')) { setError('Only CSV files are accepted.'); return }
    setError(null)
    setUploading(true)
    const form = new FormData()
    form.append('file', file)
    try {
      const res = await fetch(`${API}/jobs/upload`, { method: 'POST', body: form })
      const data = await res.json()
      if (res.status === 409 || data.detail === 'duplicate_file') onDuplicate(data.existing_job)
      else if (res.ok) onJobCreated(data.job_id)
      else setError(data.detail ?? 'Upload failed')
    } catch { setError('Network error') }
    finally { setUploading(false) }
  }

  return (
    <div className="upload-section">
      <div
        className={`dropzone ${dragging ? 'dropzone--active' : ''}`}
        onDragOver={(e) => { e.preventDefault(); setDragging(true) }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => { e.preventDefault(); setDragging(false); handleFile(e.dataTransfer.files[0]) }}
        onClick={() => inputRef.current?.click()}
      >
        <input ref={inputRef} type="file" accept=".csv" style={{ display: 'none' }} onChange={(e) => handleFile(e.target.files[0])} />
        <div className="dropzone__icon">📂</div>
        {uploading
          ? <p className="dropzone__text dropzone__text--uploading">Uploading…</p>
          : <>
              <p className="dropzone__text">Drop a CSV file here</p>
              <p className="dropzone__hint">or <strong>click to browse</strong></p>
            </>
        }
      </div>
      {error && <p className="error-text">{error}</p>}
    </div>
  )
}
