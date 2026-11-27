// Send the viewer's time zone with every API request, so the server saves
// booked meeting times in the booker's zone and returns times in the viewer's
// zone. Everyone sees meetings in their own local time.

const getTimeZone = () => {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || ''
  } catch {
    return ''
  }
}

const isApiRequest = (url) => {
  try {
    const target = new URL(url, window.location.origin)
    const apiBase = import.meta.env.VITE_API_BASE_URL || '/api'
    const base = new URL(apiBase, window.location.origin)
    return target.origin === base.origin && target.pathname.startsWith(base.pathname)
  } catch {
    return false
  }
}

export function installTimezoneHeader() {
  if (typeof window === 'undefined' || window.__tciTimezoneHeader) return
  const timeZone = getTimeZone()
  if (!timeZone) return
  const originalFetch = window.fetch.bind(window)

  window.fetch = (input, init = {}) => {
    const url = typeof input === 'string' ? input : input?.url
    if (!url || !isApiRequest(url)) return originalFetch(input, init)

    const headers = new Headers(init.headers || (input instanceof Request ? input.headers : undefined))
    if (!headers.has('X-Timezone')) headers.set('X-Timezone', timeZone)
    return originalFetch(input, { ...init, headers })
  }
  window.__tciTimezoneHeader = true
}
