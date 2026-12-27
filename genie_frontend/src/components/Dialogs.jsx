import { useEffect, useState } from 'react'
import { api } from '../api'
import { rupees, STAGES } from '../format'
import Dialog from './Dialog'
import ProfileFields from './ProfileFields'

export function ProfileDialog({ profile, onSaved, onClose }) {
  const [draft, setDraft] = useState({
    ...profile, allergens: [...profile.allergens, ...profile.unverified_allergens],
  })
  const [error, setError] = useState('')
  const save = async (event) => {
    event.preventDefault()
    const { name, address, city, diet, allergens, budget } = draft
    try {
      onSaved(await api.put('/me', { name, address, city, diet, allergens, budget }))
    } catch (problem) {
      setError(problem.message)
    }
  }
  return (
    <Dialog title="Your food rules" onClose={onClose}>
      <form onSubmit={save}>
        <ProfileFields value={draft} onChange={setDraft} />
        {error && <p className="form-error" role="alert">{error}</p>}
        <button className="button primary full">Save rules</button>
      </form>
    </Dialog>
  )
}

export function OrdersDialog({ onClose, onRepeat }) {
  const [orders, setOrders] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    api.get('/orders').then((r) => setOrders(r.orders)).catch((problem) => setError(problem.message))
  }, [])
  const stage = (status) => STAGES.find(([id]) => id === status)?.[1] || 'Cancelled'
  return (
    <Dialog title="Past orders" onClose={onClose}>
      {error && <p className="form-error" role="alert">{error}</p>}
      {!orders && !error && <p className="working">Finding your tickets</p>}
      {orders?.length === 0 && <p>No orders yet. Your first one will show up here.</p>}
      <ul className="past-orders">
        {orders?.map((o) => (
          <li key={o.order_id}>
            <div><strong>{o.restaurant_name}</strong>
              <p>{o.items.map((i) => `${i.quantity} × ${i.name}`).join(', ')}</p>
              <p className="hint">{new Date(o.placed_at).toLocaleString('en-IN', {
                day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })}, {stage(o.status).toLowerCase()}</p>
            </div>
            <div className="past-buy"><b>{rupees(o.total)}</b>
              <button type="button" className="button small quiet"
                onClick={() => onRepeat(`My usual from ${o.restaurant_name}`)}>Order again</button></div>
          </li>
        ))}
      </ul>
    </Dialog>
  )
}

export function ConnectDialog({ onClose }) {
  const url = `${window.location.origin}/mcp`
  const [token, setToken] = useState('')
  const [error, setError] = useState('')
  const [client, setClient] = useState('Cursor')
  const key = token || 'YOUR_TOKEN'
  const setups = {
    Cursor: JSON.stringify({ mcpServers: { twiggy: { url, headers: { Authorization: `Bearer ${key}` } } } }, null, 2),
    'Claude Desktop': JSON.stringify({ mcpServers: { twiggy: { command: 'npx', args: ['-y', 'mcp-remote',
      url, '--header', `Authorization: Bearer ${key}`] } } }, null, 2),
    'MCP Inspector': `npx @modelcontextprotocol/inspector --cli ${url} \\\n  --transport http --method tools/list \\\n  --header "Authorization: Bearer ${key}"`,
  }
  const create = async () => {
    try {
      setToken((await api.post('/me/mcp-token')).token)
    } catch (problem) {
      setError(problem.message)
    }
  }
  return (
    <Dialog title="Use Twiggy in your own AI" onClose={onClose} wide>
      <p>Twiggy speaks MCP, so Claude, Cursor and other assistants can order for you. The same
        diet, allergy and confirmation rules apply there.</p>
      <Copyable name="Server address" text={url} />
      {token ? <Copyable name="Your token, valid for 24 hours. Keep it private." text={token} />
        : <button type="button" className="button primary" onClick={create}>Create my token</button>}
      {error && <p className="form-error" role="alert">{error}</p>}
      <div className="chips" aria-label="Your assistant">
        {Object.keys(setups).map((name) => (
          <button key={name} type="button" className="chip" aria-pressed={client === name}
            onClick={() => setClient(name)}>{name}</button>
        ))}
      </div>
      <Copyable name={`Setup for ${client}`} text={setups[client]} />
    </Dialog>
  )
}

function Copyable({ name, text }) {
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    await navigator.clipboard.writeText(text)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }
  return (
    <div className="copyable">
      <div><span>{name}</span>
        <button type="button" className="link" onClick={copy}>{copied ? 'Copied' : 'Copy'}</button></div>
      <pre>{text}</pre>
    </div>
  )
}
