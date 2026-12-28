import { Component, lazy, Suspense, useEffect, useRef, useState, type ReactNode } from 'react'
import { ATTRIBUTION } from 'open-anatomy-3d'
import { ArrowLeft, Hand, RotateCcw, RotateCw, ZoomIn, ZoomOut } from 'lucide-react'
import { NavLink, useLocation, useNavigate, useParams } from 'react-router-dom'
import { request } from './api'
import { fitModel, pan, type View } from './modelView'
import type { Report } from './types'
import './experience.css'

const BodyViewer = lazy(() => import('./BodyViewer'))

export type PainLocation = {
  region: string
  label: string
  point: readonly [number, number, number]
}

type PainResult = {
  reportName: string
  language?: string
  received: boolean
  painLocations: PainLocation[]
}

export type Layer = 'all' | 'skeleton' | 'organs' | 'vessels'
const fullView: View = { angle: 0, zoom: 1, center: 0 }
const minZoom = .6
const maxZoom = 5

class ViewerBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() {
    return { failed: true }
  }
  render() {
    return this.state.failed ? <p role="alert">The 3D model could not load.</p> : this.props.children
  }
}

export function ModelCredit() {
  return <details className="model-credit">
    <summary>3D model credits</summary>
    <p>{ATTRIBUTION} Display adapted with custom colors and visible layers. <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">CC BY 4.0</a></p>
  </details>
}

export function ModelStage({ view, onView, locations = [], layer = 'all', reducedMotion, rotateOnClick = false }: {
  view: View
  onView: (view: View) => void
  locations?: PainLocation[]
  layer?: Layer
  reducedMotion: boolean
  rotateOnClick?: boolean
}) {
  const drag = useRef<{
    x: number; y: number; start: View; pointerId: number; axis?: 'rotate' | 'pan'
    pixelsPerUnit: number
  } | null>(null)
  const moved = useRef(false)
  const [dragging, setDragging] = useState(false)
  const canPan = !rotateOnClick && view.zoom > 1
  const turn = (angle: number) => onView({ ...view, angle: view.angle + angle })
  const label = locations.length
    ? `3D anatomy highlighting ${locations.map(item => item.label).join(', ')}`
    : '3D human skeleton, organs and blood vessels'
  return <div className="model-drag" role={rotateOnClick ? 'button' : 'img'}
    tabIndex={rotateOnClick || canPan ? 0 : undefined}
    aria-label={rotateOnClick ? 'Rotate the 3D body' : label}
    aria-description={rotateOnClick ? 'Click to turn or drag horizontally. Use the arrow keys for smaller turns.'
      : canPan ? 'Drag up or down to move the body, or use the up and down arrow keys.' : undefined}
    onKeyDown={event => {
      if (canPan && (event.key === 'ArrowUp' || event.key === 'ArrowDown')) {
        event.preventDefault()
        onView(pan(view, event.key === 'ArrowUp' ? .2 : -.2))
        return
      }
      if (!rotateOnClick) return
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault()
        turn(Math.PI / 2)
      } else if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
        event.preventDefault()
        turn(event.key === 'ArrowLeft' ? -Math.PI / 8 : Math.PI / 8)
      }
    }}
    onClick={event => {
      if (rotateOnClick && (!moved.current || event.detail === 0)) turn(Math.PI / 2)
    }}
    onPointerDown={event => {
      if (!event.isPrimary || event.button !== 0) return
      event.currentTarget.setPointerCapture?.(event.pointerId)
      moved.current = false
      const { width, height } = event.currentTarget.getBoundingClientRect()
      drag.current = {
        x: event.clientX, y: event.clientY, start: view, pointerId: event.pointerId,
        pixelsPerUnit: fitModel(width, height) * (view.zoom - 1),
      }
    }}
    onPointerMove={event => {
      const start = drag.current
      if (!start || start.pointerId !== event.pointerId) return
      const dx = event.clientX - start.x
      const dy = event.clientY - start.y
      if (!start.axis) {
        if (Math.max(Math.abs(dx), Math.abs(dy)) < 5) return
        start.axis = canPan && Math.abs(dy) > Math.abs(dx) ? 'pan' : 'rotate'
      }
      moved.current = true
      setDragging(true)
      if (start.axis === 'pan') {
        if (start.pixelsPerUnit > 0) onView(pan(start.start, dy / start.pixelsPerUnit))
      } else {
        onView({ ...start.start, angle: start.start.angle + dx * .012 })
      }
    }}
    onPointerUp={() => { drag.current = null; setDragging(false) }}
    onPointerCancel={() => { drag.current = null; setDragging(false) }}
    onLostPointerCapture={() => { drag.current = null; setDragging(false) }}>
    <ViewerBoundary>
      <Suspense fallback={<p role="status">Loading anatomy…</p>}>
        <BodyViewer view={view} locations={locations} layer={layer} reducedMotion={reducedMotion || dragging} />
      </Suspense>
    </ViewerBoundary>
  </div>
}

export default function HealthMap({ reducedMotion }: { reducedMotion: boolean }) {
  const { id } = useParams()
  return <ReportMap key={id} id={id} reducedMotion={reducedMotion} />
}

function ReportMap({ id, reducedMotion }: { id?: string; reducedMotion: boolean }) {
  const { state } = useLocation()
  const navigate = useNavigate()
  const [reports, setReports] = useState<Report[]>([])
  const [loadingReports, setLoadingReports] = useState(!id)
  const [result, setResult] = useState<PainResult>()
  const [error, setError] = useState('')
  const [retry, setRetry] = useState(0)
  const [view, setView] = useState<View>(fullView)
  const [layer, setLayer] = useState<Layer>('all')
  const [selected, setSelected] = useState<string>()
  const locations = result?.painLocations ?? []
  const ar = result?.language === "Arabic"
  const show = (location: PainLocation) => {
    const [, y, z] = location.point
    setSelected(location.region)
    setView({ center: y - .86, angle: z < 0 ? Math.PI : 0, zoom: 1.85 })
  }

  useEffect(() => {
    const controller = new AbortController()
    const options = { signal: controller.signal }
    const onError = (reason: Error) => {
      if (!controller.signal.aborted) setError(reason.message || 'Unable to load the report.')
    }
    if (id) {
      request<PainResult>(`/api/reports/${encodeURIComponent(id)}/pain-locations`, options)
        .then(data => {
          if (controller.signal.aborted) return
          setResult(data)
          if (data.painLocations.length === 1) show(data.painLocations[0])
        }).catch(onError)
    } else {
      request<Report[]>('/api/reports', options).then(setReports).catch(onError).finally(() => {
        if (!controller.signal.aborted) setLoadingReports(false)
      })
    }
    return () => controller.abort()
  }, [id, retry])

  const refresh = () => {
    setLoadingReports(!id)
    setError('')
    setResult(undefined)
    setSelected(undefined)
    setView(fullView)
    setRetry(value => value + 1)
  }
  const rotate = (step: number) => setView(current => ({ ...current, angle: current.angle + step }))
  const zoom = (step: number) => setView(current => {
    const zoom = Math.max(minZoom, Math.min(maxZoom, Number((current.zoom + step).toFixed(2))))
    return { ...current, zoom, center: zoom <= 1 ? 0 : current.center }
  })

  return <main className="experience map-experience" dir={ar ? "rtl" : undefined}>
    <header className="experience-header">
      <div><h1>{ar ? "خريطة الجسم" : "Health map"}</h1>{result && <p>{result.reportName}</p>}</div>
      {id && <NavLink className="experience-link" to={`/review/${id}`} state={{ factId: state?.factId }}><ArrowLeft />Review report</NavLink>}
    </header>
    <section className="map-workspace" aria-label="Report pain map">
      <div className="model-stage">
        <ModelStage view={view} onView={setView} locations={locations} layer={layer} reducedMotion={reducedMotion} />
        <div className="model-controls" role="group" aria-label="Model controls">
          <button aria-label="Rotate left" title="Rotate left" onClick={() => rotate(-Math.PI / 4)}><RotateCcw /></button>
          <button aria-label="Rotate right" title="Rotate right" onClick={() => rotate(Math.PI / 4)}><RotateCw /></button>
          <button aria-label="Zoom in" title="Zoom in" disabled={view.zoom >= maxZoom} onClick={() => zoom(.25)}><ZoomIn /></button>
          <button aria-label="Zoom out" title="Zoom out" disabled={view.zoom <= minZoom} onClick={() => zoom(-.25)}><ZoomOut /></button>
          <output aria-label="Zoom level">{Math.round(view.zoom * 100)}%</output>
        </div>
        <span className="model-hint"><Hand />{view.zoom > 1 ? 'Drag up or down to move, sideways to rotate' : 'Drag to rotate'}</span>
        <button className="view-reset" onClick={() => { setView(fullView); setSelected(undefined) }}>Full body</button>
      </div>
      <aside className="map-sheet">
        <div className="layer-switch" role="group" aria-label="Anatomy layers">
          {(['all', 'skeleton', 'organs', 'vessels'] as const).map(item =>
            <button key={item} aria-pressed={layer === item} onClick={() => setLayer(item)}>{item}</button>)}
        </div>
        {error ? <div role="alert" className="error-message">{error}
          <button onClick={refresh} className="experience-link">Retry</button>
        </div> : loadingReports ? <p role="status">Loading reports…</p> : !id ? <div className="pain-list">
          <h2>Choose a report</h2>
          {reports.length ? <select aria-label="Choose a report" value="" onChange={event => navigate(`/map/${event.target.value}`)}>
            <option disabled value="">Select a report</option>
            {reports.map(report => <option value={report.id} key={report.id}>{report.name} — {new Date(report.uploadedAt).toLocaleDateString()}</option>)}
          </select> : <NavLink to="/upload" className="experience-link">Upload a report</NavLink>}
        </div> : !result ? <p role="status">Loading pain locations…</p> : !result.received ? <div className="pain-list">
          <h2>Waiting for AI results</h2>
          <button className="experience-link" onClick={refresh}>Check again</button>
        </div> : !locations.length ? <p role="status">{ar ? "لم يُحدّد موضع للألم في التقرير." : "No pain locations in this report."}</p> : <div className="pain-list">
          <h2>{ar ? "مواضع الألم المذكورة" : "Reported pain"}</h2>
          {locations.map(location => <button key={location.region} dir="auto" aria-pressed={selected === location.region}
            onClick={() => show(location)}>{location.label}</button>)}
        </div>}
        {id && <NavLink className="experience-link" to="/map">Choose another report</NavLink>}
      </aside>
    </section>
    <ModelCredit />
  </main>
}
