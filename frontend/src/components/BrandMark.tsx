import { useEffect, useState } from 'react'
import { ImagePlus } from 'lucide-react'
import { resolveMediaUrl } from '../api'
import { BRAND_ASSETS } from '../brandConfig'
import type { MenuItem } from '../types'

export function BrandMark({
  small = false,
  large = false,
  variant = 'icon',
}: {
  small?: boolean
  large?: boolean
  variant?: 'icon' | 'submark'
}) {
  const src = variant === 'submark' ? BRAND_ASSETS.submark : BRAND_ASSETS.icon
  return (
    <div
      className={`brand-mark ${small ? 'brand-mark-small' : ''} ${large ? 'brand-mark-large' : ''} ${variant === 'submark' ? 'brand-mark-submark' : ''}`}
      aria-label={`${BRAND_ASSETS.appName} logo`}
    >
      <img src={src} alt={`${BRAND_ASSETS.appName} logo`} />
    </div>
  )
}

export function BrandBanner({
  tone = 'light',
  className = '',
}: {
  tone?: 'light' | 'dark'
  className?: string
}) {
  const src = tone === 'dark' ? BRAND_ASSETS.logoDark : BRAND_ASSETS.bannerLight
  return (
    <div className={`brand-banner ${tone} ${className}`}>
      <img src={src} alt={`${BRAND_ASSETS.appName} — Scan • Explore • Order`} />
    </div>
  )
}

export function FoodVisual({
  item,
  eager = false,
  staffMode = false,
}: {
  item: Pick<MenuItem, 'name' | 'image_url' | 'food_type'>
  eager?: boolean
  staffMode?: boolean
}) {
  const src = resolveMediaUrl(item.image_url)
  const [loaded, setLoaded] = useState(false)
  const [failed, setFailed] = useState(false)

  useEffect(() => {
    setLoaded(false)
    setFailed(false)
  }, [src])

  if (!src || failed) {
    return (
      <div className={`food-photo-fallback upload-needed-state ${item.food_type.toLowerCase()}`}>
        <img
          src={BRAND_ASSETS.fallbackPlate}
          alt={item.name}
          className="fallback-plate-thumb"
        />
        <div className="fallback-overlay">
          <span className="upload-needed-pill">
            <ImagePlus size={12} /> {staffMode ? 'Upload needed' : 'Photo pending'}
          </span>
          <strong>{item.name}</strong>
          <small>{failed ? 'Photograph unavailable — upload needed' : 'Staff photograph upload needed'}</small>
        </div>
      </div>
    )
  }

  return (
    <div className="food-photo-frame">
      {!loaded && <div className="food-photo-skeleton" aria-hidden="true" />}
      <img
        src={src}
        alt={item.name}
        loading={eager ? 'eager' : 'lazy'}
        decoding="async"
        className={`food-photo-img ${loaded ? 'is-loaded' : ''}`}
        onLoad={() => setLoaded(true)}
        onError={() => setFailed(true)}
      />
    </div>
  )
}
