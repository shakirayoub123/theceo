import { useEffect, useMemo, useState } from 'react'
import { Search, Send, X } from 'lucide-react'
import { toast } from 'react-hot-toast'
import authService from '@/services/authService'

const normalize = (value) => String(value || '').toLowerCase().replace(/[^a-z0-9]+/g, ' ').trim()

const findInterestMatch = (contracts, interest) => {
  const wanted = normalize(interest)
  if (!wanted) return null
  return contracts.find((c) => {
    const title = normalize(c.programTitle)
    return title && (title.includes(wanted) || wanted.includes(title))
  })
}

/**
 * Email a program's contract to a client (before final payment).
 *
 * Two ways to open it:
 * - with `lead` (Potential Leads): the client is fixed, choose program + contract;
 * - with `initialContract` (Program Contracts box): the contract is pre-selected,
 *   choose the client from the people you're allowed to send to.
 */
export default function SendContractModal({ isOpen, lead = null, initialContract = null, onClose, onSent }) {
  const [contracts, setContracts] = useState([])
  const [recipients, setRecipients] = useState([])
  const [loading, setLoading] = useState(false)
  const [programId, setProgramId] = useState('')
  const [contractId, setContractId] = useState('')
  const [recipientId, setRecipientId] = useState('')
  const [search, setSearch] = useState('')
  const [sending, setSending] = useState(false)

  const pickRecipient = !lead

  useEffect(() => {
    if (!isOpen) return undefined
    let cancelled = false
    setLoading(true)
    setSearch('')
    setRecipientId('')
    Promise.all([
      authService.getProgramContracts(),
      pickRecipient ? authService.getContractRecipients() : Promise.resolve(null),
    ])
      .then(([contractData, recipientData]) => {
        if (cancelled) return
        const list = contractData?.contracts || []
        setContracts(list)
        setRecipients(recipientData?.recipients || [])
        const preset =
          (initialContract && list.find((c) => String(c.id) === String(initialContract.id))) ||
          findInterestMatch(list, lead?.programOfInterest) ||
          list[0]
        setProgramId(preset ? String(preset.programId) : '')
        setContractId(preset ? String(preset.id) : '')
      })
      .catch((err) => !cancelled && toast.error(err?.error || err?.message || 'Could not load contracts.'))
      .finally(() => !cancelled && setLoading(false))
    return () => {
      cancelled = true
    }
  }, [isOpen, pickRecipient, initialContract, lead?.programOfInterest])

  const programs = useMemo(() => {
    const map = new Map()
    contracts.forEach((c) => map.set(String(c.programId), c.programTitle))
    return [...map.entries()].map(([id, title]) => ({ id, title }))
  }, [contracts])

  const programContracts = contracts.filter((c) => String(c.programId) === String(programId))

  const changeProgram = (value) => {
    setProgramId(value)
    const first = contracts.find((c) => String(c.programId) === String(value))
    setContractId(first ? String(first.id) : '')
  }

  const filteredRecipients = useMemo(() => {
    const term = search.trim().toLowerCase()
    if (!term) return recipients
    return recipients.filter((r) => `${r.name} ${r.email}`.toLowerCase().includes(term))
  }, [recipients, search])

  if (!isOpen) return null

  const selectedRecipient = pickRecipient
    ? recipients.find((r) => String(r.userId) === String(recipientId)) || null
    : null
  const clientUserId = pickRecipient ? selectedRecipient?.userId : lead?.uuid || lead?.id
  const clientName = pickRecipient ? selectedRecipient?.name : lead?.clientName || lead?.name || 'Client'
  const clientEmail = pickRecipient ? selectedRecipient?.email : lead?.clientEmail || lead?.email || ''

  const send = async () => {
    const contract = contracts.find((c) => String(c.id) === String(contractId))
    if (!contract || !clientUserId) return
    if (!window.confirm(`Email "${contract.title}" (${contract.programTitle}) to ${clientName} <${clientEmail}>?`)) return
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
          {loading ? (
            <div className='flex justify-center py-6'>
              <div className='h-8 w-8 animate-spin rounded-full border-b-2 border-[#F6B72D]' />
            </div>
          ) : programs.length === 0 ? (
            <p className='rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900'>
              No contracts have been uploaded yet. Add them in Program Contracts first.
            </p>
          ) : (
            <>
              {pickRecipient ? (
                <div>
                  <p className='text-xs font-semibold text-gray-600'>Send to</p>
                  <div className='relative mt-1'>
                    <Search className='absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-gray-400' />
                    <input
                      type='text'
                      value={search}
                      onChange={(e) => setSearch(e.target.value)}
                      placeholder='Search by name or email'
                      className='w-full rounded-lg border-2 border-gray-200 py-2 pl-9 pr-3 text-sm focus:border-[#F6B72D] focus:outline-none'
                    />
                  </div>
                  <ul className='mt-2 max-h-48 divide-y divide-gray-100 overflow-y-auto rounded-lg border border-gray-200'>
                    {filteredRecipients.length === 0 ? (
                      <li className='px-3 py-3 text-sm text-gray-500'>No matching clients.</li>
                    ) : (
                      filteredRecipients.map((r) => (
                        <li key={r.userId}>
                          <button
                            type='button'
                            onClick={() => setRecipientId(r.userId)}
                            className={`w-full px-3 py-2 text-left hover:bg-[#F6B72D]/10 ${
                              String(recipientId) === String(r.userId) ? 'bg-[#F6B72D]/20' : ''
                            }`}
                          >
                            <p className='text-sm font-semibold text-gray-900'>{r.name}</p>
                            <p className='break-all text-xs text-gray-500'>{r.email}</p>
                          </button>
                        </li>
                      ))
                    )}
                  </ul>
                </div>
              ) : (
                <div className='text-sm text-gray-700'>
                  <p>
                    Client: <span className='font-semibold'>{clientName}</span>
                  </p>
                  <p className='break-all text-xs text-gray-500'>Will be emailed to: {clientEmail || 'No email on file'}</p>
                </div>
              )}

              <label className='block text-xs font-semibold text-gray-600'>
                Program
                <select value={programId} onChange={(e) => changeProgram(e.target.value)} className={selectClass}>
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
              {pickRecipient && selectedRecipient && (
                <p className='break-all text-xs text-gray-600'>
                  Will be emailed to: <span className='font-semibold'>{selectedRecipient.email}</span>
                </p>
              )}
              <p className='text-xs text-gray-500'>
                The contract is attached to the email, with you in CC. Contract Status changes to &quot;Sent -
                Unsigned&quot;.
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
              disabled={sending || !contractId || !clientUserId || !clientEmail}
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
