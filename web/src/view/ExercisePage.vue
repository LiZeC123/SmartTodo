<template>
  <main class="exercise-page">
    <header class="page-heading">
      <p class="eyebrow">运动记录</p>
      <h1>把每一次运动记下来</h1>
      <p class="heading-copy">
        开始后自动计时，结束后保存为一条运动记录。这里的记录与私人助理共用同一份数据。
      </p>
    </header>

    <p v-if="errorMessage && state" class="message error-message" role="alert">
      {{ errorMessage }}
    </p>

    <section v-if="loading" class="panel placeholder-panel" aria-live="polite">
      正在加载运动状态…
    </section>

    <section v-else-if="!state" class="panel placeholder-panel">
      <h2>暂时无法加载运动状态</h2>
      <p>{{ errorMessage || '请检查网络后重试。' }}</p>
      <button type="button" class="secondary-button" @click="loadInitial">重新加载</button>
    </section>

    <template v-else>
      <div class="overview-grid">
        <section
          class="panel status-panel"
          :class="{ 'is-active': active }"
          aria-labelledby="status-title"
        >
          <template v-if="active">
            <div class="status-row">
              <span class="status-dot" aria-hidden="true"></span>
              <span class="status-label">正在进行</span>
            </div>
            <h2 id="status-title">{{ active.activity }}</h2>
            <p class="started-at">开始于 {{ formatDateTime(active.startTime) }}</p>

            <div class="elapsed-block">
              <span>已进行</span>
              <strong>{{ formattedElapsed }}</strong>
            </div>

            <button type="button" class="finish-button" :disabled="finishing" @click="finishActive">
              {{ finishing ? '正在结束…' : '结束运动' }}
            </button>
          </template>

          <template v-else>
            <div class="status-row">
              <span class="status-dot idle" aria-hidden="true"></span>
              <span class="status-label">当前空闲</span>
            </div>
            <h2 id="status-title">准备开始运动</h2>
            <p class="status-copy">输入运动类型，开始时由服务端记下开始时间。</p>

            <form class="start-form" @submit.prevent="startTypedActivity">
              <label for="exercise-activity">运动类型</label>
              <div class="input-row">
                <input
                  id="exercise-activity"
                  v-model="activityDraft"
                  type="text"
                  maxlength="80"
                  autocomplete="off"
                  placeholder="例如：跑步、游泳、力量训练"
                  :disabled="starting"
                />
                <button type="submit" class="start-button" :disabled="!canStartTyped || starting">
                  {{ starting ? '正在开始…' : '开始运动' }}
                </button>
              </div>
              <p class="form-hint">最多 80 个字符；结束时会按服务端时间计算运动时长。</p>
            </form>
          </template>
        </section>

        <aside class="panel recent-panel" aria-labelledby="recent-title">
          <div class="section-heading">
            <h2 id="recent-title">最近使用</h2>
            <span class="section-kicker">点击直接开始</span>
          </div>

          <div v-if="recentActivities.length > 0" class="recent-list">
            <button
              v-for="name in recentActivities"
              :key="name"
              type="button"
              class="recent-button"
              :disabled="busy || !!active"
              :title="active ? '请先结束当前运动' : `开始${name}运动`"
              :aria-label="`开始${name}运动`"
              @click="startRecentActivity(name)"
            >
              <span class="recent-name">{{ name }}</span>
              <span class="recent-action" aria-hidden="true">开始</span>
            </button>
          </div>
          <p v-else class="recent-empty">
            完成一次运动后，这里会记住最近使用的运动类型，下一次可以直接开始。
          </p>

          <p class="recent-note">
            {{
              active
                ? '结束当前运动后，可以点击最近类型再次开始。'
                : '类型来自你的运动记录，也会同步助理记录的类型。'
            }}
          </p>
        </aside>
      </div>

      <section class="panel history-panel" aria-labelledby="history-title">
        <div class="history-heading">
          <div>
            <p class="eyebrow">运动记录</p>
            <h2 id="history-title">历史记录</h2>
          </div>
          <span v-if="totalCount > 0" class="history-count">共 {{ totalCount }} 条</span>
        </div>

        <p v-if="historyError" class="message error-message" role="alert">
          {{ historyError }}
          <button type="button" class="inline-retry" @click="loadRecords(true)">重试</button>
        </p>

        <div v-if="recordsLoading" class="history-placeholder" aria-live="polite">
          正在加载历史记录…
        </div>

        <div v-else-if="records.length === 0 && !historyError" class="history-empty">
          <p>还没有已完成的运动记录</p>
          <span>结束一段运动后，它会出现在这里。</span>
        </div>

        <template v-else-if="records.length > 0">
          <ol class="record-list">
            <li v-for="record in records" :key="record.id" class="record-item">
              <div class="record-mark" aria-hidden="true">
                {{ activityInitial(record.activity) }}
              </div>
              <div class="record-main">
                <h3>{{ record.activity }}</h3>
                <p>
                  <time :datetime="toDateTimeAttribute(record.startTime)">
                    {{ formatRecordDate(record.startTime) }}
                  </time>
                  <span aria-hidden="true">·</span>
                  <span>{{ formatTimeRange(record) }}</span>
                </p>
              </div>
              <div class="record-duration">
                <strong>{{ formatDuration(record.durationSeconds) }}</strong>
                <span>运动时长</span>
              </div>
            </li>
          </ol>

          <div v-if="hasMore" class="load-more-row">
            <button
              type="button"
              class="secondary-button"
              :disabled="loadingMore"
              @click="loadMoreHistory"
            >
              {{ loadingMore ? '正在加载…' : `加载更多（还有 ${remainingCount} 条）` }}
            </button>
          </div>
        </template>
      </section>
    </template>
  </main>
</template>

<script setup lang="ts">
import axios from 'axios'
import dayjs from 'dayjs'
import { computed, onMounted, onUnmounted, ref } from 'vue'

import type {
  ExerciseMutationResponse,
  ExerciseRecord,
  ExerciseRecordsPage,
  ExerciseState
} from '@/components/exercise/types'
import { useClockRuntime } from '@/features/clocks/runtime'

const PAGE_SIZE = 20
const POLL_INTERVAL = 30_000
const clockRuntime = useClockRuntime()

const loading = ref(true)
const starting = ref(false)
const finishing = ref(false)
const loadingMore = ref(false)
const recordsLoading = ref(true)

const syncError = ref('')
const actionError = ref('')
const historyError = ref('')
const activityDraft = ref('')

const state = ref<ExerciseState | null>(null)
const records = ref<ExerciseRecord[]>([])
const totalCount = ref(0)

const stateReceivedAt = ref(0)
const tickNow = ref(0)

let tickTimer: number | undefined
let pollTimer: number | undefined
let stateVersion = 0
let recordsVersion = 0

const active = computed(() => state.value?.active ?? null)
const recentActivities = computed(() => state.value?.recentActivities ?? [])
const busy = computed(() => starting.value || finishing.value)
const errorMessage = computed(() => actionError.value || syncError.value)
const canStartTyped = computed(() => activityDraft.value.trim().length > 0 && !active.value)
const hasMore = computed(() => records.value.length < totalCount.value)
const remainingCount = computed(() => Math.max(0, totalCount.value - records.value.length))

const formattedElapsed = computed(() => {
  const record = active.value
  if (!record) return '00:00:00'
  const elapsed =
    (record.elapsedSeconds ?? 0) + Math.max(0, (tickNow.value - stateReceivedAt.value) / 1000)
  return formatClock(elapsed)
})

function getErrorMessage(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const data = err.response?.data as { message?: string } | undefined
    return data?.message ?? '请求失败，请稍后重试'
  }
  return err instanceof Error ? err.message : '请求失败，请稍后重试'
}

function applyState(next: ExerciseState) {
  state.value = next
  stateReceivedAt.value = performance.now()
  tickNow.value = stateReceivedAt.value
}

async function fetchState(): Promise<boolean> {
  const version = ++stateVersion
  try {
    const response = await axios.get<ExerciseState>('/exercise/state')
    if (version !== stateVersion) return false

    const previousActiveId = active.value?.id ?? null
    const hadState = state.value !== null
    applyState(response.data)
    syncError.value = ''

    const nextActiveId = response.data.active?.id ?? null
    if (hadState && previousActiveId !== null && previousActiveId !== nextActiveId) {
      await loadRecords(true)
    }
    return true
  } catch (err) {
    if (version === stateVersion) {
      syncError.value = getErrorMessage(err)
    }
    return false
  }
}

async function loadRecords(reset: boolean): Promise<void> {
  const version = ++recordsVersion
  if (reset) {
    recordsLoading.value = true
    loadingMore.value = false
  } else {
    loadingMore.value = true
  }

  try {
    const offset = reset ? 0 : records.value.length
    const response = await axios.get<ExerciseRecordsPage>('/exercise/records', {
      params: { offset, limit: PAGE_SIZE }
    })
    if (version !== recordsVersion) return

    records.value = reset ? response.data.records : [...records.value, ...response.data.records]
    totalCount.value = response.data.totalCount
    historyError.value = ''
  } catch (err) {
    if (version === recordsVersion) {
      historyError.value = getErrorMessage(err)
    }
  } finally {
    if (version === recordsVersion) {
      recordsLoading.value = false
      loadingMore.value = false
    }
  }
}

async function loadInitial(): Promise<void> {
  loading.value = true
  syncError.value = ''
  actionError.value = ''
  historyError.value = ''
  await Promise.all([fetchState(), loadRecords(true)])
  loading.value = false
}

async function loadMoreHistory(): Promise<void> {
  if (loadingMore.value || !hasMore.value) return
  await loadRecords(false)
}

async function startActivity(name: string, clearDraft: boolean): Promise<void> {
  const activity = name.trim()
  if (!activity || active.value || starting.value || finishing.value) return

  starting.value = true
  actionError.value = ''
  const version = ++stateVersion
  try {
    const response = await axios.post<ExerciseMutationResponse>('/exercise/start', { activity })
    if (version !== stateVersion) return
    if (!response.data.success || !response.data.state) {
      actionError.value = response.data.message ?? '启动失败，请稍后重试'
      return
    }

    syncError.value = ''
    applyState(response.data.state)
    void clockRuntime.sync(false)
    if (clearDraft) activityDraft.value = ''
  } catch (err) {
    if (version !== stateVersion) return
    actionError.value = getErrorMessage(err)
    starting.value = false
    await fetchState()
    return
  } finally {
    starting.value = false
  }
}

function startTypedActivity(): Promise<void> {
  return startActivity(activityDraft.value, true)
}

function startRecentActivity(name: string): Promise<void> {
  return startActivity(name, false)
}

async function finishActive(): Promise<void> {
  const record = active.value
  if (!record || finishing.value) return
  if (!window.confirm(`确定结束“${record.activity}”吗？本次运动将记录为已完成。`)) return

  finishing.value = true
  actionError.value = ''
  const version = ++stateVersion
  try {
    const response = await axios.post<ExerciseMutationResponse>(
      `/exercise/records/${record.id}/finish`
    )
    if (version !== stateVersion) return
    if (!response.data.success || !response.data.state) {
      actionError.value = response.data.message ?? '结束失败，请稍后重试'
      return
    }

    syncError.value = ''
    applyState(response.data.state)
    void clockRuntime.sync(false)
    await loadRecords(true)
  } catch (err) {
    if (version !== stateVersion) return
    actionError.value = getErrorMessage(err)
    finishing.value = false
    await fetchState()
    return
  } finally {
    finishing.value = false
  }
}

function tick() {
  tickNow.value = performance.now()
}

function pollState() {
  if (document.visibilityState !== 'visible' || loading.value || busy.value) return
  void fetchState()
}

function refreshFromFocus() {
  if (document.visibilityState === 'visible' && !loading.value && !busy.value) {
    void fetchState()
  }
}

function onVisibilityChange() {
  refreshFromFocus()
}

function formatClock(totalSeconds: number): string {
  const safeSeconds = Math.max(0, Math.floor(totalSeconds))
  const hours = Math.floor(safeSeconds / 3600)
  const minutes = Math.floor((safeSeconds % 3600) / 60)
  const seconds = safeSeconds % 60
  return [hours, minutes, seconds].map((value) => String(value).padStart(2, '0')).join(':')
}

function formatDuration(totalSeconds: number | null): string {
  const seconds = Math.max(0, Math.floor(totalSeconds ?? 0))
  const hours = Math.floor(seconds / 3600)
  const minutes = Math.floor((seconds % 3600) / 60)
  const rest = seconds % 60
  if (hours > 0) return `${hours} 小时 ${minutes} 分钟`
  if (minutes > 0) return rest > 0 ? `${minutes} 分钟 ${rest} 秒` : `${minutes} 分钟`
  return `${rest} 秒`
}

function formatDateTime(value: string): string {
  return dayjs(value).format('M月D日 HH:mm')
}

function formatRecordDate(value: string): string {
  return dayjs(value).format('YYYY年M月D日')
}

function formatTimeRange(record: ExerciseRecord): string {
  const start = dayjs(record.startTime)
  if (!record.endTime) return start.format('HH:mm')
  const end = dayjs(record.endTime)
  if (start.isSame(end, 'day')) {
    return `${start.format('HH:mm')} – ${end.format('HH:mm')}`
  }
  return `${start.format('MM-DD HH:mm')} – ${end.format('MM-DD HH:mm')}`
}

function toDateTimeAttribute(value: string): string {
  return value.replace(' ', 'T')
}

function activityInitial(value: string): string {
  return Array.from(value.trim())[0] ?? '运'
}

onMounted(() => {
  document.title = '运动记录'
  tickTimer = window.setInterval(tick, 500)
  pollTimer = window.setInterval(pollState, POLL_INTERVAL)
  window.addEventListener('focus', refreshFromFocus)
  document.addEventListener('visibilitychange', onVisibilityChange)
  void loadInitial()
})

onUnmounted(() => {
  if (tickTimer !== undefined) clearInterval(tickTimer)
  if (pollTimer !== undefined) clearInterval(pollTimer)
  window.removeEventListener('focus', refreshFromFocus)
  document.removeEventListener('visibilitychange', onVisibilityChange)
})
</script>

<style scoped>
.exercise-page {
  box-sizing: border-box;
  width: min(1060px, calc(100% - 32px));
  margin: 24px auto 48px;
  padding: 34px;
  color: #223347;
  background:
    radial-gradient(circle at 8% 0%, rgba(119, 157, 174, 0.2), transparent 34%),
    linear-gradient(
      150deg,
      rgba(229, 233, 238, 0.96),
      rgba(245, 247, 249, 0.95) 48%,
      rgba(218, 225, 233, 0.94)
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

.placeholder-panel h2 {
  margin-top: 0;
  color: #223347;
}

.overview-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.35fr) minmax(250px, 0.8fr);
  gap: 18px;
  align-items: stretch;
}

.status-panel {
  display: flex;
  flex-direction: column;
  min-height: 300px;
  padding: 26px;
  transition:
    background 0.3s ease,
    border-color 0.3s ease;
}

.status-panel.is-active {
  background: linear-gradient(145deg, rgba(244, 251, 248, 0.96), rgba(229, 241, 236, 0.93));
  border-color: rgba(82, 134, 118, 0.28);
}

.status-row {
  display: flex;
  gap: 10px;
  align-items: center;
  color: #5c6c80;
  font-size: 13px;
  font-weight: 600;
  letter-spacing: 0.08em;
}

.is-active .status-row {
  color: #2b6456;
}

.status-dot {
  width: 9px;
  height: 9px;
  background: #2f7d6c;
  border-radius: 50%;
  box-shadow: 0 0 0 5px rgba(47, 125, 108, 0.12);
  animation: status-breathe 2.4s ease-in-out infinite;
}

.status-dot.idle {
  background: #93a1b1;
  box-shadow: 0 0 0 5px rgba(147, 161, 177, 0.12);
  animation: none;
}

@keyframes status-breathe {
  0%,
  100% {
    box-shadow: 0 0 0 4px rgba(47, 125, 108, 0.1);
  }

  50% {
    box-shadow: 0 0 0 8px rgba(47, 125, 108, 0.04);
  }
}

.status-panel h2 {
  margin: 12px 0 4px;
  font-size: clamp(1.4rem, 2.4vw, 1.7rem);
  line-height: 1.35;
  overflow-wrap: anywhere;
}

.started-at,
.status-copy {
  margin: 0;
  color: #5c6c80;
  line-height: 1.65;
}

.elapsed-block {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  align-items: baseline;
  margin: 22px 0 24px;
}

.elapsed-block span {
  color: #5c6c80;
  font-size: 14px;
  font-weight: 600;
}

.elapsed-block strong {
  font-size: clamp(2.5rem, 6vw, 3.6rem);
  font-weight: 650;
  line-height: 1;
  letter-spacing: 0.02em;
  font-variant-numeric: tabular-nums;
}

.start-form {
  margin-top: 18px;
}

.start-form label {
  display: block;
  margin-bottom: 8px;
  color: #31465d;
  font-size: 14px;
  font-weight: 600;
}

.input-row {
  display: flex;
  gap: 10px;
  align-items: stretch;
}

.input-row input {
  flex: 1;
  min-width: 0;
  height: 46px;
  padding: 0 14px;
  color: #223347;
  font: inherit;
  background: rgba(255, 255, 255, 0.82);
  border: 1px solid rgba(61, 88, 112, 0.2);
  border-radius: 12px;
}

.input-row input::placeholder {
  color: #8b99a8;
}

.input-row input:focus-visible {
  border-color: #35678c;
  outline: 3px solid rgba(53, 103, 140, 0.22);
  outline-offset: 1px;
}

.form-hint {
  margin: 9px 0 0;
  color: #7b8999;
  font-size: 12px;
  line-height: 1.5;
}

.start-button,
.finish-button,
.secondary-button,
.inline-retry {
  font: inherit;
  cursor: pointer;
  border-radius: 12px;
  transition:
    background 0.2s ease,
    border-color 0.2s ease,
    transform 0.2s ease;
}

.start-button {
  flex-shrink: 0;
  min-height: 46px;
  padding: 0 20px;
  color: #fff;
  font-weight: 600;
  background: #2d6b5d;
  border: 1px solid #245a4e;
}

.start-button:hover:not(:disabled) {
  background: #245c50;
  transform: translateY(-1px);
}

.finish-button {
  align-self: flex-start;
  min-height: 44px;
  padding: 0 18px;
  margin-top: auto;
  color: #864a3d;
  font-weight: 600;
  background: rgba(255, 250, 247, 0.72);
  border: 1px solid rgba(150, 83, 67, 0.34);
}

.finish-button:hover:not(:disabled) {
  background: #fff5f0;
  border-color: rgba(150, 83, 67, 0.52);
}

.secondary-button {
  min-height: 42px;
  padding: 0 18px;
  color: #2b5364;
  font-weight: 600;
  background: rgba(255, 255, 255, 0.6);
  border: 1px solid rgba(58, 88, 108, 0.24);
}

.secondary-button:hover:not(:disabled) {
  background: #fff;
  border-color: rgba(58, 88, 108, 0.4);
}

.start-button:disabled,
.finish-button:disabled,
.secondary-button:disabled,
.recent-button:disabled {
  cursor: not-allowed;
  opacity: 0.58;
  transform: none;
}

.start-button:focus-visible,
.finish-button:focus-visible,
.secondary-button:focus-visible,
.inline-retry:focus-visible,
.recent-button:focus-visible {
  outline: 3px solid rgba(53, 103, 140, 0.35);
  outline-offset: 2px;
}

.recent-panel {
  display: flex;
  flex-direction: column;
  padding: 24px;
}

.section-heading {
  display: flex;
  gap: 12px;
  justify-content: space-between;
  align-items: baseline;
}

.section-heading h2 {
  margin: 0;
  font-size: 1.1rem;
}

.section-kicker {
  color: #7b8999;
  font-size: 12px;
  white-space: nowrap;
}

.recent-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 16px;
}

.recent-button {
  display: flex;
  gap: 12px;
  align-items: center;
  justify-content: space-between;
  width: 100%;
  min-height: 42px;
  padding: 9px 13px;
  color: #253e52;
  font: inherit;
  text-align: left;
  cursor: pointer;
  background: rgba(239, 245, 245, 0.8);
  border: 1px solid rgba(68, 111, 101, 0.14);
  border-radius: 12px;
  transition:
    background 0.2s ease,
    border-color 0.2s ease;
}

.recent-button:hover:not(:disabled) {
  background: #e6f0ed;
  border-color: rgba(68, 111, 101, 0.32);
}

.recent-name {
  font-weight: 600;
  overflow-wrap: anywhere;
}

.recent-action {
  flex-shrink: 0;
  color: #2b6e60;
  font-size: 12px;
  font-weight: 600;
}

.recent-button:disabled .recent-action {
  color: #7b8999;
}

.recent-empty {
  margin: 16px 0 0;
  color: #5c6c80;
  font-size: 14px;
  line-height: 1.75;
}

.recent-note {
  margin: auto 0 0;
  padding-top: 20px;
  color: #7b8999;
  font-size: 12px;
  line-height: 1.65;
}

.message {
  margin: 0 0 16px;
  padding: 10px 13px;
  color: #8f352b;
  line-height: 1.55;
  background: rgba(255, 241, 237, 0.88);
  border: 1px solid rgba(196, 107, 92, 0.26);
  border-radius: 10px;
}

.history-panel {
  padding: 26px;
  margin-top: 18px;
}

.history-heading {
  display: flex;
  gap: 16px;
  justify-content: space-between;
  align-items: flex-end;
  margin-bottom: 8px;
}

.history-heading .eyebrow {
  margin-bottom: 4px;
  font-size: 11px;
}

.history-heading h2 {
  margin: 0;
  font-size: 1.35rem;
}

.history-count {
  padding: 5px 11px;
  color: #4e6074;
  font-size: 12px;
  white-space: nowrap;
  background: rgba(232, 238, 244, 0.9);
  border-radius: 999px;
}

.history-panel .error-message {
  display: flex;
  gap: 10px;
  align-items: center;
  justify-content: space-between;
  margin-top: 8px;
}

.inline-retry {
  flex-shrink: 0;
  padding: 4px 10px;
  color: #2b5364;
  font-size: 13px;
  background: rgba(255, 255, 255, 0.7);
  border: 1px solid rgba(58, 88, 108, 0.24);
}

.history-placeholder {
  padding: 30px 0 12px;
  color: #7b8999;
  text-align: center;
}

.history-empty {
  padding: 36px 18px 22px;
  color: #5c6c80;
  text-align: center;
  border: 1px dashed rgba(75, 99, 121, 0.22);
  border-radius: 14px;
}

.history-empty p {
  margin: 0 0 7px;
  color: #34495e;
  font-weight: 600;
}

.history-empty span {
  font-size: 13px;
}

.record-list {
  padding: 0;
  margin: 12px 0 0;
  list-style: none;
}

.record-item {
  display: grid;
  grid-template-columns: 42px minmax(0, 1fr) auto;
  gap: 14px;
  align-items: center;
  padding: 16px 0;
  border-top: 1px solid rgba(49, 68, 89, 0.1);
}

.record-mark {
  display: grid;
  width: 42px;
  height: 42px;
  place-items: center;
  color: #2d6a5c;
  font-weight: 700;
  background: linear-gradient(145deg, #edf5f2, #dcece6);
  border-radius: 14px;
}

.record-main h3 {
  margin: 0 0 5px;
  font-size: 1.04rem;
  line-height: 1.4;
  overflow-wrap: anywhere;
}

.record-main p {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin: 0;
  color: #69788a;
  font-size: 13px;
  line-height: 1.5;
}

.record-duration {
  display: flex;
  flex-direction: column;
  gap: 4px;
  align-items: flex-end;
  white-space: nowrap;
}

.record-duration strong {
  color: #2b3f53;
  font-weight: 650;
  font-variant-numeric: tabular-nums;
}

.record-duration span {
  color: #8592a1;
  font-size: 11px;
}

.load-more-row {
  display: flex;
  justify-content: center;
  padding-top: 16px;
  margin-top: 2px;
  border-top: 1px solid rgba(49, 68, 89, 0.1);
}

@media (max-width: 760px) {
  .exercise-page {
    width: calc(100% - 24px);
    padding: 26px 20px 30px;
    margin-top: 14px;
    border-radius: 24px;
  }

  .overview-grid {
    grid-template-columns: 1fr;
  }

  .status-panel {
    min-height: 0;
  }
}

@media (max-width: 540px) {
  .exercise-page {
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

  .status-panel,
  .recent-panel,
  .history-panel {
    padding: 19px 16px;
    border-radius: 18px;
  }

  .input-row {
    flex-direction: column;
  }

  .start-button {
    width: 100%;
  }

  .history-heading {
    align-items: center;
  }

  .record-item {
    grid-template-columns: 38px minmax(0, 1fr);
    gap: 11px;
    padding: 14px 0;
  }

  .record-mark {
    width: 38px;
    height: 38px;
    border-radius: 12px;
  }

  .record-duration {
    grid-column: 2;
    flex-direction: row;
    gap: 8px;
    align-items: baseline;
    justify-content: flex-start;
  }

  .history-panel .error-message {
    align-items: flex-start;
  }
}

@media (prefers-reduced-motion: reduce) {
  .status-dot {
    animation: none;
  }

  .panel,
  .start-button,
  .finish-button,
  .secondary-button,
  .recent-button,
  .inline-retry {
    transition: none;
  }
}
</style>
