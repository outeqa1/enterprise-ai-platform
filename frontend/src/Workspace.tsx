import DemoExamples from './DemoExamples'
import { useCallback, useEffect, useRef, useState, type FormEvent } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'
import 'katex/dist/katex.min.css'
import { RateLimitError, jsonBody, request, streamChat, type AgentRun, type DocumentItem, type Source } from './api'

type Section = 'chat' | 'documents' | 'rag' | 'classification' | 'agents'
type Props = { section: Section; language: 'en' | 'ru'; token: string }
type ChatModal = { kind: 'rename' | 'delete'; id: string; title: string }

function ChatDialog({ modal, ru, busy, close, confirm, heading, description }: { heading?: string; description?: string; modal: ChatModal; ru: boolean; busy: boolean; close: () => void; confirm: (value: string) => void }) {
  const [value, setValue] = useState(modal.title)
  const dialog = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const previous = document.activeElement as HTMLElement | null
    dialog.current?.querySelector<HTMLElement>(modal.kind === 'rename' ? 'input' : 'button')?.focus()
    return () => previous?.focus()
  }, [modal.kind])
  return <div className="modal-backdrop" onMouseDown={event => { if (event.target === event.currentTarget && !busy) close() }}>
    <div className="chat-modal" ref={dialog} role="dialog" aria-modal="true" aria-labelledby="chat-dialog-title" onKeyDown={event => {
      if (event.key === 'Escape' && !busy) { event.preventDefault(); close() }
      if (event.key === 'Tab') {
        const items = [...(dialog.current?.querySelectorAll<HTMLElement>('input:not(:disabled), button:not(:disabled)') || [])]
        if (items.length && event.shiftKey && document.activeElement === items[0]) { event.preventDefault(); items[items.length - 1].focus() }
        else if (items.length && !event.shiftKey && document.activeElement === items[items.length - 1]) { event.preventDefault(); items[0].focus() }
      }
    }}>
      <h2 id="chat-dialog-title">{heading ?? (modal.kind === 'rename' ? (ru ? 'Переименовать диалог' : 'Rename conversation') : (ru ? 'Удалить диалог?' : 'Delete conversation?'))}</h2>
      <p>{description ?? (modal.kind === 'delete' ? (ru ? `Диалог «${modal.title}» и его сообщения будут удалены.` : `“${modal.title}” and its messages will be deleted.`) : (ru ? 'Введите новое название диалога.' : 'Enter a new conversation title.'))}</p>
      <form onSubmit={event => { event.preventDefault(); if (!busy && (modal.kind === 'delete' || value.trim())) confirm(value.trim()) }}>
        {modal.kind === 'rename' && <><label htmlFor="chat-title">{ru ? 'Название' : 'Title'}</label><input id="chat-title" value={value} maxLength={200} required onChange={event => setValue(event.target.value)} /></>}
        <div className="modal-actions"><button type="button" disabled={busy} onClick={close}>{ru ? 'Отмена' : 'Cancel'}</button><button type="submit" disabled={busy || (modal.kind === 'rename' && !value.trim())}>{modal.kind === 'rename' ? (ru ? 'Сохранить' : 'Save') : (ru ? 'Удалить' : 'Delete')}</button></div>
      </form>
    </div>
  </div>
}

export function Workspace({ section, language, token }: Props) {
  const ru = language === 'ru'
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  const [answers, setAnswers] = useState<Partial<Record<Section, string>>>({})
  const answer = answers[section] || ''
  const setAnswer = (value: string) => setAnswers(previous => ({ ...previous, [section]: value }))
  const [messages, setMessages] = useState<{ role: 'user' | 'assistant'; text: string }[]>([])
  const [chats, setChats] = useState<{ id: string; title: string }[]>([])
  const [chatId, setChatId] = useState('')
  const draftKey = section === 'chat' ? `chat:${chatId || 'new'}` : section
  const text = drafts[draftKey] || ''
  const setText = (value: string) => setDrafts(previous => ({ ...previous, [draftKey]: value }))
  const abort = useRef<AbortController | null>(null)
  const lastMessage = useRef<HTMLDivElement | null>(null)
  const [thinking, setThinking] = useState(false)
  const [sectionSources, setSectionSources] = useState<Partial<Record<Section, Source[]>>>({})
  const sources = sectionSources[section] || []
  const setSources = (value: Source[]) => setSectionSources(previous => ({ ...previous, [section]: value }))
  const [documents, setDocuments] = useState<DocumentItem[]>([])
  const [documentsLoaded, setDocumentsLoaded] = useState(false)
  const [editing, setEditing] = useState<DocumentItem | null>(null)
  const [run, setRun] = useState<AgentRun | null>(null)
  const [busy, setBusy] = useState(false)
  const [errors, setErrors] = useState<Partial<Record<Section, string>>>({})
  const error = errors[section] || ''
  const setError = (value: string) => setErrors(previous => ({ ...previous, [section]: value }))
  const [file, setFile] = useState<File | null>(null)
  const [dragging, setDragging] = useState(false)
  const [notices, setNotices] = useState<Partial<Record<Section, string>>>({})
  const notice = notices[section] || ''
  const setNotice = (value: string) => setNotices(previous => ({ ...previous, [section]: value }))
  const [modal, setModal] = useState<ChatModal | null>(null)
  const [selected, setSelected] = useState<string[]>([])
  const [deletion, setDeletion] = useState<{ ids: string[]; kind: 'single' | 'bulk' | 'demo'; title: string } | null>(null)
  const [demoCount, setDemoCount] = useState<number | null>(null)
  const [offset, setOffset] = useState(0)
  const [hasMore, setHasMore] = useState(false)
  const [loading, setLoading] = useState(false)
  const revision = useRef(0)
  const actionLock = useRef(false)
  const requiresToken = true

  useEffect(() => {
    if (!token || section !== 'chat') return
    void request<{ id: string; title: string }[]>('/conversations', token).then(setChats).catch(() => {})
  }, [token, section])

  useEffect(() => { if (section === 'chat') lastMessage.current?.scrollIntoView?.({ behavior: 'smooth' }) }, [messages, section])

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
    if (actionLock.current) return
    actionLock.current = true
    setBusy(true); setError('')
    try { await action() } catch (cause) { setNotice(''); setError(cause instanceof Error ? cause.message : 'Request failed') } finally { actionLock.current = false; setBusy(false) }
  }
  const list = useCallback(async (signal?: AbortSignal) => {
    const version = ++revision.current
    setLoading(true)
    try {
      const result = await request<{ items: DocumentItem[]; demo_count: number; has_more: boolean }>(`/documents/library?offset=${offset}`, token, { signal })
      if (signal?.aborted || version !== revision.current) return
      setDocuments(result.items); setSelected([]); setDemoCount(result.demo_count)
      setHasMore(result.has_more); setDocumentsLoaded(true)
      if (!result.items.length && offset) setOffset(Math.max(0, offset - 100))
    } finally {
      if (version === revision.current) setLoading(false)
    }
  }, [offset, token])

  useEffect(() => {
    if (!token || section !== 'documents') return
    const controller = new AbortController()
    void Promise.resolve().then(() => controller.signal.aborted ? undefined : list(controller.signal)).catch((cause: Error) => {
      if (!controller.signal.aborted) setErrors(previous => ({ ...previous, documents: cause.message }))
    })
    return () => controller.abort()
  }, [list, section, token])
  async function submit(event: FormEvent) {
    event.preventDefault()
    if (!text.trim()) return
    await runAction(async () => {
      setAnswer(''); setSources([]); setNotice('')
      if (section === 'chat') {
        const activeChat = chatId || await createChat()
        const controller = new AbortController()
        abort.current = controller
        setMessages(previous => [...previous, { role: 'user', text }, { role: 'assistant', text: '' }])
        try {
          await streamChat(text, token, part => setMessages(previous => previous.map((message, index) => index === previous.length - 1 ? { ...message, text: message.text + part } : message)), activeChat, thinking, controller.signal)
          setText('')
          setChats(await request<{ id: string; title: string }[]>('/conversations', token))
        } catch (cause) {
          if (!controller.signal.aborted) throw cause
          setMessages(await request<{ role: 'user' | 'assistant'; text: string }[]>(`/conversations/${activeChat}/messages`, token))
          setNotice(ru ? 'Генерация остановлена.' : 'Generation stopped.')
        } finally { abort.current = null }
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
      let uploaded: { document_id: string }
      try { uploaded = await request<{ document_id: string }>('/rag/documents', token, { method: 'POST', body }) }
      catch (cause) { if (cause instanceof Error && cause.message === 'HTTP 409') throw new Error('Document already exists'); throw cause }
      setNotice(ru ? 'Документ загружен; выполняется индексация…' : 'Document uploaded; indexing…')
      await request(`/rag/documents/${uploaded.document_id}/index`, token, jsonBody({}))
      setFile(null); await list(); setNotice(ru ? 'Документ загружен и проиндексирован.' : 'Document uploaded and indexed.')
    })
  }
  async function confirmRemoval() {
    if (!deletion) return
    await runAction(async () => {
      setDeletion(null)
      setNotice(ru ? 'Удаление документов…' : 'Deleting documents…')
      try {
        if (deletion.kind === 'demo') {
          const result = await request<{ removed: number }>('/demo/workspace', token, { method: 'DELETE' })
          setNotice(ru ? `Демонстрационных документов удалено: ${result.removed}.` : `Demo documents removed: ${result.removed}.`)
        } else {
          if (deletion.kind === 'single') await request(`/documents/${deletion.ids[0]}`, token, { method: 'DELETE' })
          else await request('/documents/bulk-delete', token, jsonBody({ ids: deletion.ids }))
          setNotice(ru ? 'Выбранные документы удалены.' : 'Selected documents deleted.')
        }
        setEditing(null)
      } catch (cause) {
        if (!(cause instanceof RateLimitError)) await list()
        throw cause
      }
      await list()
    })
  }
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
    {requiresToken && !token && <p className="notice">{ru ? 'Откройте аккаунт вверху страницы, чтобы войти.' : 'Open your account above to sign in.'}</p>}
    {section === 'chat' && <aside className="chat-history" aria-label={ru ? 'История диалогов' : 'Chat history'}><div className="chat-history-header"><div><span className="history-eyebrow">{ru ? 'ВАШЕ ПРОСТРАНСТВО' : 'YOUR WORKSPACE'}</span><strong>{ru ? 'Диалоги' : 'Chats'}</strong></div><button className="new-chat-button" aria-label={ru ? 'Новый чат' : 'New chat'} title={ru ? 'Новый чат' : 'New chat'} disabled={!token || busy} onClick={() => void runAction(async () => { await createChat() })}>＋</button></div><ul>{chats.map(chat => <li key={chat.id}><button className="chat-title" title={chat.title} aria-current={chat.id === chatId ? 'true' : undefined} disabled={busy} onClick={() => void runAction(() => selectChat(chat.id))}><span className="chat-item-icon" aria-hidden="true">◌</span><span>{chat.title}</span></button><button className="chat-icon-button" disabled={busy} aria-label={`${ru ? 'Переименовать' : 'Rename'} ${chat.title}`} onClick={() => setModal({ kind: 'rename', ...chat })}>✎</button><button className="chat-icon-button" disabled={busy} aria-label={`${ru ? 'Удалить' : 'Delete'} ${chat.title}`} onClick={() => setModal({ kind: 'delete', ...chat })}>×</button></li>)}</ul>{chats.length === 0 && <div className="history-empty"><span aria-hidden="true">◌</span><p>{ru ? 'Здесь появятся ваши диалоги' : 'Your conversations will appear here'}</p></div>}</aside>}
    {section === 'chat' && modal && <ChatDialog modal={modal} ru={ru} busy={busy} close={() => setModal(null)} confirm={value => void runAction(async () => { if (modal.kind === 'rename') { const updated = await request<{ id: string; title: string }>(`/conversations/${modal.id}`, token, { ...jsonBody({ title: value }), method: 'PATCH' }); setChats(previous => previous.map(item => item.id === modal.id ? updated : item)) } else { await request(`/conversations/${modal.id}`, token, { method: 'DELETE' }); setChats(previous => previous.filter(item => item.id !== modal.id)); if (modal.id === chatId) await selectChat('') } setModal(null) })} />}
    {section === 'chat' && <div className={`thinking-control ${thinking ? 'is-active' : ''}`}>
      <span className="thinking-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinecap="round" strokeLinejoin="round"><path d="M12 5a3.2 3.2 0 0 0-6.1 1.5 3.5 3.5 0 0 0-1 6.7 3.6 3.6 0 0 0 3.4 5.3A3 3 0 0 0 12 20M12 5a3.2 3.2 0 0 1 6.1 1.5 3.5 3.5 0 0 1 1 6.7 3.6 3.6 0 0 1-3.4 5.3A3 3 0 0 1 12 20V5Z"/><path d="M8 9a2.5 2.5 0 0 0 2 2.5M6.5 14a3 3 0 0 1 3-1M16 9a2.5 2.5 0 0 1-2 2.5M17.5 14a3 3 0 0 0-3-1"/></svg></span>
      <span className="thinking-copy"><span className="thinking-title" id="thinking-label">{ru ? 'Режим размышления' : 'Thinking mode'}</span><span id="thinking-description" className="thinking-description">{thinking ? (ru ? 'Более подробное обдумывание ответа' : 'More deliberate responses') : (ru ? 'Быстрые ответы без размышлений' : 'Faster responses without extended reasoning')}</span></span>
      <label className="thinking-switch"><input type="checkbox" role="switch" aria-labelledby="thinking-label" aria-describedby="thinking-description" checked={thinking} disabled={busy} onChange={event => setThinking(event.target.checked)} /><span className="thinking-track" aria-hidden="true"><span /></span></label>
    </div>}
    {section === 'chat' && notice && <p className="notice" role="status">{notice}</p>}
    {section === 'chat' && busy && <p className="notice" role="status">{ru ? 'Генерация ответа…' : 'Generating response…'}</p>}
    {section === 'documents' ? <>
      <section className="orion-block" aria-labelledby="orion-title">
        <h3 id="orion-title"><span aria-hidden="true">▤</span> Orion Technologies</h3>
        <p>{ru ? '20 демонстрационных документов о вымышленной компании. Удаление демонабора сохраняет ваши личные документы.' : 'Explore 20 sample documents from a fictional company. Removing the demo keeps your personal documents.'}</p>
        <p>{demoCount !== null ? (ru ? `Загружено: ${demoCount} из 20` : `Loaded: ${demoCount} of 20`) : (ru ? 'Статус загрузки неизвестен' : 'Load status unavailable')}</p>
        <div className="action-row">
        <button disabled={!token || busy} onClick={() => void runAction(async () => { setNotice(ru ? 'Загрузка демонстрационных документов…' : 'Loading demo documents…'); const result = await request<{ imported: number; indexed: number; skipped_personal_duplicates: number }>('/demo/workspace', token, { method: 'POST' }); await list(); setNotice(ru ? `Добавлено: ${result.imported}; индексировано: ${result.indexed}; совпадений с личными документами: ${result.skipped_personal_duplicates}.` : `Imported: ${result.imported}; indexed: ${result.indexed}; personal duplicates skipped: ${result.skipped_personal_duplicates}.`) })}>{ru ? 'Загрузить демо Orion' : 'Load Demo Workspace'}</button>
        <button disabled={!token || busy || !demoCount} onClick={() => setDeletion({ ids: [], kind: 'demo', title: 'Orion Technologies' })}>{ru ? 'Удалить демо' : 'Remove demo'}</button>
      </div>
      </section>
      <div className="documents-header"><div><span className="section-eyebrow">{ru ? 'БИБЛИОТЕКА' : 'YOUR LIBRARY'}</span><h2>{ru ? 'Документы' : 'Documents'}</h2><p>{ru ? 'Добавьте файлы в свою базу знаний.' : 'Add files to your knowledge base.'}</p></div><button className="refresh-button" disabled={!token || busy || loading} onClick={() => void runAction(list)}><span aria-hidden="true">↻</span> {ru ? 'Обновить список' : 'Refresh list'}</button></div>
      <label className={`upload-zone ${dragging ? 'is-dragging' : ''} ${file ? 'has-file' : ''}`} onDragEnter={event => { event.preventDefault(); if (!busy) setDragging(true) }} onDragOver={event => { event.preventDefault(); if (!busy) event.dataTransfer.dropEffect = 'copy' }} onDragLeave={event => { if (!event.currentTarget.contains(event.relatedTarget as Node | null)) setDragging(false) }} onDrop={event => { event.preventDefault(); setDragging(false); if (!busy) setFile(event.dataTransfer.files?.[0] ?? null) }}>
        <input className="file-input" aria-label={ru ? 'Файл' : 'File'} type="file" accept=".pdf,.docx,.txt,.md" disabled={busy} onChange={event => { setFile(event.target.files?.[0] ?? null); event.currentTarget.value = '' }} />
        <span className="upload-icon" aria-hidden="true"><svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round"><path d="M12 16V4m-4 4 4-4 4 4"/><path d="M5 15v3a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-3"/></svg></span>
        <strong>{file ? file.name : (ru ? 'Перетащите файл сюда' : 'Drop your file here')}</strong>
        <span>{file ? (ru ? 'Файл выбран · нажмите, чтобы заменить' : 'File selected · click to replace') : (ru ? 'или нажмите, чтобы выбрать файл' : 'or click to browse files')}</span>
        <small>PDF · DOCX · TXT · Markdown</small>
      </label>
      <div className="upload-actions"><span>{ru ? 'До 5 МБ на файл' : 'Up to 5 MB per file'}</span><button className="upload-submit" disabled={!token || !file || busy} onClick={() => void upload()}>{ru ? 'Загрузить и индексировать' : 'Upload and index'} <span aria-hidden="true">↗</span></button></div>
      {(!token || !file || busy) && <p className="notice">{busy ? (ru ? 'Дождитесь завершения операции.' : 'Wait for the current operation.') : !token ? (ru ? 'Для загрузки требуется авторизация.' : 'Sign in to upload.') : (ru ? 'Выберите файл для загрузки.' : 'Select a file to upload.')}</p>}
      {notice && <p role="status">{notice}</p>}
      {documents.length === 0 && <div className="document-empty"><span aria-hidden="true">▤</span><strong>{documentsLoaded ? (ru ? 'Документов пока нет' : 'No documents yet') : (ru ? 'Ваша библиотека' : 'Your library')}</strong><p>{documentsLoaded ? (ru ? 'Загрузите первый файл, чтобы начать работу.' : 'Upload your first file to get started.') : (ru ? 'Обновите список, чтобы увидеть свои документы.' : 'Refresh the list to see your documents.')}</p></div>}
      {(loading || busy) && <p className="library-progress" role="status">{ru ? 'Выполняется операция…' : 'Operation in progress…'}</p>}
      {documents.length > 0 && <div className="library-tools">
        <label><input type="checkbox" checked={selected.length === documents.length} disabled={busy || loading} onChange={event => setSelected(event.target.checked ? documents.map(doc => doc.id) : [])} />{ru ? 'Выбрать все на странице' : 'Select all on page'}</label>
        <span>{ru ? 'Выбрано' : 'Selected'}: {selected.length}</span>
        <button disabled={!selected.length || busy || loading} onClick={() => setDeletion({ kind: 'bulk', ids: [...selected], title: String(selected.length) })}>{ru ? 'Удалить выбранные' : 'Delete selected'}</button>
      </div>}
      {deletion && <ChatDialog modal={{ kind: 'delete', id: '', title: deletion.title }} ru={ru} busy={busy} close={() => setDeletion(null)} confirm={() => void confirmRemoval()}
        heading={deletion.kind === 'demo' ? (ru ? 'Удалить демонабор Orion?' : 'Remove Orion demo?') : (ru ? 'Подтвердить удаление' : 'Confirm deletion')}
        description={deletion.kind === 'demo' ? (ru ? 'Личные документы останутся в библиотеке.' : 'Your personal documents will stay in the library.') : deletion.kind === 'single' ? deletion.title : (ru ? `Документов для удаления: ${deletion.ids.length}` : `Documents to delete: ${deletion.ids.length}`)} />}
      <ul className="documents">{documents.map(doc => <li key={doc.id}><span><input type="checkbox" aria-label={`${ru ? 'Выбрать' : 'Select'} ${doc.title}`} disabled={busy || loading} checked={selected.includes(doc.id)} onChange={event => setSelected(event.target.checked ? [...selected, doc.id] : selected.filter(id => id !== doc.id))} /> <strong>{doc.title}</strong> · {({ indexed: ru ? 'Проиндексирован' : 'Indexed', not_indexed: ru ? 'Не проиндексирован' : 'Not indexed', stale: ru ? 'Нужна переиндексация' : 'Reindex required' } as Record<string, string>)[doc.status] || (ru ? 'Статус неизвестен' : 'Status unknown')}</span><span className="action-row"><button disabled={busy} onClick={() => void reindex(doc.id)}>{ru ? 'Индексировать' : 'Index'}</button><button disabled={busy} onClick={() => setEditing(doc)}>{ru ? 'Изменить' : 'Edit'}</button><button disabled={busy} onClick={() => setDeletion({ kind: 'single', ids: [doc.id], title: doc.title })}>{ru ? 'Удалить' : 'Delete'}</button></span></li>)}</ul>
      {(hasMore || offset > 0) && <div className="action-row"><button disabled={busy || loading || !offset} onClick={() => setOffset(offset - 100)}>{ru ? 'Назад' : 'Previous'}</button><button disabled={busy || loading || !hasMore} onClick={() => setOffset(offset + 100)}>{ru ? 'Далее' : 'Next'}</button></div>}
      {editing && <form onSubmit={event => void saveEdit(event)}><label htmlFor="edit-title">{ru ? 'Название' : 'Title'}</label><input id="edit-title" value={editing.title} maxLength={255} required onChange={event => setEditing({ ...editing, title: event.target.value })} /><label htmlFor="edit-content">{ru ? 'Содержимое' : 'Content'}</label><textarea id="edit-content" value={editing.content} maxLength={200000} required onChange={event => setEditing({ ...editing, content: event.target.value })} /><p className="notice">{ru ? 'После сохранения повторно индексируйте документ для поиска.' : 'After saving, reindex the document to make it searchable.'}</p><div className="action-row"><button disabled={busy}>{ru ? 'Сохранить' : 'Save'}</button><button type="button" onClick={() => setEditing(null)}>{ru ? 'Отмена' : 'Cancel'}</button></div></form>}
    </> : <>
      <DemoExamples section={section} ru={ru} busy={busy} onSelect={setText} />
      <form onSubmit={event => void submit(event)}><label htmlFor="workspace-input">{section === 'classification' ? (ru ? 'Текст документа' : 'Document text') : (ru ? 'Сообщение' : 'Message')}</label><textarea id="workspace-input" value={text} onChange={event => setText(event.target.value)} maxLength={section === 'classification' ? 20000 : 2000} placeholder={ru ? 'Введите текст...' : 'Enter text...'} /><button disabled={busy || !text.trim() || (requiresToken && !token)}>{busy ? (ru ? 'Выполняется…' : 'Working…') : (ru ? 'Отправить' : 'Send')} ↗</button></form>
      {section === 'chat' && messages.map((message, index) => <div className="answer" aria-live={message.role === 'assistant' ? 'polite' : undefined} key={index}><strong>{message.role === 'user' ? (ru ? 'Вы' : 'You') : (ru ? 'Ассистент' : 'Assistant')}</strong><ReactMarkdown remarkPlugins={[remarkGfm, remarkMath]} rehypePlugins={[[rehypeKatex, { trust: false, strict: 'warn' }]]}>{message.text}</ReactMarkdown>{message.role === 'assistant' && message.text && <button type="button" onClick={() => void navigator.clipboard.writeText(message.text)}>{ru ? 'Копировать' : 'Copy'}</button>}</div>)}
      {section === 'chat' && <div ref={lastMessage} />}
      {section === 'chat' && busy && <button type="button" onClick={() => abort.current?.abort()}>{ru ? 'Остановить генерацию' : 'Stop generation'}</button>}
      {answer && <div className="answer" aria-live="polite"><strong>{ru ? 'Ответ' : 'Answer'}</strong><ReactMarkdown remarkPlugins={[remarkGfm, remarkMath]} rehypePlugins={[[rehypeKatex, { trust: false }]]}>{ru ? ({ finance: 'Финансы', hr: 'Кадры', it: 'ИТ', 'Insufficient context to answer.': 'Недостаточно данных для ответа.', 'Insufficient verifiable citations in the generated answer.': 'В ответе недостаточно проверяемых цитат.' } as Record<string, string>)[answer] || answer : answer}</ReactMarkdown><button type="button" onClick={() => void navigator.clipboard.writeText(answer)}>{ru ? 'Копировать' : 'Copy'}</button></div>}
      {sources.length > 0 && <div className="sources"><strong>{ru ? 'Источники' : 'Sources'}</strong>{sources.map(source => <p key={source.reference}>[{source.reference}] {source.title}{source.page !== null ? ` · ${ru ? 'стр.' : 'page'} ${source.page}` : ''}{source.quotes.map(quote => <q key={quote}>{quote}</q>)}</p>)}</div>}
      {section === 'agents' && (run?.sources?.length || 0) > 0 && <div className="sources"><strong>{ru ? 'Источники' : 'Sources'}</strong>{run?.sources?.map(source => <p key={source.reference}>[{source.reference}] {source.title}{source.page !== null ? ` · ${ru ? 'стр.' : 'page'} ${source.page}` : ''}{source.quotes.map(quote => <q key={quote}>{quote}</q>)}</p>)}</div>}
      {section === 'agents' && run && <div className="run"><strong>{ru ? 'Задача агента' : 'Agent run'} · {ru ? ({ awaiting_approval: 'Ожидает подтверждения', completed: 'Завершена', rejected: 'Отклонена', failed: 'Ошибка' } as Record<string, string>)[run.status] || run.status : run.status}</strong><p>{agentText(run.approval?.plan || run.result || run.error)}</p><ol className="agent-steps" aria-label={ru ? 'Выполненные этапы' : 'Completed agent stages'}>{(run.events || []).map((stage, index) => <li key={`${stage}-${index}`}>{ru ? ({ router: 'Маршрутизация', planner: 'Планирование', approval: 'Подтверждение', rag: 'Поиск по документам', classification: 'Классификация', tool: 'Инструмент', reviewer: 'Проверка', rejected: 'Отклонение' } as Record<string, string>)[stage] || stage : stage}</li>)}</ol>{run.status === 'awaiting_approval' && <div className="action-row"><button disabled={busy} onClick={() => void approve(true)}>{ru ? 'Подтвердить' : 'Approve'}</button><button disabled={busy} onClick={() => void approve(false)}>{ru ? 'Отклонить' : 'Reject'}</button></div>}</div>}
    </>}
    {error && <p className="error" role="alert">{ru ? 'Ошибка запроса' : 'Request error'}: {error.startsWith('HTTP 429 ') ? (ru ? `Слишком много запросов. Повторите через ${error.slice(9)} с.` : `Too many requests. Retry in ${error.slice(9)} seconds.`) : ru ? ({ 'Documents removed; search index synchronization pending': 'документы удалены; требуется синхронизация поискового индекса', 'Document already exists': 'этот документ уже загружен', 'HTTP 401': 'требуется авторизация', 'HTTP 403': 'доступ запрещён', 'HTTP 404': 'объект не найден', 'HTTP 409': 'операция занята', 'HTTP 413': 'файл слишком велик', 'HTTP 429': 'слишком много запросов', 'HTTP 503': 'сервис недоступен', 'Streaming failed': 'ошибка генерации', 'Stream ended unexpectedly': 'генерация прервана' } as Record<string, string>)[error] || 'операция не выполнена' : error}</p>}
  </div>
}
