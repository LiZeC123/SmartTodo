import axios from 'axios'

export const ANALYTICS_DAYS = [7, 30] as const
export type AnalyticsDays = (typeof ANALYTICS_DAYS)[number]
export type AnalyticsSourceKey = 'tomato' | 'rhythm' | 'exercise'

export interface AnalyticsRange {
  days: AnalyticsDays
  from: string
  to: string
  timezone: string
}

export interface AnalyticsSource {
  summary: Record<string, number>
  trend: Array<Record<string, string | number> & { date: string }>
}

export interface AnalyticsOverview {
  range: AnalyticsRange
  sources: Record<AnalyticsSourceKey, AnalyticsSource>
}

export async function fetchAnalyticsOverview(days: AnalyticsDays): Promise<AnalyticsOverview> {
  const response = await axios.get<AnalyticsOverview>('/analytics/overview', {
    params: { days }
  })
  return response.data
}
