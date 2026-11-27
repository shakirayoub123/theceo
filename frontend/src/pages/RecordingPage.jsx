import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { Download, Film, Lock } from 'lucide-react'
import authService from '@/services/authService'
import { formatDuration, formatWhen } from '@/lib/recordingFormat'

/** Meeting recording page (linked from the "recording is ready" email). */
export default function RecordingPage() {
  const { recordingId } = useParams()
  const [state, setState] = useState({ loading: true, data: null, error: '', forbidden: false })

  useEffect(() => {
    let cancelled = false
    authService
      .getRecording(recordingId)
      .then((data) => !cancelled && setState({ loading: false, data, error: '', forbidden: false }))
      .catch((err) => {
        if (cancelled) return
        setState({
          loading: false,
          data: err?.meetingTitle ? err : null,
          forbidden: err?.httpStatus === 403,
          error: err?.error || err?.message || 'Could not load this recording.',
        })
      })
    return () => {
      cancelled = true
    }
  }, [recordingId])

  const { loading, data, error, forbidden } = state

  return (
    <div className='mx-auto max-w-5xl p-4 md:p-6 font-exo'>
      <h1 className='mb-1 flex items-center gap-2 text-xl font-semibold uppercase tracking-wide text-gray-900'>
        <Film className='h-5 w-5 text-[#F6B72D]' /> Meeting Recording
      </h1>
      {data && (
        <p className='mb-5 text-sm text-gray-600'>
          <span className='font-semibold text-gray-900'>{data.meetingTitle}</span>
          {data.scheduledAt ? ` · ${formatWhen(data.scheduledAt)}` : ''}
          {data.durationSeconds ? ` · ${formatDuration(data.durationSeconds)}` : ''}
        </p>
      )}

      {loading ? (
        <div className='flex justify-center py-16'>
          <div className='h-10 w-10 animate-spin rounded-full border-b-2 border-[#F6B72D]' />
        </div>
      ) : forbidden ? (
        <div className='rounded-xl border-2 border-[#F6B72D] bg-white p-8 text-center'>
          <Lock className='mx-auto mb-3 h-8 w-8 text-[#F6B72D]' />
          <p className='font-semibold text-gray-900'>This recording is private</p>
          <p className='mt-1 text-sm text-gray-600'>It is only available to the people who took part in the meeting.</p>
        </div>
      ) : error || !data?.videoUrl ? (
        <div className='rounded-xl border-2 border-red-200 bg-red-50 p-6 text-sm text-red-700'>
          {error || 'The recording is not available right now.'}{' '}
          <button type='button' onClick={() => window.location.reload()} className='underline'>
            Try again
          </button>
        </div>
      ) : (
        <div className='overflow-hidden rounded-xl border-2 border-[#F6B72D] bg-black'>
          <video src={data.videoUrl} controls className='aspect-video w-full' preload='metadata'>
            Your browser cannot play this video.
          </video>
        </div>
      )}

      {data?.videoUrl && (
        <div className='mt-4 flex flex-wrap items-center gap-3'>
          <a
            href={data.videoUrl}
            target='_blank'
            rel='noopener noreferrer'
            className='inline-flex items-center gap-2 rounded-lg bg-[#F6B72D] px-4 py-2 text-sm font-semibold text-black hover:bg-[#e6a02a]'
          >
            <Download className='h-4 w-4' /> Download
          </a>
          <p className='text-xs text-gray-500'>
            For privacy, this video link works for a few hours. Open this page again any time for a fresh link.
          </p>
        </div>
      )}

      <p className='mt-6 text-sm'>
        <Link to='/' className='text-[#b8860b] hover:underline'>
          ← Back to the website
        </Link>
      </p>
    </div>
  )
}
