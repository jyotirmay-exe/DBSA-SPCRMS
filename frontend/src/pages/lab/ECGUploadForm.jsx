import { useEffect, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { patientsAPI, appointmentsAPI, ecgAPI } from '../../services/api'

export default function ECGUploadForm() {
  const navigate = useNavigate()
  const [patients, setPatients] = useState([])
  const [appointments, setAppointments] = useState([])
  const [patientId, setPatientId] = useState('')
  const [appointmentId, setAppointmentId] = useState('')
  const [heaFile, setHeaFile] = useState(null)
  const [datFile, setDatFile] = useState(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const [success, setSuccess] = useState(false)

  useEffect(() => {
    patientsAPI.list().then(r => setPatients(r.data.filter(p => p.is_active))).catch(() => {})
  }, [])

  useEffect(() => {
    if (!patientId) { setAppointments([]); return }
    appointmentsAPI.list().then(r => {
      setAppointments(r.data.filter(a => a.patient_id === parseInt(patientId) && a.status !== 'Cancelled'))
    }).catch(() => {})
    setAppointmentId('')
  }, [patientId])

  function handleHea(e) {
    const f = e.target.files[0]
    if (!f) return
    if (!f.name.endsWith('.hea')) { setError('Select a .hea file here.'); return }
    setHeaFile(f); setError('')
  }

  function handleDat(e) {
    const f = e.target.files[0]
    if (!f) return
    if (!f.name.endsWith('.dat')) { setError('Select a .dat file here.'); return }
    setDatFile(f); setError('')
  }

  async function handleSubmit(e) {
    e.preventDefault()
    if (!patientId) { setError('Select a patient.'); return }
    if (!heaFile) { setError('Select a .hea file.'); return }
    if (!datFile) { setError('Select a .dat file.'); return }
    const heaStem = heaFile.name.slice(0, -4)
    const datStem = datFile.name.slice(0, -4)
    if (heaStem !== datStem) { setError(`.hea and .dat filenames must match (got "${heaFile.name}" and "${datFile.name}").`); return }

    setError(''); setLoading(true)
    try {
      const fd = new FormData()
      fd.append('patient_id', patientId)
      if (appointmentId) fd.append('appointment_id', appointmentId)
      fd.append('hea_file', heaFile)
      fd.append('dat_file', datFile)
      await ecgAPI.uploadWfdb(fd)
      setSuccess(true)
      setTimeout(() => navigate('/lab/dashboard'), 1800)
    } catch (err) {
      setError(err.response?.data?.detail || 'Upload failed.')
    } finally {
      setLoading(false)
    }
  }

  const inputCls = 'w-full border border-slate-300 rounded px-3 py-2 text-sm text-slate-800 focus:outline-none focus:ring-1 focus:ring-slate-400 focus:border-slate-400'
  const labelCls = 'block text-xs font-medium text-slate-500 uppercase tracking-wide mb-1'
  const fileCls = 'w-full text-sm text-slate-600 file:mr-3 file:py-1.5 file:px-3 file:rounded file:border-0 file:text-xs file:font-medium file:bg-slate-100 file:text-slate-700 hover:file:bg-slate-200'

  return (
    <div>
      <h1 className="text-2xl font-semibold text-slate-800 mb-1">Upload ECG Recording</h1>
      <p className="text-sm text-slate-500 mb-5">
        Upload a PhysioNet WFDB record — provide the matching <code className="bg-slate-100 px-1 rounded">.hea</code> and <code className="bg-slate-100 px-1 rounded">.dat</code> files. Backend extracts Lead II and stores it.
      </p>

      <div className="relative">
        {/* Processing overlay */}
        {loading && (
          <div className="absolute inset-0 z-10 bg-white/80 dark:bg-slate-800/80 rounded-lg flex flex-col items-center justify-center gap-3">
            <svg className="animate-spin h-8 w-8 text-slate-500" viewBox="0 0 24 24" fill="none">
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
              <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8H4z" />
            </svg>
            <p className="text-sm font-medium text-slate-600 dark:text-slate-300">Converting WFDB data…</p>
            <p className="text-xs text-slate-400">Extracting Lead II signal</p>
          </div>
        )}

        <form onSubmit={handleSubmit} className="bg-white border border-slate-200 rounded-lg p-6 max-w-xl">
          {error && <p className="text-red-600 text-sm mb-4">{error}</p>}
          {success && <p className="text-green-600 text-sm mb-4">ECG uploaded and stored. Redirecting…</p>}
          <div className="space-y-4">
            <div>
              <label className={labelCls}>Patient *</label>
              <select required className={inputCls} value={patientId} onChange={e => setPatientId(e.target.value)}>
                <option value="">Select patient…</option>
                {patients.map(p => <option key={p.patient_id} value={p.patient_id}>{p.full_name}</option>)}
              </select>
            </div>
            <div>
              <label className={labelCls}>Appointment (optional)</label>
              <select className={inputCls} value={appointmentId} onChange={e => setAppointmentId(e.target.value)} disabled={!patientId}>
                <option value="">None / standalone upload</option>
                {appointments.map(a => (
                  <option key={a.appointment_id} value={a.appointment_id}>
                    {new Date(a.scheduled_at).toLocaleString()} — {a.appointment_id}
                  </option>
                ))}
              </select>
            </div>

            <div className="border border-slate-200 rounded-lg p-4 space-y-3 bg-slate-50">
              <p className="text-xs font-semibold text-slate-500 uppercase tracking-wide">PhysioNet WFDB Files</p>
              <div>
                <label className={labelCls}>Header file (.hea) *</label>
                <input type="file" accept=".hea" onChange={handleHea} className={fileCls} />
                {heaFile && <p className="text-xs text-slate-500 mt-1">{heaFile.name} ({(heaFile.size / 1024).toFixed(1)} KB)</p>}
              </div>
              <div>
                <label className={labelCls}>Data file (.dat) *</label>
                <input type="file" accept=".dat" onChange={handleDat} className={fileCls} />
                {datFile && <p className="text-xs text-slate-500 mt-1">{datFile.name} ({(datFile.size / 1024).toFixed(1)} KB)</p>}
              </div>
              {heaFile && datFile && heaFile.name.slice(0, -4) === datFile.name.slice(0, -4) && (
                <p className="text-xs text-green-600">Files match: <strong>{heaFile.name.slice(0, -4)}</strong></p>
              )}
            </div>
          </div>

          <div className="flex gap-3 mt-6">
            <button type="submit" disabled={loading || success} className="bg-slate-700 hover:bg-slate-800 text-white px-5 py-2 rounded text-sm font-medium transition-colors disabled:opacity-50">
              {loading ? 'Processing…' : 'Upload ECG'}
            </button>
            <button type="button" onClick={() => navigate(-1)} className="border border-slate-300 text-slate-600 hover:bg-slate-50 px-5 py-2 rounded text-sm transition-colors">
              Cancel
            </button>
          </div>
        </form>
      </div>
    </div>
  )
}
