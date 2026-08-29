import { useEffect, useState } from 'react'
import api from '../api'
import { StatusBadge } from './Dashboard'
import CorrectionModal from './CorrectionModal'

function RiskBanner({ report }) {
  if (!report) return null
  const band = report.risk_band
  return (
    <div className={`risk-banner risk-${band}`}>
      <div className="risk-score">Integrity Risk Score: {report.risk_score}/100 — {band}</div>
      <div style={{ marginTop: 6, fontWeight: 600 }}>{report.note}</div>
      <div style={{ marginTop: 8, fontSize: 12.5, fontWeight: 700 }}>WHY IS THIS RECORD FLAGGED?</div>
      <ul>
        {report.reasons.map((r, i) => <li key={i}>{r}</li>)}
      </ul>
    </div>
  )
}

function VersionsTab({ recordId }) {
  const [versions, setVersions] = useState([])
  useEffect(() => { api.getVersions(recordId).then(setVersions) }, [recordId])
  return (
    <div className="version-timeline">
      {versions.map(v => (
        <div key={v.id} className="version-node">
          <div className="vn-top">
            <div className="vn-title">V{v.version_number} {v.status === 'ORIGINAL' ? '(Original)' : v.status === 'CURRENT' ? '(Corrected)' : '(Superseded)'}</div>
            {v.is_current && <span className="badge badge-neutral">CURRENT</span>}
          </div>
          <div className="vn-meta">Created by {v.created_by} · {new Date(v.created_at).toLocaleString()}</div>
          {v.change_reason && <div className="vn-meta">Reason: {v.change_reason}</div>}
          <div className="hash-box" style={{ marginTop: 8 }}>{v.sha256_hash}</div>
        </div>
      ))}
    </div>
  )
}

function CompareTab({ recordId }) {
  const [versions, setVersions] = useState([])
  const [v1, setV1] = useState(null)
  const [v2, setV2] = useState(null)
  const [diff, setDiff] = useState(null)

  useEffect(() => {
    api.getVersions(recordId).then(vs => {
      setVersions(vs)
      if (vs.length >= 2) {
        setV1(vs[vs.length - 2].version_number)
        setV2(vs[vs.length - 1].version_number)
      } else if (vs.length === 1) {
        setV1(vs[0].version_number)
        setV2(vs[0].version_number)
      }
    })
  }, [recordId])

  useEffect(() => {
    if (v1 != null && v2 != null) {
      api.compareVersions(recordId, v1, v2).then(setDiff)
    }
  }, [recordId, v1, v2])

  if (versions.length === 0) return <div className="empty-state">No versions yet.</div>

  return (
    <div>
      <div style={{ display: 'flex', gap: 12, marginBottom: 12 }}>
        <div className="form-field" style={{ margin: 0 }}>
          <label>Version A</label>
          <select value={v1 ?? ''} onChange={e => setV1(Number(e.target.value))}>
            {versions.map(v => <option key={v.id} value={v.version_number}>V{v.version_number}</option>)}
          </select>
        </div>
        <div className="form-field" style={{ margin: 0 }}>
          <label>Version B</label>
          <select value={v2 ?? ''} onChange={e => setV2(Number(e.target.value))}>
            {versions.map(v => <option key={v.id} value={v.version_number}>V{v.version_number}</option>)}
          </select>
        </div>
      </div>

      {diff && (
        <>
          {diff.sensitive_changes?.length > 0 && (
            <div className="error-banner">
              ⚠ Sensitive field(s) changed: {diff.sensitive_changes.join(', ')}
            </div>
          )}
          <table className="field-diff-table">
            <thead>
              <tr><th>Field</th><th>V{v1}</th><th></th><th>V{v2}</th><th>Status</th></tr>
            </thead>
            <tbody>
              {diff.fields.map((f, i) => (
                <tr key={i} className={f.changed ? 'changed' : ''}>
                  <td>{f.label}</td>
                  <td>{f.old_value || '—'}</td>
                  <td className="arrow">→</td>
                  <td>{f.new_value || '—'}</td>
                  <td>{f.changed ? '⚠ CHANGED' : '✓ UNCHANGED'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </div>
  )
}

function AuditTab({ recordId }) {
  const [events, setEvents] = useState([])
  const [chainResult, setChainResult] = useState(null)

  function load() { api.getAuditTrail(recordId).then(setEvents) }
  useEffect(load, [recordId])

  async function handleVerifyChain() {
    const res = await api.verifyAuditChain(recordId)
    setChainResult(res)
  }

  return (
    <div>
      <button className="btn btn-secondary btn-sm" onClick={handleVerifyChain}>Verify Audit Chain</button>
      {chainResult && (
        <div className={chainResult.valid ? 'success-banner' : 'error-banner'} style={{ marginTop: 12 }}>
          {chainResult.valid ? '🟢 AUDIT CHAIN VALID' : '🔴 AUDIT CHAIN INVALID'} — {chainResult.message}
        </div>
      )}
      <div className="audit-timeline">
        {events.map(e => (
          <div key={e.id} className="audit-item">
            <div className="audit-dot" />
            <div className="audit-body">
              <div className="audit-time">{new Date(e.timestamp).toLocaleString()} · {e.user}</div>
              <div className="audit-type">{e.event_type.replaceAll('_', ' ')}</div>
              {e.details && <div className="audit-details">{e.details}</div>}
              {e.document_hash && <div className="audit-hash">hash: {e.document_hash.slice(0, 16)}…</div>}
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

function CorrectionsTab({ recordId, onChanged }) {
  const [corrections, setCorrections] = useState([])

  function load() {
    api.listCorrections().then(all => setCorrections(all.filter(c => c.record_id === recordId)))
  }
  useEffect(load, [recordId])

  async function handleApprove(id) {
    await api.approveCorrection(id, 'Reviewer B', 'Approved after review')
    load()
    onChanged()
  }
  async function handleReject(id) {
    await api.rejectCorrection(id, 'Reviewer B', 'Rejected after review')
    load()
    onChanged()
  }

  if (corrections.length === 0) return <div className="empty-state">No correction requests yet.</div>

  return (
    <div>
      {corrections.map(c => (
        <div key={c.id} className="correction-row">
          <div>
            <div style={{ fontWeight: 700, fontSize: 13 }}>{c.reason}</div>
            <div style={{ fontSize: 12, color: 'var(--ink-soft)' }}>
              Submitted by {c.submitted_by} · {new Date(c.submitted_at).toLocaleString()}
            </div>
            {c.status !== 'PENDING' && (
              <div style={{ fontSize: 12, color: 'var(--ink-soft)' }}>
                Reviewed by {c.reviewed_by} · {c.review_comment}
              </div>
            )}
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
            {c.status === 'PENDING' ? (
              <>
                <button className="btn btn-success btn-sm" onClick={() => handleApprove(c.id)}>Approve</button>
                <button className="btn btn-danger btn-sm" onClick={() => handleReject(c.id)}>Reject</button>
              </>
            ) : (
              <span className={`badge ${c.status === 'APPROVED' ? 'badge-verified' : 'badge-alert'}`}>{c.status}</span>
            )}
          </div>
        </div>
      ))}
    </div>
  )
}

export default function RecordDetail({ recordId, onBack }) {
  const [record, setRecord] = useState(null)
  const [report, setReport] = useState(null)
  const [tab, setTab] = useState('versions')
  const [showCorrection, setShowCorrection] = useState(false)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState('')

  async function load() {
    const r = await api.getRecord(recordId)
    setRecord(r)
  }
  useEffect(() => { load(); setReport(null) }, [recordId])

  async function handleVerify() {
    setBusy(true)
    try {
      const r = await api.verifyRecord(recordId)
      setReport(r)
      load()
    } finally {
      setBusy(false)
    }
  }

  async function handleSimulateTampering() {
    setBusy(true)
    try {
      await api.simulateTampering(recordId)
      setNotice('Tampering simulated on a working copy of the current version. Click "Verify Integrity" to see the alert.')
      setTimeout(() => setNotice(''), 6000)
    } catch (err) {
      setNotice(err?.response?.data?.detail || 'Unable to simulate tampering.')
    } finally {
      setBusy(false)
    }
  }

  if (!record) return <div className="empty-state">Loading…</div>

  return (
    <div>
      <button className="btn btn-ghost btn-sm" onClick={onBack} style={{ marginBottom: 14 }}>← Back to Dashboard</button>

      <div className="detail-header">
        <div>
          <div className="detail-title">{record.case_id}</div>
          <div className="detail-sub">
            {record.patient_id} · {record.record_type} · {record.record_date} · Current Version V{record.current_version}
          </div>
        </div>
        <StatusBadge status={record.status} />
      </div>

      {notice && <div className="success-banner">{notice}</div>}

      <div className="card">
        <div style={{ fontSize: 12, fontWeight: 700, marginBottom: 6 }}>Registered Hash (V{record.current_version})</div>
        <div className="hash-box">{record.registered_hash}</div>
      </div>

      <div className="action-row">
        <button className="btn btn-primary" onClick={handleVerify} disabled={busy}>Verify Integrity</button>
        <button className="btn btn-secondary" onClick={handleSimulateTampering} disabled={busy}>Simulate Tampering (Demo)</button>
        <button className="btn btn-secondary" onClick={() => setShowCorrection(true)}>Request Correction</button>
      </div>

      <RiskBanner report={report} />

      <div className="tabs" style={{ marginTop: 20 }}>
        <button className={`tab-btn ${tab === 'versions' ? 'active' : ''}`} onClick={() => setTab('versions')}>Version History</button>
        <button className={`tab-btn ${tab === 'compare' ? 'active' : ''}`} onClick={() => setTab('compare')}>Compare Versions</button>
        <button className={`tab-btn ${tab === 'audit' ? 'active' : ''}`} onClick={() => setTab('audit')}>Audit Trail</button>
        <button className={`tab-btn ${tab === 'corrections' ? 'active' : ''}`} onClick={() => setTab('corrections')}>Corrections</button>
      </div>

      {tab === 'versions' && <VersionsTab recordId={recordId} />}
      {tab === 'compare' && <CompareTab recordId={recordId} />}
      {tab === 'audit' && <AuditTab recordId={recordId} />}
      {tab === 'corrections' && <CorrectionsTab recordId={recordId} onChanged={load} />}

      {showCorrection && (
        <CorrectionModal
          recordId={recordId}
          onClose={() => setShowCorrection(false)}
          onSubmitted={() => { setShowCorrection(false); load(); setTab('corrections') }}
        />
      )}
    </div>
  )
}
