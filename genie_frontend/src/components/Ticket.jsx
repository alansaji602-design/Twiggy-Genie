import { useEffect, useState } from 'react'
import { rupees, STAGES } from '../format'
import { FoodMark, MinusIcon, PlusIcon } from './Icons'

/** The order ticket. It starts as the cart, becomes the preview, is stamped, then tracks delivery. */
export default function Ticket({ genie, budget }) {
  const { cart, preview, order } = genie
  if (order) return <PlacedTicket order={order} genie={genie} />
  if (!cart.items.length) return <EmptyTicket />
  return <OpenTicket ticket={preview || cart} genie={genie} budget={budget} />
}

function EmptyTicket() {
  return (
    <div className="ticket empty">
      <h2>Your ticket is blank</h2>
      <p>Dishes appear here as Genie adds them. You can change anything before you say yes.</p>
      <div className="blank-lines" aria-hidden="true"><i /><i /><i /></div>
    </div>
  )
}

function OpenTicket({ ticket, genie, budget }) {
  const { preview, second, send, busy, changeCart } = genie
  const share = budget ? Math.min(ticket.total / budget, 1) : 0
  const over = budget && ticket.total > budget
  return (
    <div className={preview ? 'ticket ready' : 'ticket'}>
      <div className="ticket-head">
        <h2>{ticket.restaurant_name}</h2>
        <span>{ticket.eta_minutes} min</span>
      </div>
      <ul className="lines">
        {ticket.items.map((item) => (
          <li key={item.dish_id}>
            <FoodMark type={item.veg_type} />
            <span className="line-name">{item.name}</span>
            <div className="stepper">
              <button type="button" disabled={busy} aria-label={`One less ${item.name}`}
                onClick={() => changeCart(item.dish_id, item.quantity - 1)}><MinusIcon /></button>
              <output aria-label={`Quantity of ${item.name}`}>{item.quantity}</output>
              <button type="button" disabled={busy || item.quantity >= 20}
                aria-label={`One more ${item.name}`}
                onClick={() => changeCart(item.dish_id, item.quantity + 1)}><PlusIcon /></button>
            </div>
            <b>{rupees(item.line_total)}</b>
          </li>
        ))}
      </ul>
      {ticket.warnings?.map((w) => <p key={w} className="ticket-warning">{w}</p>)}
      <div className="ticket-total"><span>Total</span><strong key={ticket.total}>{rupees(ticket.total)}</strong></div>
      {budget && (
        <div className={over ? 'budget over' : 'budget'}>
          <div><i style={{ transform: `scaleX(${share})` }} /></div>
          <span>{over ? `${rupees(ticket.total - budget)} over your ${rupees(budget)} budget`
            : `${rupees(budget - ticket.total)} left of your ${rupees(budget)} budget`}</span>
        </div>
      )}
      {preview && <p className="ticket-address">Deliver to {preview.address}</p>}
      {second && (
        <div className="second" role="alert">
          <strong>Please confirm once more</strong>
          {second.map((reason) => <p key={reason}>{reason}</p>)}
        </div>
      )}
      {preview || second ? (
        <>
          <button type="button" className={second ? 'button full chilli' : 'button full primary'}
            disabled={busy} onClick={() => send('yes')}>
            {second ? `Yes, order for ${rupees(ticket.total)}` : 'Yes, place order'}
          </button>
          {!second && <Countdown until={preview.expires_at} />}
        </>
      ) : (
        <button type="button" className="button full primary" disabled={busy}
          onClick={() => send('Review my order')}>Review order</button>
      )}
    </div>
  )
}

function Countdown({ until }) {
  const left = () => Math.max(0, Math.round((new Date(until) - Date.now()) / 1000))
  const [seconds, setSeconds] = useState(left)
  useEffect(() => {
    const timer = setInterval(() => setSeconds(left()), 1000)
    return () => clearInterval(timer)
  })
  return (
    <p className="countdown">
      {seconds > 0 ? `This price is held for ${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`
        : 'This preview expired. Say yes to see a fresh one.'}
    </p>
  )
}

function PlacedTicket({ order, genie }) {
  const reached = new Set(order.timeline.map((s) => s.status))
  const cancelled = order.status === 'CANCELLED'
  const finished = cancelled || order.status === 'DELIVERED'
  return (
    <div className={cancelled ? 'ticket placed cancelled' : 'ticket placed'}>
      <span className={cancelled ? 'stamp void' : 'stamp'}>{cancelled ? 'Cancelled' : 'Placed'}</span>
      <div className="ticket-head"><h2>{order.restaurant_name}</h2></div>
      <ul className="lines plain">
        {order.items.map((item) => (
          <li key={item.dish_id}><span className="line-name">{item.quantity} × {item.name}</span>
            <b>{rupees(item.unit_price * item.quantity)}</b></li>
        ))}
      </ul>
      <div className="ticket-total"><span>Total</span><strong>{rupees(order.total)}</strong></div>
      {!cancelled && (
        <ol className="punches" aria-label="Order progress">
          {STAGES.map(([id, name]) => (
            <li key={id} className={reached.has(id) ? 'punched' : ''}
              aria-current={order.status === id ? 'step' : undefined}><i /><span>{name}</span></li>
          ))}
        </ol>
      )}
      <p className="ticket-address">Deliver to {order.address}</p>
      {order.can_cancel && (
        <button type="button" className="button full quiet" onClick={genie.cancelOrder}>
          Cancel order
        </button>
      )}
      {finished && (
        <button type="button" className="button full primary" onClick={genie.clearOrder}>
          Start a new ticket
        </button>
      )}
      <p className="hint">Demo kitchen: an order is delivered about 3 minutes after you place it.</p>
    </div>
  )
}
