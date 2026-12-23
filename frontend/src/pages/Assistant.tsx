import { useMemo, useState } from 'react'
import { AlertTriangle, Bot, LoaderCircle, Send, Sparkles, Trash2 } from 'lucide-react'
import { Badge, Button, Card } from '../components/ui/Primitives'
import { useApi } from '../hooks/useApi'
import { ApiError, endpoints } from '../services/api'
import type {
  AssistantChatResponse,
  AssistantMessage,
  AssistantStatusResponse,
  SupplierCriticality,
} from '../types/intelligence'

const STARTER_QUESTIONS = [
  'Summarize SUP-095 risk prediction, explanation, and key dependencies.',
  'What happens in a hypothetical 100% shutdown simulation of SUP-095?',
  'Which alternative suppliers exist for SUP-095 and are any approved?',
  'What are the top single points of failure across the supply chain?',
  'Which geographic region has the highest supplier concentration and HHI?',
  'Explain the ML model methodology and why explanations are not SHAP.',
]

export function Assistant() {
  const [messages, setMessages] = useState<AssistantMessage[]>([])
  const [input, setInput] = useState('')
  const [supplierId, setSupplierId] = useState('SUP-095')
  const [sending, setSending] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [lastFailedQuestion, setLastFailedQuestion] = useState<string | null>(null)

  const statusReq = useApi(() => endpoints.assistant.status<AssistantStatusResponse>(), [])
  const suppliersReq = useApi(() => endpoints.network.criticality<SupplierCriticality[]>(), [])
  const savedConvsReq = useApi(
    () =>
      endpoints.assistant.conversations<{
        total: number
        items: Array<{ id: string; title: string; message_count: number; updated_at: string }>
      }>({ limit: 10 }),
    [],
  )
  const [savingConv, setSavingConv] = useState(false)

  const status = statusReq.data?.data ?? null
  const suppliers = suppliersReq.data?.data ?? []

  const sortedSuppliers = useMemo(
    () => [...suppliers].sort((a, b) => a.supplier_id.localeCompare(b.supplier_id)),
    [suppliers],
  )

  const sendMessage = async (textToSend?: string) => {
    const trimmed = (textToSend ?? input).trim()
    if (!trimmed || sending) return

    setSending(true)
    setError(null)
    setLastFailedQuestion(null)

    const historyPayload = messages.slice(-12).map((m) => ({ role: m.role, content: m.content }))
    const userMsg: AssistantMessage = { role: 'user', content: trimmed }
    setMessages((prev) => [...prev, userMsg])
    if (!textToSend) setInput('')

    try {
      const res = await endpoints.assistant.chat<AssistantChatResponse>({
        message: trimmed,
        conversation_history: historyPayload,
        supplier_id: supplierId || null,
      })
      const d = res.data
      setMessages((prev) => [
        ...prev,
        {
          role: 'assistant',
          content: d.answer,
          sources: d.data_sources_used,
          is_simulated_context: d.is_simulated_context,
          model: d.model,
        },
      ])
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : 'Unable to reach AI Assistant.'
      setError(msg)
      setLastFailedQuestion(trimmed)
      // Remove optimistic user message so retry doesn't duplicate it
      setMessages((prev) => prev.slice(0, -1))
    } finally {
      setSending(false)
    }
  }

  return (
    <section className="page-wrap cc-page">
      <div className="eyebrow">
        <span className="eyebrow-dot" />
        SYSTEMS / 07
        <Badge tone="amber">SYNTHETIC DEMO DATA</Badge>
        {status && (
          <Badge tone={status.configured ? 'green' : 'red'}>
            {status.configured ? `GEMINI READY · ${status.model}` : 'GEMINI_API_KEY MISSING'}
          </Badge>
        )}
      </div>

      <div className="page-heading">
        <div>
          <h1>AI Supply Chain Assistant</h1>
          <p>Ask natural-language questions grounded strictly in live SUPPLYGUARD AI services via Google Gemini.</p>
        </div>
        <div style={{ display: 'flex', gap: '8px', flexWrap: 'wrap' }}>
          <Button
            className="button-quiet"
            onClick={async () => {
              if (messages.length === 0 || savingConv) return
              setSavingConv(true)
              try {
                const title = messages[0]?.content.slice(0, 60) || 'Saved conversation'
                await endpoints.assistant.saveConversation({
                  title,
                  messages: messages.map((m) => ({ role: m.role, content: m.content })),
                })
                void savedConvsReq.reload()
              } catch (err) {
                setError(err instanceof ApiError ? err.message : 'Unable to save conversation.')
              } finally {
                setSavingConv(false)
              }
            }}
            disabled={messages.length === 0 || sending || savingConv}
          >
            <Sparkles size={13} />
            {savingConv ? 'Saving…' : 'Save conversation'}
          </Button>
          <Button
            className="button-quiet"
            onClick={() => {
              setMessages([])
              setError(null)
              setLastFailedQuestion(null)
            }}
            disabled={messages.length === 0 || sending}
          >
            <Trash2 size={13} />
            Clear conversation
          </Button>
        </div>
      </div>

      {status && !status.configured && (
        <div className="ri-warning">
          <AlertTriangle size={14} />
          <span>{status.message} The assistant never fakes responses when no provider key is configured.</span>
        </div>
      )}

      {/* Context bar */}
      <Card className="ne-controls">
        <div className="asst-context-label">
          <Sparkles size={14} />
          Supplier context (optional):
        </div>
        <select
          className="ne-select ri-supplier-select"
          aria-label="Select optional supplier context"
          value={supplierId}
          onChange={(e) => setSupplierId(e.target.value)}
        >
          <option value="">None (network-wide context)</option>
          {sortedSuppliers.map((s) => (
            <option key={s.supplier_id} value={s.supplier_id}>
              {s.supplier_id} · T{s.tier ?? '?'} · {s.region_code ?? '—'} · {s.supplier_name ?? ''}
            </option>
          ))}
        </select>
        <span className="asst-session-note">Session memory only (not persisted).</span>
      </Card>

      {/* Chat Workspace */}
      <Card className="asst-shell">
        <div className="asst-messages">
          {messages.length === 0 ? (
            <div className="asst-empty">
              <Bot size={26} style={{ color: '#e5b869' }} />
              <strong>Ask about your synthetic supply chain</strong>
              <p>Responses are grounded in real backend service outputs (graph, ML, simulation, recommendations, geographic). Select a starter question below:</p>
              <div className="asst-starters">
                {STARTER_QUESTIONS.map((q) => (
                  <button
                    key={q}
                    type="button"
                    className="asst-starter-btn"
                    onClick={() => void sendMessage(q)}
                    disabled={sending || status?.configured === false}
                  >
                    {q}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            messages.map((m, i) => (
              <div key={i} className={`asst-msg asst-msg-${m.role}`}>
                <div className="asst-msg-role">
                  {m.role === 'user' ? 'ANALYST' : `SUPPLYGUARD AI${m.model ? ` · ${m.model}` : ''}`}
                  {m.is_simulated_context && <Badge tone="amber">HYPOTHETICAL SIM</Badge>}
                </div>
                <div className="asst-msg-body">{m.content}</div>
                {m.sources && m.sources.length > 0 && (
                  <div className="asst-sources">
                    {m.sources.map((src) => (
                      <Badge key={src}>{src}</Badge>
                    ))}
                  </div>
                )}
              </div>
            ))
          )}

          {sending && (
            <div className="asst-msg asst-msg-assistant asst-loading">
              <LoaderCircle size={14} className="spin" />
              <span>Retrieving grounded context and querying Gemini…</span>
            </div>
          )}
        </div>

        {status && !status.configured && !error && (
          <div className="asst-error" role="status">
            <span>GEMINI_API_KEY is not configured in backend/.env. Add a valid key locally and restart with .\scripts\stop-local.ps1 then .\scripts\start-local.ps1 to enable live chat.</span>
          </div>
        )}

        {error && (
          <div className="asst-error" role="alert">
            <span>{error}</span>
            {lastFailedQuestion && (
              <Button onClick={() => void sendMessage(lastFailedQuestion)} disabled={sending}>
                Retry
              </Button>
            )}
          </div>
        )}

        <form
          className="asst-input-row"
          onSubmit={(e) => {
            e.preventDefault()
            void sendMessage()
          }}
        >
          <input
            type="text"
            placeholder="Ask about SUP-095 risk, dependencies, shutdown simulation, backups, or regions..."
            value={input}
            maxLength={2000}
            onChange={(e) => setInput(e.target.value)}
            disabled={sending || status?.configured === false}
          />
          <Button type="submit" className="sim-run-btn" disabled={sending || !input.trim() || status?.configured === false}>
            <Send size={13} />
            Send
          </Button>
        </form>
      </Card>

      {/* Explicitly Saved Conversations (SQLite, user-isolated) */}
      {(savedConvsReq.data?.data.items.length ?? 0) > 0 && (
        <Card className="cc-panel">
          <div className="cc-panel-head">
            <div>
              <h2>Saved Conversations (SQLite)</h2>
              <p>Opt-in snapshots only — default chat remains session-only (not user-isolated).</p>
            </div>
          </div>
          <div className="cc-table-wrap">
            <table className="cc-table">
              <thead>
                <tr>
                  <th>Title</th>
                  <th>Messages</th>
                  <th>Updated (UTC)</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {savedConvsReq.data!.data.items.map((c) => (
                  <tr key={c.id}>
                    <td className="cc-primary-cell">{c.title}</td>
                    <td className="cc-mono-cell">{c.message_count}</td>
                    <td className="cc-mono-cell">{c.updated_at.slice(0, 19).replace('T', ' ')}</td>
                    <td>
                      <Button
                        onClick={async () => {
                          if (!window.confirm(`Delete saved conversation "${c.title}"?`)) return
                          await endpoints.assistant.deleteConversation(c.id)
                          void savedConvsReq.reload()
                        }}
                      >
                        <Trash2 size={12} /> Delete
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </section>
  )
}
