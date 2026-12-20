import { useEffect, useState } from 'react'
import { api, clean, download } from '../api.js'
import { Badge, JsonBox, LabelInputs, useStatus } from '../components.jsx'

const PAGE = 50

function Detail({ id, onSaved }) {
  const [rec, setRec] = useState(null)
  const [hist, setHist] = useState([])
  const [json, setJson] = useState('')
  const [note, setNote] = useState('')
  const [run, status] = useStatus()
  const load = async () => {
    const r = await api('GET', `/api/records/${id}`)
    setRec(r); setJson(JSON.stringify(r.data, null, 2))
    setHist(await api('GET', `/api/records/${id}/history`))
  }
  useEffect(() => { load() }, [id])
  if (!rec) return null
  const save = () => run(async () => {
    await api('PATCH', `/api/records/${id}`, { data: JSON.parse(json), merge: false, note })
    await load(); onSaved()
    return 'Saved as new revision'
  })
  return (
    <section className="detail">
      <h3>Record #{rec.id} <Badge status={rec.status} /> <small className="hint">rev {rec.revision}</small></h3>
      <p className="hint">{rec.template_name} v{rec.template_version} · {rec.environment} · {rec.release} · {rec.app_version} · {rec.feature}
        {rec.tainted_reason && <> · tainted: {rec.tainted_reason}</>}{rec.leased_by && <> · leased by {rec.leased_by}</>}</p>
      <JsonBox value={json} onChange={setJson} rows={14} />
      <div className="row"><input placeholder="change note" value={note} onChange={(e) => setNote(e.target.value)} /><button className="primary" onClick={save}>Save revision</button></div>
      {status}
      <h4>History</h4>
      <table><thead><tr><th>Rev</th><th>Action</th><th>Status</th><th>When</th><th>By</th><th>Note</th><th /></tr></thead>
        <tbody>{hist.map((h, i) => (
          <tr key={i}><td>{h.revision}</td><td>{h.action}</td><td>{h.status}</td><td>{new Date(h.changed_at).toLocaleString()}</td><td>{h.changed_by}</td><td>{h.note}</td>
            <td><button className="link" onClick={() => setJson(JSON.stringify(h.data, null, 2))}>load</button></td></tr>
        ))}</tbody>
      </table>
    </section>
  )
}

export default function Records() {
  const [filter, setFilter] = useState({ status: '' })
  const [template, setTemplate] = useState('')
  const [page, setPage] = useState({ total: 0, items: [] })
  const [offset, setOffset] = useState(0)
  const [sel, setSel] = useState(new Set())
  const [open, setOpen] = useState(null)
  const [reason, setReason] = useState('')
  const [run, status] = useStatus()

  const f = () => clean({ ...filter, template_name: template })
  const load = (off = offset) => run(async () => { setPage(await api('POST', `/api/records/search?limit=${PAGE}&offset=${off}`, f())); setSel(new Set()) })
  useEffect(() => { load(0) }, [])

  const ids = [...sel]
  const act = (label, fn) => run(async () => { const r = await fn(); await load(); return `${label}: ${r?.affected ?? ids.length} records` })
  const toggle = (id) => { const s = new Set(sel); s.has(id) ? s.delete(id) : s.add(id); setSel(s) }
  const keys = [...new Set(page.items.flatMap((r) => Object.keys(r.data)))].slice(0, 5)

  return (
    <>
      <section>
        <h3>Records <small className="hint">{page.total} matching</small></h3>
        <div className="row"><input placeholder="template" value={template} onChange={(e) => setTemplate(e.target.value)} /></div>
        <LabelInputs value={filter} onChange={setFilter} withStatus />
        <div className="row">
          <button className="primary" onClick={() => { setOffset(0); load(0) }}>Search</button>
          <button onClick={() => run(async () => { const all = await api('POST', '/api/records/search?limit=10000', f()); download('tdm-records.json', all.items); return `Exported ${all.items.length}` })}>Export JSON</button>
        </div>
        <div className="row actions">
          <span>{sel.size} selected:</span>
          <input placeholder="taint reason" value={reason} onChange={(e) => setReason(e.target.value)} />
          <button disabled={!sel.size || !reason} onClick={() => act('Tainted', () => api('POST', '/api/taint', { filter: { ids }, reason }))}>Taint</button>
          <button disabled={!sel.size} onClick={() => act('Untainted', () => api('POST', '/api/untaint', { ids }))}>Untaint</button>
          <button disabled={!sel.size} onClick={() => act('Released', () => api('POST', '/api/records/release', ids))}>Release</button>
          <button disabled={!sel.size} onClick={() => act('Consumed', () => api('POST', '/api/records/release?consumed=true', ids))}>Mark consumed</button>
          <button disabled={!sel.size} className="danger" onClick={() => act('Deleted', async () => { for (const id of ids) await api('DELETE', `/api/records/${id}`) })}>Delete</button>
        </div>
        {status}
        <table className="records">
          <thead><tr><th><input type="checkbox" onChange={(e) => setSel(new Set(e.target.checked ? page.items.map((r) => r.id) : []))} /></th>
            <th>ID</th><th>Status</th><th>Template</th><th>Env</th><th>Release</th><th>App ver</th><th>Feature</th>{keys.map((k) => <th key={k}>{k}</th>)}</tr></thead>
          <tbody>{page.items.map((r) => (
            <tr key={r.id} className={open === r.id ? 'open' : ''}>
              <td><input type="checkbox" checked={sel.has(r.id)} onChange={() => toggle(r.id)} /></td>
              <td><button className="link" onClick={() => setOpen(r.id)}>{r.id}</button></td>
              <td><Badge status={r.status} /></td><td>{r.template_name}{r.template_version ? ` v${r.template_version}` : ''}</td>
              <td>{r.environment}</td><td>{r.release}</td><td>{r.app_version}</td><td>{r.feature}</td>
              {keys.map((k) => <td key={k}>{typeof r.data[k] === 'object' ? '{…}' : String(r.data[k] ?? '')}</td>)}
            </tr>
          ))}</tbody>
        </table>
        <div className="row">
          <button disabled={offset === 0} onClick={() => { const o = Math.max(0, offset - PAGE); setOffset(o); load(o) }}>‹ Prev</button>
          <span>{page.total ? offset + 1 : 0}–{Math.min(offset + PAGE, page.total)} of {page.total}</span>
          <button disabled={offset + PAGE >= page.total} onClick={() => { const o = offset + PAGE; setOffset(o); load(o) }}>Next ›</button>
        </div>
      </section>
      {open && <Detail id={open} onSaved={() => load()} />}
    </>
  )
}
