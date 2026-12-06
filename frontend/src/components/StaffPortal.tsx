import { Suspense, lazy, useCallback, useEffect, useState } from 'react'
import { Link, useLocation, useNavigate, useParams } from 'react-router-dom'
import { motion } from 'framer-motion'
import { ArrowLeft, ArrowRight, ChefHat, CreditCard, Eye, EyeOff, LogOut, ShieldCheck, Users } from 'lucide-react'
import { api, clearAuth, DEFAULT_RESTAURANT_SLUG, getSavedUser, getToken, saveAuth } from '../api'
import type { AuthUser, Restaurant, StaffMe } from '../types'
import { BrandBanner, BrandMark } from './BrandMark'

const CashierDashboard = lazy(() => import('./CashierDashboard').then(m => ({ default: m.CashierDashboard })))
const KitchenDashboard = lazy(() => import('./KitchenDashboard').then(m => ({ default: m.KitchenDashboard })))
const ManagerDashboard = lazy(() => import('./ManagerDashboard').then(m => ({ default: m.ManagerDashboard })))
const WaiterDashboard = lazy(() => import('./WaiterDashboard').then(m => ({ default: m.WaiterDashboard })))

export function StaffLogin() {
  const navigate = useNavigate()
  const location = useLocation()
  const sessionExpired = Boolean((location.state as { expired?: boolean } | null)?.expired)
  const [role, setRole] = useState<'MANAGER' | 'CASHIER' | 'WAITER' | 'KITCHEN'>('MANAGER')
  const [email, setEmail] = useState('manager@dineflow.local')
  const [password, setPassword] = useState('')
  const [showPassword, setShowPassword] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(sessionExpired ? 'Your staff session expired. Please sign in again.' : '')
  const [restaurantName, setRestaurantName] = useState('DineFlow Demo Café')

  useEffect(() => {
    api<Restaurant>(`/public/restaurants/${encodeURIComponent(DEFAULT_RESTAURANT_SLUG)}`)
      .then(r => setRestaurantName(r.display_name || r.name))
      .catch(() => {})
  }, [])

  const demoCredentials: Record<'MANAGER' | 'CASHIER' | 'WAITER' | 'KITCHEN', string> = {
    MANAGER: 'manager@dineflow.local',
    CASHIER: 'cashier@dineflow.local',
    WAITER: 'waiter@dineflow.local',
    KITCHEN: 'kitchen@dineflow.local',
  }

  const chooseRole = (next: 'MANAGER' | 'CASHIER' | 'WAITER' | 'KITCHEN') => {
    setRole(next)
    setEmail(demoCredentials[next])
    setError('')
  }

  const fillDemoLogin = (targetRole: 'MANAGER' | 'CASHIER' | 'WAITER' | 'KITCHEN') => {
    setRole(targetRole)
    setEmail(demoCredentials[targetRole])
    setPassword('Dineflow@123')
    setShowPassword(true)
    setError('')
  }

  const submit = async () => {
    setBusy(true)
    setError('')
    try {
      const result = await api<{ access_token: string; role: string; name: string; restaurant_id: number }>(
        '/auth/staff/login',
        { method: 'POST', body: JSON.stringify({ email, password }) },
      )
      if (result.role !== role) {
        throw new Error(`This account belongs to ${result.role.toLowerCase()}, not ${role.toLowerCase()}.`)
      }
      saveAuth(result.access_token, result)
      navigate(`/staff/${role.toLowerCase()}`)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <div className="staff-login-page">
      <div className="staff-login-brand">
        <BrandMark />
        <div>
          <strong>Dine<em className="flow-accent">Flow</em></strong>
          <span>{restaurantName.toUpperCase()} · STAFF OPERATIONS</span>
        </div>
      </div>
      <motion.div className="staff-login-card" initial={{ opacity: 0, y: 18 }} animate={{ opacity: 1, y: 0 }}>
        <BrandBanner tone="light" className="staff-login-banner" />
        <span className="eyebrow">TEAM PORTAL · {restaurantName.toUpperCase()}</span>
        <h1>Welcome back.</h1>
        <p>Select your role to access your dedicated restaurant workspace.</p>
        <div className="role-tabs role-tabs-4">
          <button type="button" className={role === 'MANAGER' ? 'active' : ''} onClick={() => chooseRole('MANAGER')}><ShieldCheck size={15} /> Manager</button>
          <button type="button" className={role === 'CASHIER' ? 'active' : ''} onClick={() => chooseRole('CASHIER')}><CreditCard size={15} /> Cashier</button>
          <button type="button" className={role === 'WAITER' ? 'active' : ''} onClick={() => chooseRole('WAITER')}><Users size={15} /> Waiter</button>
          <button type="button" className={role === 'KITCHEN' ? 'active' : ''} onClick={() => chooseRole('KITCHEN')}><ChefHat size={15} /> Kitchen</button>
        </div>
        <form onSubmit={e => { e.preventDefault(); void submit() }}>
          <label className="field-label" htmlFor="staff-email">Work email</label>
          <div className="input-wrap"><ShieldCheck size={17} /><input id="staff-email" value={email} onChange={e => setEmail(e.target.value)} /></div>
          <label className="field-label" htmlFor="staff-password">Password</label>
          <div className="input-wrap password-input-wrap">
            <ShieldCheck size={17} />
            <input
              id="staff-password"
              type={showPassword ? 'text' : 'password'}
              value={password}
              onChange={e => setPassword(e.target.value)}
              placeholder="Enter your password"
            />
            <button
              type="button"
              className="password-eye-btn"
              aria-label={showPassword ? 'Hide password' : 'Show password'}
              onClick={() => setShowPassword(prev => !prev)}
            >
              {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
            </button>
          </div>
          <button type="submit" className="primary-button full-button" disabled={busy}>
            {busy ? 'Signing in…' : `Sign in as ${role.toLowerCase()}`} <ArrowRight size={17} />
          </button>
        </form>
        {error && <p className="inline-error">{error}</p>}
        <div className="demo-note testing-credentials-box">
          <div className="testing-cred-head">
            <strong>Testing convenience credentials</strong>
            <button type="button" className="mini-duty active" onClick={() => fillDemoLogin(role)}>
              Fill {role.toLowerCase()} login
            </button>
          </div>
          <div className="testing-cred-grid">
            <span><strong>Manager:</strong> manager@dineflow.local</span>
            <span><strong>Cashier:</strong> cashier@dineflow.local</span>
            <span><strong>Waiter:</strong> waiter@dineflow.local</span>
            <span><strong>Kitchen:</strong> kitchen@dineflow.local</span>
          </div>
          <div className="testing-cred-pass">
            Testing password: <code>Dineflow@123</code> <small>(visible for testing — will be hardened for production)</small>
          </div>
        </div>
        <Link className="text-button back-customer" to="/r/demo-cafe"><ArrowLeft size={15} /> Back to customer menu</Link>
      </motion.div>
    </div>
  )
}

export function StaffWorkspace() {
  const { area = 'waiter' } = useParams()
  const navigate = useNavigate()
  const user = getSavedUser() as AuthUser | null
  const token = getToken()
  const [me, setMe] = useState<StaffMe | null>(null)
  const [error, setError] = useState('')
  const [refresh, setRefresh] = useState(0)

  const syncIdentity = useCallback((nextMe: StaffMe) => {
    setMe(prev => {
      if (
        prev
        && prev.name === nextMe.name
        && prev.restaurant_display_name === nextMe.restaurant_display_name
        && prev.restaurant_name === nextMe.restaurant_name
        && prev.is_on_duty === nextMe.is_on_duty
      ) {
        return prev
      }
      return nextMe
    })
  }, [])

  useEffect(() => {
    if (!token || !user || user.role !== area.toUpperCase()) {
      clearAuth()
      navigate('/staff/login')
      return
    }
    api<StaffMe>('/staff/me', {}, true)
      .then(setMe)
      .catch((e: Error) => {
        setError(e.message)
        clearAuth()
        navigate('/staff/login', { state: { expired: true }, replace: true })
      })
  }, [area, navigate, token, user?.role])

  const logout = () => {
    clearAuth()
    navigate('/staff/login')
  }

  if (!me) return <div className="loading-screen"><BrandMark /><span>Opening your workspace…</span></div>

  const restaurantLabel = me.restaurant_display_name || me.restaurant_name || 'DineFlow Restaurant'

  return (
    <div className="staff-app">
      <header className="staff-topbar">
        <div className="topbar-brand">
          <BrandMark />
          <div>
            <strong>Dine<em className="flow-accent">Flow</em></strong>
            <span>{restaurantLabel.toUpperCase()}</span>
          </div>
        </div>
        <div className="staff-top-center"><span className="staff-role-pill">{me.role}</span><strong>{me.name}</strong></div>
        <button type="button" className="logout-button" onClick={logout}><LogOut size={16} /> Sign out</button>
      </header>
      {error && <div className="inline-error">{error}</div>}
      <Suspense fallback={<div className="staff-empty"><span>Opening workspace…</span></div>}>
        {area === 'waiter' && <WaiterDashboard me={me} refresh={refresh} onRefresh={() => setRefresh(x => x + 1)} onSyncIdentity={syncIdentity} />}
        {area === 'kitchen' && <KitchenDashboard me={me} refresh={refresh} onSyncIdentity={syncIdentity} />}
        {area === 'cashier' && <CashierDashboard me={me} refresh={refresh} onRefresh={() => setRefresh(x => x + 1)} onSyncIdentity={syncIdentity} />}
        {area === 'manager' && <ManagerDashboard me={me} refresh={refresh} onRefresh={() => setRefresh(x => x + 1)} onSyncIdentity={syncIdentity} />}
      </Suspense>
    </div>
  )
}
