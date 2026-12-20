import { useEffect, useState } from 'react'
import { api } from '../api.js'

export default function Dashboard() {
  const [s, setS] = useState(null)
  const [err, setErr] = useState(null)
  useEffect(() => { api('GET', '/api/stats').then(setS).catch((e) => setErr(e.message)) }, [])
  if (err) return <div className="msg err">{err}</div>
  if (!s) return <p>Loading…</p>
  return (
    <>
      <div className="tiles">
        <div className="tile"><span>Templates</span><b>{s.templates}</b></div>
        <div className="tile"><span>Total records</span><b>{s.total}</b></div>
        {['available', 'leased', 'consumed', 'tainted'].map((k) => (
          <div key={k} className={`tile ${k}`}><span>{k}</span><b>{s.by_status[k] || 0}</b></div>
        ))}
      </div>
      <div className="grid2">
        <section>
          <h3>By template</h3>
          <table><thead><tr><th>Template</th><th>Status</th><th>Count</th></tr></thead>
            <tbody>{s.by_template.map((r, i) => <tr key={i}><td>{r.template}</td><td>{r.status}</td><td>{r.count}</td></tr>)}</tbody>
          </table>
        </section>
        <section>
          <h3>By release</h3>
          <table><thead><tr><th>Release</th><th>Count</th></tr></thead>
            <tbody>{s.by_release.map((r, i) => <tr key={i}><td>{r.release}</td><td>{r.count}</td></tr>)}</tbody>
          </table>
        </section>
      </div>
    </>
  )
}
