import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from './api'
import Browse from './components/Browse'
import Chat from './components/Chat'
import { ConnectDialog, OrdersDialog, ProfileDialog } from './components/Dialogs'
import { CloseIcon, FoodMark, MenuIcon } from './components/Icons'
import Landing from './components/Landing'
import Ticket from './components/Ticket'
import { DIETS, label, rupees } from './format'
import { useGenie } from './hooks/useGenie'

export default function App() {
  const [profile, setProfile] = useState(undefined) // undefined while checking the session
  useEffect(() => {
    api.get('/me').then(setProfile).catch(() => setProfile(null))
  }, [])
  if (profile === undefined) return <div className="splash" role="status">Twiggy Genie</div>
  if (!profile) return <Landing onSignedIn={setProfile} />
  return <Kitchen profile={profile} setProfile={setProfile} />
}

function Kitchen({ profile, setProfile }) {
  const speak = useRef(null)
  const genie = useGenie({ onReply: useCallback((text) => speak.current?.(text), []) })
  const [view, setView] = useState('chat')
  const [dialog, setDialog] = useState(null)
  const [sheet, setSheet] = useState(false)
  const [menu, setMenu] = useState(false)
  const open = (name) => {
    setDialog(name)
    setMenu(false)
  }
  const { cart, order, preview } = genie
  const count = cart.items.reduce((sum, i) => sum + i.quantity, 0)

  const logOut = async () => {
    await api.post('/auth/logout')
    setProfile(null)
  }
  const saved = (next) => {
    setProfile(next)
    setDialog(null)
    genie.reload()
  }

  return (
    <div className="app">
      <header className="topbar">
        <span className="wordmark">Twiggy Genie</span>
        <nav aria-label="Views">
          <button type="button" aria-pressed={view === 'chat'} onClick={() => setView('chat')}>Ask Genie</button>
          <button type="button" aria-pressed={view === 'browse'} onClick={() => setView('browse')}>Browse</button>
        </nav>
        <button type="button" className="icon-button menu-toggle" onClick={() => setMenu(!menu)}
          aria-expanded={menu} aria-label="Menu"><MenuIcon /></button>
        <div className={menu ? 'topbar-actions open' : 'topbar-actions'}>
          <button type="button" onClick={() => open('orders')}>Past orders</button>
          <button type="button" onClick={() => open('connect')}>Connect your AI</button>
          <button type="button" onClick={logOut}>Log out</button>
        </div>
      </header>
      <button type="button" className="rules" onClick={() => setDialog('profile')}
        aria-label="Your food rules. Tap to edit">
        <span><FoodMark type={{ nonveg: 'nonveg', eggetarian: 'egg' }[profile.diet] || 'veg'} />{DIETS[profile.diet].name}</span>
        {[...profile.allergens, ...profile.unverified_allergens].map((a) => (
          <span key={a} className="no">No {label(a)}</span>
        ))}
        {profile.budget && <span>{rupees(profile.budget)} budget</span>}
        <span>{profile.city}</span>
        <u>Edit</u>
      </button>
      <main className="workspace">
        <div className="main-column">
          {genie.notice && (
            <p className="notice" role="alert">{genie.notice}
              <button type="button" className="icon-button" onClick={genie.dismissNotice}
                aria-label="Dismiss"><CloseIcon /></button></p>
          )}
          {view === 'chat' ? <Chat genie={genie} voiceRef={speak} /> : <Browse genie={genie} profile={profile} />}
        </div>
        <aside className={sheet ? 'ticket-column open' : 'ticket-column'} aria-label="Your order">
          <button type="button" className="icon-button sheet-close" onClick={() => setSheet(false)}
            aria-label="Close order"><CloseIcon /></button>
          <Ticket genie={genie} budget={profile.budget} />
          {genie.messages.length > 0 && view === 'chat' && (
            <button type="button" className="link quiet-link" onClick={genie.reset}>Start a new chat</button>
          )}
        </aside>
      </main>
      {(count > 0 || order) && !sheet && (
        <button type="button" className={preview ? 'ticket-bar ready' : 'ticket-bar'} onClick={() => setSheet(true)}>
          {order ? <><span>{order.restaurant_name}</span><b>Track order</b></>
            : <><span>{count} {count === 1 ? 'item' : 'items'}, {rupees(cart.total)}</span>
              <b>{preview ? 'Confirm order' : 'View order'}</b></>}
        </button>
      )}
      {dialog === 'profile' && <ProfileDialog profile={profile} onSaved={saved} onClose={() => setDialog(null)} />}
      {dialog === 'orders' && (
        <OrdersDialog onClose={() => setDialog(null)}
          onRepeat={(text) => { setDialog(null); setView('chat'); genie.send(text) }} />
      )}
      {dialog === 'connect' && <ConnectDialog onClose={() => setDialog(null)} />}
    </div>
  )
}
