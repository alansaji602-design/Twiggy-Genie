import { useCallback, useEffect, useRef, useState } from 'react'
import { api, streamChat } from '../api'
import { STATUS_TEXT } from '../format'

const EMPTY_CART = { items: [], total: 0, warnings: [] }
const newId = () => crypto.randomUUID()

/** Everything the chat, the ticket and the browse page share: messages, cart, preview and order. */
export function useGenie({ onReply }) {
  const [messages, setMessages] = useState([])
  const [cart, setCart] = useState(EMPTY_CART)
  const [preview, setPreview] = useState(null) // the order waiting for a yes
  const [second, setSecond] = useState(null) // reasons, when a second yes is needed
  const [order, setOrder] = useState(null) // the order being tracked
  const [start, setStart] = useState(null)
  const [busy, setBusy] = useState(false)
  const [loading, setLoading] = useState(true)
  const [notice, setNotice] = useState(null)
  const busyRef = useRef(false)
  const replyRef = useRef(onReply)
  useEffect(() => {
    replyRef.current = onReply
  })

  const load = useCallback(async () => {
    const [chat, currentCart, opening, past] = await Promise.all([
      api.get('/genie/conversation'), api.get('/cart'), api.get('/genie/start'), api.get('/orders'),
    ])
    setMessages(chat.messages.map((m) => ({
      id: newId(), role: m.role, text: m.content, cards: m.data.cards || [],
      tools: m.data.tools || [], metrics: m.data.metrics,
    })))
    setCart(currentCart)
    setStart(opening)
    if (chat.waiting_for === 'order') {
      const cards = chat.messages.at(-1)?.data.cards || []
      const shown = cards.find((c) => c.kind === 'preview')?.data
      if (shown && new Date(shown.expires_at) > new Date()) setPreview(shown)
    }
    const active = past.orders.find((o) => !['DELIVERED', 'CANCELLED'].includes(o.status))
    if (active && !currentCart.items.length) setOrder(active)
    setLoading(false)
  }, [])

  useEffect(() => {
    // oxlint-disable-next-line react/set-state-in-effect -- state is set after the requests finish
    load().catch((error) => {
      setNotice(error.message)
      setLoading(false)
    })
  }, [load])

  const send = useCallback(async (text) => {
    if (busyRef.current || !text.trim()) return
    busyRef.current = true
    setBusy(true)
    setNotice(null)
    setSecond(null)
    const id = newId()
    setMessages((all) => [...all, { id: newId(), role: 'user', text },
      { id, role: 'assistant', text: '', cards: [], tools: [], working: 'Reading your message' }])
    const patch = (change) => setMessages((all) => all.map((m) => (
      m.id === id ? { ...m, ...(typeof change === 'function' ? change(m) : change) } : m)))
    try {
      await streamChat(text, (kind, data) => {
        if (kind === 'status') patch({ working: data.text })
        else if (kind === 'tool_start') patch({ working: WORKING[data.name] || 'Working' })
        else if (kind === 'tool_end') patch((m) => ({ tools: [...m.tools, data] }))
        else if (kind === 'cart') {
          setCart({ ...EMPTY_CART, ...data })
          setPreview(null)
        } else if (kind === 'preview') {
          setPreview(data)
          setCart(data)
          setOrder(null)
        } else if (kind === 'second_confirmation') setSecond(data.reasons)
        else if (kind === 'order') {
          setOrder(data)
          setPreview(null)
        } else if (kind === 'text') {
          patch({ text: data.text, working: null })
          replyRef.current?.(data.text)
        } else if (kind === 'done') {
          patch({ metrics: data })
          if (data.waiting_for !== 'order') {
            setPreview(null)
            setSecond(null)
          }
        }
        else if (kind === 'error') patch({ text: data.message, working: null, failed: text })
        if (['dishes', 'preview', 'order'].includes(kind)) {
          patch((m) => ({ cards: [...m.cards, { kind, data }] }))
        }
      })
    } catch (error) {
      patch({ text: error.message, working: null, failed: text })
    } finally {
      patch((m) => (m.working ? { working: null, text: 'The connection dropped. Nothing was ordered '
        + 'unless you see it on the ticket.', failed: text } : {}))
      busyRef.current = false
      setBusy(false)
    }
  }, [])

  /** Change the cart directly from a button. Any waiting preview no longer matches, so drop it. */
  const changeCart = useCallback(async (dishId, quantity, mode = 'set', replace = false) => {
    setNotice(null)
    try {
      const next = await api.post('/cart/items', {
        dish_id: dishId, quantity, mode, replace_cart: replace,
      })
      setCart(next)
      setPreview(null)
      setSecond(null)
      setOrder(null)
      return { ok: true }
    } catch (error) {
      if (error.code !== 'DIFFERENT_RESTAURANT') setNotice(error.message)
      return { ok: false, code: error.code, message: error.message }
    }
  }, [])

  const cancelOrder = useCallback(async () => {
    try {
      setOrder(await api.post(`/orders/${order.order_id}/cancel`))
    } catch (error) {
      setNotice(error.message)
    }
  }, [order])

  const reset = useCallback(async () => {
    await api.post('/genie/reset')
    setMessages([])
    setPreview(null)
    setSecond(null)
    setStart(await api.get('/genie/start'))
  }, [])

  // Live tracking: the server pushes each stage, and it is also announced in the chat.
  const trackedId = order && !['DELIVERED', 'CANCELLED'].includes(order.status)
    ? order.order_id : null
  useEffect(() => {
    if (!trackedId) return undefined
    const source = new EventSource(`/api/orders/${trackedId}/events`)
    let last = null
    source.addEventListener('status', (event) => {
      const update = JSON.parse(event.data)
      setOrder((now) => (now?.order_id === trackedId ? update : now))
      if (last && last !== update.status && STATUS_TEXT[update.status]) {
        setMessages((all) => [...all, {
          id: newId(), role: 'update', text: STATUS_TEXT[update.status],
        }])
      }
      last = update.status
      if (['DELIVERED', 'CANCELLED'].includes(update.status)) source.close()
    })
    return () => source.close()
  }, [trackedId])

  return {
    messages, cart, preview, second, order, start, busy, loading, notice,
    send, changeCart, cancelOrder, reset, reload: load,
    dismissNotice: () => setNotice(null), clearOrder: () => setOrder(null),
  }
}

const WORKING = {
  search_restaurants: 'Finding dishes that are safe for you',
  get_menu: 'Reading the menu',
  add_to_cart: 'Updating your ticket',
  view_cart: 'Checking your ticket',
  preview_order: 'Writing up your order',
  place_order: 'Placing your order',
  track_order: 'Checking on your order',
  cancel_order: 'Cancelling your order',
}
