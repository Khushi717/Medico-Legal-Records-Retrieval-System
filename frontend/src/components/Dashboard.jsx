import { useEffect, useState } from 'react'
import api from '../api'
import UploadModal from './UploadModal'

function StatusBadge({ status }) {
  const map = {
    VERIFIED: { cls: 'badge-verified', label: '🟢 VERIFIED' },
    INTEGRITY_ALERT: { cls: 'badge-alert', label: '🔴 INTEGRITY ALERT' },
    PENDING_CORRECTION: { cls: 'badge-pending', label: '🟡 PENDING CORRECTION' },
  }
  const m = map[status] || { cls: 'badge-neutral', label: status }
  return <span className={`badge ${m.cls}`}>{m.label}</span>
}

export default function Dashboard({ onOpenRecord }) {
  const [stats, setStats] = useState(null)
  const [records, setRecords] = useState([])
  const [query, setQuery] = useState('')
  const [searchResults, setSearchResults] = useState(null)
  const [showUpload, setShowUpload] = useState(false)
  const [message, setMessage] = useState('')
  const [loading, setLoading] = useState(true)

  async function loadAll() {
    setLoading(true)
    const [dash, recs] = await Promise.all([api.dashboard(), api.listRecords()])
    setStats(dash)
    setRecords(recs)
    setLoading(false)
  }

  useEffect(() => { loadAll() }, [])

  async function handleSearch(e) {
    e.preventDefault()
    if (!query.trim()) { setSearchResults(null); return }
    const results = await api.search(query.trim())
    setSearchResults(results)
  }

  async function handleLoadDemo() {
    const res = await api.loadDemoData()
    if (res.created_case_ids?.length) {
      setMessage(`Loaded demo records: ${res.created_case_ids.join(', ')}`)
    } else {
      setMessage('Demo data already loaded.')
    }
    loadAll()
    setTimeout(() => setMessage(''), 4000)
  }

  const listToShow = searchResults !== null ? searchResults : records

  return (
    <div>
      <div className="detail-header">
        <div>
          <div className="detail-title">Dashboard</div>
          <div className="detail-sub">Record Integrity · Version History · Audit Trail</div>
        </div>
        <div className="action-row" style={{ margin: 0 }}>
          <button className="btn btn-secondary" onClick={handleLoadDemo}>Load Demo Data</button>
          <button className="btn btn-primary" onClick={() => setShowUpload(true)}>Upload Record</button>
        </div>
      </div>

      {message && <div className="success-banner">{message}</div>}

      {stats && (
        <div className="stat-grid">
          <div className="card stat-card">
            <div className="label">Total Records</div>
            <div className="value">{stats.total_records}</div>
          </div>
          <div className="card stat-card">
            <div className="label">Verified</div>
            <div className="value" style={{ color: 'var(--green)' }}>{stats.verified}</div>
          </div>
          <div className="card stat-card">
            <div className="label">Pending Corrections</div>
            <div className="value" style={{ color: 'var(--amber)' }}>{stats.pending_corrections}</div>
          </div>
          <div className="card stat-card">
            <div className="label">Integrity Alerts</div>
            <div className="value" style={{ color: 'var(--red)' }}>{stats.integrity_alerts}</div>
          </div>
        </div>
      )}

      <form className="search-bar" onSubmit={handleSearch}>
        <input
          type="text"
          placeholder="Search by Case ID, Patient ID, or Record Type…"
          value={query}
          onChange={e => setQuery(e.target.value)}
        />
        <button type="submit" className="btn btn-secondary">Search</button>
        {searchResults !== null && (
          <button type="button" className="btn btn-ghost" onClick={() => { setQuery(''); setSearchResults(null) }}>
            Clear
          </button>
        )}
      </form>

      <div className="section-title">{searchResults !== null ? 'Search Results' : 'Records'}</div>

      {loading ? (
        <div className="empty-state">Loading…</div>
      ) : listToShow.length === 0 ? (
        <div className="empty-state">No records yet. Try "Load Demo Data" or upload a record.</div>
      ) : (
        <div className="record-list">
          {listToShow.map(r => (
            <div key={r.id} className="record-row" onClick={() => onOpenRecord(r.id)}>
              <div className="rr-left">
                <div className="rr-case">{r.case_id} · {r.patient_id}</div>
                <div className="rr-meta">{r.record_type} · Version {r.current_version}</div>
              </div>
              <StatusBadge status={r.status} />
            </div>
          ))}
        </div>
      )}

      {showUpload && (
        <UploadModal
          onClose={() => setShowUpload(false)}
          onUploaded={() => { setShowUpload(false); loadAll() }}
        />
      )}
    </div>
  )
}

export { StatusBadge }
