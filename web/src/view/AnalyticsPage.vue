<script setup lang="ts">
import axios from 'axios'
import dayjs from 'dayjs'
import {
  BarController,
  BarElement,
  CategoryScale,
  Chart,
  Legend,
  LinearScale,
  Tooltip
} from 'chart.js'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import {
  ANALYTICS_DAYS,
  fetchAnalyticsOverview,
  type AnalyticsDays,
  type AnalyticsOverview,
  type AnalyticsSourceKey
} from '@/features/analytics/api'

Chart.register(BarController, BarElement, CategoryScale, LinearScale, Tooltip, Legend)

const SOURCE_LABELS: Record<AnalyticsSourceKey, string> = {
  tomato: '番茄钟',
  rhythm: '节律时钟',
  exercise: '运动'
}

const days = ref<AnalyticsDays>(7)
const overview = ref<AnalyticsOverview | null>(null)
const loading = ref(true)
const error = ref('')
const chartSource = ref<AnalyticsSourceKey>('tomato')
const chartMetric = ref<'time' | 'count'>('time')
const chartCanvas = ref<HTMLCanvasElement | null>(null)
let chart: Chart | null = null
let loadVersion = 0

const rangeLabel = computed(() => {
  if (!overview.value) return ''
  const range = overview.value.range
  return `${dayjs(range.from).format('M月D日')} — ${dayjs(range.to).format('M月D日')}`
})

const selectedSourceEmpty = computed(() => {
  if (!overview.value) return false
  return Object.values(overview.value.sources[chartSource.value].summary).every(
    (value) => value === 0
  )
})

function durationLabel(totalSeconds: number): string {
  const seconds = Math.max(0, Math.floor(totalSeconds))
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  if (hours > 0) return `${hours} 小时 ${minutes} 分`
  if (minutes > 0) return `${minutes} 分钟`
  return `${seconds} 秒`
}

function numeric(day: Record<string, string | number>, key: string): number {
  return Number(day[key] ?? 0)
}

function chartDatasets() {
  if (!overview.value) return { labels: [] as string[], datasets: [] }
  const source = overview.value.sources[chartSource.value]
  const labels = source.trend.map((day) => dayjs(day.date).format('M/D'))
  if (chartSource.value === 'rhythm' || chartMetric.value === 'time') {
    if (chartSource.value === 'rhythm') {
      return {
        labels,
        datasets: [
          {
            label: '活动（分钟）',
            data: source.trend.map((day) => numeric(day, 'activitySeconds') / 60),
            backgroundColor: 'rgba(47, 125, 114, 0.82)',
            borderRadius: 4
          },
          {
            label: '休息（分钟）',
            data: source.trend.map((day) => numeric(day, 'restSeconds') / 60),
            backgroundColor: 'rgba(155, 197, 191, 0.8)',
            borderRadius: 4
          }
        ]
      }
    }
    const key = chartSource.value === 'tomato' ? 'focusSeconds' : 'durationSeconds'
    const color = chartSource.value === 'tomato' ? 'rgba(196, 116, 86, 0.84)' : 'rgba(77, 114, 147, 0.86)'
    return {
      labels,
      datasets: [
        {
          label: '时长（分钟）',
          data: source.trend.map((day) => numeric(day, key) / 60),
          backgroundColor: color,
          borderRadius: 4
        }
      ]
    }
  }
  const key = chartSource.value === 'tomato' ? 'completedCount' : 'completedCount'
  const label = chartSource.value === 'tomato' ? '完成番茄（个）' : '运动次数（次）'
  const color = chartSource.value === 'tomato' ? 'rgba(196, 116, 86, 0.84)' : 'rgba(77, 114, 147, 0.86)'
  return {
    labels,
    datasets: [
      {
        label,
        data: source.trend.map((day) => numeric(day, key)),
        backgroundColor: color,
        borderRadius: 4
      }
    ]
  }
}

function destroyChart(): void {
  chart?.destroy()
  chart = null
}

function drawChart(): void {
  destroyChart()
  if (!chartCanvas.value || !overview.value || selectedSourceEmpty.value) return
  const { labels, datasets } = chartDatasets()
  chart = new Chart(chartCanvas.value, {
    type: 'bar',
    data: { labels, datasets },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      animation: { duration: 180 },
      interaction: { mode: 'index', intersect: false },
      plugins: {
        legend: {
          display: datasets.length > 1,
          position: 'top',
          align: 'end',
          labels: { usePointStyle: true, boxWidth: 8, color: '#667685' }
        },
        tooltip: { backgroundColor: 'rgba(31, 43, 54, 0.92)', padding: 10, cornerRadius: 8 }
      },
      scales: {
        x: {
          stacked: chartSource.value === 'rhythm',
          grid: { display: false },
          ticks: { color: '#8896a3', maxRotation: 0, autoSkip: true, maxTicksLimit: 10 }
        },
        y: {
          beginAtZero: true,
          stacked: chartSource.value === 'rhythm',
          grid: { color: 'rgba(31, 43, 54, 0.06)' },
          ticks: { color: '#8896a3', precision: 0 }
        }
      }
    }
  })
}

async function load(nextDays: AnalyticsDays = days.value): Promise<void> {
  const version = ++loadVersion
  loading.value = true
  error.value = ''
  try {
    const result = await fetchAnalyticsOverview(nextDays)
    if (version !== loadVersion) return
    overview.value = result
    days.value = nextDays
  } catch (cause) {
    if (version !== loadVersion) return
    if (axios.isAxiosError(cause)) {
      error.value = cause.response?.data?.message || '数据分析加载失败，请稍后重试。'
    } else {
      error.value = '数据分析加载失败，请稍后重试。'
    }
  } finally {
    if (version === loadVersion) loading.value = false
  }
}

async function selectDays(nextDays: AnalyticsDays): Promise<void> {
  if (days.value === nextDays && !loading.value) return
  await load(nextDays)
}

function selectSource(source: AnalyticsSourceKey): void {
  chartSource.value = source
  if (source === 'rhythm') chartMetric.value = 'time'
}

watch(
  () => [overview.value, chartSource.value, chartMetric.value] as const,
  async () => {
    await nextTick()
    drawChart()
  }
)

onMounted(() => {
  document.title = '数据分析'
  void load()
})

onBeforeUnmount(destroyChart)
</script>

<template>
  <main class="analytics-page">
    <header class="page-heading">
      <div>
        <p class="eyebrow">数据分析</p>
        <h1>看见自己的节奏</h1>
        <p class="heading-copy">汇总番茄钟、节律时钟和运动记录，只展示已经结算的实际时长。</p>
      </div>
      <div class="range-switch" aria-label="统计时间范围">
        <button
          v-for="option in ANALYTICS_DAYS"
          :key="option"
          type="button"
          :class="{ 'is-active': days === option }"
          :aria-pressed="days === option"
          :disabled="loading"
          @click="selectDays(option)"
        >
          近 {{ option }} 天
        </button>
      </div>
    </header>

    <p v-if="error" class="page-error" role="alert">
      {{ error }}
      <button type="button" @click="load()">重试</button>
    </p>

    <section v-if="loading && !overview" class="state-panel" aria-live="polite">
      正在汇总数据…
    </section>

    <template v-else-if="overview">
      <p class="range-caption">{{ rangeLabel }} · {{ overview.range.timezone }}</p>

      <div class="summary-grid">
        <section class="summary-card summary-card--tomato" aria-labelledby="tomato-summary-title">
          <p class="eyebrow">番茄钟</p>
          <h2 id="tomato-summary-title">专注</h2>
          <dl>
            <div>
              <dt>完成番茄</dt>
              <dd>{{ overview.sources.tomato.summary.completedCount }}<small>个</small></dd>
            </div>
            <div>
              <dt>专注时长</dt>
              <dd>{{ durationLabel(overview.sources.tomato.summary.focusSeconds) }}</dd>
            </div>
            <div>
              <dt>日均专注</dt>
              <dd>{{ durationLabel(overview.sources.tomato.summary.focusSeconds / days) }}</dd>
            </div>
          </dl>
        </section>

        <section class="summary-card summary-card--rhythm" aria-labelledby="rhythm-summary-title">
          <p class="eyebrow">节律时钟</p>
          <h2 id="rhythm-summary-title">节奏</h2>
          <dl>
            <div>
              <dt>活动时长</dt>
              <dd>{{ durationLabel(overview.sources.rhythm.summary.activitySeconds) }}</dd>
            </div>
            <div>
              <dt>休息时长</dt>
              <dd>{{ durationLabel(overview.sources.rhythm.summary.restSeconds) }}</dd>
            </div>
            <div>
              <dt>完成轮数</dt>
              <dd>{{ overview.sources.rhythm.summary.completedRounds }}<small>轮</small></dd>
            </div>
          </dl>
        </section>

        <section class="summary-card summary-card--exercise" aria-labelledby="exercise-summary-title">
          <p class="eyebrow">运动</p>
          <h2 id="exercise-summary-title">行动</h2>
          <dl>
            <div>
              <dt>运动次数</dt>
              <dd>{{ overview.sources.exercise.summary.completedCount }}<small>次</small></dd>
            </div>
            <div>
              <dt>运动时长</dt>
              <dd>{{ durationLabel(overview.sources.exercise.summary.durationSeconds) }}</dd>
            </div>
            <div>
              <dt>日均运动</dt>
              <dd>{{ durationLabel(overview.sources.exercise.summary.durationSeconds / days) }}</dd>
            </div>
          </dl>
        </section>
      </div>

      <section class="trend-panel" aria-labelledby="trend-title">
        <header class="trend-heading">
          <div>
            <p class="eyebrow">每日趋势</p>
            <h2 id="trend-title">{{ SOURCE_LABELS[chartSource] }}记录</h2>
          </div>
          <div class="source-switch" aria-label="数据来源">
            <button
              v-for="(label, source) in SOURCE_LABELS"
              :key="source"
              type="button"
              :class="{ 'is-active': chartSource === source }"
              :aria-pressed="chartSource === source"
              @click="selectSource(source)"
            >
              {{ label }}
            </button>
          </div>
        </header>

        <div v-if="chartSource !== 'rhythm'" class="metric-switch" aria-label="指标">
          <button
            type="button"
            :class="{ 'is-active': chartMetric === 'time' }"
            :aria-pressed="chartMetric === 'time'"
            @click="chartMetric = 'time'"
          >
            时长
          </button>
          <button
            type="button"
            :class="{ 'is-active': chartMetric === 'count' }"
            :aria-pressed="chartMetric === 'count'"
            @click="chartMetric = 'count'"
          >
            {{ chartSource === 'tomato' ? '完成数' : '次数' }}
          </button>
        </div>

        <p v-if="selectedSourceEmpty" class="trend-empty">所选时段暂无{{ SOURCE_LABELS[chartSource] }}记录。</p>
        <div v-show="!selectedSourceEmpty" class="chart-wrap">
          <canvas ref="chartCanvas" aria-label="所选来源的每日趋势图" role="img"></canvas>
        </div>
      </section>
    </template>
  </main>
</template>

<style scoped>
.analytics-page {
  width: min(1120px, calc(100% - 32px));
  margin: 0 auto;
  padding: 34px 0 48px;
}

.page-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  margin-bottom: 16px;
  gap: 20px;
}

.eyebrow {
  margin: 0 0 5px;
  color: var(--color-accent);
  font-size: 11px;
  font-weight: 750;
  letter-spacing: 0.11em;
}

.page-heading h1 {
  margin: 0;
  font-size: clamp(25px, 3.2vw, 34px);
  letter-spacing: -0.035em;
  line-height: 1.25;
}

.heading-copy {
  max-width: 68ch;
  margin: 8px 0 0;
  color: var(--color-text-muted);
}

.range-switch,
.source-switch,
.metric-switch {
  display: flex;
  flex-wrap: wrap;
  padding: 3px;
  gap: 3px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-pill);
  background: var(--color-surface-subtle);
}

.range-switch {
  flex: 0 0 auto;
}

.range-switch button,
.source-switch button,
.metric-switch button {
  padding: 6px 12px;
  color: var(--color-text-muted);
  border: 0;
  border-radius: var(--radius-pill);
  background: transparent;
  cursor: pointer;
  font-size: 12px;
  font-weight: 650;
}

.range-switch button.is-active,
.source-switch button.is-active,
.metric-switch button.is-active {
  color: var(--color-accent-strong);
  background: var(--color-surface);
  box-shadow: var(--shadow-sm);
}

.range-switch button:disabled {
  cursor: wait;
  opacity: 0.6;
}

.page-error,
.state-panel {
  margin: 16px 0;
  padding: 16px 18px;
  color: var(--color-text-muted);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
}

.page-error {
  color: var(--color-danger);
  background: var(--color-danger-soft);
}

.page-error button {
  margin-left: 8px;
  padding: 0;
  color: inherit;
  border: 0;
  background: none;
  cursor: pointer;
  font-weight: 650;
  text-decoration: underline;
}

.range-caption {
  margin: 0 0 10px;
  color: var(--color-text-soft);
  font-size: 12px;
}

.summary-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
}

.summary-card {
  --summary-color: var(--color-accent);
  padding: 20px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background:
    radial-gradient(circle at 100% 0%, var(--summary-glow), transparent 52%),
    var(--color-surface);
  box-shadow: var(--shadow-sm);
}

.summary-card--tomato {
  --summary-color: #a45d43;
  --summary-glow: rgba(232, 192, 173, 0.4);
}

.summary-card--rhythm {
  --summary-color: #286b65;
  --summary-glow: rgba(177, 213, 207, 0.43);
}

.summary-card--exercise {
  --summary-color: #426c98;
  --summary-glow: rgba(178, 202, 222, 0.4);
}

.summary-card .eyebrow {
  color: var(--summary-color);
}

.summary-card h2 {
  margin: 0 0 14px;
  font-size: 22px;
  letter-spacing: -0.02em;
}

.summary-card dl {
  display: grid;
  margin: 0;
  gap: 9px;
}

.summary-card dl div {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  padding-top: 8px;
  gap: 10px;
  border-top: 1px solid var(--color-border);
}

.summary-card dt {
  color: var(--color-text-muted);
  font-size: 12px;
}

.summary-card dd {
  margin: 0;
  color: var(--summary-color);
  font-size: 16px;
  font-variant-numeric: tabular-nums;
  font-weight: 700;
  text-align: right;
}

.summary-card small {
  margin-left: 3px;
  color: var(--color-text-muted);
  font-size: 11px;
  font-weight: 500;
}

.trend-panel {
  margin-top: 18px;
  padding: 22px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  box-shadow: var(--shadow-sm);
}

.trend-heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}

.trend-heading h2 {
  margin: 0;
  font-size: 20px;
}

.metric-switch {
  width: fit-content;
  margin: 14px 0 0 auto;
}

.chart-wrap {
  position: relative;
  height: 310px;
  margin-top: 8px;
}

.trend-empty {
  margin: 26px 0 10px;
  padding: 38px 16px;
  color: var(--color-text-muted);
  border: 1px dashed var(--color-border-strong);
  border-radius: var(--radius-md);
  background: var(--color-surface-subtle);
  text-align: center;
}

@media (max-width: 900px) {
  .summary-grid {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 640px) {
  .analytics-page {
    width: calc(100% - 20px);
    padding-top: 22px;
  }

  .page-heading,
  .trend-heading {
    align-items: flex-start;
    flex-direction: column;
  }

  .heading-copy {
    display: none;
  }

  .chart-wrap {
    height: 260px;
  }

  .trend-panel {
    padding: 18px 14px;
  }
}
</style>
