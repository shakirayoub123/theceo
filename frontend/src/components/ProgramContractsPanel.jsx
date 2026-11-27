import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Download, FileText, Pencil, Send, Trash2, Upload, X } from 'lucide-react'
import { toast } from 'react-hot-toast'
import authService from '@/services/authService'
import SendContractModal from './SendContractModal'

const isRealId = (id) => id !== null && id !== undefined && /^\d+$/.test(String(id))

const formatSize = (bytes) => {
  const n = Number(bytes || 0)
  if (n >= 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(1)} MB`
  if (n >= 1024) return `${Math.round(n / 1024)} KB`
  return n ? `${n} B` : ''
}

/**
 * Sales contracts per program.
 * - Admins and coaches (Claire & James): upload, edit (rename / replace file), delete.
 * - Sales, coaches and admins: download and send a contract to a specific client.
 * Permissions are enforced by the server.
 *
 * `programs`: [{ id, title | name }]
 */
export default function ProgramContractsPanel({ programs = [], className = '' }) {
  const [contracts, setContracts] = useState([])
  const [canManage, setCanManage] = useState(false)
  const [canSend, setCanSend] = useState(false)
  const [sendContract, setSendContract] = useState(null)
  const [editing, setEditing] = useState(null) // { contract, title, file }
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const fileInputRef = useRef(null)
  const uploadProgramRef = useRef(null)

  const load = useCallback(async () => {
    try {
      const data = await authService.getProgramContracts()
      setContracts(data?.contracts || [])
      setCanManage(Boolean(data?.canManage))
      setCanSend(Boolean(data?.canSend))
    } catch (err) {
      console.error('Failed to load program contracts:', err)
      toast.error('Could not load program contracts.')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    load()
  }, [load])

  const programList = useMemo(() => {
    const seen = new Set()
    return programs
      .filter((program) => isRealId(program?.id))
      .filter((program) => {
        const key = String(program.id)
        if (seen.has(key)) return false
        seen.add(key)
        return true
      })
      .map((program) => ({ id: String(program.id), title: program.title || program.name || 'Program' }))
  }, [programs])

  const byProgram = useMemo(() => {
    const map = new Map()
    contracts.forEach((contract) => {
      const key = String(contract.programId)
      if (!map.has(key)) map.set(key, [])
      map.get(key).push(contract)
    })
    return map
  }, [contracts])

  const pickFile = (programId) => {
    uploadProgramRef.current = programId
    if (fileInputRef.current) {
      fileInputRef.current.value = ''
      fileInputRef.current.click()
    }
  }

  const onFilePicked = async (event) => {
    const file = event.target.files?.[0]
    const programId = uploadProgramRef.current
    if (!file || !programId) return
    setBusy(true)
    try {
      await authService.uploadProgramContract(programId, file)
      toast.success(`"${file.name}" added.`)
      await load()
    } catch (err) {
      toast.error(err?.error || err?.message || 'Upload failed.')
    } finally {
      setBusy(false)
    }
  }

  const remove = async (contract) => {
    if (!window.confirm(`Delete contract "${contract.title}"? This cannot be undone.`)) return
    setBusy(true)
    try {
      await authService.deleteProgramContract(contract.id)
      toast.success('Contract deleted.')
      await load()
    } catch (err) {
      toast.error(err?.error || err?.message || 'Delete failed.')
    } finally {
      setBusy(false)
    }
  }

  const saveEdit = async (event) => {
    event.preventDefault()
    const { contract, title, file } = editing
    const newTitle = title.trim()
    if (!newTitle) {
      toast.error('Enter a title.')
      return
    }
    const changes = {}
    if (newTitle !== contract.title) changes.title = newTitle
    if (file) changes.file = file
    if (!Object.keys(changes).length) {
      setEditing(null)
      return
    }
    setBusy(true)
    try {
      await authService.updateProgramContract(contract.id, changes)
      toast.success('Contract updated.')
      setEditing(null)
      await load()
    } catch (err) {
      toast.error(err?.error || err?.message || 'Update failed.')
    } finally {
      setBusy(false)
    }
  }

  const download = async (contract) => {
    try {
      await authService.downloadProgramContract(contract.id, contract.fileName)
    } catch (err) {
      toast.error(err?.error || err?.message || 'Download failed.')
    }
  }

  return (
    <div className={`overflow-hidden rounded-xl border-2 border-[#F6B72D] bg-white shadow-sm ${className}`}>
      <div className='flex items-center justify-between gap-2 border-b border-black/10 bg-[#F6B72D] px-4 py-3'>
        <span className='text-sm font-extrabold uppercase tracking-wide text-black'>Program Contracts</span>
        <span className='rounded-full bg-black/10 px-2 py-1 text-[10px] text-black'>{contracts.length}</span>
      </div>
      <p className='border-b border-gray-100 px-4 py-2 text-xs text-gray-500 font-exo'>
        {canManage
          ? 'Upload, edit or delete the sales contract for each program (PDF or Word). Use Send to email a contract to a specific client before final payment.'
          : 'Contracts for each program. Use Send to email one to a specific client before final payment.'}
      </p>

      {loading ? (
        <div className='flex justify-center py-8'>
          <div className='h-8 w-8 animate-spin rounded-full border-b-2 border-[#F6B72D]' />
        </div>
      ) : programList.length === 0 ? (
        <p className='px-4 py-6 text-sm text-gray-500'>No programs available yet.</p>
      ) : (
        <div className='max-h-[520px] divide-y divide-gray-100 overflow-y-auto'>
          {programList.map((program, idx) => {
            const list = byProgram.get(program.id) || []
            return (
              <div key={program.id} className='px-4 py-3'>
                <div className='flex items-start justify-between gap-2'>
                  <div className='min-w-0'>
                    <p className='text-xs font-semibold uppercase tracking-wide text-gray-500'>Program {idx + 1}</p>
                    <p className='text-sm font-semibold text-gray-900'>{program.title}</p>
                  </div>
                  {canManage && (
                    <button
                      type='button'
                      disabled={busy}
                      onClick={() => pickFile(program.id)}
                      className='inline-flex shrink-0 items-center gap-1 rounded-md bg-black px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-black/80 disabled:opacity-50'
                    >
                      <Upload className='h-3.5 w-3.5' /> Add
                    </button>
                  )}
                </div>
                {list.length === 0 ? (
                  <p className='mt-1 text-xs text-gray-400'>No contract uploaded yet.</p>
                ) : (
                  <ul className='mt-2 space-y-1.5'>
                    {list.map((contract) => (
                      <li key={contract.id} className='flex flex-wrap items-center gap-2'>
                        <FileText className='h-4 w-4 shrink-0 text-[#b8860b]' />
                        <span className='min-w-0 flex-1 truncate text-xs text-gray-800' title={contract.fileName}>
                          {contract.title}
                          <span className='text-gray-400'>
                            {' '}
                            ({(contract.fileExtension || '').toUpperCase()}
                            {contract.fileSize ? `, ${formatSize(contract.fileSize)}` : ''})
                          </span>
                        </span>
                        <button
                          type='button'
                          onClick={() => download(contract)}
                          className='inline-flex shrink-0 items-center gap-1 rounded-md border border-gray-300 px-2 py-1 text-[11px] font-semibold text-gray-700 hover:bg-gray-50'
                        >
                          <Download className='h-3.5 w-3.5' /> Download
                        </button>
                        {canSend && (
                          <button
                            type='button'
                            onClick={() => setSendContract(contract)}
                            className='inline-flex shrink-0 items-center gap-1 rounded-md bg-[#F6B72D] px-2 py-1 text-[11px] font-semibold text-black hover:bg-[#e6a02a]'
                          >
                            <Send className='h-3.5 w-3.5' /> Send
                          </button>
                        )}
                        {canManage && (
                          <button
                            type='button'
                            disabled={busy}
                            onClick={() => setEditing({ contract, title: contract.title, file: null })}
                            className='inline-flex shrink-0 items-center gap-1 rounded-md border border-gray-300 px-2 py-1 text-[11px] font-semibold text-gray-700 hover:bg-gray-50 disabled:opacity-40'
                          >
                            <Pencil className='h-3.5 w-3.5' /> Edit
                          </button>
                        )}
                        {canManage && (
                          <button
                            type='button'
                            disabled={busy}
                            onClick={() => remove(contract)}
                            className='inline-flex shrink-0 items-center gap-1 rounded-md border border-red-200 bg-white px-2 py-1 text-[11px] font-semibold text-red-600 hover:bg-red-50 disabled:opacity-40'
                          >
                            <Trash2 className='h-3.5 w-3.5' /> Delete
                          </button>
                        )}
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            )
          })}
        </div>
      )}
      <SendContractModal
        isOpen={Boolean(sendContract)}
        initialContract={sendContract}
        onClose={() => setSendContract(null)}
      />

      {editing && (
        <div
          className='fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4'
          onClick={(event) => {
            if (event.target === event.currentTarget && !busy) setEditing(null)
          }}
        >
          <form
            onSubmit={saveEdit}
            className='w-full max-w-md overflow-hidden rounded-xl border-2 border-[#F6B72D] bg-white shadow-2xl'
          >
            <div className='flex items-center justify-between bg-[#F6B72D] px-5 py-3'>
              <h2 className='text-sm font-extrabold uppercase tracking-wide text-black'>Edit Contract</h2>
              <button type='button' onClick={() => setEditing(null)} disabled={busy} aria-label='Close' className='rounded-full p-1 hover:bg-black/10'>
                <X className='h-4 w-4' />
              </button>
            </div>
            <div className='space-y-4 p-5 font-exo'>
              <p className='text-xs text-gray-500'>{editing.contract.programTitle}</p>
              <label className='block text-xs font-semibold text-gray-600'>
                Title
                <input
                  type='text'
                  value={editing.title}
                  maxLength={255}
                  onChange={(e) => setEditing({ ...editing, title: e.target.value })}
                  className='mt-1 w-full rounded-lg border-2 border-gray-200 px-3 py-2 text-sm focus:border-[#F6B72D] focus:outline-none'
                />
              </label>
              <label className='block text-xs font-semibold text-gray-600'>
                Replace file (optional)
                <input
                  type='file'
                  accept='.pdf,.doc,.docx'
                  onChange={(e) => setEditing({ ...editing, file: e.target.files?.[0] || null })}
                  className='mt-1 block w-full text-xs'
                />
                <span className='mt-1 block font-normal text-gray-400'>
                  Current file: {editing.contract.fileName}
                </span>
              </label>
              <div className='flex justify-end gap-2 border-t border-gray-100 pt-4'>
                <button
                  type='button'
                  onClick={() => setEditing(null)}
                  disabled={busy}
                  className='rounded-lg border border-gray-300 px-4 py-2 text-sm font-semibold text-gray-700 hover:bg-gray-50 disabled:opacity-50'
                >
                  Cancel
                </button>
                <button
                  type='submit'
                  disabled={busy}
                  className='rounded-lg bg-[#F6B72D] px-4 py-2 text-sm font-semibold text-black hover:bg-[#e6a02a] disabled:opacity-50'
                >
                  {busy ? 'Saving…' : 'Save changes'}
                </button>
              </div>
            </div>
          </form>
        </div>
      )}

      {canManage && (
        <input
          ref={fileInputRef}
          type='file'
          accept='.pdf,.doc,.docx'
          className='hidden'
          onChange={onFilePicked}
        />
      )}
    </div>
  )
}
