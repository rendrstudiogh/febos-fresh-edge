import { useEffect, useState } from 'react'
import { api, session } from './api.js'
import { AppBar, Banner, Primary } from './ui.jsx'
import BookFlow from './BookFlow.jsx'
import ServeFlow from './ServeFlow.jsx'
import CloseDayFlow from './CloseDayFlow.jsx'

// Demo accounts created by code/backend/seed.py (sample data, not client records).
const DEMO = [
  { label: 'Customer (Ama)', phone: '+233550000001', password: 'customer123' },
  { label: 'Barber (Kojo)', phone: '+233240000001', password: 'barber123' },
  { label: 'Owner', phone: '+233200000000', password: 'owner1234' },
]

export default function App() {
  const [me, setMe] = useState(null)
  const [checking, setChecking] = useState(Boolean(session.token))

  useEffect(() => {
    if (!session.token) return
    api('/auth/me').then(setMe).catch(() => session.clear()).finally(() => setChecking(false))
  }, [])

  const logout = () => { session.clear(); setMe(null) }

  if (checking) return <div className="frame" />
  if (!me) return <div className="frame"><Login onLogin={setMe} /></div>

  const flows = { customer: BookFlow, barber: ServeFlow, owner: CloseDayFlow }
  const Flow = flows[me.role]
  return <div className="frame"><Flow me={me} onLogout={logout} /></div>
}

function Login({ onLogin }) {
  const [phone, setPhone] = useState('')
  const [password, setPassword] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  async function submit(e) {
    e.preventDefault()
    setBusy(true); setError(null)
    try {
      const token = await api('/auth/login', { method: 'POST', form: { username: phone, password } })
      session.save(token.access_token)
      onLogin(await api('/auth/me'))
    } catch (err) {
      setError(err.message)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <AppBar title="Fresh Edge Barbers" />
      <main className="screen">
        <p className="lead">Book a cut, serve the queue and close the day.</p>
        <form onSubmit={submit} className="card stack">
          <label>Phone number
            <input value={phone} onChange={(e) => setPhone(e.target.value)} inputMode="tel" placeholder="+233..." required />
          </label>
          <label>Password
            <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
          </label>
          <Banner>{error}</Banner>
          <Primary type="submit" disabled={busy}>{busy ? 'Logging in...' : 'Log in'}</Primary>
        </form>
        <p className="caption">Demo accounts (sample data from seed.py)</p>
        <div className="chips">
          {DEMO.map((d) => (
            <button key={d.phone} className="chip" type="button"
                    onClick={() => { setPhone(d.phone); setPassword(d.password) }}>
              {d.label}
            </button>
          ))}
        </div>
      </main>
    </>
  )
}
