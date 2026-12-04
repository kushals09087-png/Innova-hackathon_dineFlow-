import type { MenuItem } from '../types'

export function BrandMark({ small = false }: { small?: boolean }) {
  return (
    <div className={`brand-mark ${small ? 'brand-mark-small' : ''}`} aria-label="DineFlow logo">
      <img src="/dineflow-logo.svg" alt="DineFlow logo" />
    </div>
  )
}

export function FoodVisual({ item }: { item: Pick<MenuItem, 'name' | 'image_url' | 'food_type'> }) {
  if (item.image_url) return <img src={item.image_url} alt={item.name} loading="lazy" />
  const lower = item.name.toLowerCase()
  const emoji = lower.includes('biryani')
    ? '🍛'
    : lower.includes('dosa')
      ? '🥞'
      : lower.includes('paneer')
        ? '🧀'
        : lower.includes('fish')
          ? '🐟'
          : lower.includes('chicken')
            ? '🍗'
            : '🍽️'
  return (
    <div className={`food-emoji-art ${item.food_type.toLowerCase()}`}>
      <span>{emoji}</span>
      <i />
      <b />
    </div>
  )
}
