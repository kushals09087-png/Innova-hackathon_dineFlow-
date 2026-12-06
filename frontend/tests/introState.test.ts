import assert from 'node:assert/strict'
import test from 'node:test'

function createMockWindow(initialHref = 'http://localhost:5173/r/demo-cafe') {
  const storage = new Map<string, string>()
  const state = {
    href: initialHref,
    replaceCalls: [] as string[],
  }

  const parsed = () => new URL(state.href)

  const mockWindow = {
    sessionStorage: {
      getItem: (key: string) => storage.get(key) ?? null,
      setItem: (key: string, val: string) => {
        storage.set(key, String(val))
      },
      clear: () => storage.clear(),
    },
    location: {
      get href() {
        return state.href
      },
      set href(v: string) {
        state.href = v
      },
      get search() {
        return parsed().search
      },
    },
    history: {
      state: {},
      replaceState: (_s: unknown, _title: string, nextUrl?: string | URL | null) => {
        if (nextUrl) {
          state.href = String(nextUrl)
          state.replaceCalls.push(state.href)
        }
      },
    },
  }

  return { mockWindow, state, storage }
}

test('intro splash shows once per browser session, stays hidden on refresh/navigation, and ignores replay query params', async () => {
  const { mockWindow, state, storage } = createMockWindow('http://localhost:5173/r/demo-cafe')
  ;(globalThis as unknown as { window: unknown }).window = mockWindow

  const { hasCompletedIntroInSession, shouldShowInitialIntro, markIntroCompletedInSession } = await import(
    '../src/utils/introState.ts'
  )

  // 1. Fresh session: intro runs once
  assert.equal(hasCompletedIntroInSession(), false)
  assert.equal(shouldShowInitialIntro(), true)

  // 2. Completing/skipping intro persists session flag & prevents replay across route navigation/refresh
  markIntroCompletedInSession()
  assert.equal(storage.get('dineflow_intro_completed:v1'), '1')
  assert.equal(hasCompletedIntroInSession(), true)
  assert.equal(shouldShowInitialIntro(), false)

  // Simulated navigation, page refresh simulation & query attempts in same session keep intro hidden
  mockWindow.location.href = 'http://localhost:5173/r/demo-cafe?view=menu'
  assert.equal(shouldShowInitialIntro(), false)

  // Replay query params (?intro=1 / ?replayIntro=1) must NEVER replay the intro once completed
  mockWindow.location.href = 'http://localhost:5173/r/demo-cafe?intro=1&view=home'
  assert.equal(shouldShowInitialIntro(), false)

  mockWindow.location.href = 'http://localhost:5173/r/demo-cafe?replayIntro=1'
  assert.equal(shouldShowInitialIntro(), false)
})
