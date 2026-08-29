import axios from 'axios'

const client = axios.create({
  baseURL: 'http://127.0.0.1:8080',
})

export const api = {
  // Records
  listRecords: () => client.get('/records').then(r => r.data),
  getRecord: (id) => client.get(`/records/${id}`).then(r => r.data),
  uploadRecord: (formData) =>
    client.post('/records/upload', formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    }).then(r => r.data),
  verifyRecord: (id) => client.post(`/records/${id}/verify`).then(r => r.data),
  getVersions: (id) => client.get(`/records/${id}/versions`).then(r => r.data),
  compareVersions: (id, v1, v2) =>
    client.get(`/records/${id}/compare/${v1}/${v2}`).then(r => r.data),

  // Corrections
  requestCorrection: (id, formData) =>
    client.post(`/records/${id}/correction`, formData, {
      headers: { 'Content-Type': 'multipart/form-data' },
    }).then(r => r.data),
  listCorrections: () => client.get('/corrections').then(r => r.data),
  approveCorrection: (id, reviewedBy, comment) => {
    const form = new FormData()
    form.append('reviewed_by', reviewedBy)
    form.append('review_comment', comment || '')
    return client.post(`/corrections/${id}/approve`, form).then(r => r.data)
  },
  rejectCorrection: (id, reviewedBy, comment) => {
    const form = new FormData()
    form.append('reviewed_by', reviewedBy)
    form.append('review_comment', comment || '')
    return client.post(`/corrections/${id}/reject`, form).then(r => r.data)
  },

  // Audit
  getAuditTrail: (id) => client.get(`/records/${id}/audit`).then(r => r.data),
  verifyAuditChain: (id) => client.post(`/records/${id}/verify-audit-chain`).then(r => r.data),

  // Search & dashboard
  search: (q) => client.get('/search', { params: { q } }).then(r => r.data),
  dashboard: () => client.get('/dashboard').then(r => r.data),

  // Demo
  loadDemoData: () => client.post('/demo/load').then(r => r.data),
  simulateTampering: (id) => client.post(`/records/${id}/simulate-tampering`).then(r => r.data),

  // AI Investigation Assistant
  investigate: (payload) => client.post('/api/investigate', payload).then(r => r.data),
  getCaseRecords: (caseId, params = {}) => client.get(`/api/cases/${caseId}/records`, { params }).then(r => r.data),
  getCaseAudit: (caseId, params = {}) => client.get(`/api/cases/${caseId}/audit`, { params }).then(r => r.data),
  getCaseTimeline: (caseId, params = {}) => client.get(`/api/cases/${caseId}/timeline`, { params }).then(r => r.data),
  getCaseIntegrity: (caseId, params = {}) => client.get(`/api/cases/${caseId}/integrity`, { params }).then(r => r.data),
}

export default api
