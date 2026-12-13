// Thin client for the FastAPI backend. Every call goes through /api (see vite.config.js).
// The token lives in sessionStorage, so two browser tabs can be logged in as
// different people (used in the demo to show a double booking being refused).

const BASE = '/api'

export class ApiError extends Error {
  constructor(status, body) {
    super(messageFrom(status, body))
    this.status = status
    this.code = body?.error ?? null
  }
}

function messageFrom(status, body) {
  const d = body?.detail
  if (Array.isArray(d)) return d.map((e) => e.msg).join('; ')   // FastAPI validation errors
  return d ?? body?.error ?? `Request failed (${status})`
}

export const session = {
  get token() { return sessionStorage.getItem('febos.token') },
  save(token) { sessionStorage.setItem('febos.token', token) },
  clear() { sessionStorage.removeItem('febos.token') },
}

export async function api(path, { method = 'GET', body, form } = {}) {
  const headers = {}
  if (session.token) headers.Authorization = `Bearer ${session.token}`
  let payload
  if (form) {
    payload = new URLSearchParams(form)
  } else if (body !== undefined) {
    headers['Content-Type'] = 'application/json'
    payload = JSON.stringify(body)
  }
  const res = await fetch(BASE + path, { method, headers, body: payload })
  const text = await res.text()
  const data = text ? JSON.parse(text) : null
  if (!res.ok) throw new ApiError(res.status, data)
  return data
}

// ----- small formatting helpers -------------------------------------------
export const ghs = (n) => `GHS ${Number(n).toFixed(2)}`
export const hhmm = (iso) => iso.slice(11, 16)
export const isoDay = (d) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
export const today = () => isoDay(new Date())
export const prettyDay = (iso) =>
  new Date(`${iso.slice(0, 10)}T12:00:00`).toLocaleDateString('en-GB', { weekday: 'short', day: 'numeric', month: 'short' })
