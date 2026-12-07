import { useEffect, useState, type FormEvent } from 'react'
import { jsonBody, request, streamChat, type AgentRun, type DocumentItem, type Source } from './api'

type Section = 'chat' | 'documents' | 'rag' | 'classification' | 'agents'
type Props = { section: Section; language: 'en' | 'ru'; token: string }

export function Workspace({ section, language, token }: Props) {
  const ru = language === 'ru'
  const [text, setText] = useState('')
  const [answer, setAnswer] = useState('')
  const [messages, setMessages] = useState<{ role: 'user' | 'assistant'; text: string }[]>([])
  const [chats, setChats] = useState<{ id: string; title: string }[]>([])
  const [chatId, setChatId] = useState('')
  const [thinking, setThinking] = useState(false)
  const [sources, setSources] = useState<Source[]>([])
  const [documents, setDocuments] = useState<DocumentItem[]>([])
  const [editing, setEditing] = useState<DocumentItem | null>(null)
  const [run, setRun] = useState<AgentRun | null>(null)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [file, setFile] = useState<File | null>(null)
  const [notice, setNotice] = useState('')
  const [indexStatus, setIndexStatus] = useState<Record<string, string>>({})
  const requiresToken = true

  useEffect(() => {
    if (!token || section !== 'chat') return
    void request<{ id: string; title: string }[]>('/conversations', token).then(setChats).catch(() => {})
  }, [token, section])

  async function selectChat(id: string) {
    setChatId(id)
    setMessages(id ? await request<{ role: 'user' | 'assistant'; text: string }[]>(`/conversations/${id}/messages`, token) : [])
  }

  async function createChat() {
    const chat = await request<{ id: string; title: string }>('/conversations', token, jsonBody({ title: ru ? 'Новый чат' : 'New chat' }))
    setChats(previous => [chat, ...previous]); await selectChat(chat.id)
    return chat.id
  }

  async function runAction(action: () => Promise<void>) {
    setBusy(true); setError('')
    try { await action() } catch (cause) { setNotice(''); setError(cause instanceof Error ? cause.message : 'Request failed') } finally { setBusy(false) }
  }
  const list = async () => {
    const items = await request<DocumentItem[]>('/documents', token)
    setDocuments(items)
    const statuses = await Promise.all(items.map(async doc => [doc.id, (await request<{ status: string }>(`/rag/documents/${doc.id}/status`, token)).status] as const))
    setIndexStatus(Object.fromEntries(statuses))
  }
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!text.trim()) return
    await runAction(async () => {
      setAnswer(''); setSources([])
      if (section === 'chat') {
        const activeChat = chatId || await createChat()
        setMessages(previous => [...previous, { role: 'user', text }, { role: 'assistant', text: '' }])
        await streamChat(text, token, part => setMessages(previous => previous.map((message, index) => index === previous.length - 1 ? { ...message, text: message.text + part } : message)), activeChat, thinking)
        setText('')
      }
      if (section === 'classification') setAnswer((await request<{ label: string }>('/classification', token, jsonBody({ text }))).label)
      if (section === 'rag') {
        const result = await request<{ answer: string; sources: Source[] }>('/rag/ask', token, jsonBody({ query: text }))
        setAnswer(result.answer); setSources(result.sources)
      }
      if (section === 'agents') {
        let current = await request<AgentRun>('/agents/runs?background=true', token, jsonBody({ message: text, require_approval: true }))
        setRun(current)
        for (let attempt = 0; attempt < 180 && (current.status === 'starting' || current.status === 'running'); attempt++) {
          await new Promise(resolve => setTimeout(resolve, 1000))
          current = await request<AgentRun>(`/agents/runs/${current.thread_id}`, token)
          setRun(current)
        }
        if (current.status === 'starting' || current.status === 'running') throw new Error('Agent timed out')
      }
    })
  }
  async function upload() {
    if (!file) return
    await runAction(async () => {
      setNotice(ru ? 'Загрузка документа…' : 'Uploading document…')
      const body = new FormData(); body.append('file', file)
      const uploaded = await request<{ document_id: string }>('/rag/documents', token, { method: 'POST', body })
      setNotice(ru ? 'Документ загружен; выполняется индексация…' : 'Document uploaded; indexing…')
      await request(`/rag/documents/${uploaded.document_id}/index`, token, jsonBody({}))
      setFile(null); await list(); setNotice(ru ? 'Документ загружен и проиндексирован.' : 'Document uploaded and indexed.')
    })
  }
  async function remove(id: string) { await runAction(async () => { await request(`/documents/${id}`, token, { method: 'DELETE' }); await list() }) }
  async function reindex(id: string) { await runAction(async () => { setNotice(ru ? 'Индексация…' : 'Indexing…'); await request(`/rag/documents/${id}/index`, token, jsonBody({})); await list(); setNotice(ru ? 'Индексация завершена.' : 'Indexing completed.') }) }
  async function saveEdit(event: FormEvent) {
    event.preventDefault()
    if (!editing) return
    await runAction(async () => {
      await request(`/documents/${editing.id}`, token, { ...jsonBody({ title: editing.title, content: editing.content, source: editing.source }), method: 'PUT' })
      setEditing(null); await list()
    })
  }
  async function approve(approved: boolean) { if (run) await runAction(async () => setRun(await request<AgentRun>(`/agents/runs/${run.thread_id}/resume`, token, jsonBody({ approved })))) }
  const agentText = (value?: string) => ru ? ({
    'Retrieve source-backed evidence and answer the request.': 'Найти подтверждения в источниках и ответить на запрос.',
    'Classify the supplied document text.': 'Классифицировать переданный текст документа.',
    'Use the allowed word-count tool only when requested.': 'Подсчитать слова с помощью разрешённого инструмента.',
    'Execution was not approved.': 'Выполнение не подтверждено.',
    'Reviewer rejected the result': 'Проверка отклонила результат.',
    'Reviewer rejected an incorrect word count': 'Проверка обнаружила неверное количество слов.',
    'Provide the text to count in quotation marks or after a colon.': 'Укажите текст для подсчёта в кавычках или после двоеточия.',
    'RAG agent failed': 'Ошибка поиска по документам.',
    'Classification agent failed': 'Ошибка классификации.',
    'Tool agent failed': 'Ошибка инструмента.',
    finance: 'Финансы', hr: 'Кадры', it: 'ИТ',
  } as Record<string, string>)[value || ''] || value : value

  return <div className="workspace">
    {requiresToken && !token && <p className="notice">{ru ? 'Введите токен доступа вверху страницы.' : 'Enter an access token at the top of the page.'}</p>}
    {section === 'chat' && <div className="action-row"><select aria-label={ru ? 'Выбрать чат' : 'Select chat'} value={chatId} disabled={busy} onChange={event => void runAction(() => selectChat(event.target.value))}><option value="">{ru ? 'Выберите чат' : 'Select chat'}</option>{chats.map(chat => <option key={chat.id} value={chat.id}>{chat.title}</option>)}</select><button disabled={!token || busy} onClick={() => void runAction(async () => { await createChat() })}>{ru ? 'Новый чат' : 'New chat'}</button><button disabled={!chatId || busy} onClick={() => void runAction(async () => { await request(`/conversations/${chatId}`, token, { method: 'DELETE' }); setChats(previous => previous.filter(chat => chat.id !== chatId)); await selectChat('') })}>{ru ? 'Удалить чат' : 'Delete chat'}</button></div>}
    {section === 'chat' && <label><input type="checkbox" checked={thinking} disabled={busy} onChange={event => setThinking(event.target.checked)} /> {ru ? 'Режим размышления' : 'Thinking mode'}</label>}
    {section === 'documents' ? <>
      <div className="action-row"><button disabled={!token || busy} onClick={() => void runAction(list)}>{ru ? 'Обновить список' : 'Refresh list'}</button><input aria-label={ru ? 'Файл' : 'File'} type="file" accept=".pdf,.docx,.txt,.md" onChange={event => setFile(event.target.files?.[0] ?? null)} /><button disabled={!token || !file || busy} onClick={() => void upload()}>{ru ? 'Загрузить и индексировать' : 'Upload and index'}</button></div>
      {(!token || !file || busy) && <p className="notice">{busy ? (ru ? 'Дождитесь завершения операции.' : 'Wait for the current operation.') : !token ? (ru ? 'Для загрузки требуется авторизация.' : 'Sign in to upload.') : (ru ? 'Выберите файл для загрузки.' : 'Select a file to upload.')}</p>}
      {notice && <p role="status">{notice}</p>}
      <ul className="documents">{documents.map(doc => <li key={doc.id}><span>▤ <strong>{doc.title}</strong> · {({ indexed: ru ? 'Проиндексирован' : 'Indexed', not_indexed: ru ? 'Не проиндексирован' : 'Not indexed', stale: ru ? 'Нужна переиндексация' : 'Reindex required' } as Record<string, string>)[indexStatus[doc.id]] || (ru ? 'Статус неизвестен' : 'Status unknown')}</span><span className="action-row"><button disabled={busy} onClick={() => void reindex(doc.id)}>{ru ? 'Индексировать' : 'Index'}</button><button disabled={busy} onClick={() => setEditing(doc)}>{ru ? 'Изменить' : 'Edit'}</button><button disabled={busy} onClick={() => void remove(doc.id)}>{ru ? 'Удалить' : 'Delete'}</button></span></li>)}</ul>
      {editing && <form onSubmit={event => void saveEdit(event)}><label htmlFor="edit-title">{ru ? 'Название' : 'Title'}</label><input id="edit-title" value={editing.title} maxLength={255} required onChange={event => setEditing({ ...editing, title: event.target.value })} /><label htmlFor="edit-content">{ru ? 'Содержимое' : 'Content'}</label><textarea id="edit-content" value={editing.content} maxLength={200000} required onChange={event => setEditing({ ...editing, content: event.target.value })} /><p className="notice">{ru ? 'После сохранения повторно индексируйте документ для поиска.' : 'After saving, reindex the document to make it searchable.'}</p><div className="action-row"><button disabled={busy}>{ru ? 'Сохранить' : 'Save'}</button><button type="button" onClick={() => setEditing(null)}>{ru ? 'Отмена' : 'Cancel'}</button></div></form>}
    </> : <>
      <form onSubmit={event => void submit(event)}><label htmlFor="workspace-input">{section === 'classification' ? (ru ? 'Текст документа' : 'Document text') : (ru ? 'Сообщение' : 'Message')}</label><textarea id="workspace-input" value={text} onChange={event => setText(event.target.value)} maxLength={section === 'classification' ? 20000 : 2000} placeholder={ru ? 'Введите текст...' : 'Enter text...'} /><button disabled={busy || !text.trim() || (requiresToken && !token)}>{busy ? (ru ? 'Выполняется…' : 'Working…') : (ru ? 'Отправить' : 'Send')} ↗</button></form>
      {section === 'chat' && messages.map((message, index) => <div className="answer" aria-live={message.role === 'assistant' ? 'polite' : undefined} key={index}><strong>{message.role === 'user' ? (ru ? 'Вы' : 'You') : (ru ? 'Ассистент' : 'Assistant')}</strong><p>{message.text}</p></div>)}
      {answer && <div className="answer" aria-live="polite"><strong>{ru ? 'Ответ' : 'Answer'}</strong><p>{ru ? ({ finance: 'Финансы', hr: 'Кадры', it: 'ИТ', 'Insufficient context to answer.': 'Недостаточно данных для ответа.', 'Insufficient verifiable citations in the generated answer.': 'В ответе недостаточно проверяемых цитат.' } as Record<string, string>)[answer] || answer : answer}</p></div>}
      {sources.length > 0 && <div className="sources"><strong>{ru ? 'Источники' : 'Sources'}</strong>{sources.map(source => <p key={source.reference}>[{source.reference}] {source.title}{source.page !== null ? ` · ${ru ? 'стр.' : 'page'} ${source.page}` : ''}{source.quotes.map(quote => <q key={quote}>{quote}</q>)}</p>)}</div>}
      {section === 'agents' && (run?.sources?.length || 0) > 0 && <div className="sources"><strong>{ru ? 'Источники' : 'Sources'}</strong>{run?.sources?.map(source => <p key={source.reference}>[{source.reference}] {source.title}{source.page !== null ? ` · ${ru ? 'стр.' : 'page'} ${source.page}` : ''}{source.quotes.map(quote => <q key={quote}>{quote}</q>)}</p>)}</div>}
      {section === 'agents' && run && <div className="run"><strong>{ru ? 'Задача агента' : 'Agent run'} · {ru ? ({ awaiting_approval: 'Ожидает подтверждения', completed: 'Завершена', rejected: 'Отклонена', failed: 'Ошибка' } as Record<string, string>)[run.status] || run.status : run.status}</strong><p>{agentText(run.approval?.plan || run.result || run.error)}</p><ol className="agent-steps" aria-label={ru ? 'Выполненные этапы' : 'Completed agent stages'}>{(run.events || []).map((stage, index) => <li key={`${stage}-${index}`}>{ru ? ({ router: 'Маршрутизация', planner: 'Планирование', approval: 'Подтверждение', rag: 'Поиск по документам', classification: 'Классификация', tool: 'Инструмент', reviewer: 'Проверка', rejected: 'Отклонение' } as Record<string, string>)[stage] || stage : stage}</li>)}</ol>{run.status === 'awaiting_approval' && <div className="action-row"><button disabled={busy} onClick={() => void approve(true)}>{ru ? 'Подтвердить' : 'Approve'}</button><button disabled={busy} onClick={() => void approve(false)}>{ru ? 'Отклонить' : 'Reject'}</button></div>}</div>}
    </>}
    {error && <p className="error" role="alert">{ru ? 'Ошибка запроса' : 'Request error'}: {ru ? ({ 'HTTP 401': 'требуется авторизация', 'HTTP 403': 'доступ запрещён', 'HTTP 404': 'объект не найден', 'HTTP 409': 'документ уже существует или операция занята', 'HTTP 413': 'файл слишком велик', 'HTTP 429': 'слишком много запросов', 'HTTP 503': 'сервис недоступен', 'Streaming failed': 'ошибка генерации', 'Stream ended unexpectedly': 'генерация прервана' } as Record<string, string>)[error] || 'операция не выполнена' : error === 'HTTP 409' ? 'Document already exists or operation is busy' : error}</p>}
  </div>
}
