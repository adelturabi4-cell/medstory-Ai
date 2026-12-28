import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App'
import { request } from './api'

vi.mock('./api', async importOriginal => {
  const api = await importOriginal<typeof import('./api')>()
  return { ...api, request: vi.fn(<T,>(path: string, options?: RequestInit): Promise<T> =>
    path.startsWith('/api/auth/') ? Promise.resolve({ username: 'test' } as T) : api.request<T>(path, options)) }
})

vi.mock('./BodyViewer', () => ({
  default: ({ view }: { view: { angle: number; center: number } }) => <>
    <output data-testid="model-angle">{view.angle}</output>
    <output data-testid="model-center">{view.center}</output>
  </>,
}))

afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
  vi.unstubAllEnvs()
  vi.clearAllMocks()
  localStorage.removeItem('medstory.preferences')
})

describe('MedStory routes', () => {
  it('uses a private guest session even when login was previously enabled', async () => {
    vi.stubEnv('VITE_REQUIRE_LOGIN', '1')
    window.history.pushState({}, '', '/upload')
    render(<App />)
    expect(await screen.findByRole('heading', { name: /Upload your medical story/i })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: /Sign in to MedStory/i })).toBeNull()
    expect(screen.queryByLabelText('Username')).toBeNull()
    expect(request).toHaveBeenCalledWith('/api/auth/guest',
      expect.objectContaining({ method: 'POST' }))
  })

  it('renders the landing page headline', () => {
    window.history.pushState({}, '', '/')
    render(<App />)
    expect(screen.getByRole('heading', { name: /Understand your health/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Upload a report/i })).toBeInTheDocument()
  })

  it('rotates the home model directly and does not turn again after dragging', async () => {
    window.history.pushState({}, '', '/')
    render(<App />)
    const model = screen.getByRole('button', { name: 'Rotate the 3D body' })
    const angle = await screen.findByTestId('model-angle')
    const start = Number(angle.textContent)
    expect(screen.queryByRole('button', { name: 'Rotate' })).toBeNull()
    fireEvent.click(model)
    expect(Number(angle.textContent)).toBeCloseTo(start + Math.PI / 2)
    const pointer = { pointerId: 1, isPrimary: true, button: 0 }
    fireEvent.pointerDown(model, { ...pointer, clientX: 120 })
    fireEvent.pointerMove(model, { ...pointer, clientX: 220 })
    fireEvent.pointerUp(model, { ...pointer, clientX: 220 })
    fireEvent.click(model, { detail: 1 })
    expect(Number(angle.textContent)).toBeCloseTo(start + Math.PI / 2 + 1.2)
    fireEvent.keyDown(model, { key: 'ArrowLeft' })
    expect(Number(angle.textContent)).toBeCloseTo(start + Math.PI / 2 + 1.2 - Math.PI / 8)
  })

  it('renders the upload workflow and validation controls', async () => {
    window.history.pushState({}, '', '/upload')
    render(<App />)
    expect(await screen.findByRole('heading', { name: /Upload your medical story/i })).toBeInTheDocument()
    expect(screen.getByText(/Drag and drop your files here/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Generate video/i })).toBeDisabled()
  })

  it('blocks review when a report is missing', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => Response.json({ detail: 'Report not found.' }, { status: 404 })))
    window.history.pushState({}, '', '/review/missing')
    render(<App />)
    expect(await screen.findByRole('alert')).toHaveTextContent('Report not found.')
    expect(screen.queryByRole('button', { name: 'Approve' })).toBeNull()
  })

  it('retries only failed files after a partial upload', async () => {
    const upload = vi.fn()
      .mockResolvedValueOnce(Response.json({ id: 'first' }))
      .mockResolvedValueOnce(Response.json({ detail: 'Upload failed' }, { status: 400 }))
      .mockResolvedValueOnce(Response.json({ id: 'second' }))
      .mockResolvedValueOnce(Response.json([]))
    vi.stubGlobal('fetch', upload)
    window.history.pushState({}, '', '/upload')
    render(<App />)
    fireEvent.click(await screen.findByRole('checkbox', { name: /I agree/ }))
    const files = ['first.pdf', 'second.pdf'].map(name => new File(['%PDF-'], name, { type: 'application/pdf' }))
    fireEvent.change(screen.getByLabelText('Choose medical report files'), { target: { files } })
    fireEvent.click(screen.getByRole('button', { name: /Generate video/i }))
    expect(await screen.findByRole('alert')).toHaveTextContent('second.pdf')
    fireEvent.click(screen.getByRole('button', { name: /Retry remaining files/i }))
    await screen.findByRole('heading', { name: 'My reports' })
    expect(upload.mock.calls.slice(0, 3).map(([, init]) => init.body.get('file').name))
      .toEqual(['first.pdf', 'second.pdf', 'second.pdf'])
  })

  it('keeps display preferences across navigation and reload', async () => {
    window.history.pushState({}, '', '/accessibility')
    render(<App />)
    fireEvent.click(await screen.findByRole('switch', { name: 'Right-to-left layout' }))
    fireEvent.click(screen.getByRole('switch', { name: 'High contrast' }))
    cleanup()
    window.history.pushState({}, '', '/upload')
    render(<App />)
    expect(document.documentElement.dir).toBe('rtl')
    expect(document.documentElement.dataset.contrast).toBe('high')
  })

  it('requires source confirmation before accepting extracted findings', async () => {
    const data = { name: 'Report.pdf', pages: [{ page: 1, text: 'Fictional report' }], source_reviewed: false, revision: 0, facts: [], evidence: {}, events: [] }
    vi.stubGlobal('fetch', vi.fn(async () => Response.json(data)))
    window.history.pushState({}, '', '/review/test')
    render(<App />)
    expect(await screen.findByRole('button', { name: 'Confirm source' })).toBeDisabled()
    fireEvent.click(screen.getByRole('checkbox'))
    expect(screen.getByRole('button', { name: 'Confirm source' })).toBeEnabled()
  })

  it('automatically reviews source-supported facts without per-fact confirmation', async () => {
    const pending = { id: 'f1', category: 'condition', title: 'Condition', value: 'Documented condition',
      source: 'Documented condition', status: 'pending' }
    const review = { id: 'test', name: 'Fictional.pdf', language: 'English', written: false,
      source_reviewed: true, revision: 0, summary: null, pages: [], events: [], facts: [pending],
      evidence: { f1: { blocked: [], issues: [], symptom_id: null, original_quote: 'Documented condition',
        measurement: null, source: { page: 1, start: 0, end: 20, method: 'pdf_text' } } } }
    const accepted = { ...review, revision: 1,
      facts: [{ ...pending, status: 'approved' }],
      automatic_review: { accepted: 1, rejected: 0, left_for_review: 0 } }
    const fetchReview = vi.fn(async (url: string) => Response.json(
      url.endsWith('/auto-review') ? accepted : review))
    vi.stubGlobal('fetch', fetchReview)
    window.history.pushState({}, '', '/review/test')
    render(<App />)
    expect(await screen.findByText('approved')).toBeInTheDocument()
    expect(fetchReview).toHaveBeenCalledWith('/api/reports/test/auto-review',
      expect.objectContaining({ method: 'POST' }))
    expect(screen.queryByRole('checkbox')).toBeNull()
  })

  it('only displays locations returned for the selected report', async () => {
    const fetchReport = vi.fn(async (_url: string) => Response.json({
      reportName: 'report.pdf',
      received: true,
      painLocations: [{ region: 'left_knee', label: 'Left knee', point: [.082, .46, .038] }],
    }))
    vi.stubGlobal('fetch', fetchReport)
    window.history.pushState({}, '', '/map/report-1')
    render(<App />)
    expect(await screen.findByRole('button', { name: 'Left knee' })).toHaveAttribute('aria-pressed', 'true')
    expect(fetchReport.mock.calls[0][0]).toBe('/api/reports/report-1/pain-locations')
    fireEvent.click(screen.getByRole('button', { name: 'organs' }))
    expect(screen.getByRole('button', { name: 'organs' })).toHaveAttribute('aria-pressed', 'true')
    expect(screen.getByRole('img', { name: /Left knee/ })).toBeInTheDocument()
    expect(screen.queryByText(/Nose|Lower back|Right shoulder/)).toBeNull()
  })

  it('keeps the model unmarked until the AI returns pain locations', async () => {
    vi.stubGlobal('fetch', vi.fn()
      .mockResolvedValueOnce(Response.json({ reportName: 'test.pdf', received: false, painLocations: [] }))
      .mockResolvedValueOnce(Response.json({ reportName: 'test.pdf', received: true, painLocations: [] })))
    window.history.pushState({}, '', '/map/report-2')
    render(<App />)
    fireEvent.click(await screen.findByRole('button', { name: 'Check again' }))
    await screen.findByText('No pain locations in this report.')
    expect(screen.getByRole('img', { name: /3D human skeleton/ })).toBeInTheDocument()
    expect(screen.queryByText('Reported pain')).toBeNull()
  })

  it('zooms out from the initial view and resets to full body', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => Response.json([])))
    window.history.pushState({}, '', '/map')
    render(<App />)
    await screen.findByText('Choose a report')
    const zoomOut = screen.getByRole('button', { name: 'Zoom out' })
    expect(zoomOut).toBeEnabled()
    fireEvent.click(zoomOut)
    expect(screen.getByLabelText('Zoom level')).toHaveTextContent('75%')
    fireEvent.click(zoomOut)
    expect(zoomOut).toBeDisabled()
    fireEvent.click(screen.getByRole('button', { name: 'Zoom in' }))
    expect(screen.getByLabelText('Zoom level')).toHaveTextContent('85%')
    fireEvent.click(screen.getByRole('button', { name: 'Full body' }))
    expect(screen.getByLabelText('Zoom level')).toHaveTextContent('100%')
  })

  it('pans to the head and feet at 500% while keeping rotation independent', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => Response.json([])))
    window.history.pushState({}, '', '/map')
    render(<App />)
    const center = await screen.findByTestId('model-center')
    const stage = screen.getByRole('img', { name: /3D human skeleton/ })
    vi.spyOn(stage, 'getBoundingClientRect').mockReturnValue(new DOMRect(0, 0, 720, 490))
    const zoom = screen.getByRole('button', { name: 'Zoom in' })
    for (let i = 0; i < 16; i++) fireEvent.click(zoom)
    expect(screen.getByLabelText('Zoom level')).toHaveTextContent('500%')
    expect(zoom).toBeDisabled()
    const drag = (x: number, y: number) => {
      const pointer = { pointerId: 1, isPrimary: true, button: 0 }
      fireEvent.pointerDown(stage, { ...pointer, clientX: 360, clientY: 245 })
      fireEvent.pointerMove(stage, { ...pointer, clientX: x, clientY: y })
      fireEvent.pointerUp(stage, { ...pointer, clientX: x, clientY: y })
    }
    for (let i = 0; i < 3; i++) drag(365, 645)
    expect(Number(center.textContent)).toBeCloseTo(.95)
    expect(screen.getByTestId('model-angle')).toHaveTextContent('0')
    for (let i = 0; i < 5; i++) drag(360, -155)
    expect(Number(center.textContent)).toBeCloseTo(-.95)
    drag(460, 255)
    expect(Number(screen.getByTestId('model-angle').textContent)).toBeCloseTo(1.2)
    expect(Number(center.textContent)).toBeCloseTo(-.95)
    fireEvent.click(screen.getByRole('button', { name: 'Full body' }))
    expect(Number(center.textContent)).toBe(0)
  })

  it('starts an English video after a guest submits written symptoms', async () => {
    const fetchStory = vi.fn(async (url:string) => Response.json(url.endsWith('/symptoms')
      ? { id:'written', revision:3, language:'English', storyStatus:'generated' }
      : url.endsWith('/jobs') ? { id:'job',state:'queued' }
      : url.endsWith('/summary')
        ? { revision: 3, summary: {en:'Your report notes pain.', ar:'ألم'}, facts: [],
            automatic_review: {accepted:1, rejected:1, left_for_review:0},
            excluded: [{source:'Page 1 · possible stroke',reason:'uncertain'}] }
        : { name:'Written symptoms', language:'English', storyStatus:'generated',jobId:'job',revision:3 }))
    vi.stubGlobal('fetch', fetchStory)
    window.history.pushState({}, '', '/upload')
    render(<App />)
    fireEvent.change(await screen.findByLabelText(/Symptoms/), {target:{value:'Pain.'}})
    fireEvent.click(screen.getByRole('checkbox'))
    fireEvent.click(screen.getByRole('button', {name:'Generate video'}))
    expect(await screen.findByText('Your report notes pain.')).toBeInTheDocument()
    expect(screen.getByText(/Findings approved automatically/)).toBeInTheDocument()
    expect(screen.getByText(/Uncertain wording/)).toBeInTheDocument()
    expect(screen.queryByRole('button', {name:'Approve'})).toBeNull()
    expect(fetchStory.mock.calls.some(([url])=>url.endsWith('/review'))).toBe(false)
    expect(window.location.pathname).toBe('/player/written')
    expect(fetchStory).toHaveBeenCalledWith('/api/reports/written/jobs',expect.objectContaining({
      method:'POST',body:JSON.stringify({revision:3, language:'English'}),
    }))
  })

  it('shows the reviewed narrative and actual lab values', async () => {
    vi.stubGlobal('fetch', vi.fn(async (url: string) => Response.json(url.endsWith('/summary')
      ? { summary: { en: 'Reviewed results', ar: 'نتائج' }, facts: [{ id: 'f1', title: 'Glucose', value: '148', unit: 'mg/dL' }] }
      : { name:'test', language:'English', storyStatus:'generated' })))
    window.history.pushState({}, '', '/generate/test')
    render(<App />)
    expect(await screen.findByText('Reviewed results')).toBeInTheDocument()
    expect(screen.getByText(/148 mg/)).toBeInTheDocument()
  })
})
