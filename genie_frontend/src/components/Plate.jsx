/** A small drawing of the dish on a steel plate, seen from above. Drawn in code: no stock photos. */

const KINDS = [
  [/dosa|uttapam/i, 'dosa'], [/biryani|rice|khichdi|upma/i, 'rice'], [/noodle/i, 'noodles'],
  [/idli|vada$|vada\b(?!.*pav)/i, 'idli'], [/paratha|bhature|naan/i, 'bread'],
  [/gulab|rasmalai|custard|brownie|chikki/i, 'sweet'], [/salad|quinoa|sprouts|bowl/i, 'salad'],
  [/puri|pav|dabeli|roll|bhaji/i, 'snack'], [/fry|crab|manchurian|kung/i, 'pieces'], [/dal|sambar|chole/i, 'dal'],
]
const kindOf = (name) => KINDS.find(([pattern]) => pattern.test(name))?.[1] || 'curry'
const dots = (points, r, fill) => points.map(([x, y]) => (
  <circle key={`${x}-${y}`} cx={x} cy={y} r={r} fill={fill} />))

const FOOD = {
  dosa: <>
    <path d="M14 39 44 17q6-1 7 5L21 45q-6 0-7-6z" fill="#d98a2b" />
    <path d="M18 39 46 20M22 41 48 23" stroke="#b3661a" strokeWidth="1.5" />
    <circle cx="22" cy="22" r="5.5" fill="#fbfaf2" /><circle cx="44" cy="43" r="5.5" fill="#c4401f" /></>,
  rice: <>
    <circle cx="32" cy="32" r="16" fill="#efb93f" />
    <path d="M22 28l5 2M30 22l4 3M39 27l4-2M25 38l5-1M36 38l5 2M31 31l5 1M27 44l4-2M40 34l3 2"
      stroke="#fff3cf" strokeWidth="2.4" strokeLinecap="round" />
    {dots([[28, 26], [38, 31], [31, 40]], 2.6, '#a4471c')}{dots([[35, 25], [25, 34]], 1.8, '#2f8a4c')}</>,
  noodles: <>
    <circle cx="32" cy="32" r="16" fill="#e7b04a" />
    <path d="M19 30q6-8 12 0t13-1M20 37q7-7 13 0t11-1M24 24q6-5 9 0t8 0M25 43q5-5 9 0t6-1"
      stroke="#c17d1f" strokeWidth="2" fill="none" strokeLinecap="round" />
    {dots([[27, 29], [38, 36], [33, 24]], 2, '#2f8a4c')}{dots([[36, 29], [27, 38]], 2, '#d2361e')}</>,
  idli: <>
    {dots([[25, 27], [39, 27], [32, 39]], 8, '#fbfaf2')}
    {dots([[25, 27], [39, 27], [32, 39]], 5, '#efece0')}<circle cx="45" cy="42" r="4.5" fill="#d2701e" /></>,
  bread: <>
    <circle cx="30" cy="32" r="15" fill="#dfa24d" />
    {dots([[24, 27], [34, 25], [37, 35], [27, 38], [31, 31]], 2.2, '#a86422')}
    <circle cx="46" cy="44" r="5.5" fill="#8a3b17" /></>,
  sweet: <>
    <circle cx="32" cy="32" r="15" fill="#f6dfa6" />
    {dots([[26, 28], [38, 29], [31, 39]], 6, '#8d3f16')}{dots([[24, 26], [36, 27], [29, 37]], 1.6, '#d98a55')}
    {dots([[32, 24], [41, 38], [23, 37]], 1.3, '#2f8a4c')}</>,
  salad: <>
    <circle cx="32" cy="32" r="16" fill="#8fbf57" />
    <path d="M22 26q5-6 9 0-4 5-9 0zM35 40q5-5 9 0-5 5-9 0z" fill="#4d9440" />
    {dots([[38, 26], [26, 38], [33, 33]], 3.2, '#d2361e')}{dots([[31, 26], [40, 34], [30, 43]], 2.2, '#fbfaf2')}</>,
  snack: <>
    {dots([[25, 26], [39, 26], [25, 39], [39, 39]], 7, '#dd9b3a')}
    {dots([[25, 26], [39, 26], [25, 39], [39, 39]], 3.2, '#7f4a1c')}
    {dots([[27, 24], [41, 28], [23, 41], [37, 37]], 1.2, '#2f8a4c')}</>,
  pieces: <>
    {dots([[24, 27], [35, 24], [41, 34], [31, 35], [24, 40], [36, 43]], 5.5, '#b5421c')}
    {dots([[23, 25], [34, 22], [40, 32], [30, 33]], 1.5, '#ea8a4e')}
    <path d="M28 29l4-2M37 38l4-1M27 44l4 0" stroke="#2f8a4c" strokeWidth="2" strokeLinecap="round" /></>,
  dal: <>
    <circle cx="32" cy="32" r="16" fill="#a5501f" /><circle cx="32" cy="32" r="13" fill="#bd6428" />
    <path d="M25 31q7-8 13 0t-7 6" stroke="#f8e6c4" strokeWidth="2.6" fill="none" strokeLinecap="round" />
    {dots([[27, 38], [38, 27]], 1.8, '#2f8a4c')}</>,
  curry: <>
    <circle cx="32" cy="32" r="16" fill="#cf5a1d" /><circle cx="32" cy="32" r="13" fill="#e2732b" />
    {[[25, 26], [35, 25], [38, 35], [27, 37]].map(([x, y]) => (
      <rect key={`${x}${y}`} x={x - 3} y={y - 3} width="7" height="7" rx="1.5" fill="#fdf1d8" />))}
    <path d="M30 31q3-3 5 0" stroke="#2f8a4c" strokeWidth="2.2" fill="none" strokeLinecap="round" /></>,
}

export default function Plate({ name, size = 56 }) {
  return (
    <svg width={size} height={size} viewBox="0 0 64 64" aria-hidden="true" className="plate">
      <circle cx="32" cy="32" r="30" fill="#cfd6da" /><circle cx="32" cy="32" r="28" fill="#e9edef" />
      <circle cx="32" cy="32" r="22.5" fill="#dde3e6" />{FOOD[kindOf(name)]}
    </svg>
  )
}
