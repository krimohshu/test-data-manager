import { useState } from 'react'

export function LabelInputs({ value, onChange, withStatus = false }) {
  const set = (k) => (e) => onChange({ ...value, [k]: e.target.value })
  return (
    <div className="row">
      <input placeholder="environment" value={value.environment || ''} onChange={set('environment')} />
      <input placeholder="release" value={value.release || ''} onChange={set('release')} />
      <input placeholder="app version" value={value.app_version || ''} onChange={set('app_version')} />
      <input placeholder="feature" value={value.feature || ''} onChange={set('feature')} />
      <input placeholder="tag" value={value.tag || ''} onChange={set('tag')} />
      {withStatus && (
        <select value={value.status || ''} onChange={set('status')}>
          <option value="">any status</option>
          {['available', 'leased', 'consumed', 'tainted'].map((s) => <option key={s}>{s}</option>)}
        </select>
      )}
    </div>
  )
}

export function JsonBox({ value, onChange, rows = 12, placeholder }) {
  return <textarea className="json" rows={rows} value={value} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} />
}

export function useStatus() {
  const [msg, setMsg] = useState(null)
  const run = async (fn) => {
    setMsg({ kind: 'info', text: 'Working…' })
    try {
      const text = await fn()
      setMsg(text ? { kind: 'ok', text } : null)
    } catch (e) {
      setMsg({ kind: 'err', text: e.message })
    }
  }
  const view = msg && <div className={`msg ${msg.kind}`}>{msg.text}</div>
  return [run, view]
}

export const Badge = ({ status }) => <span className={`badge ${status}`}>{status}</span>
