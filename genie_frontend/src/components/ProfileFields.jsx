import { useState } from 'react'
import { DIETS, label } from '../format'
import { FoodMark } from './Icons'

const MARK = { veg: 'veg', jain: 'veg', eggetarian: 'egg', nonveg: 'nonveg' }
const CITIES = ['Bengaluru', 'Chennai', 'Delhi', 'Hyderabad', 'Mumbai', 'Pune']
const ALLERGENS = ['peanut', 'tree_nut', 'dairy', 'gluten', 'soy', 'egg', 'shellfish']

/** The fields shared by sign-up and "Edit profile". */
export default function ProfileFields({ value, onChange }) {
  const [other, setOther] = useState('')
  const set = (change) => onChange({ ...value, ...change })
  const toggle = (item) => set({
    allergens: value.allergens.includes(item)
      ? value.allergens.filter((x) => x !== item) : [...value.allergens, item],
  })
  const addOther = () => {
    const word = other.trim().toLowerCase()
    if (word && !value.allergens.includes(word)) toggle(word)
    setOther('')
  }
  const extra = value.allergens.filter((x) => !ALLERGENS.includes(x))
  return (
    <>
      <fieldset>
        <legend>What do you eat?</legend>
        <div className="diet-grid">
          {Object.entries(DIETS).map(([id, diet]) => (
            <label key={id} className={value.diet === id ? 'diet-option chosen' : 'diet-option'}>
              <input type="radio" name="diet" checked={value.diet === id}
                onChange={() => set({ diet: id })} />
              <FoodMark type={MARK[id]} /><span><strong>{diet.name}</strong>{diet.about}</span>
            </label>
          ))}
        </div>
      </fieldset>
      <fieldset>
        <legend>Any allergies?</legend>
        <p className="hint">Dishes with these are blocked everywhere, even if you ask for them.</p>
        <div className="chips">
          {[...ALLERGENS, ...extra].map((item) => (
            <button key={item} type="button" className="chip" onClick={() => toggle(item)}
              aria-pressed={value.allergens.includes(item)}>{label(item)}</button>
          ))}
        </div>
        <div className="inline-field">
          <input value={other} onChange={(e) => setOther(e.target.value)} aria-label="Another allergy"
            placeholder="Another allergy, like cashew" maxLength={40}
            onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); addOther() } }} />
          <button type="button" className="button quiet" onClick={addOther}>Add allergy</button>
        </div>
      </fieldset>
      <div className="two-columns">
        <label className="field">City
          <select value={value.city} onChange={(e) => set({ city: e.target.value })}>
            {CITIES.map((city) => <option key={city}>{city}</option>)}
          </select>
        </label>
        <label className="field">Usual budget (₹)
          <input type="number" min="1" max="100000" value={value.budget ?? ''} inputMode="numeric"
            onChange={(e) => set({ budget: e.target.value ? Number(e.target.value) : null })} />
        </label>
      </div>
      <label className="field">Delivery address
        <input value={value.address} onChange={(e) => set({ address: e.target.value })}
          placeholder="Flat, building, street" maxLength={300} autoComplete="street-address" />
      </label>
      <label className="field">Name
        <input value={value.name} onChange={(e) => set({ name: e.target.value })} maxLength={80}
          autoComplete="name" />
      </label>
    </>
  )
}
