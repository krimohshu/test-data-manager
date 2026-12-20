import { StrictMode, useState } from 'react'
import { createRoot } from 'react-dom/client'
import './styles.css'
import Dashboard from './pages/Dashboard.jsx'
import Templates from './pages/Templates.jsx'
import Generate from './pages/Generate.jsx'
import Records from './pages/Records.jsx'
import Maintenance from './pages/Maintenance.jsx'

const PAGES = { Dashboard, Templates, Generate, Records, Maintenance }

function App() {
  const [page, setPage] = useState('Dashboard')
  const [key, setKey] = useState(localStorage.getItem('tdm.apiKey') || '')
  const [user, setUser] = useState(localStorage.getItem('tdm.user') || '')
  const Page = PAGES[page]
  return (
    <>
      <header>
        <strong>Test Data Manager</strong>
        <nav>
          {Object.keys(PAGES).map((p) => (
            <button key={p} className={p === page ? 'active' : ''} onClick={() => setPage(p)}>{p}</button>
          ))}
        </nav>
        <div className="settings">
          <input placeholder="your name" value={user} onChange={(e) => { setUser(e.target.value); localStorage.setItem('tdm.user', e.target.value) }} />
          <input placeholder="API key" type="password" value={key} onChange={(e) => { setKey(e.target.value); localStorage.setItem('tdm.apiKey', e.target.value) }} />
          <a href="/docs" target="_blank" rel="noreferrer">API docs</a>
        </div>
      </header>
      <main><Page /></main>
    </>
  )
}

createRoot(document.getElementById('root')).render(<StrictMode><App /></StrictMode>)
