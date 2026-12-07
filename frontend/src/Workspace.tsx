import { useState, type FormEvent } from 'react'
import { jsonBody, request, streamChat, type AgentRun, type DocumentItem, type Source } from './api'

type Section = 'chat' | 'documents' | 'rag' | 'classification' | 'agents'
type Props = { section: Section; language: 'en' | 'ru'; token: string }

export function Workspace({ section, language, token }: Props) {
  const ru = language === 'ru'
  const [text, setText] = useState('')
  const [answer, setAnswer] = useState('')
  const [messages, setMessages] = useState<{ role: 'user' | 'assistant'; text: string }[]>([])
  const [sources, setSources] = useState<Source[]>([])
  const [documents, setDocuments] = useState<DocumentItem[]>([])
  const [editing, setEditing] = useState<DocumentItem | null>(null)
  const [run, setRun] = useState<AgentRun | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const requiresToken = true

  async function runAction(action: () => Promise<void>) {
    setBusy(true); setError('')
    try { await action() } catch (cause) { setError(cause instanceof Error ? cause.message : 'Request failed') } finally { setBusy(false) }
  }
  const list = async () => setDocuments(await request<DocumentItem[]>('/documents', token))
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!text.trim()) return
    await runAction(async () => {
      setAnswer(''); setSources([])
      if (section === 'chat') {
        setMessages(previous => [...previous, { role: 'user', text }, { role: 'assistant', text: '' }])
        await streamChat(text, token, part => setMessages(previous => previous.map((message, index) => index === previous.length - 1 ? { ...message, text: message.text + part } : message)))
        setText('')
      }
      if (section === 'classification') setAnswer((await request<{ label: string }>('/classification', token, jsonBody({ text }))).label)
      if (section === 'rag') {
        const result = await request<{ answer: string; sources: Source[] }>('/rag/ask', token, jsonBody({ query: text }))
        setAnswer(result.answer); setSources(result.sources)
      }
      if (section === 'agents') setRun(await request<AgentRun>('/agents/runs', token, jsonBody({ message: text, require_approval: true })))
    })
  }
  async function upload() {
    if (!file) return
    await runAction(async () => {
      const body = new FormData(); body.append('file', file)
      const uploaded = await request<{ document_id: string }>('/rag/documents', token, { method: 'POST', body })
      await request(`/rag/documents/${uploaded.document_id}/index`, token, jsonBody({}))
      setFile(null); await list()
    })
  }
  async function remove(id: string) { await runAction(async () => { await request(`/documents/${id}`, token, { method: 'DELETE' }); await list() }) }
  async function reindex(id: string) { await runAction(async () => { await request(`/rag/documents/${id}/index`, token, jsonBody({})) }) }
  async function saveEdit(event: FormEvent) {
    event.preventDefault()
    if (!editing) return
    await runAction(async () => {
      await request(`/documents/${editing.id}`, token, { ...jsonBody({ title: editing.title, content: editing.content, source: editing.source }), method: 'PUT' })
      setEditing(null); await list()
    })
  }
  async function approve(approved: boolean) { if (run) await runAction(async () => setRun(await request<AgentRun>(`/agents/runs/${run.thread_id}/resume`, token, jsonBody({ approved })))) }

  return <div className="workspace">
    {requiresToken && !token && <p className="notice">{ru ? 'Введите токен доступа вверху страницы.' : 'Enter an access token at the top of the page.'}</p>}
    {section === 'documents' ? <>
      <div className="action-row"><button disabled={!token || busy} onClick={() => void runAction(list)}>{ru ? 'Обновить список' : 'Refresh list'}</button><input aria-label={ru ? 'Файл' : 'File'} type="file" accept=".pdf,.docx,.txt,.md" onChange={event => setFile(event.target.files?.[0] ?? null)} /><button disabled={!token || !file || busy} onClick={() => void upload()}>{ru ? 'Загрузить и индексировать' : 'Upload and index'}</button></div>
      <ul className="documents">{documents.map(doc => <li key={doc.id}><span>▤ <strong>{doc.title}</strong></span><span className="action-row"><button disabled={busy} onClick={() => void reindex(doc.id)}>{ru ? 'Индексировать' : 'Index'}</button><button disabled={busy} onClick={() => setEditing(doc)}>{ru ? 'Изменить' : 'Edit'}</button><button disabled={busy} onClick={() => void remove(doc.id)}>{ru ? 'Удалить' : 'Delete'}</button></span></li>)}</ul>
      {editing && <form onSubmit={event => void saveEdit(event)}><label htmlFor="edit-title">{ru ? 'Название' : 'Title'}</label><input id="edit-title" value={editing.title} maxLength={255} required onChange={event => setEditing({ ...editing, title: event.target.value })} /><label htmlFor="edit-content">{ru ? 'Содержимое' : 'Content'}</label><textarea id="edit-content" value={editing.content} maxLength={200000} required onChange={event => setEditing({ ...editing, content: event.target.value })} /><p className="notice">{ru ? 'После сохранения повторно индексируйте документ для поиска.' : 'After saving, reindex the document to make it searchable.'}</p><div className="action-row"><button disabled={busy}>{ru ? 'Сохранить' : 'Save'}</button><button type="button" onClick={() => setEditing(null)}>{ru ? 'Отмена' : 'Cancel'}</button></div></form>}
    </> : <>
      <form onSubmit={event => void submit(event)}><label htmlFor="workspace-input">{section === 'classification' ? (ru ? 'Текст документа' : 'Document text') : (ru ? 'Сообщение' : 'Message')}</label><textarea id="workspace-input" value={text} onChange={event => setText(event.target.value)} maxLength={section === 'classification' ? 20000 : 2000} placeholder={ru ? 'Введите текст...' : 'Enter text...'} /><button disabled={busy || !text.trim() || (requiresToken && !token)}>{busy ? (ru ? 'Выполняется…' : 'Working…') : (ru ? 'Отправить' : 'Send')} ↗</button></form>
      {section === 'chat' && <p className="notice">{ru ? 'Модель обрабатывает каждое сообщение отдельно.' : 'Each message is processed independently by the model.'}</p>}
      {messages.map((message, index) => <div className="answer" aria-live={message.role === 'assistant' ? 'polite' : undefined} key={index}><strong>{message.role === 'user' ? (ru ? 'Вы' : 'You') : (ru ? 'Ассистент' : 'Assistant')}</strong><p>{message.text}</p></div>)}
      {answer && <div className="answer" aria-live="polite"><strong>{ru ? 'Ответ' : 'Answer'}</strong><p>{answer}</p></div>}
      {sources.length > 0 && <div className="sources"><strong>{ru ? 'Источники' : 'Sources'}</strong>{sources.map(source => <p key={source.reference}>[{source.reference}] {source.title}{source.page !== null ? ` · ${ru ? 'стр.' : 'page'} ${source.page}` : ''}{source.quotes.map(quote => <q key={quote}>{quote}</q>)}</p>)}</div>}
      {run && <div className="run"><strong>{ru ? 'Задача агента' : 'Agent run'} · {run.status}</strong><p>{run.approval?.route} {run.approval?.plan || run.result || run.error}</p><ol className="agent-steps" aria-label={ru ? 'Схема работы агентов' : 'Agent workflow outline'}><li>Router</li><li>Planner</li><li>{ru ? 'Подтверждение' : 'Approval'}</li><li>{run.approval?.route || (ru ? 'Агент' : 'Agent')}</li><li>Reviewer</li></ol><p className="notice">{ru ? 'Это схема маршрута; текущий статус указан выше.' : 'This is a workflow outline; the current status is shown above.'}</p>{run.status === 'awaiting_approval' && <div className="action-row"><button disabled={busy} onClick={() => void approve(true)}>{ru ? 'Подтвердить' : 'Approve'}</button><button disabled={busy} onClick={() => void approve(false)}>{ru ? 'Отклонить' : 'Reject'}</button></div>}</div>}
    </>}
    {error && <p className="error" role="alert">{ru ? 'Ошибка запроса' : 'Request error'}: {error}</p>}
  </div>
}
