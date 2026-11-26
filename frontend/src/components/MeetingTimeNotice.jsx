import { useEffect, useState } from 'react'
import { AlertTriangle, CalendarClock } from 'lucide-react'

const EARLY_MINUTES = 15

const formatWhen = (date) =>
  date.toLocaleString(undefined, {
    weekday: 'short',
    day: 'numeric',
    month: 'short',
    hour: '2-digit',
    minute: '2-digit',
  })

/**
 * Shows when this meeting is scheduled and who is invited, and warns when the
 * meeting is not happening now - so the coach and client don't end up waiting
 * in two different meetings.
 */
export default function MeetingTimeNotice({ meetingDetails }) {
  const [now, setNow] = useState(() => Date.now())

  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 30 * 1000)
    return () => clearInterval(timer)
  }, [])

  const start = meetingDetails?.scheduledStartTime
    ? new Date(meetingDetails.scheduledStartTime)
    : null
  if (!start || Number.isNaN(start.getTime())) return null

  const parsedEnd = meetingDetails?.scheduledEndTime
    ? new Date(meetingDetails.scheduledEndTime)
    : null
  const end =
    parsedEnd && !Number.isNaN(parsedEnd.getTime())
      ? parsedEnd
      : new Date(start.getTime() + 60 * 60 * 1000)

  const minutesToStart = Math.round((start.getTime() - now) / 60000)
  const isEarly = minutesToStart > EARLY_MINUTES
  const isOver = now > end.getTime()

  const names = (meetingDetails?.participants || [])
    .map((participant) => participant?.name)
    .filter(Boolean)

  let warning = null
  if (isEarly) {
    const hours = Math.floor(minutesToStart / 60)
    const minutes = minutesToStart % 60
    const inText =
      hours >= 24
        ? `${Math.round(hours / 24)} day(s)`
        : hours
          ? `${hours}h ${minutes}m`
          : `${minutes} minutes`
    warning = `This meeting starts in ${inText}. Other participants usually join at the scheduled time - if you expected to meet someone now, go back to your calendar and check you opened the right meeting.`
  } else if (isOver) {
    warning =
      'The scheduled time for this meeting has passed. If you are waiting for someone, check your calendar for a newer meeting.'
  }

  return (
    <div
      className={`mb-4 rounded-xl border-2 px-4 py-3 text-sm font-exo ${
        warning
          ? 'border-amber-300 bg-amber-50 text-amber-900'
          : 'border-[#F6B72D] bg-white text-gray-800'
      }`}
    >
      <p className='flex flex-wrap items-center gap-2 font-semibold'>
        {warning ? (
          <AlertTriangle className='h-4 w-4 shrink-0' aria-hidden='true' />
        ) : (
          <CalendarClock className='h-4 w-4 shrink-0 text-[#b8860b]' aria-hidden='true' />
        )}
        Scheduled: {formatWhen(start)}
        {names.length > 0 && (
          <span className='font-normal text-gray-600'>· With {names.join(', ')}</span>
        )}
      </p>
      {warning && <p className='mt-1'>{warning}</p>}
    </div>
  )
}
