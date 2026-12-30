<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import ClockProgressRing from '@/components/clocks/ClockProgressRing.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { useClockRuntime } from '@/features/clocks/runtime'
import { getClockPageMode } from '@/features/clocks/model'
import type { RhythmHistory } from '@/features/clocks/types'
import { fetchRecentRhythmNames, fetchRhythmHistory } from '@/features/rhythm/api'

interface StoredSettings {
  activityMinutes: number
  restMinutes: number
  rounds: number
}

const SETTINGS_KEY = 'smarttodo.rhythm.settings'
const MAX_TOTAL_SECONDS = 24 * 60 * 60

const runtime = useClockRuntime()
const title = ref('')
const activityMinutes = ref(45)
const restMinutes = ref(10)
const rounds = ref(2)
const recentNames = ref<string[]>([])
const history = ref<RhythmHistory[]>([])
const loading = ref(true)
const pageError = ref('')
const notice = ref('')
const confirmingStop = ref(false)

const active = computed(() => runtime.active.value)
const rhythmClock = computed(() => (active.value?.kind === 'rhythm' ? active.value : null))
const clockMode = computed(() =>
  getClockPageMode('rhythm', active.value, runtime.configured.value)
)
const clockReady = computed(() => clockMode.value !== 'loading')
const blockedByOtherClock = computed(() => clockMode.value === 'occupied')

const totalSeconds = computed(() => {
  const activity = Number(activityMinutes.value)
  const rest = Number(restMinutes.value)
  const count = Number(rounds.value)
  if (![activity, rest, count].every(Number.isFinite)) return 0
  return Math.max(0, (activity + rest) * count * 60)
})

function loadSettings(): void {
  try {
    const raw = localStorage.getItem(SETTINGS_KEY)
    if (!raw) return
    const saved = JSON.parse(raw) as Partial<StoredSettings>
    if (Number.isInteger(saved.activityMinutes) && Number(saved.activityMinutes) > 0) {
      activityMinutes.value = saved.activityMinutes!
    }
    if (Number.isInteger(saved.restMinutes) && Number(saved.restMinutes) > 0) {
      restMinutes.value = saved.restMinutes!
    }
    if (Number.isInteger(saved.rounds) && Number(saved.rounds) > 0) {
      rounds.value = saved.rounds!
    }
  } catch {
    // Invalid local preferences fall back to the defaults.
  }
}

function saveSettings(): void {
  localStorage.setItem(
    SETTINGS_KEY,
    JSON.stringify({
      activityMinutes: activityMinutes.value,
      restMinutes: restMinutes.value,
      rounds: rounds.value
    })
  )
}

function validate(): string {
  if (!title.value.trim()) return '请输入活动名称。'
  const activity = Number(activityMinutes.value)
  const rest = Number(restMinutes.value)
  const count = Number(rounds.value)
  if (!Number.isInteger(activity) || activity < 1 || activity > 240) {
    return '活动时长必须是 1 到 240 分钟的整数。'
  }
  if (!Number.isInteger(rest) || rest < 1 || rest > 120) {
    return '休息时长必须是 1 到 120 分钟的整数。'
  }
  if (!Number.isInteger(count) || count < 1 || count > 12) {
    return '轮数必须是 1 到 12 的整数。'
  }
  if (totalSeconds.value > MAX_TOTAL_SECONDS) return '本次总时长不能超过 24 小时。'
  return ''
}

async function loadHistory(): Promise<void> {
  try {
    history.value = await fetchRhythmHistory()
  } catch {
    pageError.value = '节律历史加载失败。'
  }
}

async function loadRecent(): Promise<void> {
  try {
    recentNames.value = await fetchRecentRhythmNames()
  } catch {
    // History is non-critical for starting the clock.
  }
}

async function start(): Promise<void> {
  notice.value = ''
  pageError.value = validate()
  if (pageError.value) return
  const result = await runtime.startRhythm({
    title: title.value.trim(),
    activityMinutes: Number(activityMinutes.value),
    restMinutes: Number(restMinutes.value),
    rounds: Number(rounds.value)
  })
  if (!result.success) {
    pageError.value = result.message
    return
  }
  saveSettings()
  confirmingStop.value = false
  await loadRecent()
}

async function stop(): Promise<void> {
  const result = await runtime.stopRhythm()
  if (!result.success) {
    pageError.value = result.message
    return
  }
  confirmingStop.value = false
  await loadHistory()
}

function selectName(name: string): void {
  title.value = name
  pageError.value = ''
}

function formatDuration(seconds: number): string {
  const minutes = Math.floor(seconds / 60)
  const rest = seconds % 60
  const parts: string[] = []
  if (minutes >= 60) parts.push(`${Math.floor(minutes / 60)} 小时`)
  if (minutes % 60 > 0) parts.push(`${minutes % 60} 分钟`)
  if (rest > 0 || parts.length === 0) parts.push(`${rest} 秒`)
  return parts.join(' ')
}

function formatDateTime(value: string): string {
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  return new Intl.DateTimeFormat('zh-CN', {
    month: '2-digit',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
    hour12: false
  }).format(date)
}

watch(
  () => rhythmClock.value?.id ?? null,
  (currentId, previousId) => {
    if (previousId !== null && currentId === null) void loadHistory()
  }
)

onMounted(async () => {
  document.title = '节律时钟'
  void runtime.sync(false)
  loadSettings()
  await Promise.all([loadRecent(), loadHistory()])
  loading.value = false
})
onBeforeUnmount(() => {
  confirmingStop.value = false
})
</script>

<template>
  <div class="rhythm-page clock-page" data-clock-kind="rhythm">
    <header class="page-heading">
      <div>
        <p class="eyebrow">节律时钟</p>
        <h1>跟着节律，松紧有度</h1>
        <p class="heading-copy">
          活动一段时间，休息一段时间；按计划轮数自动轮转，最后一轮结束后自动停止。
        </p>
      </div>
      <RouterLink to="/tomato" class="secondary-link">切换到番茄钟 →</RouterLink>
    </header>

    <p v-if="pageError" class="page-error" role="alert">{{ pageError }}</p>
    <p v-if="notice" class="page-notice" role="status">{{ notice }}</p>

    <div v-if="loading" class="loading-panel">正在加载节律时钟…</div>

    <template v-else-if="rhythmClock">
      <section class="active-panel">
        <ClockProgressRing
          :progress="runtime.progress.value"
          :time="runtime.formattedRemaining.value"
          :caption="rhythmClock.phase === 'focus' ? '本轮活动剩余' : '本轮休息剩余'"
          :phase="rhythmClock.phase"
        />
        <div class="active-panel__content">
          <p class="eyebrow">
            {{ rhythmClock.phase === 'focus' ? '活动中' : '休息中' }} · 第
            {{ rhythmClock.round }} / {{ rhythmClock.totalRounds }} 轮
          </p>
          <h2>{{ rhythmClock.title }}</h2>
          <p>
            {{
              rhythmClock.phase === 'focus'
                ? '阶段结束后会自动切换，页面切换或刷新不会停止本次节律。'
                : '放松一下，下一轮活动会按计划自动开始。'
            }}
          </p>
          <dl class="active-facts">
            <div>
              <dt>本轮{{ rhythmClock.phase === 'focus' ? '活动' : '休息' }}</dt>
              <dd>{{ formatDuration(rhythmClock.phaseSeconds) }}</dd>
            </div>
            <div>
              <dt>预计总结束</dt>
              <dd>{{ formatDateTime(new Date(rhythmClock.clockEndsAtMs).toISOString()) }}</dd>
            </div>
          </dl>
          <div class="active-panel__actions">
            <template v-if="confirmingStop">
              <span>确认提前结束？已完成的阶段会保留。</span>
              <UiButton variant="danger" :disabled="runtime.action.value !== null" @click="stop">
                {{ runtime.action.value === 'stop-rhythm' ? '正在结束…' : '确认结束' }}
              </UiButton>
              <UiButton variant="ghost" @click="confirmingStop = false">继续运行</UiButton>
            </template>
            <UiButton v-else variant="secondary" @click="confirmingStop = true">
              结束本次节律
            </UiButton>
          </div>
        </div>
      </section>
    </template>

    <p v-else-if="blockedByOtherClock" class="clock-blocked-note" role="status">
      当前有其他活动时钟正在运行，请先结束后再开始节律时钟。
    </p>

    <section v-else-if="!clockReady" class="loading-panel" aria-live="polite">
      正在确认时钟状态…
    </section>

    <section v-else class="setup-panel">
      <div class="setup-heading">
        <div>
          <p class="eyebrow">新建一段节律</p>
          <h2>开始一段节律时钟</h2>
        </div>
        <span>时长与轮数都可以在下面调整</span>
      </div>
      <form @submit.prevent="start">
        <label class="field field--wide">
          活动名称
          <input
            v-model="title"
            type="text"
            maxlength="80"
            autocomplete="off"
            placeholder="例如：看视频、轻松研究"
          />
        </label>
        <div v-if="recentNames.length" class="recent-names">
          <span>最近使用</span>
          <div>
            <button
              v-for="name in recentNames"
              :key="name"
              type="button"
              :class="{ 'is-selected': title === name }"
              @click="selectName(name)"
            >
              {{ name }}
            </button>
          </div>
        </div>
        <div class="duration-grid">
          <label class="field">
            活动时长（分钟）
            <input v-model.number="activityMinutes" type="number" min="1" max="240" />
          </label>
          <label class="field">
            休息时长（分钟）
            <input v-model.number="restMinutes" type="number" min="1" max="120" />
          </label>
          <label class="field">
            轮数
            <input v-model.number="rounds" type="number" min="1" max="12" />
          </label>
        </div>
        <div class="estimate-row">
          <p>
            每轮 {{ activityMinutes }} 分钟活动 + {{ restMinutes }} 分钟休息，共 {{ rounds }} 轮，
            预计 {{ formatDuration(totalSeconds) }}。
          </p>
          <UiButton type="submit" variant="primary" :disabled="runtime.action.value !== null">
            {{ runtime.action.value === 'start-rhythm' ? '正在开始…' : '开始节律时钟' }}
          </UiButton>
        </div>
      </form>
    </section>

    <section v-if="history.length" class="history-section">
      <div class="history-heading">
        <div>
          <p class="eyebrow">过往节奏</p>
          <h2>最近节律</h2>
        </div>
      </div>
      <ul>
        <li v-for="item in history" :key="item.id">
          <div class="history-main">
            <strong>{{ item.title }}</strong>
            <span :class="item.endReason === 'completed' ? 'is-complete' : 'is-stopped'">
              {{ item.endReason === 'completed' ? '已完成' : '提前结束' }}
            </span>
          </div>
          <div class="history-meta">
            {{ formatDateTime(item.startedAt) }} · {{ item.completedRounds }}/{{ item.plannedRounds }}
            轮 · 活动 {{ formatDuration(item.activitySeconds) }} · 休息
            {{ formatDuration(item.restSeconds) }}
          </div>
        </li>
      </ul>
    </section>
  </div>
</template>

<style scoped>
.rhythm-page {
  width: min(1080px, calc(100% - 32px));
  margin: 24px auto 48px;
  padding: 34px;
}

.page-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  margin-bottom: 20px;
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

.secondary-link {
  flex: 0 0 auto;
  color: var(--color-text-muted);
  font-size: 13px;
  font-weight: 600;
  text-decoration: none;
}

.page-error,
.page-notice,
.loading-panel {
  margin: 12px 0 0;
  padding: 10px 13px;
  border-radius: var(--radius-sm);
  font-size: 13px;
}

.page-error {
  color: var(--color-danger);
  background: var(--color-danger-soft);
}

.page-notice {
  color: var(--color-success);
  background: var(--color-success-soft);
}

.loading-panel {
  color: var(--color-text-muted);
  border: 1px solid var(--color-border);
  background: var(--color-surface);
}

.active-panel {
  display: flex;
  align-items: center;
  margin-top: 20px;
  padding: 28px 32px;
  gap: 34px;
  border: 1px solid var(--clock-panel-border);
  border-radius: var(--radius-lg);
  background: var(--clock-hero-bg);
  box-shadow: var(--shadow-md);
}

.active-panel__content {
  min-width: 0;
}

.active-panel h2,
.unavailable-panel h2,
.setup-panel h2,
.history-section h2 {
  margin: 0;
  font-size: 22px;
  letter-spacing: -0.025em;
}

.active-panel__content > p:not(.eyebrow),
.unavailable-panel p:last-child {
  margin: 8px 0 0;
  color: var(--color-text-muted);
}

.active-facts {
  display: flex;
  margin: 15px 0 0;
  gap: 24px;
}

.active-facts div {
  display: flex;
  flex-direction: column;
}

.active-facts dt {
  color: var(--color-text-soft);
  font-size: 11px;
}

.active-facts dd {
  margin: 0;
  font-size: 14px;
  font-weight: 600;
}

.active-panel__actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  margin-top: 16px;
  gap: 8px;
}

.active-panel__actions span {
  color: var(--color-warning);
  font-size: 12px;
}

.unavailable-panel {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 20px;
  padding: 23px 25px;
  gap: 20px;
  border: 1px solid var(--clock-panel-border);
  border-radius: var(--radius-lg);
  background: var(--clock-card-bg);
}

.unavailable-panel a {
  flex: 0 0 auto;
  font-size: 13px;
  font-weight: 650;
  text-decoration: none;
}

.setup-panel,
.history-section {
  margin-top: 20px;
  padding: 24px;
  border: 1px solid var(--clock-panel-border);
  border-radius: var(--radius-lg);
  background: var(--clock-card-bg);
  box-shadow: var(--shadow-sm);
}

.setup-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  margin-bottom: 18px;
  gap: 16px;
}

.setup-heading > span {
  color: var(--color-text-soft);
  font-size: 12px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 5px;
  color: var(--color-text-muted);
  font-size: 12px;
  font-weight: 650;
}

.field input {
  width: 100%;
  min-height: 40px;
  padding: 8px 11px;
  color: var(--color-text);
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-sm);
  background: var(--color-surface);
}

.field input:focus {
  border-color: var(--color-accent);
  box-shadow: 0 0 0 3px rgba(40, 107, 101, 0.1);
  outline: none;
}

.recent-names {
  margin-top: 13px;
}

.recent-names > span {
  color: var(--color-text-soft);
  font-size: 12px;
}

.recent-names > div {
  display: flex;
  flex-wrap: wrap;
  margin-top: 6px;
  gap: 6px;
}

.recent-names button {
  padding: 4px 10px;
  color: var(--color-text-muted);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-pill);
  background: var(--color-surface-subtle);
  cursor: pointer;
  font-size: 12px;
}

.recent-names button:hover,
.recent-names button.is-selected {
  color: var(--color-accent-strong);
  border-color: #a6cbc5;
  background: var(--color-accent-soft);
}

.duration-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  margin-top: 15px;
  gap: 12px;
}

.estimate-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 18px;
  gap: 20px;
}

.estimate-row p {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13px;
}

.history-section ul {
  margin: 10px 0 0;
  padding: 0;
  list-style: none;
}

.history-section li {
  padding: 12px 0;
  border-top: 1px solid var(--color-border);
}

.history-main {
  display: flex;
  align-items: center;
  gap: 8px;
}

.history-main strong {
  font-size: 14px;
}

.history-main span {
  padding: 2px 7px;
  border-radius: var(--radius-pill);
  font-size: 10px;
  font-weight: 650;
}

.history-main .is-complete {
  color: var(--color-success);
  background: var(--color-success-soft);
}

.history-main .is-stopped {
  color: var(--color-warning);
  background: var(--color-warning-soft);
}

.history-meta {
  margin-top: 3px;
  color: var(--color-text-soft);
  font-size: 12px;
}

@media (max-width: 720px) {
  .setup-heading,
  .estimate-row,
  .unavailable-panel {
    align-items: flex-start;
    flex-direction: column;
  }

  .page-heading {
    align-items: flex-start;
  }

  .page-heading .eyebrow,
  .heading-copy,
  .secondary-link {
    display: none;
  }

  .page-heading h1 {
    font-size: 24px;
  }

  .active-panel {
    align-items: flex-start;
    flex-direction: column;
    padding: 22px;
    gap: 18px;
  }
}

@media (max-width: 620px) {
  .rhythm-page {
    width: calc(100% - 20px);
    padding-top: 22px;
  }

  .duration-grid {
    grid-template-columns: 1fr;
  }

  .setup-panel,
  .history-section {
    padding: 18px;
  }
}
</style>
