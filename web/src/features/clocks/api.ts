import axios from 'axios'
import type { ClockCommandResponse, ClockSnapshot, RhythmStartPayload } from './types'

export async function fetchClockSnapshot(): Promise<ClockSnapshot> {
  const response = await axios.get<ClockSnapshot>('/clocks/current')
  return response.data
}

export async function startTomatoClock(itemId: number): Promise<ClockCommandResponse> {
  const response = await axios.post<ClockCommandResponse>('/clocks/tomato/start', { id: itemId })
  return response.data
}

export async function finishTomatoClock(clockId: number): Promise<ClockCommandResponse> {
  const response = await axios.post<ClockCommandResponse>('/clocks/tomato/finish', { clockId })
  return response.data
}

export async function cancelTomatoClock(
  clockId: number,
  reason: string
): Promise<ClockCommandResponse> {
  const response = await axios.post<ClockCommandResponse>('/clocks/tomato/cancel', {
    clockId,
    reason
  })
  return response.data
}

export async function startRhythmClock(payload: RhythmStartPayload): Promise<ClockCommandResponse> {
  const response = await axios.post<ClockCommandResponse>('/clocks/rhythm/start', payload)
  return response.data
}

export async function stopRhythmClock(clockId: number): Promise<ClockCommandResponse> {
  const response = await axios.post<ClockCommandResponse>('/clocks/rhythm/stop', { clockId })
  return response.data
}

export async function startExerciseRecord(activity: string): Promise<ClockCommandResponse> {
  try {
    const response = await axios.post<ClockCommandResponse>('/exercise/start', { activity })
    return response.data
  } catch (error) {
    if (axios.isAxiosError<ClockCommandResponse>(error) && error.response?.data?.snapshot) {
      return error.response.data
    }
    throw error
  }
}

export async function finishExerciseRecord(recordId: number): Promise<ClockCommandResponse> {
  try {
    const response = await axios.post<ClockCommandResponse>(
      `/exercise/records/${recordId}/finish`
    )
    return response.data
  } catch (error) {
    if (axios.isAxiosError<ClockCommandResponse>(error) && error.response?.data?.snapshot) {
      return error.response.data
    }
    throw error
  }
}

export function getClockErrorMessage(error: unknown): string {
  if (axios.isAxiosError<{ message?: string }>(error)) {
    return error.response?.data?.message || '请求失败，请稍后重试'
  }
  return error instanceof Error ? error.message : '请求失败，请稍后重试'
}
