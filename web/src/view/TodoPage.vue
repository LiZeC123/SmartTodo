<script setup lang="ts">
import axios from 'axios'
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import TodoFooter from '@/components/footer/TodoFooter.vue'
import TaskComposer from '@/components/todo/TaskComposer.vue'
import TaskSection from '@/components/todo/TaskSection.vue'
import { selectFile } from '@/components/footer/tools'
import type { FooterConfig } from '@/components/footer/types'
import { useClockRuntime } from '@/features/clocks/runtime'
import { useTaskCollection } from '@/features/todo/useTaskCollection'
import type { CreateTaskInput, TaskAction, TaskItem } from '@/features/todo/types'

const collection = useTaskCollection()
const runtime = useClockRuntime()
const router = useRouter()
const composerKey = ref(0)
const notice = ref('')
const pageError = ref('')
const isAdmin = ref(false)

const activeTomato = computed(() =>
  runtime.active.value?.kind === 'tomato' ? runtime.active.value : null
)

async function refresh(): Promise<void> {
  await collection.load()
}

async function createTask(input: CreateTaskInput): Promise<void> {
  const created = await collection.create(input)
  if (created) {
    composerKey.value += 1
    pageError.value = ''
    notice.value = input.itemType === 'note' ? '便签已创建，可以在列表中打开。' : '任务已添加。'
  } else {
    pageError.value = collection.error.value
  }
}

async function handleAction(action: TaskAction, item: TaskItem): Promise<void> {
  pageError.value = ''
  notice.value = ''
  if (action === 'start-tomato') {
    const result = await runtime.startTomato(item.id)
    if (result.success) notice.value = `已开始 ${item.name} 的番茄钟。`
    else pageError.value = result.message
    return
  }
  const success = await collection.perform(action, item)
  if (success) notice.value = '任务状态已更新。'
  else pageError.value = collection.error.value
}

function onFocus(): void {
  if (!collection.loading.value) void refresh()
}

const footerConfig: FooterConfig[] = [
  { name: '总结列表', needAdmin: false, f: () => void router.push('/summary/today') },
  { name: '上传文件', needAdmin: false, f: selectFile },
  { name: '查看日志', needAdmin: true, f: () => void router.push('/log') },
  { name: '退出登录', needAdmin: false, f: () => void logout() }
]

async function uploadFile(file: File | undefined): Promise<void> {
  if (!file) {
    pageError.value = '请选择需要上传的文件。'
    return
  }
  try {
    const form = new FormData()
    form.append('myFile', file)
    await axios.post('/file/upload', form)
    notice.value = '文件已上传，并作为待办添加到列表中。'
    await refresh()
  } catch {
    pageError.value = '文件上传失败，请稍后重试。'
  }
}

async function logout(): Promise<void> {
  await axios.post('/logout')
  await router.push('/login')
}

onMounted(() => {
  document.title = '待办事项'
  void refresh()
  void axios.get<boolean>('/meta/isAdmin').then((response) => (isAdmin.value = response.data))
  window.addEventListener('focus', onFocus)
})
onBeforeUnmount(() => window.removeEventListener('focus', onFocus))

watch(
  () => activeTomato.value?.revision ?? 0,
  (revision, previousRevision) => {
    if (previousRevision !== 0) void refresh()
  }
)
</script>

<template>
  <div class="todo-page">
    <header class="page-heading">
      <div>
        <p class="eyebrow">待办工作台</p>
        <h1>把注意力放在下一件事上</h1>
        <p class="heading-copy">先在活动清单里整理，再把今天真正要做的事加入今日任务。</p>
      </div>
      <RouterLink to="/tomato" class="focus-link">
        <span>当前番茄</span>
        <strong v-if="activeTomato">{{ runtime.formattedRemaining.value }}</strong>
        <strong v-else>开始专注</strong>
      </RouterLink>
    </header>

    <TaskComposer
      :key="composerKey"
      :submitting="collection.saving.value"
      :error="pageError"
      @submit="createTask"
    />

    <p v-if="notice" class="page-notice" role="status">{{ notice }}</p>
    <p v-if="collection.error.value && !pageError" class="page-error" role="alert">
      {{ collection.error.value }}
      <button type="button" @click="refresh">重新加载</button>
    </p>

    <div class="todo-layout">
      <div class="todo-layout__main">
        <TaskSection
          title="今日任务"
          description="按加入顺序排列，最多投入今天的精力预算。"
          :tasks="collection.todayTask.value"
          :actions="['complete', 'return-to-backlog', 'start-tomato', 'remove']"
          :loading="collection.loading.value"
          :pending="collection.saving.value"
          :active-clock-item-id="activeTomato?.itemId"
          :active-clock-title="activeTomato ? `番茄钟进行中 · ${runtime.formattedRemaining.value}` : ''"
          empty-text="今天还没有安排任务，可以从活动清单加入。"
          @action="handleAction"
        />
      </div>
      <div class="todo-layout__side">
        <TaskSection
          title="活动清单"
          description="按优先级自动排序。完成一个任务前，先估计需要几个番茄钟。"
          :tasks="collection.activeTask.value"
          :actions="[
            'complete',
            'move-to-today',
            'increase-estimate',
            'remove'
          ]"
          :loading="collection.loading.value"
          :pending="collection.saving.value"
          :active-clock-item-id="activeTomato?.itemId"
          empty-text="活动清单是空的，先添加一件想推进的事。"
          @action="handleAction"
        />
      </div>
    </div>

    <div class="todo-footer">
      <TodoFooter :is-admin="isAdmin" :config="footerConfig" @upload-file="uploadFile" />
    </div>
  </div>
</template>

<style scoped>
.todo-page {
  width: min(1120px, calc(100% - 32px));
  margin: 0 auto;
  padding: 34px 0 40px;
}

.page-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  margin-bottom: 22px;
  gap: 24px;
}

.eyebrow {
  margin: 0 0 5px;
  color: var(--color-accent);
  font-size: 12px;
  font-weight: 750;
  letter-spacing: 0.12em;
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

.focus-link {
  display: flex;
  flex: 0 0 auto;
  flex-direction: column;
  min-width: 120px;
  padding: 11px 15px;
  color: var(--color-text);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  box-shadow: var(--shadow-sm);
  text-decoration: none;
}

.focus-link span {
  color: var(--color-text-muted);
  font-size: 12px;
}

.focus-link strong {
  color: var(--color-accent-strong);
  font-size: 17px;
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.01em;
}

.page-notice,
.page-error {
  margin: 14px 0 0;
  padding: 9px 12px;
  border-radius: var(--radius-sm);
  font-size: 13px;
}

.page-notice {
  color: var(--color-success);
  background: var(--color-success-soft);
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

.todo-layout {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(0, 0.85fr);
  align-items: start;
  margin-top: 18px;
  gap: 18px;
}

.todo-footer {
  margin-top: 26px;
  padding-top: 12px;
  border-top: 1px solid var(--color-border);
}

@media (max-width: 900px) {
  .todo-layout {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 620px) {
  .todo-page {
    width: calc(100% - 20px);
    padding-top: 22px;
  }

  .page-heading {
    align-items: flex-start;
  }

  .page-heading .eyebrow,
  .heading-copy,
  .focus-link {
    display: none;
  }

  .page-heading h1 {
    font-size: 24px;
  }
}
</style>
