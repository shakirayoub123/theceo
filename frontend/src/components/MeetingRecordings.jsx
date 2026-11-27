import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { Film, PlayCircle } from 'lucide-react'
import authService from '@/services/authService'
import { formatDuration, formatWhen } from '@/lib/recordingFormat'

/**
 * Recordings the logged-in user can watch (meetings they took part in).
 * Pass `meetingId` to show only that meeting's recordings.
 * Renders nothing when there are none, so it never clutters a page.
 */
export default function MeetingRecordings({ meetingId, limit = 5, className = '' }) {
  const [recordings, setRecordings] = useState([])

  useEffect(() => {
    let cancelled = false
    authService
      .getRecordings(meetingId)
      .then((data) => !cancelled && setRecordings(data?.recordings || []))
      .catch(() => !cancelled && setRecordings([]))
    return () => {
      cancelled = true
    }
  }, [meetingId])

  if (!recordings.length) return null
  const shown = recordings.slice(0, limit)

  return (
    <div className={`overflow-hidden rounded-xl border-2 border-[#F6B72D] bg-white ${className}`}>
      <div className='flex items-center justify-between bg-[#F6B72D] px-4 py-3'>
        <span className='flex items-center gap-2 text-sm font-extrabold uppercase tracking-wide text-black'>
          <Film className='h-4 w-4' /> {meetingId ? 'Meeting Recordings' : 'My Recordings'}
        </span>
        <span className='rounded-full bg-black/10 px-2 py-1 text-[10px] text-black'>{recordings.length}</span>
      </div>
      <ul className='divide-y divide-gray-100'>
        {shown.map((recording) => (
          <li key={recording.id}>
            <Link
              to={`/recordings/${recording.id}`}
              className='flex items-center gap-3 px-4 py-3 hover:bg-[#F6B72D]/10'
            >
              <PlayCircle className='h-5 w-5 shrink-0 text-[#b8860b]' />
              <div className='min-w-0'>
                <p className='truncate text-sm font-semibold text-gray-900'>{recording.meetingTitle}</p>
                <p className='text-xs text-gray-500'>
                  {formatWhen(recording.recordedAt || recording.scheduledAt)}
                  {recording.durationSeconds ? ` · ${formatDuration(recording.durationSeconds)}` : ''}
                </p>
              </div>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  )
}
