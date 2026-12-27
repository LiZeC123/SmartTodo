import type { ActiveClock } from './types'

export type ClockSound = 'focus-end' | 'short'

/** Sound caused by the clock crossing a boundary, never by a manual command. */
export function transitionSound(
  previous: ActiveClock | null,
  next: ActiveClock | null,
  nowMs: number
): ClockSound | null {
  if (!previous || nowMs < previous.phaseEndsAtMs) return null
  if (next && next.id !== previous.id) return null
  if (!next) return 'short'
  if (next.phaseId === previous.phaseId) return null
  return next.phase === 'rest' ? 'focus-end' : 'short'
}
