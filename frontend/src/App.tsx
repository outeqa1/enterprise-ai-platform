import { useEffect, useState } from 'react'
import './App.css'
import { Workspace } from './Workspace'
import { request } from './api'

type Language = 'en' | 'ru'
type Section = 'chat' | 'documents' | 'rag' | 'classification' | 'agents'

const labels = {
  en: { workspace: 'WORKSPACE', chat: 'AI chat', documents: 'Documents', rag: 'Document Q&A', classification: 'Classification', agents: 'Agents', welcome: 'Your knowledge, connected.', subtitle: 'Explore your documents and work with local AI in one place.', placeholder: 'Ask a question...', send: 'Send', light: 'Light theme', dark: 'Dark theme', language: 'Change language', demo: 'Interface preview', notice: 'Backend integration is coming in the next sub-stage.', title: 'A workspace for your knowledge', description: 'Chat with your local model, search documents with citations, and follow agent activity.', secure: 'Local-first workspace', empty: 'No activity yet', chatHelp: 'Start a conversation with your local assistant.', documentsHelp: 'Upload and manage the documents in your workspace.', ragHelp: 'Ask questions and explore the sources behind each answer.', classificationHelp: 'Classify business documents in English or Russian.', agentsHelp: 'Follow agent runs and review actions that need your approval.', next: 'Backend integration pending' },
  ru: { workspace: 'РАБОЧАЯ ОБЛАСТЬ', chat: 'AI-чат', documents: 'Документы', rag: 'Вопросы к документам', classification: 'Классификация', agents: 'Агенты', welcome: 'Знания в одном месте.', subtitle: 'Работайте с документами и локальным AI в едином пространстве.', placeholder: 'Задайте вопрос...', send: 'Отправить', light: 'Светлая тема', dark: 'Тёмная тема', language: 'Сменить язык', demo: 'Предпросмотр интерфейса', notice: 'Подключение к серверу будет добавлено на следующем подэтапе.', title: 'Рабочее пространство для знаний', description: 'Общайтесь с локальной моделью, ищите документы с источниками и следите за агентами.', secure: 'Локальная рабочая среда', empty: 'Пока нет активности', chatHelp: 'Начните разговор с локальным ассистентом.', documentsHelp: 'Загружайте документы и управляйте ими.', ragHelp: 'Задавайте вопросы и изучайте источники ответов.', classificationHelp: 'Классифицируйте документы на английском и русском.', agentsHelp: 'Следите за работой агентов и подтверждайте их действия.', next: 'Ожидается подключение к серверу' },
} satisfies Record<Language, Record<string, string>>

const sections: { id: Section; icon: string }[] = [
  { id: 'chat', icon: '◈' }, { id: 'documents', icon: '▤' }, { id: 'rag', icon: '⌕' },
  { id: 'classification', icon: '◇' }, { id: 'agents', icon: '⠿' },
]

function App() {
  const [language, setLanguage] = useState<Language>(() => localStorage.getItem('ui-language') === 'ru' ? 'ru' : 'en')
  const [section, setSection] = useState<Section>('chat')
  const [dark, setDark] = useState(() => localStorage.getItem('ui-theme') === 'dark')
  const [tokenDraft, setTokenDraft] = useState('')
  const [token, setToken] = useState('')
  const [sessionVersion, setSessionVersion] = useState(0)
  const [authError, setAuthError] = useState(false)
  useEffect(() => { localStorage.setItem('ui-language', language) }, [language])
  useEffect(() => { localStorage.setItem('ui-theme', dark ? 'dark' : 'light') }, [dark])
  useEffect(() => { void request('/auth/session', '').then(() => setToken('cookie-session')).catch(() => {}) }, [])
  const t = labels[language]
  const help = { chat: t.chatHelp, documents: t.documentsHelp, rag: t.ragHelp, classification: t.classificationHelp, agents: t.agentsHelp }
  return <div className={`app ${dark ? 'dark' : ''}`}>
    <aside className="sidebar"><div className="brand"><span className="brand-mark">✳</span><span>enterprise<span className="brand-accent">.ai</span><small>PLATFORM</small></span></div>
      <div className="workspace-label">{t.workspace}</div><nav aria-label={t.workspace}>{sections.map(({ id, icon }) => <button key={id} className={`nav-item ${section === id ? 'active' : ''}`} onClick={() => setSection(id)} aria-current={section === id ? 'page' : undefined}><span className="nav-icon" aria-hidden="true">{icon}</span>{t[id]}</button>)}</nav>
      <div className="sidebar-bottom"><div className="status"><i />{t.secure}</div><p>AI WORKSPACE <span> / 01</span></p></div></aside>
    <main><header className="topbar"><div className="breadcrumb">{language === 'en' ? 'Workspace' : 'Рабочая область'} <span>/</span> <strong>{t[section]}</strong></div><div className="controls"><button onClick={() => setLanguage(language === 'en' ? 'ru' : 'en')} aria-label={t.language}>{language.toUpperCase()} ⌄</button><button onClick={() => setDark(!dark)} aria-label={dark ? t.light : t.dark}>{dark ? '☀' : '☾'}</button><span className="avatar">AI</span></div></header>
      <div className="content"><div className="eyebrow"><span /> {t.secure}</div><h1>{section === 'chat' ? t.welcome : t[section]}</h1><p className="intro">{section === 'chat' ? t.subtitle : help[section]}</p>
        <form className="token-form" onSubmit={event => { event.preventDefault(); void request('/auth/login', tokenDraft, { method: 'POST' }).then(() => { setToken('cookie-session'); setTokenDraft(''); setAuthError(false); setSessionVersion(value => value + 1) }).catch(() => { setToken(''); setAuthError(true); setSessionVersion(value => value + 1) }) }}><label htmlFor="access-token">{language === 'en' ? 'Access token' : 'Токен доступа'}</label><input id="access-token" type="password" autoComplete="off" value={tokenDraft} onChange={event => setTokenDraft(event.target.value)} /><button>{language === 'en' ? 'Set token' : 'Установить токен'}</button><button type="button" onClick={() => { void request('/auth/logout', '', { method: 'POST' }).finally(() => { setToken(''); setTokenDraft(''); setAuthError(false); setSessionVersion(value => value + 1) }) }}>{language === 'en' ? 'Log out' : 'Выйти'}</button><span role="status">{token ? (language === 'en' ? 'Authenticated' : 'Авторизация успешна') : authError ? (language === 'en' ? 'Authentication failed' : 'Ошибка авторизации') : ''}</span></form>
        <div className="layout"><section className="panel main-panel"><div className="panel-header"><div><span className="panel-symbol">✳</span><strong>{t[section]}</strong></div><span className="badge">{t.secure}</span></div><Workspace key={sessionVersion} section={section} language={language} token={token} /></section>
        <aside className="info"><div className="info-top">✳ <span>ENTERPRISE AI</span></div><h3>{t.title}</h3><p>{t.description}</p><div className="info-line" /><div className="feature"><span>01</span> {t.documents}</div><div className="feature"><span>02</span> {t.rag}</div><div className="feature"><span>03</span> {t.agents}</div></aside></div>
      </div></main></div>
}

export default App
