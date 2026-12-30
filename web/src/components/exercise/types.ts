export type ExerciseStatus = 'active' | 'completed'

export interface ExerciseRecord {
  id: number
  activity: string
  status: ExerciseStatus
  startTime: string
  endTime: string | null
  durationSeconds: number | null
  durationMinutes: number | null
  workload?: string | null
  note: string
  elapsedSeconds?: number
  hasTrack?: boolean
  trackId?: number | null
  trackDetailsAvailable?: boolean
}

export interface PhoneDockTrackDetail {
  id: number
  uploadId: string
  revision: number
  receivedAtMs: number
  exportedAtMs: number
  algorithmVersion: number
  startedAtMs: number
  endedAtMs: number
  activeDurationMs: number
  distanceM: number
  averagePaceSecPerKm: number | null
  rawPointCount: number
  computedPointCount: number
  eventCount: number
  hasDetails: boolean
  hasRawData: boolean
  detailsDeletedAtMs: number | null
  shapeSegments: number[][][]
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
