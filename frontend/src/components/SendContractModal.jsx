import { useEffect, useMemo, useState } from 'react'
import { Send, X } from 'lucide-react'
import { toast } from 'react-hot-toast'
import authService from '@/services/authService'

const normalize = (value) => String(value || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()

/**
 * Sales: email a program's contract to a client (before final payment).
 * `lead`: { uuid|id, clientName, clientEmail, programOfInterest }
 */
export default function SendContractModal({ isOpen, lead, onClose, onSent }) {
  const [contracts, setContracts] = useState([])
  const [loading, setLoading] = useState(false)
  const [programId, setProgramId] = useState('')
  const [contractId, setContractId] = useState('')
  const [sending, setSending] = useState(false)

  useEffect(() => {
    if (!isOpen) return undefined
    let cancelled = false
    setLoading(true)
    setContractId('')
    authService
      .getProgramContracts()
      .then((data) => {
        if (cancelled) return
        const list = data?.contracts || []
        setContracts(list)
        // Pre-select the program the client is interested in, when it matches.
        const interest = normalize(lead?.programOfInterest)
        const match =
          interest &&
          list.find((c) => {
            const title = normalize(c.programTitle)
            return title && (title.includes(interest) || interest.includes(title))
          })
        setProgramId(match ? String(match.programId) : list[0] ? String(list[0].programId) : '')
      })
      .catch(() => !cancelled && toast.error('Could not load contracts.'))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [isOpen, lead?.programOfInterest])

  const programs = useMemo(() => {
    const map = new Map()
    contracts.forEach((c) => map.set(String(c.programId), c.programTitle))
    return [...map.entries()].map(([id, title]) => ({ id, title }))
  }, [contracts])

  const programContracts = contracts.filter((c) => String(c.programId) === String(programId))

  useEffect(() => {
    setContractId(programContracts[0] ? String(programContracts[0].id) : '')
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [programId, contracts])

  if (!isOpen || !lead) return null

  const clientUserId = lead.uuid || lead.id
  const clientName = lead.clientName || lead.name || 'Client'
  const clientEmail = lead.clientEmail || lead.email || ''

  const send = async () => {
    const contract = contracts.find((c) => String(c.id) === String(contractId))
    if (!contract) return
    if (!window.confirm(`Email "${contract.title}" (${contract.programTitle}) to ${clientEmail || clientName}?`)) return
    setSending(true)
    try {
      const result = await authService.sendProgramContract(contract.id, clientUserId)
      toast.success(result?.message || 'Contract sent.')
      onSent?.(result)
      onClose()
    } catch (err) {
      toast.error(err?.error || err?.message || 'Could not send the contract.')
    } finally {
      setSending(false)
    }
  }

  const selectClass =
    'mt-1 w-full rounded-lg border-2 border-gray-200 bg-white px-3 py-2 text-sm font-exo focus:border-[#F6B72D] focus:outline-none'

  return (
    <div
      className='fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4'
      onClick={(event) => {
        if (event.target === event.currentTarget && !sending) onClose()
      }}
    >
      <div className='w-full max-w-lg overflow-hidden rounded-xl border-2 border-[#F6B72D] bg-white shadow-2xl'>
        <div className='flex items-center justify-between bg-[#F6B72D] px-5 py-3'>
          <h2 className='text-sm font-extrabold uppercase tracking-wide text-black'>Send Contract</h2>
          <button type='button' onClick={onClose} disabled={sending} aria-label='Close' className='rounded-full p-1 hover:bg-black/10'>
            <X className='h-4 w-4' />
          </button>
        </div>
        <div className='space-y-4 p-5 font-exo'>
          <div className='text-sm text-gray-700'>
            <p>
              Client: <span className='font-semibold'>{clientName}</span>
            </p>
            <p className='break-all text-xs text-gray-500'>Will be emailed to: {clientEmail || 'No email on file'}</p>
          </div>
          {loading ? (
            <div className='flex justify-center py-6'>
              <div className='h-8 w-8 animate-spin rounded-full border-b-2 border-[#F6B72D]' />
            </div>
          ) : programs.length === 0 ? (
            <p className='rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900'>
              No contracts have been uploaded yet. Claire or James can add them from the Coaching dashboard
              (Program Contracts).
            </p>
          ) : (
            <>
              <label className='block text-xs font-semibold text-gray-600'>
                Program
                <select value={programId} onChange={(e) => setProgramId(e.target.value)} className={selectClass}>
                  {programs.map((program) => (
                    <option key={program.id} value={program.id}>
                      {program.title}
                    </option>
                  ))}
                </select>
              </label>
              <label className='block text-xs font-semibold text-gray-600'>
                Contract
                <select value={contractId} onChange={(e) => setContractId(e.target.value)} className={selectClass}>
                  {programContracts.map((contract) => (
                    <option key={contract.id} value={contract.id}>
                      {contract.title} ({(contract.fileExtension || '').toUpperCase()})
                    </option>
                  ))}
                </select>
              </label>
              <p className='text-xs text-gray-500'>
                The contract is attached to the email, with you in CC. Contract Status changes to
                &quot;Sent but Unsigned&quot;.
              </p>
            </>
          )}
          <div className='flex justify-end gap-2 border-t border-gray-100 pt-4'>
            <button
              type='button'
              onClick={onClose}
              disabled={sending}
              className='rounded-lg border border-gray-300 px-4 py-2 text-sm font-semibold text-gray-700 hover:bg-gray-50 disabled:opacity-50'
            >
              Cancel
            </button>
            <button
              type='button'
              onClick={send}
              disabled={sending || !contractId || !clientEmail}
              className='inline-flex items-center gap-1.5 rounded-lg bg-[#F6B72D] px-4 py-2 text-sm font-semibold text-black hover:bg-[#e6a02a] disabled:opacity-50'
            >
              <Send className='h-4 w-4' />
              {sending ? 'Sending…' : 'Send Contract'}
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}
