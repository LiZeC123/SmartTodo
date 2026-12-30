import axios from 'axios'
import type { ExerciseRecord, PhoneDockTrackDetail } from '@/components/exercise/types'

export interface ExerciseTrackDetailResponse {
  success: boolean
  record: ExerciseRecord
  track: PhoneDockTrackDetail
}

export async function fetchExerciseTrack(recordId: number): Promise<ExerciseTrackDetailResponse> {
  return (await axios.get<ExerciseTrackDetailResponse>(`/exercise/records/${recordId}/track`)).data
}

export async function deleteExerciseTrackDetails(
  recordId: number
): Promise<ExerciseTrackDetailResponse> {
  return (
    await axios.delete<ExerciseTrackDetailResponse>(`/exercise/records/${recordId}/track/details`)
  ).data
}
