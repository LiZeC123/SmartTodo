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

export function getSettingsErrorMessage(error: unknown): string {
  if (axios.isAxiosError<{ message?: string }>(error)) {
    return error.response?.data?.message || '请求失败，请稍后重试'
  }
  return error instanceof Error ? error.message : '请求失败，请稍后重试'
}
