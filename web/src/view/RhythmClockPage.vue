<template>
  <TodoSubmit />

  <main class="rhythm-page">
    <header class="page-heading">
      <p class="eyebrow">节律时钟</p>
      <h1>跟着节律，松紧有度</h1>
      <p class="heading-copy">
        活动一段时间，休息一段时间；按计划轮数自动轮转，最后一轮结束后自动停止。
      </p>
    </header>

    <p v-if="error" class="error-message" role="alert">{{ error }}</p>

    <div v-if="loading" class="panel placeholder-panel" aria-live="polite">正在加载…</div>

    <section
      v-else-if="current"
      class="clock-stage"
      :class="current.phase"
      aria-labelledby="current-activity-title"
    >
      <p class="sr-only" role="status">
        {{ current.phase === 'activity' ? '进入活动阶段' : '进入休息阶段' }}，第
        {{ current.round }} 轮，共 {{ current.totalRounds }} 轮
      </p>

      <div class="stage-topline">
        <div class="phase-badge" :class="current.phase">
          <span class="phase-dot" aria-hidden="true"></span>
          {{ current.phase === 'activity' ? '活动中' : '休息中' }}
        </div>
        <span class="round-chip">第 {{ current.round }} / {{ current.totalRounds }} 轮</span>
      </div>

      <div class="clock-layout">
        <div class="ring-wrap">
          <svg
            class="progress-ring"
            viewBox="0 0 280 280"
            role="img"
            :aria-label="`${periodLabel}阶段已完成${progressPercent}%，剩余${formattedRemaining}`"
          >
            <circle class="ring-track" cx="140" cy="140" :r="RING_RADIUS" />
            <circle
              class="ring-progress"
              cx="140"
              cy="140"
              :r="RING_RADIUS"
              :stroke-dasharray="ringCircumference"
              :stroke-dashoffset="ringDashOffset"
            />
          </svg>

          <div class="ring-center">
            <span class="ring-caption">本轮{{ periodLabel }}剩余</span>
            <span class="remaining-time">{{ formattedRemaining }}</span>
            <span class="ring-round">第 {{ current.round }} / {{ current.totalRounds }} 轮</span>
          </div>
        </div>

        <div class="clock-info">
          <p class="info-label">{{ current.phase === 'activity' ? '当前活动' : '休息一下' }}</p>
          <h2 id="current-activity-title" class="activity-title">{{ current.title }}</h2>

          <dl class="clock-facts">
            <div>
              <dt>本轮{{ periodLabel }}</dt>
              <dd>{{ formatDuration(periodSeconds) }}</dd>
            </div>
            <div>
              <dt>预计结束整个时段</dt>
              <dd>{{ formatTime(current.sessionEndsAt) }}</dd>
            </div>
          </dl>

          <p class="stage-note">阶段结束后会自动切换，最后一轮结束时会自动停止。</p>
          <button type="button" class="secondary-button" :disabled="stopping" @click="stopRhythm">
            {{ stopping ? '正在结束…' : '结束本次' }}
          </button>
        </div>
      </div>
    </section>

    <section v-else class="panel setup-panel">
      <div class="setup-heading">
        <div>
          <p class="eyebrow">新建一段节律</p>
          <h2>开始一段节律时钟</h2>
        </div>
        <span class="setup-defaults">时长与轮数都可以在下面调整</span>
      </div>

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

        <div v-if="recentNames.length > 0" class="recent-names">
          <span class="recent-label">最近使用</span>
          <div class="recent-name-list">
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
        </div>

        <div class="duration-grid">
          <div class="field">
            <label for="rhythm-activity">活动时长（分钟）</label>
            <input
              id="rhythm-activity"
              v-model.number="activityMinutes"
              type="number"
              min="1"
              max="240"
            />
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

        <div class="estimate-row">
          <p class="estimate">
            每轮 {{ activityMinutes }} 分钟活动 + {{ restMinutes }} 分钟休息，共 {{ rounds }} 轮；
            预计 {{ formatDuration(totalSeconds) }}。
          </p>
          <button type="submit" class="primary-button" :disabled="submitting">
            {{ submitting ? '正在开始…' : '开始节律时钟' }}
          </button>
        </div>
      </form>
    </section>

    <section v-if="history.length > 0" class="history-section" aria-labelledby="history-heading">
      <div class="history-title-row">
        <div>
          <p class="eyebrow">过往节奏</p>
          <h2 id="history-heading">最近节律</h2>
        </div>
      </div>
      <ul>
        <li v-for="item in history" :key="item.id">
          <div class="history-main">
            <strong>{{ item.title }}</strong>
            <span class="history-status" :class="item.endReason">
              {{ item.endReason === 'completed' ? '已完成' : '提前结束' }}
            </span>
          </div>
          <div class="history-meta">
            {{ formatDateTime(item.startedAt) }} · {{ item.completedRounds }}/{{
              item.plannedRounds
            }}
            轮 · 活动 {{ formatDuration(item.activitySeconds) }} · 休息
            {{ formatDuration(item.restSeconds) }}
          </div>
        </li>
      </ul>
    </section>

    <audio ref="baseAudioRef" :src="MusicBase"></audio>
    <audio ref="shortAudioRef" :src="MusicShort"></audio>
  </main>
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
const RING_RADIUS = 118
const RING_CIRCUMFERENCE = 2 * Math.PI * RING_RADIUS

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

const rawRemainingSeconds = computed(() => {
  if (!current.value) return 0
  const elapsedSinceFetch = (tickNow.value - stateReceivedAt.value) / 1000
  return Math.max(0, current.value.remainingSeconds - elapsedSinceFetch)
})

const remainingSeconds = computed(() => Math.max(0, Math.ceil(rawRemainingSeconds.value)))

const formattedRemaining = computed(() => {
  const seconds = remainingSeconds.value
  const minutes = Math.floor(seconds / 60)
  const rest = seconds % 60
  return `${String(minutes).padStart(2, '0')}:${String(rest).padStart(2, '0')}`
})

const periodSeconds = computed(() => {
  if (!current.value) return 0
  return current.value.phase === 'activity'
    ? current.value.activitySeconds
    : current.value.restSeconds
})

const periodLabel = computed(() => (current.value?.phase === 'activity' ? '活动' : '休息'))

const progress = computed(() => {
  const period = periodSeconds.value
  if (!current.value || period <= 0) return 0
  return Math.min(1, Math.max(0, 1 - rawRemainingSeconds.value / period))
})

const progressPercent = computed(() => Math.round(progress.value * 100))

const ringCircumference = RING_CIRCUMFERENCE
const ringDashOffset = computed(() => RING_CIRCUMFERENCE * (1 - progress.value))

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
  if (!Number.isInteger(activity) || activity < 1 || activity > 240)
    return '活动时长必须是 1 到 240 分钟的整数'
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
  if (
    current.value &&
    remainingSeconds.value <= 0 &&
    !syncing &&
    tickNow.value - lastSyncAttempt > 500
  ) {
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
  box-sizing: border-box;
  width: min(1000px, calc(100% - 32px));
  margin: 24px auto 48px;
  padding: 34px;
  color: #223347;
  background:
    radial-gradient(circle at 92% 0%, rgba(148, 176, 200, 0.24), transparent 32%),
    radial-gradient(circle at 4% 32%, rgba(199, 216, 205, 0.25), transparent 30%),
    linear-gradient(
      150deg,
      rgba(226, 231, 238, 0.97) 0%,
      rgba(244, 246, 249, 0.96) 50%,
      rgba(216, 224, 232, 0.95) 100%
    );
  border: 1px solid rgba(255, 255, 255, 0.72);
  border-radius: 30px;
  box-shadow: 0 18px 50px rgba(40, 54, 72, 0.12);
}

.page-heading {
  margin-bottom: 24px;
}

.eyebrow {
  margin: 0 0 8px;
  color: #2f6b5f;
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.16em;
}

.page-heading h1 {
  margin: 0;
  font-size: clamp(28px, 4vw, 40px);
  line-height: 1.2;
  letter-spacing: -0.02em;
}

.heading-copy {
  max-width: 64ch;
  margin: 12px 0 0;
  color: #5c6c80;
  line-height: 1.75;
}

.panel {
  background: rgba(255, 255, 255, 0.78);
  border: 1px solid rgba(255, 255, 255, 0.86);
  border-radius: 22px;
  box-shadow: 0 8px 26px rgba(45, 61, 81, 0.07);
  -webkit-backdrop-filter: blur(12px);
  backdrop-filter: blur(12px);
}

.placeholder-panel {
  padding: 28px;
  color: #5c6c80;
  text-align: center;
}

.error-message {
  margin: 0 0 16px;
  padding: 10px 13px;
  color: #8f352b;
  line-height: 1.55;
  background: rgba(255, 241, 237, 0.88);
  border: 1px solid rgba(196, 107, 92, 0.26);
  border-radius: 10px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.field label {
  color: #31465d;
  font-size: 14px;
  font-weight: 600;
}

.field input {
  box-sizing: border-box;
  width: 100%;
  height: 44px;
  padding: 0 13px;
  color: #223347;
  font: inherit;
  background: rgba(255, 255, 255, 0.82);
  border: 1px solid rgba(61, 88, 112, 0.2);
  border-radius: 12px;
}

.field input::placeholder {
  color: #8b99a8;
}

.field input:focus-visible {
  border-color: #35678c;
  outline: 3px solid rgba(53, 103, 140, 0.22);
  outline-offset: 1px;
}

button {
  font: inherit;
}

.recent-names {
  display: flex;
  gap: 10px;
  align-items: flex-start;
  margin: 14px 0 18px;
  color: #637083;
  font-size: 13px;
}

.recent-label {
  flex-shrink: 0;
  padding-top: 5px;
}

.recent-name-list {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.name-button {
  padding: 5px 12px;
  color: #2c6257;
  font-size: 13px;
  cursor: pointer;
  background: rgba(231, 241, 238, 0.9);
  border: 1px solid rgba(68, 111, 101, 0.2);
  border-radius: 999px;
  transition:
    background 0.2s ease,
    border-color 0.2s ease;
}

.name-button:hover {
  background: #dfece8;
  border-color: rgba(68, 111, 101, 0.4);
}

.name-button:focus-visible {
  outline: 3px solid rgba(53, 103, 140, 0.35);
  outline-offset: 2px;
}

.setup-panel {
  padding: 28px;
}

.setup-heading {
  display: flex;
  gap: 16px;
  align-items: flex-start;
  justify-content: space-between;
  margin-bottom: 22px;
}

.setup-heading .eyebrow {
  margin-bottom: 4px;
  font-size: 11px;
}

.setup-heading h2 {
  margin: 0;
  font-size: 1.4rem;
}

.setup-defaults {
  flex-shrink: 0;
  padding: 5px 10px;
  color: #657589;
  font-size: 12px;
  line-height: 1.5;
  background: rgba(235, 240, 245, 0.82);
  border-radius: 999px;
}

.duration-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 14px;
  margin-top: 18px;
}

.estimate-row {
  display: flex;
  gap: 20px;
  align-items: center;
  justify-content: space-between;
  padding-top: 18px;
  margin-top: 20px;
  border-top: 1px solid rgba(49, 68, 89, 0.1);
}

.estimate {
  margin: 0;
  color: #5c6c80;
  font-size: 14px;
  line-height: 1.7;
}

.primary-button,
.secondary-button {
  flex-shrink: 0;
  min-height: 44px;
  padding: 0 19px;
  font-weight: 600;
  cursor: pointer;
  border-radius: 12px;
  transition:
    background 0.2s ease,
    border-color 0.2s ease,
    transform 0.2s ease;
}

.primary-button {
  color: #fff;
  background: #2d6b5d;
  border: 1px solid #245a4e;
}

.primary-button:hover:not(:disabled) {
  background: #245c50;
  transform: translateY(-1px);
}

.secondary-button {
  color: #405169;
  background: rgba(255, 255, 255, 0.55);
  border: 1px solid rgba(58, 88, 108, 0.24);
}

.secondary-button:hover:not(:disabled) {
  background: #fff;
  border-color: rgba(58, 88, 108, 0.4);
}

.primary-button:disabled,
.secondary-button:disabled {
  cursor: not-allowed;
  opacity: 0.58;
  transform: none;
}

.primary-button:focus-visible,
.secondary-button:focus-visible {
  outline: 3px solid rgba(53, 103, 140, 0.35);
  outline-offset: 2px;
}

.clock-stage {
  --phase-color: #2d7b68;
  --phase-color-deep: #225a4c;
  --phase-glow: rgba(72, 141, 120, 0.22);
  position: relative;
  padding: 26px 30px 30px;
  overflow: hidden;
  background:
    radial-gradient(circle at 19% 52%, var(--phase-glow), transparent 40%),
    linear-gradient(145deg, rgba(253, 254, 253, 0.95), rgba(235, 244, 240, 0.91));
  border: 1px solid rgba(255, 255, 255, 0.88);
  border-radius: 24px;
  box-shadow: 0 10px 30px rgba(45, 61, 81, 0.08);
}

.clock-stage.rest {
  --phase-color: #b27834;
  --phase-color-deep: #805a30;
  --phase-glow: rgba(220, 171, 106, 0.27);
  background:
    radial-gradient(circle at 19% 52%, var(--phase-glow), transparent 40%),
    linear-gradient(145deg, rgba(254, 252, 247, 0.96), rgba(246, 237, 222, 0.91));
  border-color: rgba(210, 178, 128, 0.45);
}

.stage-topline {
  display: flex;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 6px;
}

.phase-badge {
  display: inline-flex;
  gap: 8px;
  align-items: center;
  padding: 6px 12px;
  color: var(--phase-color-deep);
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.06em;
  background: rgba(255, 255, 255, 0.6);
  border: 1px solid rgba(60, 88, 82, 0.12);
  border-radius: 999px;
}

.phase-dot {
  width: 7px;
  height: 7px;
  background: var(--phase-color);
  border-radius: 50%;
  box-shadow: 0 0 0 4px var(--phase-glow);
}

.round-chip {
  padding: 4px 10px;
  color: #5c6c80;
  font-size: 12px;
  background: rgba(255, 255, 255, 0.45);
  border-radius: 999px;
}

.clock-layout {
  display: grid;
  grid-template-columns: minmax(270px, 0.9fr) minmax(0, 1fr);
  gap: 30px;
  align-items: center;
}

.ring-wrap {
  position: relative;
  display: grid;
  width: min(100%, 310px);
  aspect-ratio: 1;
  margin: 0 auto;
  place-items: center;
}

.ring-wrap::before {
  position: absolute;
  inset: 12%;
  content: '';
  background: radial-gradient(
    circle at 35% 30%,
    rgba(255, 255, 255, 0.85),
    rgba(255, 255, 255, 0.25) 57%,
    transparent 72%
  );
  border-radius: 50%;
}

.progress-ring {
  position: relative;
  z-index: 1;
  width: 100%;
  height: 100%;
  overflow: visible;
  transform: rotate(-90deg);
}

.ring-track,
.ring-progress {
  fill: none;
  stroke-width: 9;
}

.ring-track {
  stroke: rgba(61, 87, 103, 0.1);
}

.ring-progress {
  stroke: var(--phase-color);
  stroke-linecap: round;
  filter: drop-shadow(0 3px 7px var(--phase-glow));
  transition:
    stroke-dashoffset 0.35s linear,
    stroke 0.35s ease;
}

.ring-center {
  position: absolute;
  z-index: 2;
  inset: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
  align-items: center;
  justify-content: center;
  text-align: center;
  pointer-events: none;
}

.ring-caption {
  color: #5c6c80;
  font-size: 13px;
  font-weight: 600;
}

.remaining-time {
  color: #1f3243;
  font-size: clamp(2.7rem, 5.4vw, 3.5rem);
  font-weight: 650;
  font-variant-numeric: tabular-nums;
  line-height: 1.05;
  letter-spacing: 0.015em;
}

.ring-round {
  color: #718091;
  font-size: 12px;
}

.clock-info {
  min-width: 0;
}

.info-label {
  margin: 0 0 5px;
  color: var(--phase-color-deep);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.14em;
}

.activity-title {
  margin: 0;
  font-size: clamp(1.6rem, 3vw, 2.05rem);
  line-height: 1.35;
  overflow-wrap: anywhere;
}

.clock-facts {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  margin: 22px 0 0;
}

.clock-facts div {
  padding: 12px 14px;
  background: rgba(255, 255, 255, 0.52);
  border: 1px solid rgba(255, 255, 255, 0.68);
  border-radius: 14px;
}

.clock-facts dt {
  color: #647489;
  font-size: 12px;
}

.clock-facts dd {
  margin: 5px 0 0;
  color: #263a4e;
  font-size: 15px;
  font-weight: 600;
}

.stage-note {
  margin: 18px 0 20px;
  color: #647489;
  font-size: 13px;
  line-height: 1.7;
}

.history-section {
  margin-top: 26px;
}

.history-title-row {
  margin-bottom: 12px;
}

.history-title-row .eyebrow {
  margin-bottom: 4px;
  font-size: 11px;
}

.history-title-row h2 {
  margin: 0;
  font-size: 1.35rem;
}

.history-section ul {
  display: grid;
  gap: 10px;
  padding: 0;
  margin: 0;
  list-style: none;
}

.history-section li {
  padding: 15px 17px;
  background: rgba(255, 255, 255, 0.6);
  border: 1px solid rgba(255, 255, 255, 0.74);
  border-radius: 16px;
  box-shadow: 0 4px 16px rgba(45, 61, 81, 0.05);
}

.history-main {
  display: flex;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
}

.history-main strong {
  font-size: 1rem;
  line-height: 1.5;
  overflow-wrap: anywhere;
}

.history-status {
  flex-shrink: 0;
  padding: 3px 9px;
  color: #2f6a58;
  font-size: 12px;
  white-space: nowrap;
  background: rgba(222, 241, 234, 0.8);
  border-radius: 999px;
}

.history-status.stopped {
  color: #805c31;
  background: rgba(248, 237, 216, 0.88);
}

.history-meta {
  margin-top: 8px;
  color: #647489;
  font-size: 13px;
  line-height: 1.65;
}

.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

@media (max-width: 760px) {
  .rhythm-page {
    width: calc(100% - 24px);
    padding: 26px 20px 30px;
    margin-top: 14px;
    border-radius: 24px;
  }

  .clock-layout {
    grid-template-columns: 1fr;
    gap: 14px;
  }

  .clock-info {
    text-align: center;
  }

  .clock-info .secondary-button {
    display: block;
    margin: 0 auto;
  }

  .ring-wrap {
    width: min(72vw, 280px);
  }

  .setup-defaults {
    display: none;
  }
}

@media (max-width: 600px) {
  .rhythm-page {
    width: calc(100% - 16px);
    padding: 22px 15px 26px;
    margin-bottom: 24px;
    border-radius: 20px;
  }

  .page-heading {
    margin-bottom: 18px;
  }

  .heading-copy {
    font-size: 14px;
  }

  .setup-panel {
    padding: 19px 16px;
    border-radius: 18px;
  }

  .setup-heading {
    margin-bottom: 18px;
  }

  .duration-grid {
    grid-template-columns: 1fr;
  }

  .estimate-row {
    flex-direction: column;
    gap: 14px;
    align-items: stretch;
    text-align: left;
  }

  .estimate-row .primary-button {
    width: 100%;
  }

  .clock-stage {
    padding: 19px 15px 22px;
    border-radius: 20px;
  }

  .ring-wrap {
    width: min(68vw, 245px);
  }

  .remaining-time {
    font-size: 2.55rem;
  }

  .clock-info .secondary-button {
    width: 100%;
  }

  .history-section li {
    padding: 13px 14px;
  }
}

@media (max-width: 400px) {
  .clock-facts {
    grid-template-columns: 1fr;
  }

  .recent-names {
    flex-direction: column;
    gap: 5px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .ring-progress,
  .primary-button,
  .secondary-button,
  .name-button {
    transition: none;
  }
}
</style>
