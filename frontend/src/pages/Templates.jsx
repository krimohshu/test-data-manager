import { useEffect, useState } from 'react'
import { api } from '../api.js'
import { JsonBox, useStatus } from '../components.jsx'

const SIMPLE_TYPES = ['faker', 'pattern', 'enum', 'int', 'float', 'bool', 'uuid', 'date', 'const']

const EXAMPLE = {
  customerId: { type: 'pattern', pattern: 'CUST-#####' },
  firstName: { type: 'faker', provider: 'first_name' },
  email: { type: 'faker', provider: 'email' },
  tier: { type: 'enum', values: ['GOLD', 'SILVER', 'BRONZE'] },
  age: { type: 'int', min: 18, max: 90 },
  address: { type: 'object', fields: { city: { type: 'faker', provider: 'city' }, postcode: { type: 'faker', provider: 'postcode' } } },
}

// form rows <-> fields JSON
const toRows = (fields) => Object.entries(fields).map(([name, spec]) => ({ name, ...(typeof spec === 'object' ? spec : { type: 'const', value: spec }) }))
function toFields(rows) {
  const out = {}
  for (const { name, ...spec } of rows) {
    if (!name) continue
    if (spec.type === 'enum' && typeof spec.values === 'string') spec.values = spec.values.split(',').map((v) => v.trim()).filter(Boolean)
    for (const k of ['min', 'max']) if (spec[k] !== undefined && spec[k] !== '') spec[k] = Number(spec[k])
    out[name] = spec
  }
  return out
}

function FieldRow({ row, onChange, onRemove, providers }) {
  const set = (k) => (e) => onChange({ ...row, [k]: e.target.value })
  const nested = row.type === 'object' || row.type === 'list'
  return (
    <div className="row field">
      <input placeholder="field name" value={row.name} onChange={set('name')} />
      <select value={row.type} onChange={(e) => onChange({ name: row.name, type: e.target.value })} disabled={nested}>
        {(nested ? [row.type] : SIMPLE_TYPES).map((t) => <option key={t}>{t}</option>)}
      </select>
      {row.type === 'faker' && (
        <select value={row.provider || ''} onChange={set('provider')}>
          <option value="">provider…</option>
          {providers.map((p) => <option key={p}>{p}</option>)}
        </select>
      )}
      {row.type === 'pattern' && <input placeholder="e.g. ACC-####-??" value={row.pattern || ''} onChange={set('pattern')} />}
      {row.type === 'enum' && <input placeholder="A, B, C" value={Array.isArray(row.values) ? row.values.join(', ') : row.values || ''} onChange={set('values')} />}
      {(row.type === 'int' || row.type === 'float') && <><input placeholder="min" value={row.min ?? ''} onChange={set('min')} /><input placeholder="max" value={row.max ?? ''} onChange={set('max')} /></>}
      {row.type === 'date' && <><input placeholder="start e.g. -30y" value={row.start || ''} onChange={set('start')} /><input placeholder="end e.g. today" value={row.end || ''} onChange={set('end')} /></>}
      {row.type === 'const' && <input placeholder="value" value={row.value ?? ''} onChange={set('value')} />}
      {nested && <span className="hint">nested — edit in JSON mode</span>}
      <button className="link" onClick={onRemove}>remove</button>
    </div>
  )
}

export default function Templates() {
  const [list, setList] = useState([])
  const [providers, setProviders] = useState([])
  const [name, setName] = useState('')
  const [desc, setDesc] = useState('')
  const [mode, setMode] = useState('form')
  const [rows, setRows] = useState(toRows(EXAMPLE))
  const [json, setJson] = useState(JSON.stringify(EXAMPLE, null, 2))
  const [versions, setVersions] = useState([])
  const [run, status] = useStatus()

  const load = () => api('GET', '/api/templates').then(setList)
  useEffect(() => { load(); api('GET', '/api/generators').then((g) => setProviders(g.faker_providers)) }, [])

  const switchMode = (m) => {
    if (m === mode) return
    if (m === 'json') setJson(JSON.stringify(toFields(rows), null, 2))
    else run(async () => { setRows(toRows(JSON.parse(json))) })
    setMode(m)
  }

  const edit = async (t) => {
    setName(t.name); setDesc(t.description || '')
    setRows(toRows(t.fields)); setJson(JSON.stringify(t.fields, null, 2))
    setVersions(await api('GET', `/api/templates/${t.name}/versions`))
  }

  const save = () => run(async () => {
    const fields = mode === 'json' ? JSON.parse(json) : toFields(rows)
    const t = await api('POST', '/api/templates', { name, description: desc, fields })
    await load(); await edit(t)
    return `Saved ${t.name} v${t.version}`
  })

  return (
    <div className="grid2 wide-right">
      <section>
        <h3>Templates</h3>
        <button onClick={() => { setName(''); setDesc(''); setVersions([]) }}>+ New</button>
        <ul className="list">
          {list.map((t) => <li key={t.id} onClick={() => edit(t)}><b>{t.name}</b> <span className="hint">v{t.version}</span><br /><small>{t.description}</small></li>)}
        </ul>
      </section>
      <section>
        <h3>{name ? `Edit ${name}` : 'New template'} <small className="hint">(saving creates a new immutable version)</small></h3>
        <div className="row">
          <input placeholder="template name" value={name} onChange={(e) => setName(e.target.value)} />
          <input placeholder="description" value={desc} onChange={(e) => setDesc(e.target.value)} style={{ flex: 2 }} />
        </div>
        <div className="tabs">
          <button className={mode === 'form' ? 'active' : ''} onClick={() => switchMode('form')}>Form</button>
          <button className={mode === 'json' ? 'active' : ''} onClick={() => switchMode('json')}>JSON</button>
        </div>
        {mode === 'form' ? (
          <>
            {rows.map((r, i) => (
              <FieldRow key={i} row={r} providers={providers}
                onChange={(nr) => setRows(rows.map((x, j) => (j === i ? nr : x)))}
                onRemove={() => setRows(rows.filter((_, j) => j !== i))} />
            ))}
            <button onClick={() => setRows([...rows, { name: '', type: 'faker', provider: '' }])}>+ Field</button>
          </>
        ) : <JsonBox value={json} onChange={setJson} rows={18} />}
        <div className="row"><button className="primary" onClick={save} disabled={!name}>Save version</button></div>
        {status}
        {versions.length > 0 && (
          <>
            <h4>Version history</h4>
            <table><thead><tr><th>Version</th><th>Created</th><th>By</th><th /></tr></thead>
              <tbody>{versions.map((v) => (
                <tr key={v.id}><td>v{v.version}</td><td>{new Date(v.created_at).toLocaleString()}</td><td>{v.created_by}</td>
                  <td><button className="link" onClick={() => { setRows(toRows(v.fields)); setJson(JSON.stringify(v.fields, null, 2)) }}>load</button></td></tr>
              ))}</tbody>
            </table>
          </>
        )}
      </section>
    </div>
  )
}
