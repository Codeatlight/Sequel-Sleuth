import type { CaseEvent, Done, Step } from './api'

/** A question the visitor asked, kept in this browser so the case can be reopened without asking again. */
export interface HistoryEntry {
  id: string
  at: number // milliseconds since 1970
  question: string
  dbId: string
  dbLabel: string
  steps: Step[]
  done: Done | null
  error: string | null
}

const KEY = 'sequel-sleuth-history'
const MAX_ENTRIES = 25
const MAX_ROWS = 200 // rows kept per answer; the query is kept too, so the rest can be checked in the table browser

export function loadHistory(): HistoryEntry[] {
  try {
    const list = JSON.parse(localStorage.getItem(KEY) ?? '[]')
    return Array.isArray(list) ? list : []
  } catch {
    return []
  }
}

export function storeHistory(list: HistoryEntry[]) {
  // When storage is full, keep the newer half and try again
  for (let keep = list.length; keep >= 0; keep = keep ? Math.floor(keep / 2) : -1) {
    try {
      if (keep) localStorage.setItem(KEY, JSON.stringify(list.slice(0, keep)))
      else localStorage.removeItem(KEY)
      return
    } catch {
      // Too large, or storage is blocked
    }
  }
}

/** Builds an entry from a live case's events, or null when nothing worth keeping happened (a refused question). */
export function toEntry(question: string, dbId: string, dbLabel: string, events: CaseEvent[]): HistoryEntry | null {
  const steps = events.flatMap((e) => (e.type === 'step' ? [e.step] : []))
  const found = events.find((e): e is Done => e.type === 'done') ?? null
  const failed = events.find((e) => e.type === 'error')
  if (!found && steps.length === 0) return null
  const done = found && found.rows.length > MAX_ROWS ? { ...found, rows: found.rows.slice(0, MAX_ROWS), truncated: true } : found
  return {
    id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
    at: Date.now(),
    question,
    dbId,
    dbLabel,
    steps,
    done,
    error: failed && failed.type === 'error' ? failed.message : null,
  }
}

export const addEntry = (list: HistoryEntry[], entry: HistoryEntry) => [entry, ...list].slice(0, MAX_ENTRIES)
