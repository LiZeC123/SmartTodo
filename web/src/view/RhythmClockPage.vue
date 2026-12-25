<template>
  <TodoSubmit></TodoSubmit>
  <div class="rhythm-page">
    <div class="page-heading">
      <h1>节律时钟</h1>
      <p>活动一段时间，休息一段时间；按计划轮数自动轮转，最后一轮结束后自动停止。</p>
    </div>

    <p v-if="error" class="error-message" role="alert">{{ error }}</p>

    <div v-if="loading" class="panel muted">正在加载…</div>

    <section v-else-if="current" class="panel clock-panel">
      <div class="phase-badge" :class="current.phase">
        {{ current.phase === 'activity' ? '活动中' : '休息中' }}
      </div>
      <h2 class="activity-title">{{ current.title }}</h2>
      <div class="remaining-time" aria-live="polite">{{ formattedRemaining }}</div>
      <p class="round-text">
        第 {{ current.round }} / {{ current.totalRounds }} 轮 · 本轮{{ periodLabel }} {{ formatDuration(periodSeconds) }}
      </p>
      <p class="end-time">预计 {{ formatTime(current.sessionEndsAt) }} 结束整个时段</p>
      <button type="button" class="secondary-button" :disabled="stopping" @click="stopRhythm">
        {{ stopping ? '正在结束…' : '结束本次' }}
      </button>
    </section>

    <section v-else class="panel setup-panel">
      <h2>开始一段节律时钟</h2>
      <form @submit.prevent="startRhythm">
        <div class="field">
          <label for="rhythm-title">活动名称</label>
          <input
            id="rhythm-title"
            v-model="title"
            type="text"
            maxlength="80"
            autocomplete="off"
            placeholder="例如：看视频、轻松研究"
          />
        </div>

        <div class="recent-names" v-if="recentNames.length > 0">
          <span>最近使用</span>
          <button
            v-for="name in recentNames"
            :key="name"
            type="button"
            class="name-button"
            @click="selectRecentName(name)"
          >
            {{ name }}
          </button>
        </div>

        <div class="duration-grid">
          <div class="field">
            <label for="rhythm-activity">活动时长（分钟）</label>
            <input id="rhythm-activity" v-model.number="activityMinutes" type="number" min="1" max="240" />
          </div>
          <div class="field">
            <label for="rhythm-rest">休息时长（分钟）</label>
            <input id="rhythm-rest" v-model.number="restMinutes" type="number" min="1" max="120" />
          </div>
          <div class="field">
            <label for="rhythm-rounds">轮数</label>
            <input id="rhythm-rounds" v-model.number="rounds" type="number" min="1" max="12" />
          </div>
        </div>

        <p class="estimate">
          每轮 {{ activityMinutes }} 分钟活动 + {{ restMinutes }} 分钟休息，共 {{ rounds }} 轮；
          预计 {{ formatDuration(totalSeconds) }}。
        </p>

        <button type="submit" class="primary-button" :disabled="submitting">
          {{ submitting ? '正在开始…' : '开始节律时钟' }}
        </button>
      </form>
    </section>

    <section v-if="history.length > 0" class="history-section">
      <h2>最近节律</h2>
      <ul>
        <li v-for="item in history" :key="item.id">
          <div class="history-main">
            <strong>{{ item.title }}</strong>
            <span class="history-status" :class="item.endReason">
              {{ item.endReason === 'completed' ? '已完成' : '提前结束' }}
            </span>
          </div>
          <div class="history-meta">
            {{ formatDateTime(item.startedAt) }} · {{ item.completedRounds }}/{{ item.plannedRounds }} 轮 ·
            活动 {{ formatDuration(item.activitySeconds) }} · 休息 {{ formatDuration(item.restSeconds) }}
          </div>
        </li>
      </ul>
    </section>

    <audio ref="baseAudioRef" :src="MusicBase"></audio>
    <audio ref="shortAudioRef" :src="MusicShort"></audio>
  </div>
</template>

<script setup lang="ts">
import axios from 'axios'
import dayjs from 'dayjs'
import { computed, onMounted, onUnmounted, ref } from 'vue'

import TodoSubmit from '@/components/submit/TodoSubmit.vue'
import type { RhythmCurrent, RhythmHistory, RhythmStartResponse } from '@/components/rhythm/types'
import MusicBase from '@/components/tomato/M01.mp3'
import MusicShort from '@/components/tomato/S01.mp3'

interface StoredSettings {
  activityMinutes: number
  restMinutes: number
  rounds: number
}

const SETTINGS_KEY = 'smarttodo.rhythm.settings'
const MAX_TOTAL_SECONDS = 24 * 60 * 60

const loading = ref(true)
const submitting = ref(false)
const stopping = ref(false)
const error = ref('')

const title = ref('')
const activityMinutes = ref(45)
const restMinutes = ref(10)
const rounds = ref(2)
const recentNames = ref<string[]>([])
const history = ref<RhythmHistory[]>([])

const current = ref<RhythmCurrent | null>(null)
const stateReceivedAt = ref(Date.now())
const tickNow = ref(Date.now())
const baseAudioRef = ref<HTMLAudioElement | null>(null)
const shortAudioRef = ref<HTMLAudioElement | null>(null)

let timerId: number | undefined
let syncing = false
let lastSyncAttempt = 0

const remainingSeconds = computed(() => {
  if (!current.value) return 0
  const elapsedSinceFetch = (tickNow.value - stateReceivedAt.value) / 1000
  return Math.max(0, Math.ceil(current.value.remainingSeconds - elapsedSinceFetch))
})

const formattedRemaining = computed(() => {
  const seconds = Math.max(0, remainingSeconds.value)
  const minutes = Math.floor(seconds / 60)
  const rest = seconds % 60
  return `${String(minutes).padStart(2, '0')}:${String(rest).padStart(2, '0')}`
})

const periodSeconds = computed(() => {
  if (!current.value) return 0
  return current.value.phase === 'activity' ? current.value.activitySeconds : current.value.restSeconds
})

const periodLabel = computed(() => (current.value?.phase === 'activity' ? '活动' : '休息'))

const totalSeconds = computed(() => {
  const activity = Number(activityMinutes.value)
  const rest = Number(restMinutes.value)
  const count = Number(rounds.value)
  if (!Number.isFinite(activity) || !Number.isFinite(rest) || !Number.isFinite(count)) return 0
  return Math.max(0, (activity + rest) * count * 60)
})

function formatDuration(seconds: number): string {
  const safeSeconds = Math.max(0, Math.floor(seconds))
  const hours = Math.floor(safeSeconds / 3600)
  const minutes = Math.floor((safeSeconds % 3600) / 60)
  const rest = safeSeconds % 60
  const parts: string[] = []
  if (hours > 0) parts.push(`${hours} 小时`)
  if (minutes > 0) parts.push(`${minutes} 分钟`)
  if (rest > 0 || parts.length === 0) parts.push(`${rest} 秒`)
  return parts.join(' ')
}

function formatTime(value: string): string {
  return dayjs(value).format('HH:mm')
}

function formatDateTime(value: string): string {
  return dayjs(value).format('MM-DD HH:mm')
}

function getErrorMessage(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data as { message?: string } | undefined
    return data?.message ?? '请求失败，请稍后重试'
  }
  return err instanceof Error ? err.message : '请求失败，请稍后重试'
}

function loadSettings() {
  try {
    const raw = localStorage.getItem(SETTINGS_KEY)
    if (!raw) return
    const saved = JSON.parse(raw) as Partial<StoredSettings>
    if (Number.isInteger(saved.activityMinutes) && Number(saved.activityMinutes) > 0) {
      activityMinutes.value = Number(saved.activityMinutes)
    }
    if (Number.isInteger(saved.restMinutes) && Number(saved.restMinutes) > 0) {
      restMinutes.value = Number(saved.restMinutes)
    }
    if (Number.isInteger(saved.rounds) && Number(saved.rounds) > 0) {
      rounds.value = Number(saved.rounds)
    }
  } catch {
    // Ignore invalid local settings and keep the defaults.
  }
}

function saveSettings() {
  localStorage.setItem(
    SETTINGS_KEY,
    JSON.stringify({
      activityMinutes: activityMinutes.value,
      restMinutes: restMinutes.value,
      rounds: rounds.value
    })
  )
}

function selectRecentName(name: string) {
  title.value = name
  error.value = ''
}

function playPhaseSound(phase: 'activity' | 'rest') {
  const audio = phase === 'rest' ? baseAudioRef.value : shortAudioRef.value
  if (!audio) return
  audio.currentTime = 0
  audio.volume = 0.65
  void audio.play().catch(() => undefined)
}

async function loadCurrent(playTransition = true) {
  if (syncing) return
  syncing = true
  try {
    const response = await axios.get<RhythmCurrent | null>('/rhythm/current')
    const previous = current.value
    const next = response.data
    current.value = next
    stateReceivedAt.value = Date.now()
    tickNow.value = Date.now()

    if (playTransition && previous) {
      if (next === null) {
        playPhaseSound('rest')
      } else if (next.sessionId === previous.sessionId && next.phaseId !== previous.phaseId) {
        playPhaseSound(next.phase)
      }
    }

    if (previous && next === null) {
      await loadHistory()
    }
  } catch (err) {
    error.value = getErrorMessage(err)
  } finally {
    syncing = false
  }
}

async function loadRecentNames() {
  try {
    const response = await axios.get<string[]>('/rhythm/recent-names')
    recentNames.value = response.data
  } catch (err) {
    error.value = getErrorMessage(err)
  }
}

async function loadHistory() {
  try {
    const response = await axios.get<RhythmHistory[]>('/rhythm/history')
    history.value = response.data
  } catch (err) {
    error.value = getErrorMessage(err)
  }
}

function validateForm(): string {
  if (!title.value.trim()) return '请输入活动名称'
  const activity = Number(activityMinutes.value)
  const rest = Number(restMinutes.value)
  const count = Number(rounds.value)
  if (!Number.isInteger(activity) || activity < 1 || activity > 240) return '活动时长必须是 1 到 240 分钟的整数'
  if (!Number.isInteger(rest) || rest < 1 || rest > 120) return '休息时长必须是 1 到 120 分钟的整数'
  if (!Number.isInteger(count) || count < 1 || count > 12) return '轮数必须是 1 到 12 的整数'
  if (totalSeconds.value > MAX_TOTAL_SECONDS) return '本次总时长不能超过 24 小时'
  return ''
}

async function startRhythm() {
  const validationError = validateForm()
  if (validationError) {
    error.value = validationError
    return
  }

  submitting.value = true
  error.value = ''
  try {
    const response = await axios.post<RhythmStartResponse>('/rhythm/start', {
      title: title.value.trim(),
      activityMinutes: Number(activityMinutes.value),
      restMinutes: Number(restMinutes.value),
      rounds: Number(rounds.value)
    })
    if (!response.data.success || !response.data.state) {
      error.value = response.data.message ?? '启动失败'
      return
    }

    current.value = response.data.state
    stateReceivedAt.value = Date.now()
    tickNow.value = Date.now()
    saveSettings()
    await loadRecentNames()
  } catch (err) {
    error.value = getErrorMessage(err)
  } finally {
    submitting.value = false
  }
}

async function stopRhythm() {
  if (!window.confirm('确定要结束本次节律时钟吗？')) return
  stopping.value = true
  error.value = ''
  try {
    await axios.post<boolean>('/rhythm/stop')
    await loadCurrent(false)
  } catch (err) {
    error.value = getErrorMessage(err)
  } finally {
    stopping.value = false
  }
}

function tick() {
  tickNow.value = Date.now()
  if (current.value && remainingSeconds.value <= 0 && !syncing && tickNow.value - lastSyncAttempt > 500) {
    lastSyncAttempt = tickNow.value
    void loadCurrent()
  }
}

function onFocus() {
  void loadCurrent()
}

function onVisibilityChange() {
  if (document.visibilityState === 'visible') {
    void loadCurrent()
  }
}

onMounted(async () => {
  document.title = '节律时钟'
  loadSettings()
  timerId = window.setInterval(tick, 250)
  window.addEventListener('focus', onFocus)
  document.addEventListener('visibilitychange', onVisibilityChange)

  await loadCurrent(false)
  await Promise.all([loadRecentNames(), loadHistory()])
  loading.value = false
})

onUnmounted(() => {
  if (timerId !== undefined) clearInterval(timerId)
  window.removeEventListener('focus', onFocus)
  document.removeEventListener('visibilitychange', onVisibilityChange)
})
</script>

<style scoped>
.rhythm-page {
  max-width: 760px;
  margin: 0 auto;
  padding: 24px 12px 48px;
  color: #263244;
}

.page-heading {
  margin-bottom: 18px;
}

.page-heading h1 {
  margin: 0 0 8px;
  font-size: 28px;
}

.page-heading p {
  margin: 0;
  color: #637083;
  line-height: 1.7;
}

.panel {
  padding: 24px;
  background: #fff;
  border: 1px solid #dde5ef;
  border-radius: 10px;
  box-shadow: 0 2px 8px rgba(37, 55, 80, 0.06);
}

.panel h2 {
  margin-top: 0;
}

.muted {
  color: #637083;
}

.error-message {
  margin: 0 0 16px;
  padding: 10px 14px;
  color: #9d2b2b;
  background: #fff0f0;
  border: 1px solid #f1c9c9;
  border-radius: 6px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.field label {
  font-weight: 600;
  color: #44536a;
}

.field input {
  box-sizing: border-box;
  width: 100%;
  height: 40px;
  padding: 0 11px;
  font-size: 16px;
  color: #263244;
  background: #fff;
  border: 1px solid #cbd6e4;
  border-radius: 6px;
}

.field input:focus {
  outline: 2px solid #a9c7f5;
  border-color: #5f8fda;
}

.recent-names {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin: 12px 0 16px;
  color: #637083;
  font-size: 14px;
}

.name-button {
  padding: 4px 10px;
  color: #2e5e9e;
  cursor: pointer;
  background: #edf3fc;
  border: 1px solid #c9daf3;
  border-radius: 14px;
}

.duration-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 14px;
  margin-top: 16px;
}

.estimate {
  margin: 16px 0;
  color: #637083;
  line-height: 1.6;
}

.primary-button,
.secondary-button {
  min-width: 132px;
  padding: 9px 18px;
  font-size: 15px;
  cursor: pointer;
  border-radius: 6px;
}

.primary-button {
  color: #fff;
  background: #356bb7;
  border: 1px solid #2d5b9e;
}

.secondary-button {
  color: #405169;
  background: #f4f7fb;
  border: 1px solid #cbd6e4;
}

.primary-button:disabled,
.secondary-button:disabled {
  cursor: default;
  opacity: 0.6;
}

.clock-panel {
  text-align: center;
}

.phase-badge {
  display: inline-block;
  padding: 4px 14px;
  font-size: 14px;
  font-weight: 600;
  border-radius: 16px;
}

.phase-badge.activity {
  color: #1d5d4c;
  background: #e3f5ee;
}

.phase-badge.rest {
  color: #735414;
  background: #fff2d9;
}

.activity-title {
  margin: 14px 0 8px;
  font-size: 24px;
  word-break: break-word;
}

.remaining-time {
  margin: 6px 0;
  font-size: 58px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
  letter-spacing: 2px;
}

.round-text,
.end-time {
  margin: 6px 0;
  color: #637083;
}

.clock-panel .secondary-button {
  margin-top: 18px;
}

.history-section {
  margin-top: 24px;
}

.history-section h2 {
  font-size: 20px;
}

.history-section ul {
  padding: 0;
  margin: 0;
  list-style: none;
}

.history-section li {
  padding: 12px 14px;
  margin-bottom: 8px;
  background: #fff;
  border: 1px solid #e1e8f2;
  border-radius: 7px;
}

.history-main {
  display: flex;
  justify-content: space-between;
  gap: 12px;
}

.history-status {
  color: #3b7a61;
  font-size: 13px;
  white-space: nowrap;
}

.history-status.stopped {
  color: #8b6b35;
}

.history-meta {
  margin-top: 6px;
  color: #637083;
  font-size: 13px;
  line-height: 1.6;
}

@media (max-width: 600px) {
  .rhythm-page {
    padding: 16px 8px 36px;
  }

  .panel {
    padding: 18px 14px;
  }

  .duration-grid {
    grid-template-columns: 1fr;
  }

  .remaining-time {
    font-size: 48px;
  }
}
</style>
