import { createContext, useContext, useEffect, useRef, useState } from 'react'
import { BrowserRouter, Navigate, NavLink, Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import {
  ArrowRight, ChevronRight, FileText,
  House, Search, Settings as SettingsIcon, SlidersHorizontal, Upload, Video, X,
  Trash2, Files, Image as ImageIcon, Camera, HeartPulse,
} from 'lucide-react'
import './App.css'
import HealthMap, { ModelStage, ModelCredit } from './HealthMap'
import type { View } from './modelView'
import type { Report } from './types'
import { ReviewPage, SummaryPage, PlayerPage, SignIn, Sample, startStory } from './Workflow'

import { request, send } from './api'

const defaults = {
  dark: false, rtl: false, highContrast: false, textSize: 16, reduceMotion: false,
  captions: true, name: 'Demo patient', language: 'English',
}
type Preferences = typeof defaults
const Settings = createContext<{
  preferences: Preferences
  update: (changes: Partial<Preferences>) => void
}>({ preferences: defaults, update: () => undefined })

function readPreferences(): Preferences {
  try {
    const data = JSON.parse(localStorage.getItem('medstory.preferences') ?? '{}')
    const result = { ...defaults }
    for (const key of Object.keys(defaults) as (keyof Preferences)[]) {
      if (typeof data[key] === typeof defaults[key]) Object.assign(result, { [key]: data[key] })
    }
    if (result.textSize < 14 || result.textSize > 20) result.textSize = 16
    if (!['English', 'Arabic', 'Both'].includes(result.language)) result.language = 'English'
    return result
  } catch {
    return defaults
  }
}

const MAX_FILE_BYTES = 10 * 1024 * 1024
const ACCEPTED_TYPES = new Set(['application/pdf', 'image/png', 'image/jpeg'])

function Logo() {
  return <NavLink to="/" className="brand" aria-label="MedStory home">
    <HeartPulse aria-hidden="true" /><span>MedStory</span>
  </NavLink>
}

function useReducedMotion() {
  const { preferences } = useContext(Settings)
  return preferences.reduceMotion || !!window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
}

function AnatomyHero({ showLink = true }: { showLink?: boolean }) {
  const reducedMotion = useReducedMotion()
  const [view, setView] = useState<View>({ angle: -.28, center: 0, zoom: 1.08, widthScale: 1.16 })
  return <div className="hero-anatomy">
    <ModelStage view={view} onView={setView} reducedMotion={reducedMotion} rotateOnClick />
    {showLink && <NavLink className="experience-link" to="/map">Health map<ArrowRight /></NavLink>}
  </div>
}

function Landing() {
  const navigate = useNavigate()
  return <main className="landing">
    <header className="landing-bar">
      <Logo />
      <NavLink className="experience-link" to="/app">My space<ArrowRight /></NavLink>
    </header>
    <section className="hero">
      <div className="hero-copy">
        <h1>Understand your health, one report at a time.</h1>
        <p>Upload a fictional report or describe symptoms. Your guest session is private.</p>
        <div className="hero-actions">
          <button className="btn btn-primary" onClick={() => navigate('/upload')}><Upload />Upload a report</button>
          <NavLink className="experience-link" to="/upload">Enter symptoms</NavLink>
          <NavLink className="experience-link" to="/review/demo">Try a sample<ArrowRight /></NavLink>
        </div>
      </div>
      <AnatomyHero />
      <ModelCredit />
    </section>
  </main>
}

function AppShell() {
  const { preferences } = useContext(Settings)
  const [user, setUser] = useState<string | null>()
  const [authError, setAuthError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    const signedOut = () => {
      if (import.meta.env.VITE_REQUIRE_LOGIN==='1') setUser(null)
      else window.location.replace('/app')
    }
    window.addEventListener('medstory-signin', signedOut)
    const authPath = '/api/auth/' + (import.meta.env.VITE_REQUIRE_LOGIN==='1' ? 'me' : 'guest')
    request<{username: string}>(authPath, { signal: controller.signal, method: authPath.endsWith('guest') ? 'POST' : 'GET' })
      .then(account => setUser(account.username))
      .catch(e => {
        if (!controller.signal.aborted) {
          setUser(null)
          if (!e.message.includes('Sign in')) setAuthError(e.message)
        }
      })
    return () => { controller.abort(); window.removeEventListener('medstory-signin', signedOut) }
  }, [])
  const location = useLocation()
  const reducedMotion = useReducedMotion()
  const currentReport = location.pathname.match(/^\/(?:review|generate|player|map)\/([^/]+)$/)?.[1]
  const mapPath = currentReport && currentReport !== 'demo' ? `/map/${currentReport}` : '/map'
  useEffect(() => {
    if (window.scrollY) window.scrollTo(0, 0)
  }, [location.pathname])

  if (user === undefined) return <main className="experience" role="status">Opening your workspace…</main>
  if (!user) return <><header className="landing-bar"><Logo /></header>
    {authError && <p role="alert">{authError}</p>}<SignIn onSuccess={name => {setUser(name); setAuthError('')}} /></>

  return <div className="app-shell">
    <header className="topbar">
      <Logo />
      <nav aria-label="Main navigation">
        <NavLink to="/app"><House /><span>Home</span></NavLink>
        <NavLink to="/reports"><Files /><span>Reports</span></NavLink>
        <NavLink to={mapPath}><SlidersHorizontal /><span>Health map</span></NavLink>
        <NavLink to="/stories"><Video /><span>Stories</span></NavLink>
        <NavLink to="/settings"><SettingsIcon /><span>Settings</span></NavLink>
        {import.meta.env.VITE_REQUIRE_LOGIN==='1' && <button className="experience-link" title={user} onClick={async () => {
          try { await request('/api/auth/logout', { method:'POST' }); setUser(null) }
          catch (e) { setAuthError(e instanceof Error ? e.message : 'Unable to sign out.') }
        }}>Sign out</button>}
      </nav>
    </header>
    {authError && <p role="alert">{authError}</p>}
    <Routes>
      <Route path="/app" element={<ReportsPage home />} />
      <Route path="/map/:id?" element={<HealthMap reducedMotion={reducedMotion} />} />
      <Route path="/upload" element={<UploadPage />} />
      <Route path="/review/demo" element={<Sample />} />
      <Route path="/review/:id" element={<ReviewPage />} />
      <Route path="/generate/:id" element={<SummaryPage />} />
      <Route path="/player/:id?" element={<PlayerPage captions={preferences.captions} />} />
      <Route path="/reports" element={<ReportsPage />} />
      <Route path="/stories" element={<ReportsPage summaries />} />
      <Route path="/accessibility" element={<SettingsPage />} />
      <Route path="/settings" element={<SettingsPage />} />
      <Route path="*" element={<Navigate to="/app" replace />} />
    </Routes>
  </div>
}

function FilePreview({ file }: { file: File }) {
  const image = useRef<HTMLImageElement>(null)
  useEffect(() => {
    if (!image.current || !URL.createObjectURL) return
    const url = URL.createObjectURL(file)
    image.current.src = url
    return () => URL.revokeObjectURL(url)
  }, [file])
  return <span className="file-icon">{file.type.startsWith('image/') ? <img ref={image} alt="" /> : <FileText />}</span>
}

function UploadPage() {
  const navigate = useNavigate()
  const [drag, setDrag] = useState(false)
  const [files, setFiles] = useState<File[]>([])
  const [uploaded, setUploaded] = useState(new Map<File, string>())
  const { preferences } = useContext(Settings)
  const [symptoms, setSymptoms] = useState('')
  const [language, setLanguage] = useState(preferences.language)
  const [sourceLanguage, setSourceLanguage] = useState('mixed')
  const [consent, setConsent] = useState(false)
  const [uploading, setUploading] = useState(false)
  const [current, setCurrent] = useState<File | null>(null)
  const [error, setError] = useState('')
  const input = useRef<HTMLInputElement>(null)
  const camera = useRef<HTMLInputElement>(null)

  const addFiles = (selected: FileList | File[]) => {
    if (uploading) return
    const incoming = Array.from(selected)
    const invalid = incoming.find(file => !ACCEPTED_TYPES.has(file.type) || file.size === 0 || file.size > MAX_FILE_BYTES)
    if (invalid) {
      setError(!ACCEPTED_TYPES.has(invalid.type) ? `${invalid.name}: choose a PDF, PNG, or JPEG file.` : `${invalid.name}: choose a non-empty file up to 10 MiB.`)
      return
    }
    setError('')
    setFiles(current => {
      const unique = new Map<string, File>()
      for (const file of [...current, ...incoming]) {
        const key = JSON.stringify([file.name, file.size, file.lastModified])
        if (!unique.has(key)) unique.set(key, file)
      }
      return Array.from(unique.values())
    })
  }

  const upload = async () => {
    if ((!files.length && !symptoms.trim()) || uploading || !consent) return
    setUploading(true)
    setError('')
    let currentFile = ''
    try {
      if (!files.length) {
        const result = await send<Report>('/api/symptoms', { text:symptoms, language })
        await startStory(result,navigate)
        return
      }
      let separate = false
      let single: Report | undefined
      const completed = new Map(uploaded)
      for (const file of files) {
        if (completed.has(file)) continue
        currentFile = file.name
        setCurrent(file)
        const body = new FormData()
        body.append('file', file)
        body.append('symptoms', symptoms)
        body.append('language', language)
        body.append('source_language', sourceLanguage)
        const result = await request<Report>('/api/reports/upload', { method: 'POST', body })
        single = result
        completed.set(file, result.id)
        separate = separate || !!result.noteId
        if (result.noteError) {setError(result.noteError); return}
        setUploaded(new Map(completed))
      }
      if (completed.size > 1 || separate) navigate('/reports', { state: { uploadedCount: completed.size } })
      else if (single) await startStory(single,navigate)
    } catch (reason) {
      setError(`${currentFile}: ${reason instanceof Error ? reason.message : 'Upload failed.'}`)
    } finally {
      setCurrent(null)
      setUploading(false)
    }
  }

  function chooseFiles(event: React.ChangeEvent<HTMLInputElement>) {
    if (event.target.files) addFiles(event.target.files)
    event.target.value = ''
  }

  return <main className="experience upload-experience">
    <header className="experience-header">
      <div><h1>Upload your medical story</h1><p>Choose a PDF or photo. Each file can be up to 10 MiB.</p></div>
    </header>
    <div className="upload-layout">
      <section className="upload-main">
        <div className={`drop-zone ${drag ? 'drag' : ''}`}
          onDragOver={event => { event.preventDefault(); setDrag(true) }}
          onDragLeave={() => setDrag(false)}
          onDrop={event => { event.preventDefault(); setDrag(false); addFiles(event.dataTransfer.files) }}>
          <input disabled={uploading} hidden ref={input} type="file" accept=".pdf,.png,.jpg,.jpeg" multiple
            aria-label="Choose medical report files" onChange={chooseFiles} />
          <input disabled={uploading} hidden ref={camera} type="file" accept="image/*" capture="environment"
            aria-label="Photograph a report" onChange={chooseFiles} />
          <Upload aria-hidden="true" />
          <h2>Drag and drop your files here</h2>
          <div className="file-options">
            <button className="btn btn-secondary" disabled={uploading} onClick={() => input.current?.click()}>Browse files</button>
            <button className="experience-link" disabled={uploading} onClick={() => camera.current?.click()}><Camera />Take a photo</button>
          </div>
        </div>
        {!!files.length && <div className="file-list" aria-label="Selected reports">
          {files.map((file, index) => <div className="file-row" key={`${file.name}-${file.size}-${file.lastModified}`}>
            <FilePreview file={file} />
            <span className="file-meta">
              <b>{file.name}</b>
              <span>{(file.size / 1024 / 1024).toFixed(2)} MB — {uploaded.has(file) ? 'Uploaded' : current === file ? 'Uploading…' : 'Ready'}</span>
              {(current === file || uploaded.has(file)) && <progress aria-label={`Upload ${file.name}`} max={1} value={uploaded.has(file) ? 1 : undefined} />}
            </span>
            {!uploaded.has(file) && <button disabled={uploading} aria-label={`Remove ${file.name}`} onClick={() => setFiles(current => current.filter((_, i) => i !== index))}><X /></button>}
          </div>)}
        </div>}
        {error && <div className="error-message" role="alert">{error}</div>}
      </section>
      <section className="upload-side">
        <label htmlFor="symptoms">Symptoms <span>(optional)</span></label>
        <textarea disabled={uploading || uploaded.size > 0} maxLength={5000} id="symptoms" value={symptoms}
          onChange={event => setSymptoms(event.target.value)} placeholder="What have you noticed?" />
        <label htmlFor="sourceLanguage">Document language</label>
        <select id="sourceLanguage" value={sourceLanguage} onChange={e=>setSourceLanguage(e.target.value)}>
          <option value="mixed">Mixed / automatic</option><option value="en">English</option><option value="ar">Arabic</option>
        </select>
        <label htmlFor="language">Video language</label>
        <select disabled={uploading || uploaded.size > 0} id="language" value={language} onChange={event => setLanguage(event.target.value)}>
          <option>English</option><option>Arabic</option><option>Both</option>
        </select>
        <p className="upload-note">Use fictional data only. Written symptoms are reviewed separately and cannot be combined with a report in one story.</p>
        <label className="consent"><input type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)} />
          I agree to analysis of this fictional source.</label>
        <button className="btn btn-primary" disabled={(!files.length && !symptoms.trim()) || uploading || !consent} onClick={upload}>
          {uploading ? 'Analyzing…' : uploaded.size && uploaded.size < files.length ? 'Retry remaining files' : 'Generate video'}<ArrowRight />
        </button>
      </section>
    </div>
  </main>
}

function ReportsPage({ summaries = false, home = false }: { summaries?: boolean; home?: boolean }) {
  const { preferences } = useContext(Settings)
  const [reports, setReports] = useState<Report[]>([])
  const [search, setSearch] = useState('')
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const [retry, setRetry] = useState(0)
  const [deleting, setDeleting] = useState<string | null>(null)
  const location = useLocation()
  const count = location.state?.uploadedCount
  const latest = reports[0]
  useEffect(() => {
    const controller = new AbortController()
    request<Report[]>('/api/reports', { signal: controller.signal })
      .then(setReports)
      .catch(() => {
        if (!controller.signal.aborted) setError('Could not load reports. Check the local service and retry.')
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false)
      })
    return () => controller.abort()
  }, [retry])
  const remove = async (report: Report) => {
    if (deleting || !window.confirm(`Delete ${report.name} and revoke platform access? Engine copies may remain.`)) return
    setDeleting(report.id)
    try {
      await request(`/api/reports/${report.id}`, { method: 'DELETE' })
      setError('')
      setReports(current => current.filter(item => item.id !== report.id))
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'Could not delete the report.')
    } finally {
      setDeleting(null)
    }
  }
  const visible = reports.filter(report =>
    (!summaries || report.jobId || report.storyStatus === 'generated') && report.name.toLowerCase().includes(search.trim().toLowerCase())
  )
  const title = home ? (preferences.name.trim() && preferences.name !== 'Demo patient' ? `Hello, ${preferences.name.trim()}` : 'Your health space')
    : summaries ? 'My stories' : 'My reports'
  if (home) return <main className="space-home">
    <section className="hero">
      <div className="hero-copy">
        <h1>{title}</h1>
        {latest && <p className="latest-report">{latest.name}</p>}
        {!latest && !loading && !error && <p>Explore a fictional report or upload a report.</p>}
        {loading && <p role="status">Loading reports…</p>}
        {error && <p className="error-message" role="alert">{error}</p>}
        <div className="hero-actions">
          <NavLink className="btn btn-primary" to="/upload"><Upload />Upload a report</NavLink>
          {!loading && !error && <NavLink className="experience-link" to={latest ? (latest.storyStatus === 'generated' ? `/generate/${latest.id}` : `/review/${latest.id}`) : '/review/demo'}>
            {latest ? (latest.storyStatus === 'generated' ? 'Read summary' : 'Check source') : 'Try a sample'}<ArrowRight />
          </NavLink>}
        </div>
      </div>
      <AnatomyHero showLink={false} />
      <ModelCredit />
    </section>
  </main>
  return <main className="experience library">
    <header className="experience-header">
      <h1>{title}</h1>
      {!summaries && <NavLink className="btn btn-primary" to="/upload"><Upload />Upload a report</NavLink>}
    </header>
    {count > 1 && <p role="status">{count} reports uploaded.</p>}
    <div className="library-toolbar">
      <div className="library-tabs">
        <NavLink to="/reports">All reports</NavLink>
        <NavLink to="/stories">Stories</NavLink>
      </div>
      {reports.length > 0 && <label><Search /><input type="search" aria-label="Search reports" value={search}
        onChange={event => setSearch(event.target.value)} placeholder="Search reports" /></label>}
    </div>
    {error && <p role="alert" className="error-message">{error} <button className="experience-link" onClick={() => {
      setLoading(true)
      setError('')
      setRetry(retry + 1)
    }}>Retry</button></p>}
    {loading ? <p role="status">Loading reports…</p> : visible.length ? <ul className="report-list">
      {visible.map(report => <li key={report.id}>
        <div className="report-name">
          {report.type === 'application/pdf' ? <FileText /> : <ImageIcon />}
          <div><strong>{report.name}</strong><time>{new Date(report.uploadedAt).toLocaleDateString()}</time></div>
        </div>
        <div className="report-actions">
          {!summaries && <NavLink className="experience-link" to={`/review/${report.id}`}>
            {report.reviewStatus === 'uploaded' ? 'Start review' : 'Review'}
          </NavLink>}
          <NavLink className="experience-link" to={`/map/${report.id}`}>Pain map</NavLink>
          {report.storyStatus === 'generated' && <NavLink className="experience-link" to={`/generate/${report.id}`}>Summary<ChevronRight /></NavLink>}
          {report.jobId && <NavLink className="experience-link" to={'/player/'+report.id}><Video />{report.jobState === 'ready' ? 'Watch story' : 'Story progress'}</NavLink>}
          {!summaries && <button className="experience-icon remove-report" disabled={!!deleting}
            aria-label={`Delete ${report.name}`} onClick={() => remove(report)}><Trash2 /></button>}
        </div>
      </li>)}
    </ul> : !error && <section className="empty-state">
      <h2>{search.trim() ? 'No matching reports' : summaries ? 'No summaries yet' : 'No reports yet'}</h2>
      {search.trim() ? <button className="experience-link" onClick={() => setSearch('')}>Clear search</button>
        : summaries ? <NavLink className="experience-link" to="/reports">Review a report</NavLink>
        : <p>Upload a file to begin.</p>}
    </section>}
  </main>
}

function SettingsPage() {
  const { preferences, update } = useContext(Settings)
  const { textSize, highContrast, rtl, captions, reduceMotion } = preferences
  return <main className="experience settings-page">
    <header className="experience-header"><h1>Settings</h1></header>
    <div className="preferences">
      <section><h2>Profile</h2>
        <label>Display name<input maxLength={60} value={preferences.name} onChange={event => update({ name: event.target.value })} /></label>
        <label>Default story language<select value={preferences.language} onChange={event => update({ language: event.target.value })}>
          <option>English</option><option>Arabic</option><option>Both</option>
        </select></label>
      </section>
      <section><h2>Display and accessibility</h2>
        <label>Text size <output>{textSize}px</output><input type="range" min="14" max="20" value={textSize} onChange={event => update({ textSize: +event.target.value })} /></label>
        <Toggle label="Dark mode" checked={preferences.dark} onChange={dark => update({ dark })} />
        <Toggle label="High contrast" checked={highContrast} onChange={highContrast => update({ highContrast })} />
        <Toggle label="Right-to-left layout" checked={rtl} onChange={rtl => update({ rtl })} />
        <Toggle label="Reduce motion" checked={reduceMotion} onChange={reduceMotion => update({ reduceMotion })} />
        <Toggle label="Show captions when available" checked={captions} onChange={captions => update({ captions })} />
      </section>
    </div>
  </main>
}

function Toggle({ label, checked, onChange }: { label: string; checked: boolean; onChange: (value: boolean) => void }) {
  return <label className="toggle-row">
    <span>{label}</span>
    <button type="button" role="switch" aria-label={label} aria-checked={checked}
      className={checked ? 'on' : ''} onClick={() => onChange(!checked)}><i /></button>
  </label>
}

export default function App() {
  const [preferences, setPreferences] = useState(readPreferences)
  const update = (changes: Partial<Preferences>) => setPreferences(current => ({ ...current, ...changes }))
  useEffect(() => {
    const root = document.documentElement
    root.dataset.theme = preferences.dark ? 'dark' : 'light'
    root.dir = preferences.rtl ? 'rtl' : 'ltr'
    root.dataset.contrast = preferences.highContrast ? 'high' : 'normal'
    root.dataset.motion = preferences.reduceMotion ? 'reduced' : 'normal'
    root.style.setProperty('--text-scale', String(preferences.textSize / 16))
    try {
      localStorage.setItem('medstory.preferences', JSON.stringify(preferences))
    } catch {
      // Private browsing can disable storage. Keep the current session usable.
    }
  }, [preferences])
  return <Settings.Provider value={{ preferences, update }}>
      <BrowserRouter><Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/*" element={<AppShell />} />
      </Routes></BrowserRouter>
  </Settings.Provider>
}
