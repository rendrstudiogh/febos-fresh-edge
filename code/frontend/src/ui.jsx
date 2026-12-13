// Shared building blocks that follow the design system in figma/figma_build_guide.md.

export function AppBar({ title, onBack, right }) {
  return (
    <header className="appbar">
      {onBack ? <button className="icon-btn" onClick={onBack} aria-label="Back">&#8592;</button> : <span className="icon-gap" />}
      <h1>{title}</h1>
      <div className="appbar-right">{right}</div>
    </header>
  )
}

export function Banner({ kind = 'error', children }) {
  if (!children) return null
  return <div className={`banner banner-${kind}`} role={kind === 'error' ? 'alert' : 'status'}>{children}</div>
}

export function Badge({ status }) {
  const label = { InService: 'In service', NoShow: 'No-show' }[status] ?? status
  return <span className={`badge badge-${status}`}>{label}</span>
}

export function Primary({ children, ...props }) {
  return <button className="btn btn-primary" {...props}>{children}</button>
}

export function Secondary({ children, ...props }) {
  return <button className="btn btn-secondary" {...props}>{children}</button>
}

export function Row({ label, value, strong }) {
  return (
    <div className={`row${strong ? ' row-strong' : ''}`}>
      <span>{label}</span>
      <span>{value}</span>
    </div>
  )
}
