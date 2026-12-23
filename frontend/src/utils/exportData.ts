function escapeCsvCell(value: unknown): string {
  if (value === null || value === undefined) return ''
  const str = typeof value === 'object' ? JSON.stringify(value) : String(value)
  if (/[",\r\n]/.test(str)) {
    return `"${str.replace(/"/g, '""')}"`
  }
  return str
}

function triggerDownload(filename: string, content: string, mimeType: string): void {
  const blob = new Blob([content], { type: mimeType })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  document.body.appendChild(link)
  link.click()
  link.remove()
  URL.revokeObjectURL(url)
}

export function downloadCsv(filename: string, rows: Array<Record<string, unknown>>): void {
  if (!rows.length) return
  const keys = Array.from(
    rows.reduce((set, row) => {
      for (const k of Object.keys(row)) set.add(k)
      return set
    }, new Set<string>()),
  )
  const lines = [
    keys.map(escapeCsvCell).join(','),
    ...rows.map((row) => keys.map((k) => escapeCsvCell(row[k])).join(',')),
  ]
  const safeName = filename.endsWith('.csv') ? filename : `${filename}.csv`
  triggerDownload(safeName, lines.join('\r\n'), 'text/csv;charset=utf-8;')
}

export function downloadJson(filename: string, data: unknown): void {
  const safeName = filename.endsWith('.json') ? filename : `${filename}.json`
  triggerDownload(safeName, JSON.stringify(data, null, 2), 'application/json;charset=utf-8;')
}
