export const rupees = (amount) => `₹${Number(amount || 0).toLocaleString('en-IN')}`

export const label = (word) => word.replaceAll('_', ' ')

export const DIETS = {
  veg: { name: 'Vegetarian', about: 'No egg, meat or fish' },
  jain: { name: 'Jain', about: 'Only Jain-friendly dishes' },
  eggetarian: { name: 'Eggetarian', about: 'Vegetarian plus egg' },
  nonveg: { name: 'Non-vegetarian', about: 'Everything' },
}

export const STAGES = [
  ['PLACED', 'Placed'],
  ['ACCEPTED', 'Accepted'],
  ['PREPARING', 'Cooking'],
  ['OUT_FOR_DELIVERY', 'On the way'],
  ['DELIVERED', 'Delivered'],
]

export const STATUS_TEXT = {
  ACCEPTED: 'The restaurant accepted your order.',
  PREPARING: 'Your food is being cooked.',
  OUT_FOR_DELIVERY: 'Your order is on the way.',
  DELIVERED: 'Delivered. Enjoy your meal.',
}

export const BLANK_PROFILE = {
  name: '', address: '', city: 'Bengaluru', diet: 'veg', allergens: [], budget: 500,
}
