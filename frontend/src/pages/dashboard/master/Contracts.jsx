import { useEffect, useState } from 'react'
import ProgramContractsPanel from '@/components/ProgramContractsPanel'
import authService from '@/services/authService'

/** Admin: upload, edit, delete and send the sales contract for every program. */
export default function Contracts() {
  const [programs, setPrograms] = useState([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let cancelled = false
    authService
      .getAllPrograms()
      .then((data) => !cancelled && setPrograms(data?.programs || data || []))
      .catch((err) => console.error('Failed to load programs:', err))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [])

  return (
    <div>
      <h2 className='mb-2 text-xl font-semibold uppercase tracking-wide text-gray-900'>Sales Contracts</h2>
      <p className='mb-6 max-w-3xl text-sm text-gray-600 font-exo'>
        Upload the individual sales contract for each program. You can rename or replace a contract with
        <strong> Edit</strong>, remove it with <strong>Delete</strong>, and email it to a specific client with
        <strong> Send</strong>. Coaches and sales see the same contracts on their dashboards.
      </p>
      {loading ? (
        <div className='flex justify-center py-16'>
          <div className='h-10 w-10 animate-spin rounded-full border-b-2 border-[#F6B72D]' />
        </div>
      ) : (
        <ProgramContractsPanel programs={programs} />
      )}
    </div>
  )
}
