import { useEffect, useState } from 'react'
import { api, clean, download } from '../api.js'
import { JsonBox, LabelInputs, useStatus } from '../components.jsx'

export default function Generate() {
  const [templates, setTemplates] = useState([])
  const [source, setSource] = useState('template') // template | adhoc | import
  const [tpl, setTpl] = useState('')
  const [version, setVersion] = useState('')
  const [count, setCount] = useState(10)
  const [labels, setLabels] = useState({})
  const [overrides, setOverrides] = useState('')
  const [adhoc, setAdhoc] = useState('{\n  "orderId": {"type": "pattern", "pattern": "ORD-######"},\n  "amount": {"type": "float", "min": 1, "max": 500}\n}')
  const [importJson, setImportJson] = useState('[\n  {"sku": "SKU-1", "price": 9.99}\n]')
  const [seed, setSeed] = useState('')
  const [ttl, setTtl] = useState('')
  const [result, setResult] = useState(null)
  const [run, status] = useStatus()

  useEffect(() => { api('GET', '/api/templates').then((t) => { setTemplates(t); if (t[0]) setTpl(t[0].name) }) }, [])

  const lbl = () => { const { tag, ...rest } = clean(labels); return { ...rest, tags: tag ? [tag] : [] } }

  const go = (persist) => run(async () => {
    if (source === 'import') {
      const data = JSON.parse(importJson)
      const r = await api('POST', '/api/records/import', clean({ records: Array.isArray(data) ? data : [data], template_name: tpl || null, labels: lbl(), ttl_days: ttl ? Number(ttl) : null }))
      setResult(null)
      return `Imported ${r.affected} records (ids ${r.ids[0]}…${r.ids.at(-1)})`
    }
    const body = clean({
      count: Number(count), persist, labels: lbl(),
      seed: seed ? Number(seed) : null, ttl_days: ttl ? Number(ttl) : null,
      overrides: overrides.trim() ? JSON.parse(overrides) : null,
      ...(source === 'template' ? { template_name: tpl, template_version: version ? Number(version) : null } : { fields: JSON.parse(adhoc) }),
    })
    const r = await api('POST', '/api/generate', body)
    setResult(r)
    return persist ? `Stored ${r.count} records in batch ${r.batch_id}` : `Preview of ${r.count} records (not stored)`
  })

  return (
    <section>
      <h3>Generate or import data</h3>
      <div className="tabs">
        {[['template', 'From template'], ['adhoc', 'Ad-hoc JSON spec'], ['import', 'Import my JSON']].map(([k, t]) => (
          <button key={k} className={source === k ? 'active' : ''} onClick={() => setSource(k)}>{t}</button>
        ))}
      </div>
      <div className="row">
        {source !== 'adhoc' && (
          <select value={tpl} onChange={(e) => setTpl(e.target.value)}>
            {source === 'import' && <option value="">(no template)</option>}
            {templates.map((t) => <option key={t.name} value={t.name}>{t.name} (latest v{t.version})</option>)}
          </select>
        )}
        {source === 'template' && <input placeholder="version (latest)" value={version} onChange={(e) => setVersion(e.target.value)} />}
        {source !== 'import' && <label>Count <input type="number" min="1" max="10000" value={count} onChange={(e) => setCount(e.target.value)} /></label>}
        {source !== 'import' && <input placeholder="seed (repeatable data)" value={seed} onChange={(e) => setSeed(e.target.value)} />}
        <input placeholder="TTL days (auto clean)" value={ttl} onChange={(e) => setTtl(e.target.value)} />
      </div>
      <h4>Labels</h4>
      <LabelInputs value={labels} onChange={setLabels} />
      {source === 'adhoc' && <><h4>Field spec</h4><JsonBox value={adhoc} onChange={setAdhoc} /></>}
      {source === 'import' && <><h4>Records (JSON array)</h4><JsonBox value={importJson} onChange={setImportJson} /></>}
      {source !== 'import' && <><h4>Overrides (optional, fixed values)</h4><JsonBox rows={3} value={overrides} onChange={setOverrides} placeholder='{"tier": "GOLD", "address": {"city": "Leeds"}}' /></>}
      <div className="row">
        {source !== 'import' && <button onClick={() => go(false)}>Preview</button>}
        <button className="primary" onClick={() => go(true)}>{source === 'import' ? 'Import' : 'Generate & store'}</button>
        {result && <button onClick={() => download(`tdm-${result.batch_id || 'preview'}.json`, result.records)}>Download JSON</button>}
      </div>
      {status}
      {result && <pre className="out">{JSON.stringify(result.records.slice(0, 20), null, 2)}{result.records.length > 20 ? '\n… (download for all)' : ''}</pre>}
    </section>
  )
}
