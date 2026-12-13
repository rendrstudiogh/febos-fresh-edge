// Flow B, Serve and pay (UC-05 to UC-07, FR-10 to FR-12):
// Today's queue > Appointment detail > Record payment > Receipt.
// The buttons shown depend on the appointment's state, and the server enforces
// the same rules again (State pattern), so a stale screen still cannot break them.
import { useCallback, useEffect, useState } from 'react'
import { api, ghs, hhmm, prettyDay, today } from './api.js'
import { AppBar, Badge, Banner, Primary, Row, Secondary } from './ui.jsx'

export default function ServeFlow({ me, onLogout }) {
  const [screen, setScreen] = useState('queue')
  const [current, setCurrent] = useState(null)
  const [receipt, setReceipt] = useState(null)
  const [lookups, setLookups] = useState({ services: [], customers: {} })

  const loadCustomer = useCallback(async (id) => {
    if (lookups.customers[id]) return
    const c = await api(`/customers/${id}`)
    setLookups((l) => ({ ...l, customers: { ...l.customers, [id]: c } }))
  }, [lookups.customers])

  useEffect(() => { api('/services').then((services) => setLookups((l) => ({ ...l, services }))) }, [])
  const serviceName = (id) => lookups.services.find((s) => s.id === id)?.name ?? 'Service'
  const customerName = (id) => lookups.customers[id]?.name ?? `Customer ${id}`
  const names = { serviceName, customerName, loadCustomer }

  if (screen === 'detail')
    return <Detail appt={current} {...names} onBack={() => setScreen('queue')}
                   onChange={setCurrent} onPay={() => setScreen('pay')} />
  if (screen === 'pay')
    return <RecordPayment appt={current} {...names} onBack={() => setScreen('detail')}
                          onPaid={(r) => { setReceipt(r); setScreen('receipt') }} />
  if (screen === 'receipt')
    return <ReceiptScreen receipt={receipt} {...names} onDone={() => setScreen('queue')} />
  return <Queue {...names} onLogout={onLogout}
                onOpen={(a) => { setCurrent(a); setScreen('detail') }} />
}

function Queue({ serviceName, customerName, loadCustomer, onOpen, onLogout }) {
  const [list, setList] = useState(null)
  useEffect(() => {
    api(`/appointments?day=${today()}`).then((l) => {
      l.sort((a, b) => a.start_time.localeCompare(b.start_time))
      setList(l)
      l.forEach((a) => loadCustomer(a.customer_id))
    })
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  return (
    <>
      <AppBar title="Today's queue" right={<button className="link" onClick={onLogout}>Log out</button>} />
      <main className="screen">
        <p className="muted">{prettyDay(today())}</p>
        {list && list.length === 0 && <p className="muted">No appointments today.</p>}
        {list?.map((a) => (
          <button className="card list-item tappable" key={a.id} onClick={() => onOpen(a)}>
            <div className="time">{hhmm(a.start_time)}</div>
            <div className="grow">
              <strong>{customerName(a.customer_id)}</strong>
              <div className="muted">{serviceName(a.service_id)}{a.is_walk_in ? ', walk-in' : ''}</div>
            </div>
            <Badge status={a.status} />
          </button>
        ))}
      </main>
    </>
  )
}

function Detail({ appt, serviceName, customerName, onBack, onChange, onPay }) {
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  async function act(action) {
    setBusy(true); setError(null)
    try {
      onChange(await api(`/appointments/${appt.id}/${action}`, { method: 'POST' }))
    } catch (err) {
      setError(err.message)                     // 422 invalid_transition or booking_rule
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <AppBar title={`Appointment #${appt.id}`} onBack={onBack} />
      <main className="screen">
        <div className="card">
          <Row label="Customer" value={customerName(appt.customer_id)} strong />
          <Row label="Service" value={serviceName(appt.service_id)} />
          <Row label="Time" value={`${hhmm(appt.start_time)} to ${hhmm(appt.end_time)}`} />
          <Row label="Amount due" value={ghs(appt.amount_due)} />
          <Row label="Status" value={<Badge status={appt.status} />} />
        </div>
        <Banner>{error}</Banner>
        {appt.status === 'Booked' && (
          <>
            <Primary disabled={busy} onClick={() => act('start')}>Start service</Primary>
            <Secondary disabled={busy} onClick={() => act('no-show')}>Mark as no-show</Secondary>
          </>
        )}
        {appt.status === 'InService' && <Primary onClick={onPay}>Record payment</Primary>}
        {['Completed', 'Cancelled', 'NoShow'].includes(appt.status) && (
          <p className="muted">This appointment is closed; no further actions are allowed.</p>
        )}
      </main>
    </>
  )
}

function RecordPayment({ appt, serviceName, customerName, onBack, onPaid }) {
  const [method, setMethod] = useState('cash')
  const [reference, setReference] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  async function pay() {
    setBusy(true); setError(null)
    try {
      const body = { method, ...(method === 'momo' && reference ? { reference } : {}) }
      onPaid(await api(`/appointments/${appt.id}/complete`, { method: 'POST', body }))
    } catch (err) {
      setError(err.message)                     // 422 payment_invalid (FR-12, Strategy)
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <AppBar title="Record payment" onBack={onBack} />
      <main className="screen">
        <div className="card">
          <Row label={customerName(appt.customer_id)} value={serviceName(appt.service_id)} />
          <Row label="Amount due" value={ghs(appt.amount_due)} strong />
        </div>
        <h3>Payment method</h3>
        <div className="segmented">
          {[['cash', 'Cash'], ['momo', 'MoMo']].map(([v, label]) => (
            <button key={v} className={method === v ? 'on' : ''} onClick={() => setMethod(v)}>{label}</button>
          ))}
        </div>
        {method === 'momo' && (
          <label>MoMo transaction reference
            <input value={reference} onChange={(e) => setReference(e.target.value)}
                   placeholder="e.g. MP2612140001" autoCapitalize="characters" />
          </label>
        )}
        <Banner>{error}</Banner>
        <Primary disabled={busy} onClick={pay}>Confirm {ghs(appt.amount_due)} by {method === 'cash' ? 'cash' : 'MoMo'}</Primary>
      </main>
    </>
  )
}

function ReceiptScreen({ receipt, serviceName, customerName, onDone }) {
  const { appointment: a, payment: p } = receipt
  return (
    <>
      <AppBar title="Receipt" />
      <main className="screen">
        <div className="card card-tint center">
          <div className="tick" aria-hidden>&#10003;</div>
          <h2>Payment recorded</h2>
          <p className="muted">Receipt #{p.id}</p>
        </div>
        <div className="card">
          <Row label="Customer" value={customerName(a.customer_id)} />
          <Row label="Service" value={serviceName(a.service_id)} />
          <Row label="Method" value={p.method === 'momo' ? 'MoMo' : 'Cash'} />
          {p.reference && <Row label="Reference" value={p.reference} />}
          {Number(a.discount) > 0 && <Row label="Referral discount" value={`- ${ghs(a.discount)}`} />}
          <Row label="Paid" value={ghs(p.amount)} strong />
          <Row label="Customer loyalty points" value={receipt.loyalty_points} />
          <Row label="Status" value={<Badge status={a.status} />} />
        </div>
        <Primary onClick={onDone}>Back to queue</Primary>
      </main>
    </>
  )
}
