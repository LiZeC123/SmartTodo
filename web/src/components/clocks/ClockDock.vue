<script setup lang="ts">
import { computed, ref } from 'vue'
import { RouterLink } from 'vue-router'
import UiButton from '@/components/ui/UiButton.vue'
import { useClockRuntime } from '@/features/clocks/runtime'
import { isCountdownClock } from '@/features/clocks/types'

const runtime = useClockRuntime()
const dialog = ref<'cancel' | 'stop' | null>(null)
const reason = ref('')

const clock = runtime.active
const countdown = computed(() => (isCountdownClock(clock.value) ? clock.value : null))
const exercise = computed(() => (clock.value?.kind === 'exercise' ? clock.value : null))
const kindLabel = computed(() => {
  const current = clock.value
  if (!current) return ''
  if (current.kind === 'exercise') return '运动计时'
  if (current.kind === 'tomato') {
    return current.phase === 'focus' ? '番茄专注' : '番茄休息'
  }
  return current.phase === 'focus' ? '节律活动' : '节律休息'
})
const target = computed(() => {
  const current = clock.value
  if (current?.kind === 'exercise') return '/exercise'
  return current?.kind === 'rhythm' ? '/rhythm' : '/tomato'
})

function openDialog(next: 'cancel' | 'stop'): void {
  runtime.clearError()
  reason.value = ''
  dialog.value = next
}

function closeDialog(): void {
  dialog.value = null
}

async function finishTomato(): Promise<void> {
  const result = await runtime.finishTomato()
  if (result.success) runtime.clearError()
}

async function finishExercise(): Promise<void> {
  const result = await runtime.finishExercise()
  if (result.success) runtime.clearError()
}

async function confirmAction(): Promise<void> {
  let result
  if (dialog.value === 'cancel') {
    if (!reason.value.trim()) return
    result = await runtime.cancelTomato(reason.value.trim())
  } else {
    result = await runtime.stopRhythm()
  }
  if (result.success) dialog.value = null
}
</script>

<template>
  <aside v-if="clock" class="clock-dock" aria-label="当前项目时钟">
    <div class="clock-dock__topline">
      <span class="clock-dock__kind">{{ kindLabel }}</span>
      <span v-if="countdown" class="clock-dock__round">
        第 {{ countdown.round }} / {{ countdown.totalRounds }} 轮
      </span>
    </div>
    <div class="clock-dock__main">
      <span class="clock-dock__time">
        {{ exercise ? runtime.formattedElapsed.value : runtime.formattedRemaining.value }}
      </span>
      <div class="clock-dock__summary">
        <strong>{{ clock.title }}</strong>
        <span v-if="countdown">
          {{ countdown.phase === 'focus' ? '保持当前节奏' : '稍作休息' }}
        </span>
        <span v-else>已运动</span>
      </div>
    </div>
    <div
      v-if="countdown"
      class="clock-dock__progress"
      role="progressbar"
      aria-label="本阶段进度"
      :aria-valuenow="Math.round(runtime.progress.value * 100)"
      aria-valuemin="0"
      aria-valuemax="100"
    >
      <span :style="{ width: `${runtime.progress.value * 100}%` }"></span>
    </div>
    <p v-if="runtime.error.value" class="clock-dock__error" role="alert">
      {{ runtime.error.value }}
    </p>
    <div class="clock-dock__actions">
      <UiButton
        v-if="countdown?.kind === 'tomato'"
        size="small"
        variant="primary"
        :disabled="runtime.action.value !== null"
        @click="finishTomato"
      >
        {{ runtime.action.value === 'finish-tomato' ? '正在结束…' : '完成本轮' }}
      </UiButton>
      <UiButton
        v-if="countdown?.kind === 'tomato'"
        size="small"
        variant="ghost"
        :disabled="runtime.action.value !== null"
        @click="openDialog('cancel')"
      >
        取消
      </UiButton>
      <UiButton
        v-if="countdown?.kind === 'rhythm'"
        size="small"
        variant="ghost"
        :disabled="runtime.action.value !== null"
        @click="openDialog('stop')"
      >
        结束本次
      </UiButton>
      <UiButton
        v-if="exercise"
        size="small"
        variant="primary"
        :disabled="runtime.action.value !== null"
        @click="finishExercise"
      >
        {{ runtime.action.value === 'finish-exercise' ? '正在结束…' : '结束运动' }}
      </UiButton>
      <RouterLink :to="target" class="clock-dock__link">查看详情</RouterLink>
    </div>
  </aside>

  <Teleport to="body">
    <div v-if="dialog" class="dialog-backdrop" @click.self="closeDialog">
      <section
        class="dialog"
        role="dialog"
        aria-modal="true"
        :aria-labelledby="dialog === 'cancel' ? 'cancel-title' : 'stop-title'"
      >
        <template v-if="dialog === 'cancel'">
          <h2 id="cancel-title">取消当前番茄钟</h2>
          <p>未完成的专注不会计入番茄数。请填写取消原因：</p>
          <label for="clock-cancel-reason">取消原因</label>
          <textarea
            id="clock-cancel-reason"
            v-model="reason"
            rows="3"
            placeholder="例如：临时切换到其他任务"
            autofocus
          ></textarea>
        </template>
        <template v-else>
          <h2 id="stop-title">结束本次节律时钟？</h2>
          <p>已经实际进行的阶段会保留在历史记录中。</p>
        </template>
        <p v-if="runtime.error.value" class="dialog__error" role="alert">
          {{ runtime.error.value }}
        </p>
        <div class="dialog__actions">
          <UiButton variant="ghost" :disabled="runtime.action.value !== null" @click="closeDialog">
            暂不结束
          </UiButton>
          <UiButton
            variant="danger"
            :disabled="
              runtime.action.value !== null || (dialog === 'cancel' && !reason.trim())
            "
            @click="confirmAction"
          >
            {{ runtime.action.value ? '正在保存…' : '确认结束' }}
          </UiButton>
        </div>
      </section>
    </div>
  </Teleport>
</template>

<style scoped>
.clock-dock {
  position: fixed;
  z-index: 40;
  right: max(18px, env(safe-area-inset-right));
  bottom: max(18px, env(safe-area-inset-bottom));
  width: min(360px, calc(100vw - 28px));
  padding: 16px;
  border: 1px solid rgba(197, 211, 220, 0.95);
  border-radius: var(--radius-lg);
  background: rgba(255, 255, 255, 0.97);
  box-shadow: var(--shadow-lg);
  -webkit-backdrop-filter: blur(14px);
  backdrop-filter: blur(14px);
}

.clock-dock__topline,
.clock-dock__actions {
  display: flex;
  align-items: center;
}

.clock-dock__topline {
  justify-content: space-between;
  color: var(--color-text-muted);
  font-size: 12px;
}

.clock-dock__kind {
  color: var(--color-accent-strong);
  font-weight: 750;
  letter-spacing: 0.08em;
}

.clock-dock__main {
  display: flex;
  align-items: center;
  margin: 10px 0;
  gap: 14px;
}

.clock-dock__time {
  color: var(--color-text);
  font-size: 32px;
  font-variant-numeric: tabular-nums;
  font-weight: 720;
  letter-spacing: -0.045em;
  line-height: 1;
}

.clock-dock__summary {
  display: flex;
  min-width: 0;
  flex-direction: column;
}

.clock-dock__summary strong {
  overflow: hidden;
  font-size: 14px;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.clock-dock__summary span {
  color: var(--color-text-muted);
  font-size: 12px;
}

.clock-dock__progress {
  height: 5px;
  overflow: hidden;
  border-radius: var(--radius-pill);
  background: var(--color-surface-strong);
}

.clock-dock__progress span {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--color-accent);
  transition: width 250ms linear;
}

.clock-dock__error,
.dialog__error {
  margin: 8px 0 0;
  color: var(--color-danger);
  font-size: 13px;
}

.clock-dock__actions {
  justify-content: flex-end;
  margin-top: 12px;
  gap: 6px;
}

.clock-dock__link {
  margin-left: auto;
  color: var(--color-text-muted);
  font-size: 13px;
  font-weight: 600;
  text-decoration: none;
}

.clock-dock__link:hover {
  color: var(--color-accent-strong);
}

.dialog-backdrop {
  position: fixed;
  z-index: 100;
  inset: 0;
  display: grid;
  padding: 20px;
  place-items: center;
  background: rgba(22, 34, 44, 0.38);
}

.dialog {
  width: min(430px, 100%);
  padding: 24px;
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  box-shadow: var(--shadow-lg);
}

.dialog h2 {
  margin: 0 0 8px;
  font-size: 20px;
  line-height: 1.3;
}

.dialog p {
  margin: 0 0 14px;
  color: var(--color-text-muted);
}

.dialog label {
  display: block;
  margin-bottom: 5px;
  color: var(--color-text-muted);
  font-size: 13px;
  font-weight: 600;
}

.dialog textarea {
  width: 100%;
  padding: 10px 11px;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-sm);
  resize: vertical;
}

.dialog__actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 18px;
  gap: 8px;
}

@media (max-width: 1120px) {
  .clock-dock {
    top: calc(var(--app-header-height) + 8px);
    right: auto;
    bottom: auto;
    left: 50%;
    transform: translateX(-50%);
  }
}

@media (max-width: 520px) {
  .clock-dock {
    top: calc(var(--app-header-height) + 8px);
    right: 10px;
    bottom: auto;
    left: 10px;
    width: auto;
    transform: none;
    padding: 10px 12px 11px;
    border-radius: 14px;
  }

  .clock-dock__topline {
    display: none;
  }

  .clock-dock__main {
    margin: 0 0 7px;
    gap: 10px;
  }

  .clock-dock__time {
    font-size: 27px;
  }

  .clock-dock__summary span {
    display: none;
  }

  .clock-dock__actions {
    margin-top: 8px;
  }
}

</style>
