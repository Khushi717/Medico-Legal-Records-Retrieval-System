import { useState } from 'react'
import api from '../api'

export default function CorrectionModal({ recordId, onClose, onSubmitted }) {
  const [reason, setReason] = useState('')
  const [submittedBy, setSubmittedBy] = useState('Dr. A')
  const [file, setFile] = useState(null)
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(e) {
    e.preventDefault()
    if (!file) { setError('Please choose the corrected PDF file.'); return }
    setSubmitting(true)
    setError('')
    try {
      const form = new FormData()
      form.append('reason', reason)
      form.append('submitted_by', submittedBy)
      form.append('file', file)
      await api.requestCorrection(recordId, form)
      onSubmitted()
    } catch (err) {
      setError(err?.response?.data?.detail || 'Failed to submit correction request.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal-box" onClick={(e) => e.stopPropagation()}>
        <h3>Request Correction</h3>
        <p style={{ fontSize: 12, color: '#4b5563', marginTop: -8 }}>
          This does not prove the correction is factually true — it only records
          that a correction was requested, with a reason, for review.
        </p>
        {error && <div className="error-banner">{error}</div>}
        <form onSubmit={handleSubmit}>
          <div className="form-field">
            <label>Reason</label>
            <textarea rows={3} value={reason} onChange={e => setReason(e.target.value)}
              placeholder="Incorrect examination date" required />
          </div>
          <div className="form-field">
            <label>Requested By</label>
            <select value={submittedBy} onChange={e => setSubmittedBy(e.target.value)}>
              <option>Dr. A</option>
              <option>Dr. B</option>
              <option>Investigator C</option>
            </select>
          </div>
          <div className="form-field">
            <label>Corrected PDF</label>
            <input type="file" accept="application/pdf" onChange={e => setFile(e.target.files[0])} required />
          </div>
          <div className="modal-actions">
            <button type="button" className="btn btn-ghost" onClick={onClose}>Cancel</button>
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting ? 'Submitting…' : 'Submit Correction'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
