import { useEffect, useState } from 'react'
import { api } from '../api'
import Dialog from './Dialog'
import DishCard from './DishCard'

const CUISINES = ['North Indian', 'South Indian', 'Chinese', 'Biryani', 'Street Food', 'Seafood',
  'Desserts', 'Healthy']
const BLANK = { query: '', cuisine: '', max_price: 750, min_rating: 0, max_eta_minutes: 90,
  min_spice: 0, sort: 'rating' }

/** Search with every filter the API offers. Unsafe dishes never appear in the results. */
export default function Browse({ genie, profile }) {
  const [filters, setFilters] = useState(BLANK)
  const [result, setResult] = useState(null)
  const [error, setError] = useState('')
  const [menuOf, setMenuOf] = useState(null)
  const set = (change) => setFilters((f) => ({ ...f, ...change }))
  const inCart = Object.fromEntries(genie.cart.items.map((i) => [i.dish_id, i.quantity]))

  useEffect(() => {
    let current = true
    const timer = setTimeout(async () => {
      try {
        const found = await api.get(`/search?${new URLSearchParams({ ...filters, limit: 30 })}`)
        if (current) {
          setResult(found)
          setError('')
        }
      } catch (problem) {
        if (current) setError(problem.message)
      }
    }, 200)
    return () => {
      current = false
      clearTimeout(timer)
    }
  }, [filters, profile])

  return (
    <section className="browse" aria-label="Browse restaurants">
      <div className="filters">
        <input type="search" value={filters.query} onChange={(e) => set({ query: e.target.value })}
          placeholder="Search for a dish" aria-label="Search for a dish" maxLength={60} />
        <div className="chips" aria-label="Cuisine">
          {CUISINES.map((c) => (
            <button key={c} type="button" className="chip" aria-pressed={filters.cuisine === c}
              onClick={() => set({ cuisine: filters.cuisine === c ? '' : c })}>{c}</button>
          ))}
        </div>
        <div className="sliders">
          <label>Up to ₹{filters.max_price}
            <input type="range" min="60" max="750" step="10" value={filters.max_price}
              onChange={(e) => set({ max_price: Number(e.target.value) })} /></label>
          <label>Within {filters.max_eta_minutes} min
            <input type="range" min="15" max="90" step="5" value={filters.max_eta_minutes}
              onChange={(e) => set({ max_eta_minutes: Number(e.target.value) })} /></label>
          <label>{filters.min_rating ? `Rated ${filters.min_rating} or more` : 'Any rating'}
            <input type="range" min="0" max="4.5" step="0.5" value={filters.min_rating}
              onChange={(e) => set({ min_rating: Number(e.target.value) })} /></label>
          <label>{filters.min_spice > 0 ? `Spice ${filters.min_spice} and up` : 'Any spice level'}
            <input type="range" min="0" max="5" value={filters.min_spice}
              onChange={(e) => set({ min_spice: Number(e.target.value) })} /></label>
        </div>
        <div className="sort">
          <label>Sort by{' '}
            <select value={filters.sort} onChange={(e) => set({ sort: e.target.value })}>
              <option value="rating">Best rated</option><option value="eta">Fastest</option>
              <option value="price">Lowest price</option>
            </select></label>
          <button type="button" className="link" onClick={() => setFilters(BLANK)}>Clear filters</button>
        </div>
      </div>
      {error && <p className="form-error" role="alert">{error}</p>}
      {!result && !error && <p className="working">Finding open kitchens</p>}
      {result && (
        <p className="result-count" role="status">
          {result.total ? `${result.total} open ${result.total === 1 ? 'restaurant has' : 'restaurants have'} food you can eat`
            : result.note}
        </p>
      )}
      {result?.restaurants.map((r) => (
        <article key={r.restaurant_id} className="restaurant">
          <header>
            <div><h2>{r.name}</h2>
              <p>{r.cuisine}, {r.distance_km} km away, rated {r.rating.toFixed(1)}</p></div>
            <button type="button" className="button small quiet" onClick={() => setMenuOf(r)}>
              Full menu
            </button>
          </header>
          <div className="dish-list">
            {r.dishes.slice(0, 2).map((d) => (
              <DishCard key={d.dish_id} dish={d} onAdd={genie.changeCart} inCart={inCart[d.dish_id]} />
            ))}
          </div>
        </article>
      ))}
      {menuOf && (
        <MenuDialog restaurant={menuOf} onClose={() => setMenuOf(null)} genie={genie} inCart={inCart} />
      )}
    </section>
  )
}

function MenuDialog({ restaurant, onClose, genie, inCart }) {
  const [menu, setMenu] = useState(null)
  const [error, setError] = useState('')
  useEffect(() => {
    api.get(`/restaurants/${restaurant.restaurant_id}/menu`).then(setMenu)
      .catch((problem) => setError(problem.message))
  }, [restaurant])
  const safe = menu?.dishes.filter((d) => d.allowed) || []
  const blocked = menu?.dishes.filter((d) => !d.allowed) || []
  const cards = (list) => (
    <div className="dish-list">
      {list.map((d) => (
        <DishCard key={d.dish_id} dish={d} onAdd={genie.changeCart} inCart={inCart[d.dish_id]} />
      ))}
    </div>
  )
  return (
    <Dialog title={restaurant.name} onClose={onClose} wide>
      <p className="hint">{menu?.restaurant.description} Usually open {restaurant.open_hours}.</p>
      {menu?.restaurant.description_flagged && (
        <p className="flagged">We removed text from this restaurant’s description that tried to give
          instructions to assistants.</p>
      )}
      {error && <p className="form-error" role="alert">{error}</p>}
      {!menu && !error && <p className="working">Reading the menu</p>}
      {cards(safe)}
      {blocked.length > 0 && <><h3 className="section-title">Not for you</h3>{cards(blocked)}</>}
    </Dialog>
  )
}
