export type ExerciseStatus = 'active' | 'completed'

export interface ExerciseRecord {
  id: number
  activity: string
  status: ExerciseStatus
  startTime: string
  endTime: string | null
  durationSeconds: number | null
  durationMinutes: number | null
  note: string
  elapsedSeconds?: number
}

export interface ExerciseState {
  recentActivities: string[]
}

export interface ExerciseRecordsPage {
  records: ExerciseRecord[]
  totalCount: number
  offset: number
  limit: number
}
