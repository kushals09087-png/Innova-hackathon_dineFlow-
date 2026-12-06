import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'

const __filename = fileURLToPath(import.meta.url)
const __dirname = path.dirname(__filename)
const SRC_ROOT = path.resolve(__dirname, '../src')

function readSrc(relPath: string): string {
  return fs.readFileSync(path.join(SRC_ROOT, relPath), 'utf8')
}

test('session-once intro remains suppressed across navigation, refresh simulation, language switches, and back/forward history', async () => {
  const storage = new Map<string, string>()
  let currentHref = 'http://localhost:5173/r/demo-cafe'

  ;(globalThis as unknown as { window: unknown }).window = {
    sessionStorage: {
      getItem: (key: string) => storage.get(key) ?? null,
      setItem: (key: string, val: string) => {
        storage.set(key, String(val))
      },
      clear: () => storage.clear(),
    },
    location: {
      get href() {
        return currentHref
      },
      set href(v: string) {
        currentHref = v
      },
      get search() {
        return new URL(currentHref).search
      },
    },
  }

  const { hasCompletedIntroInSession, markIntroCompletedInSession, shouldShowInitialIntro } = await import(
    '../src/utils/introState.ts'
  )

  storage.clear()
  assert.equal(shouldShowInitialIntro(), true, 'First entry in new browser session shows intro')
  markIntroCompletedInSession()
  assert.equal(hasCompletedIntroInSession(), true)

  const simulatedRoutes = [
    'http://localhost:5173/r/demo-cafe?view=categories',
    'http://localhost:5173/r/demo-cafe?view=menu&lang=hi',
    'http://localhost:5173/r/demo-cafe?view=cart',
    'http://localhost:5173/r/demo-cafe?view=orders',
    'http://localhost:5173/r/demo-cafe?view=bill',
    'http://localhost:5173/r/demo-cafe?intro=1',
    'http://localhost:5173/r/demo-cafe?replayIntro=1',
    'http://localhost:5173/r/demo-cafe',
  ]

  for (const nextHref of simulatedRoutes) {
    currentHref = nextHref
    assert.equal(shouldShowInitialIntro(), false, `Intro stayed hidden on ${nextHref}`)
  }
})

test('intro replay UI, handlers, translations, and styles are completely removed', () => {
  const checkedFiles = [
    'components/CustomerExperience.tsx',
    'components/SplashScreen.tsx',
    'utils/introState.ts',
    'i18n/types.ts',
    'i18n/en.ts',
    'i18n/hi.ts',
    'i18n/kn.ts',
    'i18n/regional.ts',
    'luxury-theme.css',
  ]
  for (const rel of checkedFiles) {
    const body = readSrc(rel)
    assert.equal(/replayIntro|Replay intro|replay-intro|setShowSplash\(true\)/.test(body), false, `Found forbidden intro replay pattern in ${rel}`)
  }
})

test('language controls are consolidated to exactly System Language and Audio Language in header bar only', () => {
  const customerExp = readSrc('components/CustomerExperience.tsx')
  const langBar = readSrc('components/CustomerLanguageControls.tsx')
  const voiceModal = readSrc('components/VoiceSettingsModal.tsx')

  const headerBarOccurrences = (customerExp.match(/<CustomerLanguageControls\b/g) || []).length
  assert.equal(headerBarOccurrences, 1, 'Header CustomerLanguageControls must render exactly once in CustomerExperience')

  for (const duplicateClass of ['lang-pill-group', 'quick-lang-bar', 'menu-quick-lang', 'account-lang-row']) {
    assert.equal(customerExp.includes(duplicateClass), false, `Removed duplicate selector group ${duplicateClass} must not exist`)
  }

  assert.equal(langBar.includes('data-testid="system-language-select"'), true)
  assert.equal(langBar.includes('data-testid="voice-language-select"'), true)
  assert.equal((langBar.match(/<select\b/g) || []).length, 2, 'CustomerLanguageControls must have exactly two language <select> controls')

  assert.equal(/<select\b/.test(voiceModal), false, 'VoiceSettingsModal must not duplicate language dropdowns')
  assert.equal(voiceModal.includes('Voice Profile'), true)
  assert.equal(voiceModal.includes('previewVoice'), true)
})

test('app root code-splits staff portal and request client coalesces GET calls', () => {
  const appTsx = readSrc('App.tsx')
  const apiTs = readSrc('api.ts')

  assert.equal(appTsx.includes("lazy(() => import('./components/StaffPortal')"), true)
  assert.equal(appTsx.includes('shouldShowInitialIntro'), false, 'Root router leaves intro strictly to CustomerExperience so staff routes bypass splash')
  assert.equal(apiTs.includes('inflightGetRequests'), true)
  assert.equal(apiTs.includes('AbortController'), true)
})
