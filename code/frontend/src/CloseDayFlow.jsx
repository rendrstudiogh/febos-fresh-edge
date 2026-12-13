// Flow C, Close day (UC-10, FR-14, FR-15):
// Owner dashboard > Close day (enter counts) > Variance report.
// The variance preview on screen is only a hint; the server computes the real
// figures and refuses a non-zero variance without a note, or a second closure.
import { useEffect, useState } from 'react'
import { api, ghs, prettyDay, today } from './api.js'
import { AppBar, Banner, Primary, Row, Secondary } from './ui.jsx'

export default function CloseDayFlow({ onLogout }) {
  const [screen, setScreen] = useState('dashboard')
  const [closure, setClosure] = useState(null)

  if (screen === 'close')
    return <CloseDay onBack={() => setScreen('dashboard')}
                     onClosed={(c) => { setClosure(c); setScreen('report') }} />
  if (screen === 'report')
    return <VarianceReport closure={closure} onDone={() => setScreen('dashboard')} />
  return <Dashboard onLogout={onLogout} onClose={() => setScreen('close')}
                    onShow={(c) => { setClosure(c); setScreen('report') }} />
}

function Dashboard({ onLogout, onClose, onShow }) {
  const [expected, setExpected] = useState(null)
  const [appts, setAppts] = useState([])
  const [closed, setClosed] = useState(null)

  useEffect(() => {
    api(`/closures/expected?day=${today()}`).then(setExpected)
    api(`/appointments?day=${today()}`).then(setAppts)
    api(`/closures/${today()}`).then(setClosed).catch(() => setClosed(null))   // 404 until closed
  }, [])

  const count = (s) => appts.filter((a) => a.status === s).length
  return (
    <>
      <AppBar title="Owner dashboard" right={<button className="link" onClick={onLogout}>Log out</button>} />
      <main className="screen">
        <p className="muted">{prettyDay(today())}</p>
        <div className="tiles">
          <div className="tile"><span className="caption">Cash recorded</span><strong>{expected ? ghs(expected.cash) : '...'}</strong></div>
          <div className="tile"><span className="caption">MoMo recorded</span><strong>{expected ? ghs(expected.momo) : '...'}</strong></div>
        </div>
        <div className="card">
          <Row label="Total recorded today" value={expected ? ghs(Number(expected.cash) + Number(expected.momo)) : '...'} strong />
          <Row label="Completed" value={count('Completed')} />
          <Row label="In service" value={count('InService')} />
          <Row label="Still booked" value={count('Booked')} />
        </div>
        {closed
          ? <>
              <Banner kind="success">Today has been closed.</Banner>
              <Secondary onClick={() => onShow(closed)}>View variance report</Secondary>
            </>
          : <Primary onClick={onClose}>Close the day</Primary>}
      </main>
    </>
  )
}

function CloseDay({ onBack, onClosed }) {
  const [expected, setExpected] = useState(null)
  const [cash, setCash] = useState('')
  const [momo, setMomo] = useState('')
  const [note, setNote] = useState('')
  const [error, setError] = useState(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => { api(`/closures/expected?day=${today()}`).then(setExpected) }, [])

  const filled = cash !== '' && momo !== ''
  const cashVar = expected && filled ? Number(cash) - Number(expected.cash) : 0
  const momoVar = expected && filled ? Number(momo) - Number(expected.momo) : 0
  const hasVariance = filled && (cashVar !== 0 || momoVar !== 0)

  async function submit() {
    setBusy(true); setError(null)
    try {
      onClosed(await api('/closures', {
        method: 'POST',
        body: { date: today(), counted_cash: Number(cash), counted_momo: Number(momo), note: note || null },
      }))
    } catch (err) {
      setError(err.message)                     // 422 note_required or 409 day_already_closed
    } finally {
      setBusy(false)
    }
  }

  return (
    <>
      <AppBar title="Close the day" onBack={onBack} />
      <main className="screen">
        <p className="muted">Count the cash in the till and check the MoMo wallet, then enter the totals.</p>
        <label>Cash counted (GHS)
          <input inputMode="decimal" value={cash} onChange={(e) => setCash(e.target.value)} placeholder="0.00" />
        </label>
        <label>MoMo received (GHS)
          <input inputMode="decimal" value={momo} onChange={(e) => setMomo(e.target.value)} placeholder="0.00" />
        </label>
        {expected && filled && (
          <div className={`card compare ${hasVariance ? 'card-warn' : 'card-tint'}`}>
            <span /><span className="caption">Expected</span><span className="caption">Counted</span><span className="caption">Difference</span>
            <span>Cash</span><span>{ghs(expected.cash)}</span><span>{ghs(cash)}</span><strong>{ghs(cashVar)}</strong>
            <span>MoMo</span><span>{ghs(expected.momo)}</span><span>{ghs(momo)}</span><strong>{ghs(momoVar)}</strong>
          </div>
        )}
        <label>Note {hasVariance ? '(required: explain the difference)' : '(optional)'}
          <textarea rows={3} value={note} onChange={(e) => { setNote(e.target.value); setError(null) }} maxLength={500} />
        </label>
        <Banner>{error}</Banner>
        <Primary disabled={!filled || busy} onClick={submit}>Close the day</Primary>
      </main>
    </>
  )
}

function VarianceReport({ closure: c, onDone }) {
  return (
    <>
      <AppBar title="Variance report" />
      <main className="screen">
        <Banner kind={c.balanced ? 'success' : 'warning'}>
          {c.balanced ? 'Balanced: counts match the records.' : 'Not balanced: see the note below.'}
        </Banner>
        <div className="card">
          <p className="caption">{prettyDay(c.date)}</p>
          <Row label="Cash expected" value={ghs(c.expected_cash)} />
          <Row label="Cash counted" value={ghs(c.counted_cash)} />
          <Row label="Cash variance" value={<span className={Number(c.cash_variance) < 0 ? 'neg' : ''}>{ghs(c.cash_variance)}</span>} strong />
          <Row label="MoMo expected" value={ghs(c.expected_momo)} />
          <Row label="MoMo counted" value={ghs(c.counted_momo)} />
          <Row label="MoMo variance" value={<span className={Number(c.momo_variance) < 0 ? 'neg' : ''}>{ghs(c.momo_variance)}</span>} strong />
        </div>
        {c.note && <div className="card"><p className="caption">Note</p><p>{c.note}</p></div>}
        <Primary onClick={onDone}>Back to dashboard</Primary>
      </main>
    </>
  )
}
