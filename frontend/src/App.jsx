import { useState } from 'react'
import Dashboard from './components/Dashboard'
import RecordDetail from './components/RecordDetail'
import InvestigationAssistant from './components/InvestigationAssistant'

export default function App() {
  const [currentTab, setCurrentTab] = useState('dashboard') // dashboard | investigation
  const [selectedRecordId, setSelectedRecordId] = useState(null)

  return (
    <div className="app-shell">
      <div className="topbar">
        <div className="topbar-title">
          <div className="name">Medico-Legal Records Integrity System</div>
          <div className="sub">Record Integrity · Version History · Audit Trail · AI Investigation</div>
        </div>
        <div className="topbar-actions">
          <button
            className={`btn ${currentTab === 'dashboard' && !selectedRecordId ? 'btn-primary' : 'btn-secondary'}`}
            onClick={() => { setSelectedRecordId(null); setCurrentTab('dashboard') }}
          >
            📊 Dashboard
          </button>
          <button
            className={`btn ${currentTab === 'investigation' && !selectedRecordId ? 'btn-primary' : 'btn-secondary'}`}
            onClick={() => { setSelectedRecordId(null); setCurrentTab('investigation') }}
          >
            🤖 AI Investigation Assistant
          </button>
        </div>
      </div>

      <div className="main-content">
        {selectedRecordId ? (
          <RecordDetail recordId={selectedRecordId} onBack={() => setSelectedRecordId(null)} />
        ) : currentTab === 'investigation' ? (
          <InvestigationAssistant onOpenRecord={setSelectedRecordId} />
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
