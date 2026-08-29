import { useState } from 'react'
import api from '../api'

export default function UploadModal({ onClose, onUploaded }) {
  const [caseId, setCaseId] = useState('')
  const [patientId, setPatientId] = useState('')
  const [recordType, setRecordType] = useState('Injury Report')
  const [recordDate, setRecordDate] = useState('')
  const [createdBy, setCreatedBy] = useState('Dr. A')
  const [file, setFile] = useState(null)
  const [error, setError] = useState('')
  const [submitting, setSubmitting] = useState(false)

  async function handleSubmit(e) {
    e.preventDefault()
    if (!file) { setError('Please choose a PDF file.'); return }
    setSubmitting(true)
    setError('')
    try {
      const form = new FormData()
      form.append('case_id', caseId)
      form.append('patient_id', patientId)
      form.append('record_type', recordType)
      form.append('record_date', recordDate)
      form.append('created_by', createdBy)
      form.append('file', file)
      await api.uploadRecord(form)
      onUploaded()
    } catch (err) {
      setError(err?.response?.data?.detail || 'Upload failed.')
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div className="modal-overlay" onClick={onClose}>
      <div className="modal-box" onClick={(e) => e.stopPropagation()}>
        <h3>Upload Medico-Legal Record</h3>
        {error && <div className="error-banner">{error}</div>}
        <form onSubmit={handleSubmit}>
          <div className="form-field">
            <label>Case ID</label>
            <input type="text" value={caseId} onChange={e => setCaseId(e.target.value)} placeholder="CASE-003" required />
          </div>
          <div className="form-field">
            <label>Patient ID</label>
            <input type="text" value={patientId} onChange={e => setPatientId(e.target.value)} placeholder="PAT-003" required />
          </div>
          <div className="form-field">
            <label>Record Type</label>
            <select value={recordType} onChange={e => setRecordType(e.target.value)}>
              <option>Injury Report</option>
              <option>Medical Examination</option>
              <option>Autopsy Report</option>
              <option>Discharge Summary</option>
            </select>
          </div>
          <div className="form-field">
            <label>Record Date</label>
            <input type="text" value={recordDate} onChange={e => setRecordDate(e.target.value)} placeholder="2026-08-29" required />
          </div>
          <div className="form-field">
            <label>Uploaded By</label>
            <select value={createdBy} onChange={e => setCreatedBy(e.target.value)}>
              <option>Dr. A</option>
              <option>Dr. B</option>
              <option>Investigator C</option>
            </select>
          </div>
          <div className="form-field">
            <label>PDF File (synthetic data only)</label>
            <input type="file" accept="application/pdf" onChange={e => setFile(e.target.files[0])} required />
          </div>
          <div className="modal-actions">
            <button type="button" className="btn btn-ghost" onClick={onClose}>Cancel</button>
            <button type="submit" className="btn btn-primary" disabled={submitting}>
              {submitting ? 'Uploading…' : 'Upload & Fingerprint'}
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
