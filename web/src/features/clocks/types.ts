export type ClockKind = 'tomato' | 'rhythm'
export type ClockPhase = 'focus' | 'rest'

export interface ActiveClock {
  id: number
  kind: ClockKind
  title: string
  itemId: number | null
  phaseId: number
  phase: ClockPhase
  round: number
  totalRounds: number
  focusSeconds: number
  restSeconds: number
  phaseSeconds: number
  phaseStartedAtMs: number
  phaseEndsAtMs: number
  clockEndsAtMs: number
  remainingMs: number
  revision: number
}

export interface ClockSnapshot {
  serverNowMs: number
  active: ActiveClock | null
}

export interface ClockCommandResponse {
  success: boolean
  message: string
  snapshot: ClockSnapshot
}

export interface RhythmStartPayload {
  title: string
  activityMinutes: number
  restMinutes: number
  rounds: number
}

export interface RhythmHistory {
  id: number
  title: string
  endReason: 'completed' | 'stopped'
  startedAt: string
  endedAt: string
  plannedRounds: number
  completedRounds: number
  activitySeconds: number
  restSeconds: number
}
