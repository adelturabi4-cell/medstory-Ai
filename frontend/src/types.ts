export type FactStatus = 'pending' | 'approved' | 'corrected' | 'rejected'
export type ReportStatus = 'uploaded' | 'reviewing' | 'ready'
export type Language = 'English' | 'Arabic' | 'Both'
export type Bilingual = { en: string; ar: string }
export type Track = { video: string; captions: string; subtitles: string; audio: string; transcript: string; described: string }

export interface MedicalFact {
  id: string
  category: 'condition' | 'symptom' | 'laboratory' | 'timeline'
  title: string
  value: string
  detail?: string
  unit?: string
  referenceRange?: string
  source: string
  status: FactStatus
}

export interface Report {
  id: string
  name: string
  uploadedAt: string
  type: string
  size: number
  reviewStatus: ReportStatus
  videoUrl?: string
  captionsUrl?: string
  storyStatus: 'not_started' | 'generated'
  url: string | null
  language: Language
  sourceLanguage: string
  written: boolean
  revision: number
  jobId: string | null
  jobState: string | null
  noteId?: string
  noteError?: string
}
export interface Measurement {
  name: string
  value: string | null
  unit: string | null
  qualifier: string | null
  reference_interval: string[] | null
  reference_unit: string | null
  flag: string | null
}
export interface Evidence {
  blocked: string[]
  issues: string[]
  symptom_id: string | null
  original_quote: string
  measurement: Measurement | null
  source: { page: number; start: number; end: number; method: string }
}
export interface Review extends Report {
  facts: MedicalFact[]
  evidence: Record<string, Evidence>
  automatic_review?: { accepted: number; rejected: number; left_for_review: number }
  exclusions?: Record<string,string>
  source_method?: string
  source_reviewed: boolean
  summary: Bilingual | null
  pages: { page: number; text: string; method?: string; quality?: { warnings: string[] } }[]
  events: { text: string; event_date: string | null; page: number }[]
}
export interface Story {
  state: 'queued' | 'running' | 'ready' | 'failed'
  error?: string
  phase: string
  elapsed_seconds: number
  frames: Record<string, { submitted: number; total: number }>
  tracks: Record<string, Track>
  credits?: { name: string; attribution: string; license: string; source_url: string }[]
}
