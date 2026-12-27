import { useState } from 'react'
import { label, rupees } from '../format'
import { CheckIcon, FoodMark, Spice } from './Icons'
import Plate from './Plate'

/** One dish with everything needed to decide, and an Add button that respects the safety rules. */
export default function DishCard({ dish, onAdd, inCart, showRestaurant = true }) {
  const [state, setState] = useState('idle') // idle | adding | replace
  const [note, setNote] = useState('')

  const add = async (replace = false) => {
    setState('adding')
    const result = await onAdd(dish.dish_id, (inCart || 0) + 1, 'set', replace)
    setState(result.code === 'DIFFERENT_RESTAURANT' ? 'replace' : 'idle')
    setNote(result.ok ? '' : result.message)
  }

  return (
    <article className={dish.allowed === false ? 'dish blocked' : 'dish'}>
      <Plate name={dish.name} />
      <div className="dish-info">
        <h3><FoodMark type={dish.veg_type} />{dish.name}</h3>
        {showRestaurant && dish.restaurant_name && <p className="dish-from">{dish.restaurant_name}</p>}
        <p className="dish-facts">
          <span>Rated {dish.rating.toFixed(1)}</span><span>{dish.eta_minutes} min</span>
          <Spice level={dish.spice_level} />
        </p>
        {dish.allowed === false
          ? <p className="dish-blocked">{dish.blocked_reasons.join(' ')}</p>
          : dish.allergens.length > 0 && (
            <p className="dish-contains">Contains {dish.allergens.map(label).join(', ')}</p>)}
        {state === 'replace' && (
          <div className="dish-replace" role="alert">
            <p>{note}</p>
            <button type="button" className="button small primary" onClick={() => add(true)}>
              Start a new order
            </button>
            <button type="button" className="button small quiet" onClick={() => setState('idle')}>
              Keep my order
            </button>
          </div>
        )}
      </div>
      <div className="dish-buy">
        <strong>{rupees(dish.price)}</strong>
        {dish.allowed !== false && (
          <button type="button" className={inCart ? 'button small added' : 'button small primary'}
            onClick={() => add()} disabled={state === 'adding'}
            aria-label={`Add ${dish.name}`}>
            {inCart ? <><CheckIcon />{inCart} added</> : 'Add'}
          </button>
        )}
      </div>
    </article>
  )
}
