import { computed, ref, shallowRef } from 'vue'
import * as api from './api'
import { formatElapsedDuration, transitionSound } from './model'
import { playClockSound, prepareClockAudio } from './sound'
import { ClockTabCoordinator } from './tabCoordinator'
import {
  isCountdownClock,
  type ActiveClock,
  type ClockCommandResponse,
  type ClockSnapshot,
  type RhythmStartPayload
} from './types'

const snapshot = shallowRef<ClockSnapshot>({ serverNowMs: Date.now(), active: null })
const displayNowMs = ref(Date.now())
const configured = ref(false)
const syncing = ref(false)
const action = ref<string | null>(null)
const error = ref('')
const isLeader = ref(false)

let anchorServerMs = Date.now()
let anchorPerformanceMs = 0
let lastSyncAttempt = 0
let lastSuccessfulSync = 0
let initialized = false
let coordinator: ClockTabCoordinator | null = null
let pendingSound: { kind: 'focus-end' | 'short'; at: number } | null = null
let runtimeEnabled = false

const active = computed(() => snapshot.value.active)
const remainingMs = computed(() => {
  const clock = active.value
  return isCountdownClock(clock) ? Math.max(0, clock.phaseEndsAtMs - displayNowMs.value) : 0
})
const displaySeconds = computed(() => Math.ceil(remainingMs.value / 1000))
const formattedRemaining = computed(() => formatClockDuration(displaySeconds.value))
const elapsedMs = computed(() => {
  const clock = active.value
  return clock && clock.kind === 'exercise'
    ? Math.max(0, displayNowMs.value - clock.startedAtMs)
    : 0
})
const formattedElapsed = computed(() =>
  formatElapsedDuration(Math.floor(elapsedMs.value / 1000))
)
const progress = computed(() => {
  const clock = active.value
  if (!isCountdownClock(clock) || clock.phaseSeconds <= 0) return 0
  return Math.min(1, Math.max(0, 1 - remainingMs.value / (clock.phaseSeconds * 1000)))
})

export function formatClockDuration(totalSeconds: number): string {
  const seconds = Math.max(0, Math.ceil(totalSeconds))
  const minutes = Math.floor(seconds / 60)
  const rest = seconds % 60
  return `${String(minutes).padStart(2, '0')}:${String(rest).padStart(2, '0')}`
}

function computeServerNow(): number {
  return anchorServerMs + (performance.now() - anchorPerformanceMs)
}

function updateDisplayNow(): void {
  displayNowMs.value = computeServerNow()
}

function applySnapshot(next: ClockSnapshot, allowSound: boolean): void {
  const previous = snapshot.value.active
  const wasInitial = !configured.value
  const now = computeServerNow()
  const sound =
    allowSound && !wasInitial ? transitionSound(previous, next.active, now) : null

  anchorServerMs = next.serverNowMs
  anchorPerformanceMs = performance.now()
  displayNowMs.value = next.serverNowMs
  snapshot.value = next
  configured.value = true

  if (!sound) return
  if (isLeader.value) {
    playClockSound(sound)
  } else {
    pendingSound = { kind: sound, at: performance.now() }
  }
}

export async function syncClock(allowSound = false): Promise<void> {
  if (syncing.value || !runtimeEnabled) return
  syncing.value = true
  try {
    const next = await api.fetchClockSnapshot()
    if (!runtimeEnabled) return
    applySnapshot(next, allowSound)
    lastSuccessfulSync = performance.now()
    error.value = ''
  } catch {
    // Authentication redirects are handled by the global axios interceptor.
    // Other transient failures keep the last known countdown on screen.
  } finally {
    syncing.value = false
  }
}

function tick(): void {
  if (!runtimeEnabled) return
  updateDisplayNow()
  const clock = active.value
  const nowPerf = performance.now()
  if (
    isCountdownClock(clock) &&
    remainingMs.value <= 0 &&
    !syncing.value &&
    nowPerf - lastSyncAttempt > 500
  ) {
    lastSyncAttempt = nowPerf
    void syncClock(true)
    return
  }
  if (
    document.visibilityState === 'visible' &&
    !syncing.value &&
    nowPerf - Math.max(lastSuccessfulSync, lastSyncAttempt) > 20_000
  ) {
    lastSyncAttempt = nowPerf
    void syncClock(false)
  }
}

function handleFocus(): void {
  if (runtimeEnabled) void syncClock(true)
}

function handleOnline(): void {
  if (runtimeEnabled) void syncClock(true)
}

function handleVisibility(): void {
  if (runtimeEnabled && document.visibilityState === 'visible') void syncClock(true)
}

export function initializeClockRuntime(): void {
  if (initialized || typeof window === 'undefined') return
  initialized = true
  coordinator = new ClockTabCoordinator(
    () => void syncClock(true),
    (value) => {
      isLeader.value = value
      if (value && pendingSound && performance.now() - pendingSound.at < 5000) {
        playClockSound(pendingSound.kind)
        pendingSound = null
      }
    }
  )
  coordinator.start()
  window.setInterval(tick, 250)
  window.addEventListener('focus', handleFocus)
  window.addEventListener('online', handleOnline)
  document.addEventListener('visibilitychange', handleVisibility)
}

export function resetClockState(): void {
  snapshot.value = { serverNowMs: Date.now(), active: null }
  displayNowMs.value = Date.now()
  configured.value = false
  error.value = ''
  pendingSound = null
}

export function setClockRuntimeEnabled(enabled: boolean): void {
  runtimeEnabled = enabled
  if (!enabled) pendingSound = null
}

async function runCommand(
  name: string,
  request: () => Promise<ClockCommandResponse>
): Promise<ClockCommandResponse> {
  action.value = name
  error.value = ''
  try {
    const result = await request()
    applySnapshot(result.snapshot, false)
    if (!result.success) error.value = result.message
    coordinator?.notifyStateChanged()
    return result
  } catch (cause) {
    const message = api.getClockErrorMessage(cause)
    error.value = message
    return { success: false, message, snapshot: snapshot.value }
  } finally {
    action.value = null
  }
}

export function startTomatoClock(itemId: number): Promise<ClockCommandResponse> {
  prepareClockAudio()
  return runCommand('start-tomato', () => api.startTomatoClock(itemId))
}

export function finishTomatoClock(): Promise<ClockCommandResponse> {
  const clock = active.value
  if (!clock || clock.kind !== 'tomato') return Promise.resolve(failedCommand())
  return runCommand('finish-tomato', () => api.finishTomatoClock(clock.id))
}

export function cancelTomatoClock(reason: string): Promise<ClockCommandResponse> {
  const clock = active.value
  if (!clock || clock.kind !== 'tomato') return Promise.resolve(failedCommand())
  return runCommand('cancel-tomato', () => api.cancelTomatoClock(clock.id, reason))
}

export function startRhythmClock(payload: RhythmStartPayload): Promise<ClockCommandResponse> {
  prepareClockAudio()
  return runCommand('start-rhythm', () => api.startRhythmClock(payload))
}

export function stopRhythmClock(): Promise<ClockCommandResponse> {
  const clock = active.value
  if (!clock || clock.kind !== 'rhythm') return Promise.resolve(failedCommand())
  return runCommand('stop-rhythm', () => api.stopRhythmClock(clock.id))
}

export async function finishExerciseClock(): Promise<ClockCommandResponse> {
  const clock = active.value
  if (!clock || clock.kind !== 'exercise' || clock.exerciseRecordId === null) {
    return failedCommand()
  }
  action.value = 'finish-exercise'
  error.value = ''
  try {
    await api.finishExerciseRecord(clock.exerciseRecordId)
    applySnapshot(await api.fetchClockSnapshot(), false)
    coordinator?.notifyStateChanged()
    return { success: true, message: '', snapshot: snapshot.value }
  } catch (cause) {
    const message = api.getClockErrorMessage(cause)
    error.value = message
    return { success: false, message, snapshot: snapshot.value }
  } finally {
    action.value = null
  }
}

function failedCommand(): ClockCommandResponse {
  return { success: false, message: '当前没有进行中的时钟', snapshot: snapshot.value }
}

export function clearClockError(): void {
  error.value = ''
}

export function useClockRuntime() {
  return {
    snapshot,
    active,
    displayNowMs,
    remainingMs,
    displaySeconds,
    formattedRemaining,
    elapsedMs,
    formattedElapsed,
    progress,
    syncing,
    action,
    error,
    isLeader,
    configured,
    sync: syncClock,
    startTomato: startTomatoClock,
    finishTomato: finishTomatoClock,
    cancelTomato: cancelTomatoClock,
    startRhythm: startRhythmClock,
    stopRhythm: stopRhythmClock,
    finishExercise: finishExerciseClock,
    clearError: clearClockError
  }
}

export type { ActiveClock }
