import { isCountdownClock, type ActiveClock, type ClockKind } from './types'

export type ClockSound = 'focus-end' | 'short'
export type ClockPageMode = 'loading' | 'idle' | 'own' | 'occupied'

/** A boundary sound is stale after this delay and must not be replayed. */
export const SOUND_MAX_LATENESS_MS = 2 * 60 * 1000

export function getClockPageMode(
  ownKind: ClockKind,
  active: ActiveClock | null,
  configured: boolean
): ClockPageMode {
  if (!configured) return 'loading'
  if (active === null) return 'idle'
  return active.kind === ownKind ? 'own' : 'occupied'
}

export function formatElapsedDuration(totalSeconds: number): string {
  const seconds = Math.max(0, Math.floor(totalSeconds))
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const rest = seconds % 60
  return `${String(hours).padStart(2, '0')}:${String(minutes).padStart(2, '0')}:${String(rest).padStart(2, '0')}`
}

/** Sound caused by the clock crossing a boundary, never by a manual command. */
export function transitionSound(
  previous: ActiveClock | null,
  next: ActiveClock | null,
  nowMs: number
): ClockSound | null {
  if (!previous || !isCountdownClock(previous) || nowMs < previous.phaseEndsAtMs) return null
  if (nowMs - previous.phaseEndsAtMs > SOUND_MAX_LATENESS_MS) return null
  if (next && next.id !== previous.id) return null
  if (!next) return 'short'
  if (!isCountdownClock(next)) return null
  if (next.phaseId === previous.phaseId) return null
  return next.phase === 'rest' ? 'focus-end' : 'short'
}
