import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { ImagePlus } from 'lucide-react'
import { resolveMediaUrl } from '../api'
import { BRAND_ASSETS } from '../brandConfig'
import type { MenuItem } from '../types'

const prefetchedDetailUrls = new Set<string>()

export function deriveResponsiveFoodUrls(resolvedUrl: string | null): {
  thumbSrc: string | null
  detailSrc: string | null
  srcSet?: string
} {
  if (!resolvedUrl) return { thumbSrc: null, detailSrc: null }
  if (resolvedUrl.startsWith('/food-images/') && resolvedUrl.endsWith('.webp') && !resolvedUrl.startsWith('/food-images/thumbs/')) {
    const filename = resolvedUrl.slice('/food-images/'.length)
    const thumbSrc = `/food-images/thumbs/${filename}`
    return {
      thumbSrc,
      detailSrc: resolvedUrl,
      srcSet: `${thumbSrc} 360w, ${resolvedUrl} 720w`,
    }
  }
  return { thumbSrc: resolvedUrl, detailSrc: resolvedUrl }
}

export function prefetchDetailImage(rawImageUrl?: string | null): void {
  if (typeof window === 'undefined') return
  const resolved = resolveMediaUrl(rawImageUrl)
  if (!resolved || prefetchedDetailUrls.has(resolved) || prefetchedDetailUrls.size > 40) return
  prefetchedDetailUrls.add(resolved)
  const img = new Image()
  img.decoding = 'async'
  img.src = resolved
}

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
      <img src={src} alt={`${BRAND_ASSETS.appName} logo`} decoding="async" />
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
      <img src={src} alt={`${BRAND_ASSETS.appName} — Scan • Explore • Order`} decoding="async" />
    </div>
  )
}

export function FoodVisual({
  item,
  eager = false,
  staffMode = false,
  variant = 'card',
}: {
  item: Pick<MenuItem, 'name' | 'image_url' | 'food_type'>
  eager?: boolean
  staffMode?: boolean
  variant?: 'card' | 'detail' | 'mini'
}) {
  const resolved = resolveMediaUrl(item.image_url)
  const { thumbSrc, detailSrc, srcSet } = deriveResponsiveFoodUrls(resolved)
  const primarySrc = variant === 'detail' ? detailSrc : (thumbSrc || detailSrc)
  const imgRef = useRef<HTMLImageElement | null>(null)
  const [loaded, setLoaded] = useState(false)
  const [failed, setFailed] = useState(false)
  const [fallbackFailed, setFallbackFailed] = useState(false)

  useEffect(() => {
    setLoaded(false)
    setFailed(false)
    setFallbackFailed(false)
  }, [primarySrc])

  useLayoutEffect(() => {
    const el = imgRef.current
    if (el && el.complete && el.naturalWidth > 0) {
      setLoaded(true)
    }
  }, [primarySrc])

  if (!primarySrc || failed) {
    const fallbackUrl = variant === 'detail' ? BRAND_ASSETS.fallbackPlate : '/food-images/thumbs/fallback-plate.webp'
    if (variant === 'mini') {
      return (
        <div className={`food-photo-fallback mini-fallback ${item.food_type.toLowerCase()}`} title={item.name}>
          <ImagePlus size={15} />
        </div>
      )
    }
    return (
      <div className={`food-photo-fallback upload-needed-state ${item.food_type.toLowerCase()}`}>
        {!fallbackFailed ? (
          <img
            src={fallbackUrl}
            alt={item.name}
            loading="lazy"
            decoding="async"
            width={variant === 'detail' ? 720 : 360}
            height={variant === 'detail' ? 540 : 270}
            className="fallback-plate-thumb"
            onError={() => setFallbackFailed(true)}
          />
        ) : (
          <div className="fallback-monogram" aria-hidden="true">{item.name.slice(0, 2).toUpperCase()}</div>
        )}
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

  const useSrcSet = variant !== 'mini' ? srcSet : undefined
  const sizesAttr = variant === 'detail'
    ? '(max-width: 760px) 100vw, 480px'
    : variant === 'mini'
      ? '64px'
      : '(max-width: 760px) 48vw, 320px'

  return (
    <div className="food-photo-frame">
      {!loaded && <div className="food-photo-skeleton" aria-hidden="true" />}
      <img
        ref={imgRef}
        src={primarySrc}
        srcSet={useSrcSet}
        sizes={useSrcSet ? sizesAttr : undefined}
        alt={item.name}
        width={variant === 'detail' ? 720 : variant === 'mini' ? 64 : 360}
        height={variant === 'detail' ? 540 : variant === 'mini' ? 48 : 270}
        loading={eager ? 'eager' : 'lazy'}
        decoding="async"
        fetchPriority={eager ? 'high' : 'low'}
        className={`food-photo-img ${loaded ? 'is-loaded' : ''}`}
        onLoad={() => setLoaded(true)}
        onError={() => {
          setLoaded(false)
          setFailed(true)
        }}
      />
    </div>
  )
}
