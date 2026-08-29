import { useState } from 'react'
import Dashboard from './components/Dashboard'
import RecordDetail from './components/RecordDetail'

export default function App() {
  const [selectedRecordId, setSelectedRecordId] = useState(null)

  return (
    <div className="app-shell">
      <div className="topbar">
        <div className="topbar-title">
          <div className="name">Medico-Legal Records Integrity System</div>
          <div className="sub">Record Integrity · Version History · Audit Trail · Verification</div>
        </div>
      </div>

      <div className="main-content">
        {selectedRecordId ? (
          <RecordDetail recordId={selectedRecordId} onBack={() => setSelectedRecordId(null)} />
        ) : (
          <Dashboard onOpenRecord={setSelectedRecordId} />
        )}
      </div>

      <div className="footer-disclaimer">
        <strong>Disclaimer:</strong> This prototype is a records management and integrity-verification tool.
        It does not provide medical, legal, or forensic advice and does not determine the factual authenticity
        or legal admissibility of records. Use synthetic data only.
      </div>
    </div>
  )
}
