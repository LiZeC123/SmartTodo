import axios from 'axios'
import type { RhythmHistory } from '@/features/clocks/types'

export async function fetchRhythmHistory(): Promise<RhythmHistory[]> {
  return (await axios.get<RhythmHistory[]>('/rhythm/history')).data
}

export async function fetchRecentRhythmNames(): Promise<string[]> {
  return (await axios.get<string[]>('/rhythm/recent-names')).data
}
