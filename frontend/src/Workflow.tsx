import { useEffect, useRef, useState } from 'react'
import { NavLink, useLocation, useNavigate, useParams } from 'react-router-dom'
import { ArrowLeft, ArrowRight, Check, FileText, MapPin, Video } from 'lucide-react'
import { API, request, send } from './api'
import type { Review, MedicalFact, Measurement, Story, Bilingual, Language, Report } from './types'

const pathFor = (id: string) => '/api/reports/' + encodeURIComponent(id)
const message = (reason: unknown) => reason instanceof Error ? reason.message : 'Please try again.'
const labFields = ['name', 'value', 'unit', 'qualifier', 'reference_interval', 'reference_unit', 'flag']

export function SignIn({ onSuccess }: { onSuccess: (name: string) => void }) {
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const [register, setRegister] = useState(false)
  return <main className="experience access-page">
    <section className="sample-sheet">
      <h1>{register ? 'Create an account' : 'Sign in to MedStory'}</h1>
      <p>Use fictional reports for this demonstration.</p>
      <form className="correction-form" onSubmit={async event => {
        event.preventDefault()
        const data = new FormData(event.currentTarget)
        setError('')
        setBusy(true)
        try {
          const result = await send<{username: string}>('/api/auth/' + (register ? 'register' : 'login'),
            { username: data.get('username'), password: data.get('password') })
          onSuccess(result.username)
        } catch (e) { setError(message(e)) } finally { setBusy(false) }
      }}>
        <label>Username<input required name="username" autoComplete="username" minLength={3} maxLength={64} /></label>
        <label>Password<input required name="password" type="password" minLength={10} maxLength={128}
          autoComplete={register ? 'new-password' : 'current-password'} /></label>
        {error && <p role="alert">{error}</p>}
        <button className="btn btn-primary" disabled={busy}>{register ? 'Create account' : 'Sign in'}</button>
        <button type="button" className="experience-link" onClick={() => {setRegister(!register); setError('')}}>
          {register ? 'Back to sign in' : 'Create an account'}
        </button>
      </form>
    </section>
  </main>
}

export async function startStory(report: Report, navigate: ReturnType<typeof useNavigate>) {
  const summary = '/generate/' + report.id
  if (report.storyStatus !== 'generated') {
    navigate(summary)
    return
  }
  try {
    await send(pathFor(report.id) + '/jobs', { revision: report.revision, language: report.language })
    navigate('/player/' + report.id)
  } catch (error) {
    navigate(summary, { state: { generationError: message(error) } })
  }
}

export function Sample() {
  const navigate = useNavigate()
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  return <main className="experience">
    <h1>Fictional report</h1>
    <p>Start a new review using the demonstration PDF.</p>
    <button className="btn btn-primary" disabled={busy} onClick={async () => {
      setBusy(true)
      try {
        const report = await send<Report>('/api/reports/sample', {})
        await startStory(report, navigate)
      } catch (e) { setError(message(e)); setBusy(false) }
    }}> {busy ? 'Analyzing…' : 'Analyze sample'} </button>
    {error && <p role="alert">{error}</p>}
  </main>
}

function SourceCheck({ report, onSave, busy }: {report: Review; onSave: (pages: {page: number; text: string}[]) => void; busy: boolean}) {
  const [pages, setPages] = useState(report.pages.map(({page, text}) => ({page, text})))
  const [checked, setChecked] = useState(false)
  return <section className="evidence-layout source-check">
    <aside className="sample-sheet">
      <h2>Original source</h2>
      {report.url ? <>
        <a className="experience-link" href={API + report.url} target="_blank" rel="noreferrer">Open in new tab</a>
        {report.type === 'application/pdf'
          ? <iframe title="Original PDF report" src={API + report.url} />
          : <img alt="Original report" src={API + report.url} />}
      </> : <p dir="auto">{report.pages[0]?.text}</p>}
    </aside>
    <section className="decision-panel">
      <h2>Check the transcription</h2>
      <p>Compare every page with the original. Changing text resets prior decisions.</p>
      {pages.map((page, i) => <label key={page.page}>Page {page.page} · {report.pages[i].method}
        {report.pages[i].quality?.warnings.map(w => <small role="alert" key={w}>{w.replaceAll('_', ' ')}</small>)}
        <textarea dir="auto" value={page.text} rows={9} maxLength={30000}
          onChange={event => {
            const value = event.target.value
            setPages(pages.map((p, j) => j === i ? {...p, text: value} : p))
            setChecked(false)
          }} />
      </label>)}
      <label><input type="checkbox" checked={checked} onChange={e => setChecked(e.target.checked)} />
        I checked every page, including numbers, decimal points and units.</label>
      <button disabled={busy || !checked || pages.some(p => !p.text.trim())} className="btn btn-primary"
        onClick={() => onSave(pages)}>Confirm source</button>
    </section>
  </section>
}

function LabEdit({ value, save, cancel, busy }: {value: Measurement; save: (value: object) => void; cancel: () => void; busy: boolean}) {
  return <form className="correction-form" onSubmit={e => {
    e.preventDefault()
    const data = new FormData(e.currentTarget)
    const get = (key: string) => String(data.get(key) ?? '').trim() || null
    const lower = get('lower'), upper = get('upper')
    save({ value: get('value'), unit: get('unit'), qualifier: get('qualifier'), flag: get('flag'),
      reference_interval: lower || upper ? [lower, upper] : null, reference_unit: get('reference_unit') })
  }}>
    {([['value', 'Value', value.value], ['unit', 'Unit', value.unit], ['qualifier', 'Qualifier', value.qualifier],
      ['lower', 'Lower limit', value.reference_interval?.[0]], ['upper', 'Upper limit', value.reference_interval?.[1]],
      ['reference_unit', 'Reference unit', value.reference_unit], ['flag', 'Printed flag', value.flag]] as const).map(([name, label, initial]) =>
      <label key={name}>{label}<input name={name} defaultValue={initial ?? ''} required={name === 'value' || name === 'unit'} /></label>)}
    <button className="btn btn-primary" disabled={busy}>Save correction</button>
    <button className="experience-link" type="button" onClick={cancel}>Cancel</button>
  </form>
}

function reasonText(key: string, ar: boolean) {
  const reasons: Record<string, [string, string]> = {
    conflicting_information: ['Conflicting information', 'معلومات متعارضة'],
    uncertain: ['Uncertain wording', 'صياغة غير مؤكدة'],
    negated: ['Denied finding', 'نتيجة منفية'],
    excluded_symptom: ['Linked symptom was excluded', 'استُبعد العرض المرتبط'],
    unknown: ['Unconfirmed statement', 'معلومة غير مؤكدة'],
    family_history: ['Family history', 'تاريخ عائلي'],
    historical: ['Previous history', 'تاريخ سابق'],
    uncertain_context: ['Uncertain context', 'سياق غير مؤكد'],
    unconfirmed_model_prediction: ['Unconfirmed prediction', 'تنبؤ غير مؤكد'],
    medical_validation_failed: ['Medical validation failed', 'تعذر التحقق الطبي'],
    unsupported_association: ['Unclear association', 'ارتباط غير واضح'],
    ambiguous_symptom: ['Ambiguous symptom', 'عرض ملتبس'],
    unmapped_location: ['Unclear location', 'موضع غير واضح'],
    incomplete_measurement: ['Incomplete measurement', 'قياس غير مكتمل'],
    source_mismatch: ['Source mismatch', 'عدم تطابق المصدر'],
  }
  return reasons[key]?.[ar ? 1 : 0] ?? (ar ? 'تحتاج المعلومة إلى مراجعة' : key.replaceAll('_', ' '))
}

export function ReviewPage() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const path = pathFor(id)
  const [report, setReport] = useState<Review>()
  const [current, setCurrent] = useState('')
  const [checking, setChecking] = useState(false)
  const [editing, setEditing] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  useEffect(() => {
    const controller = new AbortController()
    request<Review>(path + '/review', { signal: controller.signal })
      .then(data => {
        if (controller.signal.aborted) return
        setReport(data)
        setChecking(!data.source_reviewed)
        setError('')
        if (data.source_reviewed && data.facts.some(item => item.status === 'pending')) {
          setBusy(true)
          send<Review>(path + '/auto-review', {}).then(updated => {
            if (!controller.signal.aborted) setReport(updated)
          }).catch(e => {
            if (!controller.signal.aborted) setError(message(e))
          }).finally(() => {
            if (!controller.signal.aborted) setBusy(false)
          })
        }
      })
      .catch(e => { if (!controller.signal.aborted) setError(message(e)) })
    return () => controller.abort()
  }, [path, retry])
  const change = async (url: string, data: object, method = 'POST') => {
    setBusy(true); setError('')
    try {
      await send(url, data, method)
      setEditing(false); setChecking(false); setCurrent('')
      setRetry(i => i + 1)
    } catch (e) { setError(message(e)) } finally { setBusy(false) }
  }
  if (!report) return <main className="experience">{error ? <section><p role="alert">{error}</p>
    {error.includes('expired') && <button className="btn btn-primary" onClick={()=>change(path+'/reopen',{})}>Reopen original and review again</button>}
    <NavLink to="/reports">My reports</NavLink></section> : <p role="status">Loading review…</p>}</main>
  const pending = report.facts.filter(f => f.status === 'pending')
  const fact = report.facts.find(f => f.id === current) ?? pending[0] ?? report.facts[0]
  const evidence = fact && report.evidence[fact.id]
  const decide = (status: string, correction?: object) => change(path + '/facts/' + fact.id, {
    revision: report.revision, status, source_checked: true, correction,
    checked_fields: status !== 'rejected' && evidence.measurement ? labFields : [],
    decimal_checked: !!evidence.measurement && status !== 'rejected'
  }, 'PATCH')
  const select = (item: MedicalFact) => {setCurrent(item.id); setEditing(false); setError('')}
  const parent = evidence?.symptom_id && report.facts.find(f => f.id === evidence.symptom_id)
  const blocked = evidence?.blocked.length || (parent && !['approved','corrected'].includes(parent.status))
  const reviewed = report.facts.length - pending.length
  const ar = report.language === 'Arabic'
  const automatic = report.automatic_review
  const excluded = report.facts.filter(item => report.exclusions?.[item.id])
  return <main className="experience review-experience" dir={report.language === 'Arabic' ? 'rtl' : undefined}>
    <header className="experience-header">
      <div><h1>{ar ? 'مراجعة النتائج' : report.written ? 'Review written symptoms' : 'Review report'}</h1><p>{report.name} · Revision {report.revision}</p></div>
      <NavLink className="experience-link" to={'/map/' + id}><MapPin />{ar ? 'مواضع الألم' : 'Pain locations'}</NavLink>
      {report.url && <a className="experience-link" href={API + report.url} target="_blank" rel="noreferrer"><FileText />Original</a>}
      {report.source_reviewed && <button className="experience-link" onClick={() => setChecking(!checking)}>{checking ? 'Return to facts' : 'Review transcription'}</button>}
    </header>
    {error && <div className="error-message" role="alert">{error}
      <button className="experience-link" onClick={() => setRetry(i => i+1)}>Reload review</button>
      {error.includes('expired') && <button className="experience-link" onClick={() => change(path+'/reopen',{})}>Reopen original and review again</button>}
    </div>}
    {checking ? <SourceCheck report={report} key={report.revision} busy={busy}
      onSave={pages => change(path+'/source-review',{pages, source_checked:true, complete:true, revision:report.revision})} />
      : !fact ? <p role="alert">{ar ? 'لا توجد معلومات موثقة كافية. راجع النص وصححه.' : 'Too little verified information. Review the transcription and add missing information.'}</p> : <>
      <div className="review-progress"><span role="status">{reviewed} of {report.facts.length} reviewed</span>
        <progress aria-label="Review progress" value={reviewed} max={report.facts.length} /></div>
      {automatic && <p role="status" className="review-guidance">
        {ar ? `المراجعة الآلية · تم اعتماد ${automatic.accepted} واستبعاد ${automatic.rejected} من النتائج.`
          : `Automatic review approved ${automatic.accepted} findings and excluded ${automatic.rejected}.`}
      </p>}
      {excluded.length > 0 && <details open className="review-guidance">
        <summary>{ar ? 'المعلومات المستبعدة من الملخص والفيديو' : 'Excluded from the summary and video'}</summary>
        <ul>{excluded.map(item => <li key={item.id} dir="auto">{item.source} · {reasonText(report.exclusions![item.id], ar)}</li>)}</ul>
      </details>}
      <div className="evidence-layout">
        <section className="sample-sheet">
          <h2>Extracted facts</h2>
          <div className="source-list">{report.facts.map(item =>
            <button className="source-line" key={item.id} disabled={busy} aria-pressed={item.id===fact.id} onClick={() => select(item)}>
              <span className="source-label" dir="auto">{item.source}</span>
              <strong>{item.title}</strong>
              <span className="source-value" dir="auto">{item.value} {item.unit}</span>
              <span className={'review-status '+item.status}>{item.status}</span>
            </button>)}</div>
        </section>
        <section className="decision-panel">
          <div className="decision-copy" aria-live="polite">
            <h2>{fact.title}</h2><p dir="auto">{fact.value} {fact.unit}</p>
            {fact.category==='laboratory' && <small>Reference interval {fact.referenceRange || 'Not supplied'} {evidence.measurement?.reference_unit}</small>}
            <small>Page {evidence.source.page} · {evidence.source.method} · {evidence.source.start}–{evidence.source.end}</small>
            <blockquote dir="auto">{evidence.original_quote}</blockquote>
            {fact.detail && <small>{fact.detail}</small>}
            {evidence.measurement && <small>Flag {evidence.measurement.flag || 'None'} · Qualifier {evidence.measurement.qualifier || 'None'}</small>}
            {[...evidence.issues,...evidence.blocked].map(issue => <small key={issue}>{issue.replaceAll('_',' ')}</small>)}
            {parent && <small>Review the linked symptom first. {parent.value}</small>}
          </div>
          {editing && evidence.measurement ? <LabEdit value={evidence.measurement} busy={busy} cancel={() => setEditing(false)} save={v => decide('corrected',v)} />
            : fact.status === 'rejected' ? <p>{ar ? 'صحّح النص لتحديث النتيجة.' : 'Correct the transcription to revise this finding.'}</p>
            : <>
              <div className="decision-actions">
                {fact.status==='pending' && <button className="btn btn-primary" disabled={busy || !!blocked} onClick={() => decide('approved')}><Check />Approve</button>}
                {evidence.measurement && <button className="btn btn-secondary" disabled={busy || !!blocked} onClick={() => setEditing(true)}>Correct</button>}
                <button className="btn btn-secondary" disabled={busy} onClick={() => decide('rejected')}>Reject</button>
              </div>
            </>}
        </section>
      </div>
      <footer className="review-actions">
        {!report.summary && <p role="alert">{ar ? 'لا توجد معلومات موثقة كافية. صحّح النص للمتابعة.' : 'Too little verified information to generate a story. Review and correct the transcription.'}</p>}
        <button className="btn btn-primary" disabled={busy || !!pending.length || !report.summary} onClick={() => navigate('/generate/'+id)}>{ar ? 'عرض الملخص' : 'Continue to summary'}<ArrowRight /></button>
      </footer>
    </>}
    {!!report.events?.length && <details className="source-timeline"><summary>Source timeline · dates require review</summary>
      {report.events.map((event,i) => <p key={i} dir="auto">{event.event_date || 'Undated'} · {event.text}</p>)}
    </details>}
  </main>
}

const arabicTitles: Record<string, string> = {
  'Symptom type': 'العرض', 'Body region': 'المنطقة', Location: 'الموضع', Condition: 'الحالة',
  Duration: 'المدة', 'Pain severity': 'شدة الألم', Spread: 'الامتداد', Glucose: 'سكر الدم',
}

export function SummaryPage() {
  const { id = '' } = useParams()
  const path = pathFor(id)
  const [report, setReport] = useState<Report>()
  const [summary, setSummary] = useState<{
    summary: Bilingual
    facts: MedicalFact[]
    automatic_review?: Review['automatic_review']
    excluded?: { source: string; reason: string }[]
    revision: number
  }>()
  const [error, setError] = useState(useLocation().state?.generationError ?? '')
  const [language, setLanguage] = useState<Language>('English')
  const [busy, setBusy] = useState(false)
  const navigate = useNavigate()
  useEffect(() => {
    const controller = new AbortController()
    request<Report>(path,{signal:controller.signal}).then(r => {
      setReport(r); setLanguage(r.language)
      if (r.storyStatus==='generated') return request<typeof summary>(path+'/summary',{signal:controller.signal}).then(setSummary)
      setError(r.language === 'Arabic'
        ? 'لا توجد معلومات موثقة كافية. راجع النص وصححه للمتابعة.'
        : 'Too little verified information to generate a story. Check the source and correct the transcription.')
    }).catch(e=>{if(!controller.signal.aborted)setError(message(e))})
    return () => controller.abort()
  },[path])
  const run = async () => {
    setBusy(true); setError('')
    try {
      if (summary && report) {
        await send(path+'/jobs',{revision:summary.revision,language})
        navigate('/player/'+id)
      }
    } catch (e) { setError(message(e)) } finally { setBusy(false) }
  }
  const ar = language==='Arabic'
  return <main className="experience summary-page" dir={ar?'rtl':'ltr'}>
    <header className="experience-header"><div><h1>{ar?'ملخص التقرير':'Medical summary'}</h1><p>{report?.name}</p></div>
      <NavLink className="experience-link" to={'/review/'+id}><ArrowLeft />{ar ? 'مراجعة وتصحيح' : 'Review and correct'}</NavLink></header>
    {error && <p role="alert">{error}</p>}
    {summary && <>
      {!!summary.automatic_review?.accepted && <p role="status">{ar ? 'تم اعتماد النتائج آليًا.' : 'Findings approved automatically.'}</p>}
      {!!summary.excluded?.length && <details className="review-guidance">
        <summary>{ar ? 'المعلومات المستبعدة من الملخص والفيديو' : 'Excluded from the summary and video'}</summary>
        <ul>{summary.excluded.map(({source,reason},i) => <li key={i} dir="auto">{source} · {reasonText(reason,ar)}</li>)}</ul>
      </details>}
      {language!=='Arabic' && <p lang="en" dir="ltr" className="narrative">{summary.summary.en}</p>}
      {language!=='English' && <p lang="ar" dir="rtl" className="narrative">{summary.summary.ar}</p>}
      <dl className="summary-list">{summary.facts.map(f => <div key={f.id}>
        <dt>{ar ? (arabicTitles[f.title] ?? f.title) : f.title}</dt><dd dir="auto">{f.value} {f.unit} {f.referenceRange && ' · '+f.referenceRange}</dd>
        <small dir="auto">{ar ? f.source?.replace('Page ', 'صفحة ') : f.source}</small>
      </div>)}</dl>
      <label>{ar ? 'لغة القصة' : 'Story language'} <select value={language} onChange={e => setLanguage(e.target.value as Language)}>
        <option>English</option><option>Arabic</option><option>Both</option></select></label>
    </>}
    <div className="summary-actions">
      <NavLink className="experience-link" to={'/map/'+id}><MapPin />{ar ? 'مواضع الألم' : 'Pain locations'}</NavLink>
      {report?.jobId && <NavLink className="experience-link" to={'/player/'+id}><Video />View story</NavLink>}
      {summary && report && (!report.jobId || !['queued','running'].includes(report.jobState ?? '')) && <button className="btn btn-primary" disabled={busy} onClick={run}>
        {busy?'Working…':report.jobId?'Generate another video':ar?'إنشاء الفيديو':'Generate video'}</button>}
    </div>
  </main>
}

export function PlayerPage({ captions }: { captions: boolean }) {
  const { id = '' } = useParams()
  const path = pathFor(id)
  const [report,setReport] = useState<Report>()
  const [story,setStory] = useState<Story>()
  const [preview,setPreview] = useState<{summary: Bilingual; revision: number; automatic_review?: Review['automatic_review']; excluded?: {source:string; reason:string}[]}>()
  const [lang,setLang] = useState('en')
  const [mode,setMode] = useState('video')
  const [speed,setSpeed] = useState(1)
  const [error,setError] = useState('')
  const [transcript,setTranscript] = useState('')
  const [retry,setRetry] = useState(0)
  const player=useRef<HTMLMediaElement|null>(null)
  useEffect(() => {
    let active=true
    let timer:number | undefined
    const controller=new AbortController()
    const poll=async (job:string) => {
      try {
        const data=await request<Story>(path+'/jobs/'+job,{signal:controller.signal})
        if (!active) return
        setStory(data)
        if (data.state==='ready') setLang(Object.keys(data.tracks)[0])
        else if (data.state!=='failed') timer=window.setTimeout(()=>poll(job),2500)
      } catch(e) { if (active) setError(message(e)) }
    }
    if (id) request<Report>(path,{signal:controller.signal}).then(r=>{
      if (!active) return
      setReport(r)
      setLang(r.language==='Arabic'?'ar':'en')
      if (r.jobId) {
        void poll(r.jobId)
        request<NonNullable<typeof preview>>(path+'/summary',{signal:controller.signal})
          .then(data=>{if(active && data.revision===r.revision) setPreview(data)})
          .catch(e=>{if(active)setError(message(e))})
      }
    }).catch(e=>{if(active)setError(message(e))})
    return ()=>{active=false;controller.abort();window.clearTimeout(timer)}
  },[id,path,retry])
  const track=story?.tracks?.[lang]
  useEffect(()=>{
    setTranscript('')
    if (!track) return
    const controller=new AbortController()
    fetch(API+track.transcript,{credentials:'include',signal:controller.signal,cache:'no-store'})
      .then(r=>{if(!r.ok)throw new Error('Transcript unavailable');return r.text()})
      .then(setTranscript).catch(e=>{if(!controller.signal.aborted)setError(message(e))})
    return ()=>controller.abort()
  },[track])
  useEffect(()=>{if(player.current)player.current.playbackRate=speed},[speed,lang,mode,track])
  const ar = lang==='ar'
  return <main className="experience summary-page" dir={ar?'rtl':'ltr'} lang={lang}>
    <header className="experience-header"><div><h1>{lang==='ar'?'الفيديو التعليمي':'Video explanation'}</h1><p>{report?.name}</p></div>
      <NavLink className="experience-link" to={id?'/generate/'+id:'/stories'}><ArrowLeft />{lang==='ar'?'العودة إلى الملخص':'Back to summary'}</NavLink></header>
    {error && <p role="alert">{error}<button className="experience-link" onClick={()=>{setError('');setRetry(i=>i+1)}}>Retry</button></p>}
    {!story && !error && <p role="status">{!id || (report && !report.jobId) ? 'Generate a video from a reviewed summary.' : 'Loading story…'}</p>}
    {story?.state==='failed' && <p role="alert">{story.error || 'Generation failed.'} Return to the summary to retry.</p>}
    {story && ['running','queued'].includes(story.state) && <section className="sample-sheet" role="status">
      <h2>{story.phase.replaceAll('-',' ')} · {Math.floor(story.elapsed_seconds)} s</h2>
      {Object.entries(story.frames).map(([key,frame]) => <div key={key}>{key.toUpperCase()} · {frame.submitted} / {frame.total} frames
        <progress aria-label={key+' frames'} value={frame.submitted} max={frame.total} /></div>)}
    </section>}
    {preview && <details open={!track} className="review-guidance">
      <summary>{ar ? 'الملخص الطبي' : 'Medical summary'}</summary>
      {!!preview.automatic_review?.accepted && <p>{ar ? 'تم اعتماد النتائج آليًا.' : 'Findings approved automatically.'}</p>}
      <p className="narrative" dir={ar?'rtl':'ltr'}>{preview.summary[ar?'ar':'en']}</p>
      {!!preview.excluded?.length && <details>
        <summary>{ar ? 'المعلومات المستبعدة من الملخص والفيديو' : 'Excluded from the summary and video'}</summary>
        <ul>{preview.excluded.map(({source,reason},i) => <li key={i} dir="auto">{source} · {reasonText(reason,ar)}</li>)}</ul>
      </details>}
      <NavLink className="experience-link" to={'/review/'+id}>{ar ? 'مراجعة وتصحيح' : 'Review and correct'}</NavLink>
    </details>}
    {track && <section className="story-controls">
      <div className="summary-actions">
        {Object.keys(story!.tracks).length>1 && <select aria-label="Language" value={lang} onChange={e=>setLang(e.target.value)}>
          <option value="en">English</option><option value="ar">العربية</option></select>}
        {Object.keys(story!.tracks).length===1 && <NavLink className="experience-link" to={'/generate/'+id}>
          {ar?'تغيير لغة الفيديو':'Change video language'}
        </NavLink>}
        <select aria-label="Playback mode" value={mode} onChange={e=>setMode(e.target.value)}>
          <option value="video">{lang==='ar'?'فيديو':'Video'}</option><option value="audio">{lang==='ar'?'صوت فقط':'Audio only'}</option>
          <option value="described">{lang==='ar'?'وصف صوتي':'Audio description'}</option>
        </select>
        <select aria-label="Playback speed" value={speed} onChange={e=>setSpeed(+e.target.value)}>
          {[.5,.75,1,1.25,1.5,2].map(n=><option key={n} value={n}>{n}×</option>)}
        </select>
      </div>
      {mode==='video' ? <video key={lang} className="real-video" ref={el=>{player.current=el}} crossOrigin="use-credentials"
        controls playsInline preload="metadata" src={API+track.video} onError={()=>setError('Video unavailable.')}>
        <track kind="captions" src={API+track.captions} srcLang={lang} label={lang==='ar'?'العربية':'English'} default={captions} />
      </video> : <audio key={lang+mode} controls crossOrigin="use-credentials" preload="none" ref={el=>{player.current=el}}
        src={API+(mode==='audio'?track.audio:track.described)} onError={()=>setError('Audio unavailable. Retry in a moment.')} />}
      {mode==='described' && <p>{lang==='ar'?'يتضمن هذا التسجيل وصفًا قبل كل مشهد.':'This edition adds spoken descriptions before each scene and has its own timing.'}</p>}
      <details open><summary>{lang==='ar'?'النص':'Transcript'}</summary><p className="narrative">{transcript}</p></details>
      <details><summary>{lang==='ar'?'التنزيلات':'Downloads'}</summary>
        <div className="summary-actions">{Object.entries(track).map(([key,url])=><a className="experience-link" key={key} href={API+url+'?download=true'}>{key}</a>)}</div>
      </details>
      <details><summary>{lang==='ar'?'المصادر والتراخيص':'Sources and licenses'}</summary>
        {story?.credits?.map(a=><p key={a.name}>{a.name} · {a.attribution} · {a.license}</p>)}
      </details>
    </section>}
  </main>
}
