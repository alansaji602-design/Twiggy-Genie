import { useState } from 'react'
import { api } from '../api'
import { BLANK_PROFILE } from '../format'
import Dialog from './Dialog'
import { FoodMark } from './Icons'
import ProfileFields from './ProfileFields'

const DINERS = [
  { id: 'meera', name: 'Meera', mark: 'veg', about: 'Vegetarian, allergic to peanuts', city: 'Bengaluru' },
  { id: 'harsh', name: 'Harsh', mark: 'veg', about: 'Jain food only', city: 'Mumbai' },
  { id: 'daniel', name: 'Daniel', mark: 'nonveg', about: 'Eats everything but shellfish', city: 'Chennai' },
]

export default function Landing({ onSignedIn }) {
  const [form, setForm] = useState(null) // 'login' | 'register'
  const [opening, setOpening] = useState('')
  const [error, setError] = useState('')

  const tryAs = async (who) => {
    setOpening(who)
    setError('')
    try {
      onSignedIn(await api.post(`/auth/demo/${who}`))
    } catch (problem) {
      setError(problem.message)
      setOpening('')
    }
  }

  return (
    <div className="landing">
      <header className="landing-bar">
        <span className="wordmark">Twiggy Genie</span>
        <div>
          <button type="button" className="button ghost" onClick={() => setForm('login')}>Log in</button>
          <button type="button" className="button haldi" onClick={() => setForm('register')}>Sign up</button>
        </div>
      </header>
      <main className="landing-main">
        <section className="pitch">
          <h1>Say what you feel like eating.</h1>
          <p className="lead">
            Genie finds it, checks every dish against your diet and allergies, and writes up the
            order. Nothing is placed until you say yes.
          </p>
          <h2>Try it as one of these people</h2>
          <div className="diners">
            {DINERS.map((d) => (
              <button key={d.id} type="button" className="diner" onClick={() => tryAs(d.id)}
                disabled={Boolean(opening)}>
                <FoodMark type={d.mark} />
                <span><strong>{d.name}</strong>{d.about}</span>
                <em>{opening === d.id ? 'Setting the table…' : d.city}</em>
              </button>
            ))}
          </div>
          <p className="hint on-dark">No sign-up needed. You get your own private demo account.</p>
          {error && <p className="form-error" role="alert">{error}</p>}
        </section>
        <SampleTicket />
      </main>
      {form && (
        <AuthDialog mode={form} setMode={setForm} onClose={() => setForm(null)} onDone={onSignedIn} />
      )}
    </div>
  )
}

/** A real exchange with real dishes, written out the way the app shows it. */
function SampleTicket() {
  return (
    <div className="sample" aria-hidden="true">
      <p className="bubble user">Something spicy under ₹300 in 30 minutes. No peanuts.</p>
      <div className="ticket sample-ticket">
        <div className="ticket-head"><h3>Sweet Corner 85</h3><span>19 min</span></div>
        <div className="sample-line"><FoodMark type="veg" /><span>1 × Mysore Masala Dosa</span><b>₹272</b></div>
        <p className="sample-check">Vegetarian. No peanut. Within ₹300.</p>
        <div className="ticket-total"><span>Total</span><strong>₹272</strong></div>
      </div>
      <p className="bubble user late">Yes, place it</p>
      <span className="stamp">Placed</span>
    </div>
  )
}

function AuthDialog({ mode, setMode, onClose, onDone }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [profile, setProfile] = useState(BLANK_PROFILE)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const joining = mode === 'register'

  const submit = async (event) => {
    event.preventDefault()
    setBusy(true)
    setError('')
    try {
      onDone(joining ? await api.post('/auth/register', { email, password, ...profile })
        : await api.post('/auth/login', { email, password }))
    } catch (problem) {
      setError(problem.message)
      setBusy(false)
    }
  }

  return (
    <Dialog title={joining ? 'Create your account' : 'Log in'} onClose={onClose}>
      <form onSubmit={submit}>
        <label className="field">Email
          <input type="email" required value={email} onChange={(e) => setEmail(e.target.value)}
            autoComplete="email" />
        </label>
        <label className="field">Password
          <input type="password" required minLength={joining ? 8 : 1} maxLength={128} value={password}
            onChange={(e) => setPassword(e.target.value)}
            autoComplete={joining ? 'new-password' : 'current-password'} />
          {joining && <span className="hint">At least 8 characters</span>}
        </label>
        {joining && <ProfileFields value={profile} onChange={setProfile} />}
        {error && <p className="form-error" role="alert">{error}</p>}
        <button className="button primary full" disabled={busy}>
          {joining ? 'Create account' : 'Log in'}
        </button>
        <p className="switch">
          {joining ? 'Already have an account?' : 'New here?'}{' '}
          <button type="button" className="link"
            onClick={() => { setMode(joining ? 'login' : 'register'); setError('') }}>
            {joining ? 'Log in' : 'Create an account'}
          </button>
        </p>
      </form>
    </Dialog>
  )
}
