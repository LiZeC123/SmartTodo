import axios from 'axios'

export interface WeatherSettings {
  success?: boolean
  enabled: boolean
  cityCode: string
  hasApiKey: boolean
  message?: string
}

export interface WeatherSettingsPayload {
  enabled: boolean
  cityCode: string
  apiKey?: string
}

export interface PhoneDockSettings {
  hasActive: boolean
  keyHint: string | null
  createdAtMs: number | null
  uploadPath: string
}

export interface PhoneDockGeneratedKey extends PhoneDockSettings {
  success: boolean
  sk: string
}

export async function fetchWeatherSettings(): Promise<WeatherSettings> {
  return (await axios.get<WeatherSettings>('/settings/weather')).data
}

export async function saveWeatherSettings(
  payload: WeatherSettingsPayload
): Promise<WeatherSettings> {
  return (await axios.put<WeatherSettings>('/settings/weather', payload)).data
}

export async function clearWeatherSettings(): Promise<WeatherSettings> {
  return (await axios.delete<WeatherSettings>('/settings/weather')).data
}

export async function fetchPhoneDockSettings(): Promise<PhoneDockSettings> {
  return (await axios.get<PhoneDockSettings>('/settings/phonedock')).data
}

export async function generatePhoneDockKey(): Promise<PhoneDockGeneratedKey> {
  return (await axios.post<PhoneDockGeneratedKey>('/settings/phonedock/sk')).data
}

export async function revokePhoneDockKey(): Promise<PhoneDockSettings> {
  return (await axios.delete<PhoneDockSettings>('/settings/phonedock/sk')).data
}

export function getSettingsErrorMessage(error: unknown): string {
  if (axios.isAxiosError<{ message?: string }>(error)) {
    return error.response?.data?.message || '请求失败，请稍后重试'
  }
  return error instanceof Error ? error.message : '请求失败，请稍后重试'
}
