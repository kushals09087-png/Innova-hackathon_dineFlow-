import { Suspense, lazy } from 'react'
import { Navigate, Route, Routes } from 'react-router-dom'
import { DEFAULT_RESTAURANT_SLUG } from './api'
import { BrandMark } from './components/BrandMark'
import { CustomerExperience } from './components/CustomerExperience'

const StaffLogin = lazy(() => import('./components/StaffPortal').then(m => ({ default: m.StaffLogin })))
const StaffWorkspace = lazy(() => import('./components/StaffPortal').then(m => ({ default: m.StaffWorkspace })))

function RouteLoadingFallback() {
  return (
    <div className="loading-screen" role="status" aria-label="Loading workspace">
      <BrandMark />
      <span>Opening workspace…</span>
    </div>
  )
}

function App() {
  return (
    <Routes>
      <Route path="/" element={<Navigate to={`/r/${DEFAULT_RESTAURANT_SLUG}`} replace />} />
      <Route path="/r/:slug" element={<CustomerExperience />} />
      <Route
        path="/staff/login"
        element={(
          <Suspense fallback={<RouteLoadingFallback />}>
            <StaffLogin />
          </Suspense>
        )}
      />
      <Route
        path="/staff/:area"
        element={(
          <Suspense fallback={<RouteLoadingFallback />}>
            <StaffWorkspace />
          </Suspense>
        )}
      />
      <Route path="*" element={<Navigate to={`/r/${DEFAULT_RESTAURANT_SLUG}`} replace />} />
    </Routes>
  )
}

export default App
