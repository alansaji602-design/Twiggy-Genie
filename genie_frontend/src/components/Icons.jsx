const Icon = ({ children, size = 20 }) => (
  <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor"
    strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{children}</svg>
)

export const SendIcon = () => <Icon><path d="M12 19V5M5 12l7-7 7 7" /></Icon>
export const MicIcon = () => (
  <Icon><rect x="9" y="3" width="6" height="11" rx="3" /><path d="M5 11a7 7 0 0 0 14 0M12 18v3" /></Icon>
)
export const SpeakerIcon = ({ on }) => (
  <Icon><path d="M4 9v6h4l5 4V5L8 9z" />
    {on ? <path d="M16.5 8.5a5 5 0 0 1 0 7M19 6a8.5 8.5 0 0 1 0 12" /> : <path d="m17 9 5 6M22 9l-5 6" />}
  </Icon>
)
export const MenuIcon = () => <Icon><path d="M4 7h16M4 12h16M4 17h16" /></Icon>
export const CloseIcon = () => <Icon><path d="M6 6l12 12M18 6 6 18" /></Icon>
export const MinusIcon = () => <Icon size={16}><path d="M5 12h14" /></Icon>
export const PlusIcon = () => <Icon size={16}><path d="M12 5v14M5 12h14" /></Icon>
export const CheckIcon = () => <Icon size={16}><path d="m5 12.5 4.5 4.5L19 7.5" /></Icon>
export const ShieldIcon = () => <Icon size={16}><path d="M12 3 5 6v5c0 4.5 3 8 7 10 4-2 7-5.5 7-10V6z" /></Icon>
export const ChevronIcon = () => <Icon size={16}><path d="m6 9 6 6 6-6" /></Icon>

const MARKS = {
  veg: ['Vegetarian', <circle key="v" cx="8" cy="8" r="3.4" fill="currentColor" />],
  egg: ['Contains egg', <ellipse key="e" cx="8" cy="8" rx="2.8" ry="3.6" fill="currentColor" />],
  nonveg: ['Non-vegetarian', <path key="n" d="M8 4.4 11.8 11H4.2z" fill="currentColor" />],
}

/** The square mark printed on every food packet in India. */
export function FoodMark({ type }) {
  const [name, shape] = MARKS[type] || MARKS.veg
  return (
    <svg className={`food-mark ${type}`} width="16" height="16" viewBox="0 0 16 16" role="img"
      aria-label={name}><title>{name}</title>
      <rect x="1" y="1" width="14" height="14" rx="2" fill="none" stroke="currentColor"
        strokeWidth="1.6" />{shape}</svg>
  )
}

export function Spice({ level }) {
  const words = ['Not spicy', 'Very mild', 'Mild', 'Medium', 'Spicy', 'Very spicy']
  return (
    <span className="spice" role="img" aria-label={words[level]} title={words[level]}>
      {[1, 2, 3, 4, 5].map((n) => (
        <svg key={n} width="9" height="14" viewBox="0 0 9 14" aria-hidden="true"
          className={n <= level ? 'hot' : ''}>
          <path d="M5 2.5C8 5 8 10.5 2 13.5 1 10 1 5 5 2.500ZM5 2.6 6.5.8" fill="currentColor"
            stroke="currentColor" strokeLinecap="round" />
        </svg>
      ))}
    </span>
  )
}
