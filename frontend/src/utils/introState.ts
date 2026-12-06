const INTRO_COMPLETED_KEY = 'dineflow_intro_completed:v1'

export function hasCompletedIntroInSession(): boolean {
  if (typeof window === 'undefined') return true
  try {
    return window.sessionStorage.getItem(INTRO_COMPLETED_KEY) === '1'
  } catch {
    return false
  }
}

export function shouldShowInitialIntro(): boolean {
  if (typeof window === 'undefined') return false
  return !hasCompletedIntroInSession()
}

export function markIntroCompletedInSession(): void {
  if (typeof window === 'undefined') return
  try {
    window.sessionStorage.setItem(INTRO_COMPLETED_KEY, '1')
  } catch {
    /* Ignore private browsing storage quota restrictions. */
  }
}
