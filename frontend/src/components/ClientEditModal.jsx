import { useEffect, useState } from 'react'
import { KeyRound, X } from 'lucide-react'
import { toast } from 'react-hot-toast'
import authService from '@/services/authService'

const FIELDS = [
  { key: 'firstName', label: 'First name *', maxLength: 100 },
  { key: 'lastName', label: 'Last name *', maxLength: 100 },
  { key: 'email', label: 'Email *', type: 'email', maxLength: 254, full: true },
  { key: 'phone', label: 'Phone', maxLength: 20 },
  { key: 'jobTitle', label: 'Job title', maxLength: 255 },
  { key: 'position', label: 'Position', maxLength: 255 },
  { key: 'industry', label: 'Industry', maxLength: 255 },
  { key: 'address', label: 'Address', maxLength: 255, full: true },
  { key: 'programOfInterest', label: 'Program of interest', maxLength: 255, full: true },
]

const inputClass =
  'mt-1 w-full rounded-lg border-2 border-gray-200 px-3 py-2 text-sm font-exo focus:border-[#F6B72D] focus:outline-none'

/**
 * Admin / assigned-salesperson dialog to correct a client's contact details.
 * Payment, program and contract status are intentionally not editable here.
 */
export default function ClientEditModal({ isOpen, userId, onClose, onSaved }) {
  const [form, setForm] = useState(null)
  const [original, setOriginal] = useState(null)
  const [loadError, setLoadError] = useState('')
  const [fieldErrors, setFieldErrors] = useState({})
  const [saving, setSaving] = useState(false)
  const [resending, setResending] = useState(false)

  useEffect(() => {
    if (!isOpen || !userId) return undefined
    let cancelled = false
    setForm(null)
    setLoadError('')
    setFieldErrors({})
    authService
      .getClientEditDetails(userId)
      .then((data) => {
        if (cancelled) return
        setForm(data)
        setOriginal(data)
      })
      .catch((err) => {
        if (!cancelled) setLoadError(err?.error || err?.message || 'Could not load client details.')
      })
    return () => {
      cancelled = true
    }
  }, [isOpen, userId])

  useEffect(() => {
    if (!isOpen) return undefined
    const onKey = (event) => {
      if (event.key === 'Escape' && !saving && !resending) onClose()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [isOpen, onClose, saving, resending])

  if (!isOpen) return null

  const busy = saving || resending
  const emailChanged =
    form && original && form.email.trim().toLowerCase() !== (original.email || '').toLowerCase()

  const handleSave = async (event) => {
    event.preventDefault()
    if (emailChanged) {
      const ok = window.confirm(
        `Change this client's email from\n${original.email}\nto\n${form.email.trim()}?\n\n` +
          'They will log in with the new email from now on. Their assessments and history stay with their account.',
      )
      if (!ok) return
    }
    // Send only the fields that changed.
    const payload = {}
    FIELDS.forEach(({ key }) => {
      if ((form[key] || '').trim() !== (original[key] || '').trim()) payload[key] = form[key]
    })
    if (!Object.keys(payload).length) {
      toast('No changes to save.')
      return
    }
    setSaving(true)
    setFieldErrors({})
    try {
      const updated = await authService.updateClientDetails(userId, payload)
      setForm(updated)
      setOriginal(updated)
      toast.success(
        updated.emailChanged
          ? 'Client updated. Use "Resend login details" so they receive a login at the new email.'
          : 'Client details updated.',
      )
      onSaved?.(updated)
      if (!updated.emailChanged) onClose()
    } catch (err) {
      if (err?.errors && typeof err.errors === 'object') setFieldErrors(err.errors)
      toast.error(err?.error || (err?.errors ? 'Please correct the highlighted fields.' : err?.message) || 'Could not save.')
    } finally {
      setSaving(false)
    }
  }

  const handleResend = async () => {
    const ok = window.confirm(
      `Send new login details to ${original.email}?\n\n` +
        'A new temporary password will be created and emailed to the client. Their old password will stop working.',
    )
    if (!ok) return
    setResending(true)
    try {
      const result = await authService.resendClientLogin(userId)
      toast.success(result?.message || 'Login details sent.')
    } catch (err) {
      toast.error(err?.error || err?.message || 'Could not send login details.')
    } finally {
      setResending(false)
    }
  }

  return (
    <div
      className='fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4'
      onClick={(event) => {
        if (event.target === event.currentTarget && !busy) onClose()
      }}
    >
      <div className='w-full max-w-2xl overflow-hidden rounded-xl border-2 border-[#F6B72D] bg-white shadow-2xl'>
        <div className='flex items-center justify-between bg-[#F6B72D] px-5 py-3'>
          <h2 className='text-sm font-extrabold uppercase tracking-wide text-black'>Edit Client Details</h2>
          <button
            type='button'
            onClick={onClose}
            disabled={busy}
            aria-label='Close'
            className='rounded-full p-1 hover:bg-black/10'
          >
            <X className='h-4 w-4' />
          </button>
        </div>

        {loadError ? (
          <p className='p-6 text-sm text-red-600'>{loadError}</p>
        ) : !form ? (
          <div className='flex justify-center p-10'>
            <div className='h-8 w-8 animate-spin rounded-full border-b-2 border-[#F6B72D]' />
          </div>
        ) : (
          <form onSubmit={handleSave} className='space-y-4 p-5 font-exo'>
            <div className='grid grid-cols-1 gap-3 sm:grid-cols-2'>
              {FIELDS.map(({ key, label, type, maxLength, full }) => (
                <label key={key} className={`text-xs font-semibold text-gray-600 ${full ? 'sm:col-span-2' : ''}`}>
                  {label}
                  <input
                    type={type || 'text'}
                    value={form[key] || ''}
                    maxLength={maxLength}
                    required={label.endsWith('*')}
                    onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                    className={`${inputClass} ${fieldErrors[key] ? 'border-red-400' : ''}`}
                  />
                  {fieldErrors[key] && <span className='mt-1 block text-xs text-red-600'>{fieldErrors[key]}</span>}
                </label>
              ))}
            </div>

            {emailChanged && (
              <p className='rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-900'>
                The client will log in with the new email. After saving, use <strong>Resend login details</strong>{' '}
                if their original login email went to the wrong address.
              </p>
            )}

            <p className='text-xs text-gray-500'>
              Payment, program and contract status can&apos;t be changed here.
            </p>

            <div className='flex flex-col-reverse gap-2 border-t border-gray-100 pt-4 sm:flex-row sm:items-center sm:justify-between'>
              <button
                type='button'
                onClick={handleResend}
                disabled={busy || emailChanged}
                title={emailChanged ? 'Save the new email first' : 'Email a new temporary password'}
                className='inline-flex items-center justify-center gap-1.5 rounded-lg border border-gray-300 px-3 py-2 text-xs font-semibold text-gray-700 hover:bg-gray-50 disabled:opacity-50'
              >
                <KeyRound className='h-3.5 w-3.5' />
                {resending ? 'Sending…' : 'Resend login details'}
              </button>
              <div className='flex gap-2'>
                <button
                  type='button'
                  onClick={onClose}
                  disabled={busy}
                  className='rounded-lg border border-gray-300 px-4 py-2 text-sm font-semibold text-gray-700 hover:bg-gray-50 disabled:opacity-50'
                >
                  Close
                </button>
                <button
                  type='submit'
                  disabled={busy}
                  className='rounded-lg bg-[#F6B72D] px-4 py-2 text-sm font-semibold text-black hover:bg-[#e6a02a] disabled:opacity-50'
                >
                  {saving ? 'Saving…' : 'Save changes'}
                </button>
              </div>
            </div>
          </form>
        )}
      </div>
    </div>
  )
}
