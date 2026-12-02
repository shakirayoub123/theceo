import { useCallback, useEffect, useRef, useState } from 'react'
import toast from 'react-hot-toast'
import { useAuth } from '@/contexts/AuthContext'
import authService from '@/services/authService'
import { Clock } from 'lucide-react'
import {
  MEETING_CHANGE_EVENT,
  isInMeetingThisTab,
  isMeetingActiveAnywhere,
} from '@/lib/activeMeeting'

const DEFAULT_IDLE_TIMEOUT_MS = 15 * 60 * 1000
const DEFAULT_HIDDEN_TIMEOUT_MS = 60 * 1000
// When the dashboard itself opens a new tab (learning-session PDF, toolkit file,
// program page...), the user is still working: allow longer before signing out.
const DEFAULT_DOCUMENT_TAB_TIMEOUT_MS = 30 * 60 * 1000
// A tab switch within this window after opening a tab counts as "reading it".
const OPENED_TAB_WINDOW_MS = 5 * 1000
// During a video call: leave after 10 minutes without any interaction.
const MEETING_IDLE_TIMEOUT_MS = 10 * 60 * 1000
const ACTIVITY_EVENTS = [
  'mousemove',
  'mousedown',
  'keydown',
  'scroll',
  'touchstart',
  'focus',
]

const parseTimeout = (value, fallback) => {
  const parsedValue = Number(value)
  return Number.isFinite(parsedValue) && parsedValue > 0
    ? parsedValue
    : fallback
}

const IDLE_TIMEOUT_MS = parseTimeout(
  import.meta.env.VITE_IDLE_LOGOUT_TIMEOUT_MS,
  DEFAULT_IDLE_TIMEOUT_MS,
)
const HIDDEN_TIMEOUT_MS = parseTimeout(
  import.meta.env.VITE_HIDDEN_TAB_LOGOUT_TIMEOUT_MS,
  DEFAULT_HIDDEN_TIMEOUT_MS,
)
const DOCUMENT_TAB_TIMEOUT_MS = parseTimeout(
  import.meta.env.VITE_DOCUMENT_TAB_LOGOUT_TIMEOUT_MS,
  DEFAULT_DOCUMENT_TAB_TIMEOUT_MS,
)

// Open-tab registry: closing one dashboard tab must not sign out the others.
const TABS_KEY = 'tci_open_tabs'
const TAB_HEARTBEAT_MS = 10 * 1000
const TAB_STALE_MS = 30 * 1000
const TAB_ID = `${Date.now()}-${Math.random().toString(36).slice(2, 10)}`

const readTabs = () => {
  try {
    const parsed = JSON.parse(localStorage.getItem(TABS_KEY) || '{}')
    return parsed && typeof parsed === 'object' ? parsed : {}
  } catch {
    return {}
  }
}

const writeTabs = (tabs) => {
  try {
    localStorage.setItem(TABS_KEY, JSON.stringify(tabs))
  } catch {
    // storage unavailable: fall back to signing out on close
  }
}

const touchThisTab = () => {
  const now = Date.now()
  const tabs = readTabs()
  Object.keys(tabs).forEach((id) => {
    if (now - Number(tabs[id] || 0) > TAB_STALE_MS) delete tabs[id]
  })
  tabs[TAB_ID] = now
  writeTabs(tabs)
}

/** True if another dashboard tab is still open and alive. */
const otherTabsAlive = () => {
  const now = Date.now()
  return Object.entries(readTabs()).some(
    ([id, seen]) => id !== TAB_ID && now - Number(seen || 0) <= TAB_STALE_MS,
  )
}

/** Remove this tab; returns true if another live dashboard tab remains open. */
const leaveAndCheckOthers = () => {
  const now = Date.now()
  const tabs = readTabs()
  delete tabs[TAB_ID]
  writeTabs(tabs)
  return Object.values(tabs).some((seen) => now - Number(seen || 0) <= TAB_STALE_MS)
}

const clearTimer = (timerRef) => {
  if (timerRef.current) {
    window.clearTimeout(timerRef.current)
    timerRef.current = null
  }
}

export default function SessionGuard() {
  const { isAuthenticated, loading, logout } = useAuth()
  const idleTimerRef = useRef(null)
  const hiddenTimerRef = useRef(null)
  const logoutReasonRef = useRef(null)
  const openedTabAtRef = useRef(0)

  const [timeLeft, setTimeLeft] = useState(IDLE_TIMEOUT_MS)
  const [inMeeting, setInMeeting] = useState(isInMeetingThisTab())
  // Live 24-hour clock shown next to the session timer (viewer's local time).
  const [now, setNow] = useState(() => new Date())

  useEffect(() => {
    if (!isAuthenticated) return undefined
    const tick = window.setInterval(() => setNow(new Date()), 1000)
    return () => window.clearInterval(tick)
  }, [isAuthenticated])

  const clearTimers = useCallback(() => {
    if (idleTimerRef.current) clearInterval(idleTimerRef.current)
    clearTimer(hiddenTimerRef)
  }, [])

  const performLogout = useCallback(
    async (reason) => {
      if (logoutReasonRef.current) return

      logoutReasonRef.current = reason
      clearTimers()

      if (reason === 'meeting-idle') {
        toast.error('You left the meeting after 10 minutes of inactivity.')
      } else if (reason === 'idle') {
        toast.error('You were signed out due to inactivity.')
      } else if (reason === 'hidden') {
        toast.error('You were signed out after leaving the tab.')
      }

      await logout()
    },
    [clearTimers, logout],
  )

  const scheduleIdleLogout = useCallback(() => {
    if (idleTimerRef.current) clearInterval(idleTimerRef.current)

    if (
      !isAuthenticated ||
      loading ||
      logoutReasonRef.current ||
      document.visibilityState === 'hidden'
    ) {
      return
    }

    const meetingNow = isInMeetingThisTab()
    const timeoutMs = meetingNow ? MEETING_IDLE_TIMEOUT_MS : IDLE_TIMEOUT_MS
    setTimeLeft(timeoutMs)
    const endTime = Date.now() + timeoutMs

    idleTimerRef.current = window.setInterval(() => {
      const remaining = endTime - Date.now()
      if (remaining <= 0) {
        clearInterval(idleTimerRef.current)
        void performLogout(meetingNow ? 'meeting-idle' : 'idle')
      } else {
        setTimeLeft(Math.max(0, remaining))
      }
    }, 1000)
  }, [isAuthenticated, loading, performLogout])

  useEffect(() => {
    if (!isAuthenticated) {
      clearTimers()
      logoutReasonRef.current = null
    }
  }, [clearTimers, isAuthenticated])

  useEffect(() => {
    const handleMeetingChange = () => {
      setInMeeting(isInMeetingThisTab())
      scheduleIdleLogout()
    }
    window.addEventListener(MEETING_CHANGE_EVENT, handleMeetingChange)
    return () => window.removeEventListener(MEETING_CHANGE_EVENT, handleMeetingChange)
  }, [scheduleIdleLogout])

  useEffect(() => {
    if (!isAuthenticated || loading) {
      if (idleTimerRef.current) clearInterval(idleTimerRef.current)
      return undefined
    }

    const handleActivity = () => {
      scheduleIdleLogout()
    }

    ACTIVITY_EVENTS.forEach((eventName) => {
      window.addEventListener(eventName, handleActivity, { passive: true })
    })

    scheduleIdleLogout()

    return () => {
      ACTIVITY_EVENTS.forEach((eventName) => {
        window.removeEventListener(eventName, handleActivity)
      })
      if (idleTimerRef.current) clearInterval(idleTimerRef.current)
    }
  }, [isAuthenticated, loading, scheduleIdleLogout])

  useEffect(() => {
    if (!isAuthenticated || loading) {
      clearTimer(hiddenTimerRef)
      return undefined
    }

    const handleVisibilityChange = () => {
      if (document.visibilityState === 'hidden') {
        if (idleTimerRef.current) clearInterval(idleTimerRef.current)
        clearTimer(hiddenTimerRef)
        if (isMeetingActiveAnywhere()) return
        const openedDocumentTab =
          Date.now() - openedTabAtRef.current < OPENED_TAB_WINDOW_MS
        hiddenTimerRef.current = window.setTimeout(
          () => {
            if (isMeetingActiveAnywhere()) return
            // The user is working in another dashboard tab, which has its own
            // inactivity sign-out: don't end the shared session from here.
            if (otherTabsAlive()) return
            void performLogout('hidden')
          },
          openedDocumentTab ? DOCUMENT_TAB_TIMEOUT_MS : HIDDEN_TIMEOUT_MS,
        )
        return
      }

      clearTimer(hiddenTimerRef)
      scheduleIdleLogout()
    }

    document.addEventListener('visibilitychange', handleVisibilityChange)
    handleVisibilityChange()

    return () => {
      document.removeEventListener('visibilitychange', handleVisibilityChange)
      clearTimer(hiddenTimerRef)
    }
  }, [isAuthenticated, loading, performLogout, scheduleIdleLogout])

  // Note when the app opens a new tab (window.open or a target="_blank" link), so
  // switching to that tab gets the longer document timeout above.
  useEffect(() => {
    if (!isAuthenticated) return undefined

    const markOpenedTab = () => {
      openedTabAtRef.current = Date.now()
    }
    const originalOpen = window.open
    window.open = function patchedOpen(...args) {
      markOpenedTab()
      return originalOpen.apply(window, args)
    }
    const handleClick = (event) => {
      const link = event.target?.closest?.('a[target="_blank"]')
      if (link) markOpenedTab()
    }
    document.addEventListener('click', handleClick, true)
    document.addEventListener('auxclick', handleClick, true)

    return () => {
      window.open = originalOpen
      document.removeEventListener('click', handleClick, true)
      document.removeEventListener('auxclick', handleClick, true)
    }
  }, [isAuthenticated])

  useEffect(() => {
    if (!isAuthenticated) return undefined

    touchThisTab()
    const heartbeat = window.setInterval(touchThisTab, TAB_HEARTBEAT_MS)

    const handleWindowExit = () => {
      if (logoutReasonRef.current) return
      // Another dashboard tab is still open (e.g. a program page or Chat
      // opened in a new tab): only that tab closes, the session stays.
      if (leaveAndCheckOthers()) return
      // A call is in progress (this tab or another): keep the session.
      if (isMeetingActiveAnywhere()) return

      logoutReasonRef.current = 'window-exit'
      authService.clearStoredAuth()
      void authService.logout({ keepalive: true })
    }

    window.addEventListener('pagehide', handleWindowExit)
    window.addEventListener('beforeunload', handleWindowExit)

    return () => {
      window.clearInterval(heartbeat)
      window.removeEventListener('pagehide', handleWindowExit)
      window.removeEventListener('beforeunload', handleWindowExit)
    }
  }, [isAuthenticated])

  if (!isAuthenticated || loading || logoutReasonRef.current) return null

  const minutes = Math.floor(timeLeft / 60000)
  const seconds = Math.floor((timeLeft % 60000) / 1000)
  const isWarning = timeLeft <= 60000 // Under 1 minute left

  const timePill = (
    // Session pill stays centred; the clock pill hangs off its right edge.
    <div className='fixed top-4 md:top-5 left-1/2 -translate-x-1/2 z-[9999]'>
    <div
      aria-label='Session time left'
      className={`relative flex items-center gap-1.5 px-3 py-1 rounded-full border select-none leading-none ${
        isWarning
          ? 'bg-red-600 text-white border-red-700 animate-pulse shadow-md'
          : 'bg-[#000023] text-white border-[#F6B72D] shadow-md'
      }`}
    >
      <Clock
        className={`w-4 h-4 shrink-0 ${isWarning ? 'text-white' : 'text-[#F6B72D]'}`}
        strokeWidth={2.5}
      />
      <span
        className={`hidden sm:inline text-[10px] font-semibold uppercase tracking-wide ${isWarning ? 'text-white/90' : 'text-[#F6B72D]'}`}
      >
        Session
      </span>
      <span className='font-mono font-bold text-sm md:text-base tracking-wide'>
        {minutes.toString().padStart(2, '0')}:{seconds.toString().padStart(2, '0')}
      </span>
    </div>
    <time
      dateTime={now.toISOString()}
      aria-label='Current time'
      className='absolute left-full top-0 bottom-0 ml-2 hidden sm:flex items-center gap-1.5 px-3 py-1 rounded-full border border-[#F6B72D] bg-[#000023] text-white shadow-md select-none leading-none whitespace-nowrap font-mono font-bold text-sm md:text-base tracking-wide'
    >
      <Clock className='w-4 h-4 shrink-0 text-[#F6B72D]' strokeWidth={2.5} aria-hidden='true' />
      {now.toLocaleTimeString('en-US', {
        hour: '2-digit',
        minute: '2-digit',
        second: '2-digit',
        hour12: true,
      })}
    </time>
    </div>
  )

  // In a video call, warn clearly before the 10-minute inactivity timeout.
  if (inMeeting && isWarning) {
    return (
      <>
        {timePill}
        <div className='fixed inset-0 z-[10000] flex items-center justify-center bg-black/50 p-4'>
          <div className='w-full max-w-md rounded-xl border-2 border-[#F6B72D] bg-white p-6 text-center shadow-2xl font-exo'>
            <Clock className='mx-auto mb-3 h-10 w-10 text-[#F6B72D]' />
            <h2 className='text-xl font-extrabold text-gray-900'>Are you still there?</h2>
            <p className='mt-2 text-sm text-gray-600'>
              You will leave the meeting in{' '}
              <span className='font-bold text-red-600'>{seconds}s</span> because there has been
              no activity for almost 10 minutes.
            </p>
            <button
              type='button'
              onClick={() => scheduleIdleLogout()}
              className='mt-5 inline-flex items-center justify-center rounded-lg bg-[#F6B72D] px-6 py-2.5 text-sm font-bold text-black hover:bg-[#e6b82a]'
            >
              Stay in meeting
            </button>
          </div>
        </div>
      </>
    )
  }

  return timePill
}
