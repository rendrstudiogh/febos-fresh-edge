// Flow A, Book (UC-03, FR-02 to FR-04, FR-07, FR-22):
// Home > Choose service > Choose barber and slot > Confirmation.
import { useEffect, useState } from 'react'
import { api, ghs, hhmm, isoDay, prettyDay } from './api.js'
import { AppBar, Badge, Banner, Primary, Row, Secondary } from './ui.jsx'

function nextOpenDays(count = 6) {
  const days = []
  const d = new Date()
  while (days.length < count) {
    if (d.getDay() !== 0) days.push(isoDay(d))   // closed on Sunday (FR-02)
    d.setDate(d.getDate() + 1)
  }
  return days
}

export default function BookFlow({ me, onLogout }) {
  const [screen, setScreen] = useState('home')
  const [service, setService] = useState(null)
  const [booking, setBooking] = useState(null)
  const [barbers, setBarbers] = useState([])

  useEffect(() => { api('/barbers').then(setBarbers) }, [])
  const barberName = (id) => barbers.find((b) => b.id === id)?.name ?? `Barber ${id}`
  const logout = <button className="link" onClick={onLogout}>Log out</button>

  if (screen === 'service')
    return <ChooseService onBack={() => setScreen('home')}
                          onPick={(s) => { setService(s); setScreen('slot') }} />
  if (screen === 'slot')
    return <ChooseSlot service={service} barbers={barbers} onBack={() => setScreen('service')}
                       onBooked={(a) => { setBooking(a); setScreen('done') }} />
  if (screen === 'done')
    return <Confirmation booking={booking} service={service} barberName={barberName}
                         onHome={() => setScreen('home')} />
  return <Home me={me} barberName={barberName} right={logout} onBook={() => setScreen('service')} />
}

function Home({ me, barberName, right, onBook }) {
  const [salon, setSalon] = useState(null)
  const [customer, setCustomer] = useState(null)
  const [upcoming, setUpcoming] = useState([])
  const [services, setServices] = useState([])

  useEffect(() => {
    api('/salon').then(setSalon)
    api('/customers/me').then(setCustomer)
    api('/services').then(setServices)
    api('/appointments').then((list) => setUpcoming(list.filter((a) => a.status === 'Booked')))
  }, [me.account_id])

  const serviceName = (id) => services.find((s) => s.id === id)?.name ?? 'Service'
  return (
    <>
      <AppBar title="Fresh Edge Barbers" right={right} />
      <main className="screen">
        <h2>Hello{customer ? `, ${customer.name.split(' ')[0]}` : ''}</h2>
        {salon && <p className="muted">Open {salon.open_days[0]} to {salon.open_days.at(-1)}, {salon.opening_hours}</p>}
        <Primary onClick={onBook}>Book an appointment</Primary>
        {customer && (
          <div className="card card-tint">
            <Row label="Loyalty points" value={customer.loyalty_points} strong />
            {customer.referral_code && <Row label="Your referral code" value={customer.referral_code} />}
          </div>
        )}
        <h3>Upcoming</h3>
        {upcoming.length === 0 && <p className="muted">No upcoming bookings.</p>}
        {upcoming.map((a) => (
          <div className="card list-item" key={a.id}>
            <div>
              <strong>{serviceName(a.service_id)} with {barberName(a.barber_id)}</strong>
              <div className="muted">{prettyDay(a.start_time)} at {hhmm(a.start_time)}</div>
            </div>
            <Badge status={a.status} />
          </div>
        ))}
      </main>
    </>
  )
}

function ChooseService({ onBack, onPick }) {
  const [services, setServices] = useState([])
  useEffect(() => { api('/services').then((s) => setServices(s.filter((x) => x.active))) }, [])
  return (
    <>
      <AppBar title="Choose a service" onBack={onBack} />
      <main className="screen">
        <p className="caption">Step 1 of 2</p>
        {services.map((s) => (
          <button className="card list-item tappable" key={s.id} onClick={() => onPick(s)}>
            <div>
              <strong>{s.name}</strong>
              <div className="muted">{s.duration_minutes} min</div>
            </div>
            <strong>{ghs(s.price)}</strong>
          </button>
        ))}
      </main>
    </>
  )
}

function ChooseSlot({ service, barbers, onBack, onBooked }) {
  const days = nextOpenDays()
  const [barberId, setBarberId] = useState(null)
  const [day, setDay] = useState(days[0])
  const [slots, setSlots] = useState([])
  const [slot, setSlot] = useState(null)
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)
  const [reload, setReload] = useState(0)

  useEffect(() => { if (!barberId && barbers.length) setBarberId(barbers[0].id) }, [barbers, barberId])
  useEffect(() => {
    if (!barberId) return
    setSlot(null)
    api(`/barbers/${barberId}/slots?service_id=${service.id}&day=${day}`).then(setSlots)
  }, [barberId, day, service.id, reload])

  async function confirm() {
    setBusy(true); setError(null)
    try {
      const appt = await api('/appointments', {
        method: 'POST', body: { service_id: service.id, barber_id: barberId, start_time: slot },
      })
      onBooked(appt)
    } catch (err) {
      setError(err.message)                    // 409 slot_conflict (FR-04) or a 422 booking rule
      if (err.status === 409) setReload((n) => n + 1)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <AppBar title="Barber and time" onBack={onBack} />
      <main className="screen">
        <p className="caption">Step 2 of 2: {service.name}, {ghs(service.price)}</p>
        <h3>Barber</h3>
        <div className="chips">
          {barbers.map((b) => (
            <button key={b.id} className={`chip${b.id === barberId ? ' chip-on' : ''}`}
                    onClick={() => setBarberId(b.id)}>{b.name}</button>
          ))}
        </div>
        <h3>Day</h3>
        <div className="chips">
          {days.map((d) => (
            <button key={d} className={`chip${d === day ? ' chip-on' : ''}`} onClick={() => setDay(d)}>
              {prettyDay(d)}
            </button>
          ))}
        </div>
        <h3>Time</h3>
        {slots.length === 0 && <p className="muted">No free times on this day. Try another day or barber.</p>}
        <div className="slots">
          {slots.map((t) => (
            <button key={t} className={`slot${t === slot ? ' slot-on' : ''}`} onClick={() => setSlot(t)}>
              {hhmm(t)}
            </button>
          ))}
        </div>
        <Banner>{error}</Banner>
        <div className="sticky-action">
          <Primary disabled={!slot || busy} onClick={confirm}>
            {slot ? `Book ${hhmm(slot)} on ${prettyDay(slot)}` : 'Choose a time'}
          </Primary>
        </div>
      </main>
    </>
  )
}

function Confirmation({ booking, service, barberName, onHome }) {
  return (
    <>
      <AppBar title="Booked" />
      <main className="screen">
        <div className="card card-tint center">
          <div className="tick" aria-hidden>&#10003;</div>
          <h2>You are booked</h2>
          <p className="muted">Reference #{booking.id}</p>
        </div>
        <div className="card">
          <Row label="Service" value={service.name} />
          <Row label="Barber" value={barberName(booking.barber_id)} />
          <Row label="When" value={`${prettyDay(booking.start_time)}, ${hhmm(booking.start_time)}`} />
          <Row label="Amount due" value={ghs(booking.amount_due)} strong />
          <Row label="Status" value={<Badge status={booking.status} />} />
        </div>
        <p className="muted">A confirmation SMS is sent to your phone. Pay by cash or MoMo after your cut.</p>
        <Secondary onClick={onHome}>Back to home</Secondary>
      </main>
    </>
  )
}
