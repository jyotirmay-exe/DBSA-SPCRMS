import { useEffect, useState } from 'react'
import { labReportsAPI } from '../../services/api'
import Breadcrumb from '../../components/Breadcrumb'

export default function ReportTemplateViewer() {
  const [html, setHtml] = useState('')
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState(null)
  const [tab, setTab] = useState('preview')

  useEffect(() => {
    Promise.all([
      labReportsAPI.getTemplatePreview(),
      labReportsAPI.getTemplateSource(),
    ]).then(([preview, source]) => {
      setHtml({ preview: preview.data.content, source: source.data.content })
    }).catch(e => setError(e.message)).finally(() => setLoading(false))
  }, [])

  if (loading) return <p className="text-slate-500">Loading template…</p>
  if (error)   return <p className="text-red-500">Error: {error}</p>

  return (
    <div>
      <Breadcrumb items={[
        { label: 'Admin', to: '/admin/dashboard' },
        { label: 'Report Template' },
      ]} />

      <div className="flex items-center justify-between mb-5">
        <h1 className="text-2xl font-semibold text-slate-800">Report Template</h1>
        <div className="flex gap-2">
          <button
            onClick={() => setTab('preview')}
            className={`px-4 py-1.5 rounded text-sm font-medium transition-colors ${
              tab === 'preview' ? 'bg-slate-700 text-white' : 'border border-slate-300 text-slate-600 hover:bg-slate-50'
            }`}
          >
            Preview
          </button>
          <button
            onClick={() => setTab('source')}
            className={`px-4 py-1.5 rounded text-sm font-medium transition-colors ${
              tab === 'source' ? 'bg-slate-700 text-white' : 'border border-slate-300 text-slate-600 hover:bg-slate-50'
            }`}
          >
            Source
          </button>
        </div>
      </div>

      {tab === 'preview' ? (
        <div className="border border-slate-200 rounded-lg overflow-hidden bg-white">
          <iframe
            srcDoc={html.preview}
            title="Report Template Preview"
            className="w-full"
            style={{ height: '80vh', border: 'none' }}
          />
        </div>
      ) : (
        <pre className="bg-slate-900 text-green-300 text-xs p-5 rounded-lg overflow-auto" style={{ height: '80vh' }}>
          {html.source}
        </pre>
      )}
    </div>
  )
}
