import { useState } from 'react'
import { api, clean } from '../api.js'
import { LabelInputs, useStatus } from '../components.jsx'

function toFilter(v, template, before) {
  return clean({ ...v, template_name: template, created_before: before || null })
}

export default function Maintenance() {
  const [taintF, setTaintF] = useState({})
  const [taintTpl, setTaintTpl] = useState('')
  const [before, setBefore] = useState('')
  const [reason, setReason] = useState('')
  const [promoteF, setPromoteF] = useState({})
  const [target, setTarget] = useState({})
  const [statuses, setStatuses] = useState({ tainted: true, consumed: true })
  const [olderThan, setOlderThan] = useState(0)
  const [run, status] = useStatus()

  const cleanup = (dry_run) => run(async () => {
    const r = await api('POST', '/api/cleanup', { statuses: Object.keys(statuses).filter((k) => statuses[k]), older_than_days: Number(olderThan), include_expired: true, dry_run })
    return dry_run ? `Dry run: ${r.affected} records would be deleted` : `Deleted ${r.affected} records`
  })

  return (
    <>
      <section>
        <h3>Taint data</h3>
        <p className="hint">Mark data as unusable, e.g. after a release changes the schema, an environment refresh, or by date. Tainted data is never handed out by checkout.</p>
        <div className="row">
          <input placeholder="template" value={taintTpl} onChange={(e) => setTaintTpl(e.target.value)} />
          <label>Created before <input type="date" value={before} onChange={(e) => setBefore(e.target.value)} /></label>
        </div>
        <LabelInputs value={taintF} onChange={setTaintF} withStatus />
        <div className="row">
          <input placeholder="reason (required)" value={reason} onChange={(e) => setReason(e.target.value)} style={{ flex: 2 }} />
          <button className="primary" disabled={!reason} onClick={() => run(async () => `Tainted ${(await api('POST', '/api/taint', { filter: toFilter(taintF, taintTpl, before), reason })).affected} records`)}>Taint matching</button>
          <button onClick={() => run(async () => `Untainted ${(await api('POST', '/api/untaint', toFilter(taintF, taintTpl, before))).affected} records`)}>Untaint matching</button>
        </div>
      </section>

      <section>
        <h3>Promote data to a new release</h3>
        <p className="hint">Copy still-valid data forward to a new release / app version. Originals stay untouched for older test runs.</p>
        <h4>From</h4><LabelInputs value={promoteF} onChange={setPromoteF} withStatus />
        <h4>To</h4><LabelInputs value={target} onChange={setTarget} />
        <button className="primary" onClick={() => run(async () => {
          const { tag, ...t } = clean(target)
          return `Promoted ${(await api('POST', '/api/promote', { filter: clean(promoteF), target: { ...t, tags: tag ? [tag] : [] } })).affected} records`
        })}>Promote</button>
      </section>

      <section>
        <h3>Clean up</h3>
        <p className="hint">Deletes records in the chosen states plus any past their TTL. Run a dry run first. The pipeline can run this nightly.</p>
        <div className="row">
          {['tainted', 'consumed', 'available'].map((s) => (
            <label key={s}><input type="checkbox" checked={!!statuses[s]} onChange={(e) => setStatuses({ ...statuses, [s]: e.target.checked })} /> {s}</label>
          ))}
          <label>Older than (days) <input type="number" min="0" value={olderThan} onChange={(e) => setOlderThan(e.target.value)} /></label>
          <button onClick={() => cleanup(true)}>Dry run</button>
          <button className="danger" onClick={() => cleanup(false)}>Delete</button>
        </div>
      </section>
      {status}
    </>
  )
}
