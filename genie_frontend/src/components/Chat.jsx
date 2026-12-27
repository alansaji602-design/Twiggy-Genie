import { useEffect, useRef, useState } from 'react'
import { useVoice } from '../hooks/useVoice'
import DishCard from './DishCard'
import { MicIcon, SendIcon, SpeakerIcon } from './Icons'
import Trace from './Trace'

export default function Chat({ genie, voiceRef }) {
  const { messages, busy, send, start, loading, cart, preview, second } = genie
  const [text, setText] = useState('')
  const [language, setLanguage] = useState('en-IN')
  const end = useRef(null)
  const input = useRef(null)
  const voice = useVoice({ onText: send })
  useEffect(() => {
    voiceRef.current = voice.say
  })
  useEffect(() => {
    if (messages.length) end.current?.scrollIntoView({ block: 'end', behavior: 'smooth' })
  }, [messages])

  const submit = (event) => {
    event.preventDefault()
    if (busy) return
    send(text)
    setText('')
    input.current?.focus()
  }
  const inCart = Object.fromEntries(cart.items.map((i) => [i.dish_id, i.quantity]))
  const replies = quickReplies({ preview, second, cart, start, empty: messages.length === 0 })

  return (
    <section className="chat" aria-label="Chat with Genie">
      <div className="messages" aria-live="polite">
        {!loading && messages.length === 0 && (
          <div className="opening">
            <h1>{start?.name ? `What will it be, ${start.name}?` : 'What will it be?'}</h1>
            <p>Name a dish, a mood, a price or a time limit. English or Hinglish, typed or spoken.</p>
            {start?.picks.length > 0 && (
              <>
                <h2>Good right now</h2>
                <div className="dish-list">
                  {start.picks.map((d) => (
                    <DishCard key={d.dish_id} dish={d} onAdd={genie.changeCart} inCart={inCart[d.dish_id]} />
                  ))}
                </div>
              </>
            )}
          </div>
        )}
        {loading && <p className="working">Opening your table</p>}
        {messages.map((m) => (
          <Message key={m.id} message={m} onAdd={genie.changeCart} inCart={inCart} onRetry={send} />
        ))}
        <div ref={end} />
      </div>
      <div className="composer-area">
        {!busy && replies.length > 0 && (
          <div className="quick" aria-label="Suggested replies">
            {replies.map((r) => (
              <button key={r} type="button" onClick={() => send(r)}>{r}</button>
            ))}
          </div>
        )}
        {(voice.listening || voice.problem) && (
          <p className={voice.problem ? 'heard problem' : 'heard'} role="status">
            {voice.problem || voice.heard || 'Listening. Say what you would like.'}
          </p>
        )}
        <form className="composer" onSubmit={submit}>
          <input ref={input} value={text} onChange={(e) => setText(e.target.value)} maxLength={1000}
            placeholder={preview ? 'Say yes, or change it' : 'What would you like?'}
            aria-label="Message Genie" enterKeyHint="send" />
          {voice.supported && (
            <>
              <button type="button" className="language" title="Voice language"
                onClick={() => setLanguage(language === 'en-IN' ? 'hi-IN' : 'en-IN')}
                aria-label={`Voice language: ${language === 'en-IN' ? 'English' : 'Hindi'}. Tap to change`}>
                {language === 'en-IN' ? 'En' : 'हि'}
              </button>
              <button type="button" className={voice.listening ? 'icon-button live' : 'icon-button'}
                onClick={() => voice.listen(language)} disabled={busy}
                aria-label={voice.listening ? 'Stop listening' : 'Speak your order'}><MicIcon /></button>
            </>
          )}
          <button type="button" className="icon-button" onClick={voice.toggleSpeaking}
            aria-pressed={voice.speaking}
            aria-label={voice.speaking ? 'Stop reading replies aloud' : 'Read replies aloud'}>
            <SpeakerIcon on={voice.speaking} />
          </button>
          <button className="send" disabled={busy || !text.trim()} aria-label="Send"><SendIcon /></button>
        </form>
      </div>
    </section>
  )
}

function Message({ message: m, onAdd, inCart, onRetry }) {
  if (m.role === 'update') return <p className="update" role="status">{m.text}</p>
  if (m.role === 'user') return <p className="bubble user">{m.text}</p>
  const dishes = m.cards?.find((c) => c.kind === 'dishes')?.data.dishes
  return (
    <div className="reply">
      {m.working && <p className="working" role="status">{m.working}</p>}
      {m.text && <p className="bubble genie">{m.text}</p>}
      {m.failed && (
        <button type="button" className="button small quiet" onClick={() => onRetry(m.failed)}>
          Try again
        </button>
      )}
      {dishes && !m.working && (
        <div className="dish-list">
          {dishes.map((d) => (
            <DishCard key={d.dish_id} dish={d} onAdd={onAdd} inCart={inCart[d.dish_id]} />
          ))}
        </div>
      )}
      {!m.working && <Trace tools={m.tools} metrics={m.metrics} />}
    </div>
  )
}

function quickReplies({ preview, second, cart, start, empty }) {
  if (second) return ['Yes, I am sure', 'No, cancel that']
  if (preview) return ['Yes, place it', 'Make it two', 'Something less spicy instead', 'No, not now']
  if (cart.items.length) return ['Review my order', 'Clear my cart']
  return empty ? start?.suggestions || [] : []
}
