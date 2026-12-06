import { useEffect, useRef, useState } from 'react'
import { motion } from 'framer-motion'
import { BRAND_ASSETS } from '../brandConfig'
import { BrandMark } from './BrandMark'

export function SplashScreen({
  restaurantName,
  onComplete,
}: {
  restaurantName?: string
  onComplete: () => void
}) {
  const [leaving, setLeaving] = useState(false)
  const onCompleteRef = useRef(onComplete)
  onCompleteRef.current = onComplete

  useEffect(() => {
    const prefersReduced =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

    const leaveDelay = prefersReduced ? 700 : 2300
    const finishDelay = prefersReduced ? 950 : 2750

    const leaveTimer = window.setTimeout(() => setLeaving(true), leaveDelay)
    const doneTimer = window.setTimeout(() => onCompleteRef.current(), finishDelay)
    return () => {
      window.clearTimeout(leaveTimer)
      window.clearTimeout(doneTimer)
    }
  }, [])

  return (
    <motion.div
      className="splash-screen"
      initial={{ opacity: 1 }}
      animate={{ opacity: leaving ? 0 : 1 }}
      transition={{ duration: 0.45, ease: 'easeOut' }}
      role="dialog"
      aria-label="Welcome to DineFlow"
    >
      <div className="splash-aura" aria-hidden="true" />
      <motion.div
        className="splash-inner"
        initial={{ opacity: 0, scale: 0.9 }}
        animate={{ opacity: 1, scale: 1 }}
        transition={{ duration: 1.0, ease: [0.22, 1, 0.36, 1] }}
      >
        <div className="splash-logo-halo">
          <BrandMark large variant="submark" />
        </div>
        <motion.div
          className="splash-brand-copy"
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.75, delay: 0.25 }}
        >
          <span className="splash-kicker">{restaurantName ? restaurantName.toUpperCase() : 'WELCOME TO'}</span>
          <h1>{BRAND_ASSETS.appName.toUpperCase()}</h1>
          <p className="splash-tagline">{BRAND_ASSETS.tagline}</p>
          <small className="splash-subline">{BRAND_ASSETS.splashSubline}</small>
        </motion.div>
      </motion.div>
      <button type="button" className="splash-skip" onClick={onComplete}>
        Continue
      </button>
    </motion.div>
  )
}
