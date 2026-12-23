import { useState } from 'react'
import { FileDown, LoaderCircle } from 'lucide-react'
import { ApiError, endpoints } from '../../services/api'
import { Button } from './Primitives'

interface PdfExportButtonProps {
  supplierId: string
  featurePeriod?: string
  includeSimulation?: boolean
  scenarioType?: string
  severity?: number
  label?: string
  disabled?: boolean
}

/** Downloads an executive synthetic-data PDF report generated in-memory by FastAPI. */
export function PdfExportButton({
  supplierId,
  featurePeriod = '2026-Q4',
  includeSimulation = false,
  scenarioType = 'supplier_shutdown',
  severity = 100,
  label = 'Generate PDF Report',
  disabled = false,
}: PdfExportButtonProps) {
  const [generating, setGenerating] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const handleExport = async () => {
    if (generating || disabled) return
    setGenerating(true)
    setError(null)
    try {
      const { blob, filename } = await endpoints.reports.supplierPdf({
        supplier_id: supplierId,
        feature_period: featurePeriod,
        include_simulation: includeSimulation,
        scenario_type: scenarioType,
        severity,
      })
      const url = URL.createObjectURL(blob)
      const link = document.createElement('a')
      link.href = url
      link.download = filename
      document.body.appendChild(link)
      link.click()
      link.remove()
      URL.revokeObjectURL(url)
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'Unable to generate PDF report.')
    } finally {
      setGenerating(false)
    }
  }

  return (
    <span style={{ display: 'inline-flex', flexDirection: 'column', alignItems: 'flex-end', gap: 4 }}>
      <Button
        type="button"
        className="button-quiet"
        onClick={() => void handleExport()}
        disabled={disabled || generating}
      >
        {generating ? <LoaderCircle size={13} className="spin" /> : <FileDown size={13} />}
        {generating ? 'Generating PDF…' : label}
      </Button>
      {error && (
        <span role="alert" style={{ fontSize: '10px', color: '#dc8e89', maxWidth: '240px', textAlign: 'right' }}>
          {error}
        </span>
      )}
    </span>
  )
}
