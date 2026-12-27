<script setup lang="ts">
import axios from 'axios'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import ClockProgressRing from '@/components/clocks/ClockProgressRing.vue'
import TaskSection from '@/components/todo/TaskSection.vue'
import UiButton from '@/components/ui/UiButton.vue'
import { useClockRuntime } from '@/features/clocks/runtime'
import { completeTask, fetchTomatoTasks } from '@/features/todo/api'
import type { TaskAction, TaskItem } from '@/features/todo/types'

interface TimelineItem {
  start: string
  finish: string
  title: string
}

interface TomatoReport {
  counter: { tomatoCounts: number; totalMinutes: number }
  items: TimelineItem[]
}

const runtime = useClockRuntime()
const tasks = ref<TaskItem[]>([])
const report = ref<TomatoReport>({ counter: { tomatoCounts: 0, totalMinutes: 0 }, items: [] })
const loading = ref(false)
const pending = ref(false)
const pageError = ref('')
const notice = ref('')
const recordName = ref('')
const recordStart = ref('')

const tomatoClock = computed(() =>
  runtime.active.value?.kind === 'tomato' ? runtime.active.value : null
)
const rhythmClock = computed(() =>
  runtime.active.value?.kind === 'rhythm' ? runtime.active.value : null
)

async function loadTasks(): Promise<void> {
  loading.value = true
  try {
    const groups = await fetchTomatoTasks()
    const unique = new Map<number, TaskItem>()
    for (const group of groups) {
      for (const item of group.children) unique.set(item.id, item)
    }
    tasks.value = [...unique.values()].sort(
      (a, b) => new Date(a.update_time).getTime() - new Date(b.update_time).getTime()
    )
    pageError.value = ''
  } catch {
    pageError.value = '今日番茄任务加载失败，请稍后重试。'
  } finally {
    loading.value = false
  }
}

async function loadReport(): Promise<void> {
  try {
    const response = await axios.post<TomatoReport>('/summary/getReport')
    report.value = response.data
  } catch {
    pageError.value = '番茄记录加载失败。'
  }
}

async function refresh(): Promise<void> {
  await Promise.all([loadTasks(), loadReport()])
}

async function addManualRecord(): Promise<void> {
  if (!recordName.value.trim() || !recordStart.value) {
    pageError.value = '请填写记录名称和开始时间。'
    return
  }
  try {
    await axios.post('/tomato/addRecord', {
      name: recordName.value.trim(),
      startTime: recordStart.value
    })
    recordName.value = ''
    notice.value = '补录记录已添加。'
    await loadReport()
  } catch {
    pageError.value = '补录失败，请检查时间后重试。'
  }
}

async function handleAction(action: TaskAction, item: TaskItem): Promise<void> {
  if (action === 'start-tomato') {
    const result = await runtime.startTomato(item.id)
    if (result.success) {
      notice.value = `已开始 ${item.name}。`
      pageError.value = ''
    } else pageError.value = result.message
    return
  }
  if (action === 'complete') {
    pending.value = true
    try {
      const success = await completeTask(item.id)
      if (success) notice.value = '任务已标记完成。'
      else pageError.value = '任务状态已经变化，列表已刷新。'
      await loadTasks()
    } catch {
      pageError.value = '操作失败，请稍后重试。'
    } finally {
      pending.value = false
    }
  }
}

function onFocus(): void {
  if (!loading.value) void refresh()
}

watch(
  () => runtime.active.value?.revision ?? 0,
  (revision, previousRevision) => {
    if (previousRevision !== 0) void refresh()
    else if (revision !== 0) void loadReport()
  }
)

onMounted(() => {
  document.title = '番茄时钟'
  const now = new Date()
  recordStart.value = `${String(now.getHours()).padStart(2, '0')}:${String(now.getMinutes()).padStart(2, '0')}`
  void refresh()
  window.addEventListener('focus', onFocus)
})
onBeforeUnmount(() => window.removeEventListener('focus', onFocus))
</script>

<template>
  <div class="tomato-page">
    <header class="page-heading">
      <div>
        <p class="eyebrow">番茄工作法</p>
        <h1>一次只做一件事</h1>
        <p class="heading-copy">每个任务按计划完成 25 分钟专注和 5 分钟休息，切换页面也不会中断。</p>
      </div>
      <RouterLink to="/rhythm" class="secondary-link">切换到节律时钟 →</RouterLink>
    </header>

    <p v-if="pageError" class="page-error" role="alert">{{ pageError }}</p>
    <p v-if="notice" class="page-notice" role="status">{{ notice }}</p>

    <section v-if="tomatoClock" class="focus-panel">
      <ClockProgressRing
        :progress="runtime.progress.value"
        :time="runtime.formattedRemaining.value"
        :caption="tomatoClock.phase === 'focus' ? '本轮专注剩余' : '本轮休息剩余'"
        :phase="tomatoClock.phase"
      />
      <div class="focus-panel__content">
        <p class="eyebrow">
          {{ tomatoClock.phase === 'focus' ? '专注中' : '休息一下' }} · 第
          {{ tomatoClock.round }} / {{ tomatoClock.totalRounds }} 轮
        </p>
        <h2>{{ tomatoClock.title }}</h2>
        <p class="focus-panel__hint">
          {{
            tomatoClock.phase === 'focus'
              ? '专注结束会自动记为一次番茄，并进入休息；页面切换或刷新不会影响计时。'
              : '休息已经由计划的完成阶段计算，结束休息后会进入下一轮。'
          }}
        </p>
        <div class="focus-panel__actions">
          <UiButton
            variant="primary"
            :disabled="runtime.action.value !== null"
            @click="runtime.finishTomato()"
          >
            {{ runtime.action.value === 'finish-tomato' ? '正在结束…' : '完成当前番茄' }}
          </UiButton>
          <span>取消操作与原因记录在右下角的全局时钟入口中。</span>
        </div>
      </div>
    </section>
    <section v-else-if="rhythmClock" class="empty-focus">
      <div>
        <p class="eyebrow">另一种节奏正在进行</p>
        <h2>节律时钟正在运行</h2>
        <p>番茄钟和节律时钟互斥，请先结束当前节律，或在任意页面继续使用右下角的节律入口。</p>
      </div>
      <RouterLink to="/rhythm">查看节律时钟 →</RouterLink>
    </section>
    <section v-else class="empty-focus">
      <div>
        <p class="eyebrow">准备开始</p>
        <h2>从今日任务中选择一件开始</h2>
        <p>开始后可以在任意页面查看倒计时；完成或取消后，番茄数量会自动更新。</p>
      </div>
    </section>

    <div class="tomato-layout">
      <div class="tomato-layout__main">
        <TaskSection
          title="今日任务"
          description="最多同时进行一次专注。进行中的任务不能在别处被直接标记完成。"
          :tasks="tasks"
          :actions="['complete', 'start-tomato', 'return-to-backlog']"
          :loading="loading"
          :pending="pending"
          :active-clock-item-id="tomatoClock?.itemId"
          :active-clock-title="tomatoClock ? '当前番茄任务' : ''"
          empty-text="今日任务还是空的。请到待办页把任务加入今日清单。"
          @action="handleAction"
        />
      </div>

      <aside class="record-panel">
        <header>
          <div>
            <p class="eyebrow">今天</p>
            <h2>完成记录</h2>
          </div>
          <RouterLink to="/summary/today">查看统计</RouterLink>
        </header>
        <div class="record-summary">
          <div>
            <strong>{{ report.counter.tomatoCounts }}</strong>
            <span>完成番茄</span>
          </div>
          <div>
            <strong>{{ report.counter.totalMinutes }}</strong>
            <span>专注分钟</span>
          </div>
        </div>
        <ol v-if="report.items.length" class="record-list">
          <li v-for="(item, index) in report.items" :key="`${item.start}-${item.title}-${index}`">
            <span>{{ item.start }} — {{ item.finish }}</span>
            <strong>{{ item.title }}</strong>
          </li>
        </ol>
        <p v-else class="record-empty">今天完成一个番茄后，记录会出现在这里。</p>
        <details class="record-add">
          <summary>手动补录一段专注</summary>
          <form @submit.prevent="addManualRecord">
            <label>
              名称
              <input v-model="recordName" type="text" placeholder="例如：整理资料" />
            </label>
            <label>
              开始时间
              <input v-model="recordStart" type="time" />
            </label>
            <UiButton type="submit" size="small" variant="secondary">添加记录</UiButton>
          </form>
        </details>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.tomato-page {
  width: min(1120px, calc(100% - 32px));
  margin: 0 auto;
  padding: 34px 0 48px;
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
  letter-spacing: 0.1em;
  text-transform: uppercase;
}

.page-heading h1 {
  margin: 0;
  font-size: clamp(25px, 3.2vw, 34px);
  letter-spacing: -0.035em;
  line-height: 1.25;
}

.heading-copy {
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

.secondary-link:hover {
  color: var(--color-accent-strong);
}

.page-error,
.page-notice {
  margin: 12px 0 0;
  padding: 9px 12px;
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

.focus-panel {
  display: flex;
  align-items: center;
  margin-top: 20px;
  padding: 26px 30px;
  gap: 30px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background:
    radial-gradient(circle at 92% 0%, rgba(177, 213, 207, 0.33), transparent 38%),
    var(--color-surface);
  box-shadow: var(--shadow-md);
}

.focus-panel__content {
  min-width: 0;
}

.focus-panel h2,
.empty-focus h2 {
  margin: 0;
  font-size: 24px;
  letter-spacing: -0.025em;
}

.focus-panel__hint,
.empty-focus p:last-child {
  margin: 8px 0 0;
  color: var(--color-text-muted);
}

.focus-panel__actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  margin-top: 16px;
  gap: 12px;
}

.focus-panel__actions span {
  color: var(--color-text-soft);
  font-size: 12px;
}

.empty-focus {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 18px;
  padding: 20px 22px;
  gap: 20px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
}

.empty-focus a {
  flex: 0 0 auto;
  font-size: 13px;
  font-weight: 650;
  text-decoration: none;
}

.tomato-layout {
  display: grid;
  grid-template-columns: minmax(0, 1.25fr) minmax(260px, 0.75fr);
  align-items: start;
  margin-top: 18px;
  gap: 18px;
}

.record-panel {
  padding: 20px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  box-shadow: var(--shadow-sm);
}

.record-panel > header {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}

.record-panel h2 {
  margin: 0;
  font-size: 17px;
}

.record-panel a {
  color: var(--color-text-muted);
  font-size: 12px;
  text-decoration: none;
}

.record-summary {
  display: grid;
  grid-template-columns: 1fr 1fr;
  margin-top: 16px;
  gap: 8px;
}

.record-summary div {
  display: flex;
  flex-direction: column;
  padding: 12px;
  border-radius: var(--radius-md);
  background: var(--color-surface-subtle);
}

.record-summary strong {
  color: var(--color-accent-strong);
  font-size: 25px;
  font-variant-numeric: tabular-nums;
  line-height: 1.2;
}

.record-summary span {
  color: var(--color-text-muted);
  font-size: 12px;
}

.record-list {
  margin: 14px 0 0;
  padding: 0;
  list-style: none;
}

.record-list li {
  display: flex;
  flex-direction: column;
  padding: 10px 0;
  border-top: 1px solid var(--color-border);
  gap: 2px;
}

.record-list span,
.record-empty {
  color: var(--color-text-soft);
  font-size: 12px;
}

.record-add {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px solid var(--color-border);
}

.record-add summary {
  width: fit-content;
  color: var(--color-text-muted);
  cursor: pointer;
  font-size: 12px;
}

.record-add form {
  display: grid;
  margin-top: 10px;
  gap: 8px;
}

.record-add label {
  display: flex;
  flex-direction: column;
  gap: 4px;
  color: var(--color-text-muted);
  font-size: 11px;
}

.record-add input {
  min-height: 34px;
  padding: 6px 8px;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-sm);
  font-size: 13px;
}

.record-list strong {
  font-size: 13px;
  font-weight: 600;
}

.record-empty {
  margin: 14px 0 0;
  padding-top: 12px;
  border-top: 1px solid var(--color-border);
}

@media (max-width: 860px) {
  .tomato-layout {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 620px) {
  .tomato-page {
    width: calc(100% - 20px);
    padding-top: 22px;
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

  .focus-panel {
    align-items: flex-start;
    flex-direction: column;
    padding: 20px;
    gap: 18px;
  }

  .empty-focus {
    align-items: flex-start;
    flex-direction: column;
  }
}
</style>
