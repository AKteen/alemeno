export const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'

export const STATUS_COLORS = {
  pending: '#f59e0b',
  processing: '#6366f1',
  completed: '#22c55e',
  failed: '#ef4444',
}

export const statusColor = (s) => STATUS_COLORS[s] ?? '#6b7280'

export const fmt = (d) => d ? new Date(d).toLocaleString() : '—'
