export type RhythmPhase = 'activity' | 'rest'

export interface RhythmCurrent {
  sessionId: number
  phaseId: number
  title: string
  phase: RhythmPhase
  round: number
  totalRounds: number
  activitySeconds: number
  restSeconds: number
  phaseStartedAt: string
  phaseEndsAt: string
  sessionEndsAt: string
  remainingSeconds: number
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

export interface RhythmStartResponse {
  success: boolean
  message?: string
  state?: RhythmCurrent
}
