<script setup lang="ts">
import axios from 'axios'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute } from 'vue-router'
import NoteEditor from '@/components/note/NoteEditor.vue'
import TaskComposer from '@/components/todo/TaskComposer.vue'
import TaskSection from '@/components/todo/TaskSection.vue'
import { useClockRuntime } from '@/features/clocks/runtime'
import * as noteApi from '@/features/todo/api'
import { useTaskCollection } from '@/features/todo/useTaskCollection'
import type { CreateTaskInput, TaskAction, TaskItem } from '@/features/todo/types'

const route = useRoute()
const noteId = Number(route.params.id)
const collection = useTaskCollection(noteId)
const runtime = useClockRuntime()

const title = ref('')
const content = ref('')
const savedContent = ref('')
const serverVersion = ref(1)
const versionConflict = ref(false)
const showConflictDialog = ref(false)
const conflictDismissButton = ref<HTMLButtonElement | null>(null)
const loading = ref(true)
const saving = ref(false)
const pageError = ref('')
const saveNotice = ref<{ kind: 'success' | 'error'; message: string } | null>(null)
const composerKey = ref(0)
const dirty = computed(() => content.value !== savedContent.value)
const activeTomato = computed(() =>
  runtime.active.value?.kind === 'tomato' ? runtime.active.value : null
)

let autoSaveTimer: number | undefined
let saveNoticeTimer: number | undefined
let reloadAllowed = false

function clearSaveNotice(): void {
  if (saveNoticeTimer !== undefined) window.clearTimeout(saveNoticeTimer)
  saveNoticeTimer = undefined
  saveNotice.value = null
}

function showSaveNotice(kind: 'success' | 'error', message: string): void {
  clearSaveNotice()
  saveNotice.value = { kind, message }
  if (kind === 'success') {
    saveNoticeTimer = window.setTimeout(() => {
      saveNotice.value = null
      saveNoticeTimer = undefined
    }, 1800)
  }
}

async function load(): Promise<void> {
  loading.value = true
  try {
    const [noteTitle, noteDocument] = await Promise.all([
      noteApi.fetchTaskTitle(noteId),
      noteApi.fetchNoteDocument(noteId),
      collection.load()
    ])
    title.value = noteTitle || '便签'
    content.value = noteDocument.content
    savedContent.value = noteDocument.content
    serverVersion.value = noteDocument.version
    versionConflict.value = false
    showConflictDialog.value = false
    document.title = `${title.value} · 便签`
    pageError.value = ''
  } catch {
    pageError.value = '便签加载失败，请稍后重试。'
  } finally {
    loading.value = false
  }
}

async function save(manual = false): Promise<boolean> {
  if (saving.value || versionConflict.value) return false
  if (!dirty.value) {
    if (manual) showSaveNotice('success', '文档已保存')
    return true
  }
  const contentToSave = content.value
  const baseVersion = serverVersion.value
  saving.value = true
  try {
    const nextVersion = await noteApi.saveNoteContent(noteId, contentToSave, baseVersion)
    serverVersion.value = nextVersion
    savedContent.value = contentToSave
    pageError.value = ''
    if (manual) showSaveNotice('success', '文档已保存')
    return true
  } catch (error) {
    if (
      axios.isAxiosError(error) &&
      error.response?.status === 409 &&
      error.response.data?.code === 'NOTE_VERSION_CONFLICT'
    ) {
      versionConflict.value = true
      showConflictDialog.value = true
      clearSaveNotice()
      void nextTick(() => conflictDismissButton.value?.focus())
      return false
    }
    showSaveNotice('error', '保存失败，当前修改仍保留在页面中。')
    return false
  } finally {
    saving.value = false
  }
}

async function createSubtask(input: CreateTaskInput): Promise<void> {
  const success = await collection.create(input)
  if (success) {
    composerKey.value += 1
  }
}

async function handleAction(action: TaskAction, item: TaskItem): Promise<void> {
  if (action === 'start-tomato') {
    pageError.value = '番茄钟请从番茄钟页面或全局入口开始。'
    return
  }
  await collection.perform(action, item)
}

function onBeforeUnload(event: BeforeUnloadEvent): void {
  if (!dirty.value || reloadAllowed) return
  event.preventDefault()
  event.returnValue = ''
}

onBeforeRouteLeave(async () => {
  if (!dirty.value) return true
  return await save(false)
})

function manualSave(): void {
  void save(true)
}

function refreshConflictedNote(skipConfirmation = true): void {
  if (!versionConflict.value) return
  if (
    !skipConfirmation &&
    !window.confirm('刷新会丢失本页尚未保存的修改，确定刷新并加载最新版本吗？')
  ) {
    return
  }
  reloadAllowed = true
  window.location.reload()
}

function closeConflictDialog(): void {
  showConflictDialog.value = false
}

onMounted(() => {
  void load()
  window.addEventListener('beforeunload', onBeforeUnload)
  autoSaveTimer = window.setInterval(() => {
    if (dirty.value && !versionConflict.value) void save(false)
  }, 30_000)
})

onBeforeUnmount(() => {
  window.removeEventListener('beforeunload', onBeforeUnload)
  if (autoSaveTimer !== undefined) window.clearInterval(autoSaveTimer)
  clearSaveNotice()
})

watch(
  () => activeTomato.value?.revision ?? 0,
  (revision, previousRevision) => {
    if (previousRevision !== 0) void collection.load()
  }
)
</script>

<template>
  <div class="note-page" :inert="showConflictDialog ? true : undefined">
    <header class="note-heading">
      <div class="note-heading__main">
        <RouterLink to="/todo" class="back-link">← 返回待办</RouterLink>
        <p class="eyebrow">便签详情</p>
        <h1>{{ title || '正在加载…' }}</h1>
      </div>
      <div class="save-state" aria-live="polite">
        <span v-if="dirty" class="save-state__dirty">有尚未保存的修改</span>
        <span v-else class="save-state__saved">所有修改已保存</span>
      </div>
    </header>

    <p v-if="pageError" class="page-error" role="alert">{{ pageError }}</p>
    <p v-if="collection.error.value" class="page-error" role="alert">
      {{ collection.error.value }}
      <button type="button" @click="collection.load()">刷新列表</button>
    </p>

    <section v-if="versionConflict" class="version-conflict" role="alert">
      <div>
        <strong>这份便签已被其他页面或设备更新</strong>
        <p>
          当前端已停止保存。请手动刷新页面后继续编辑；刷新会丢失本页尚未保存的修改。
        </p>
      </div>
      <button type="button" @click="refreshConflictedNote(false)">刷新并加载最新版本</button>
    </section>

    <div v-if="loading" class="loading-panel">正在加载便签…</div>
    <template v-else>
      <section class="subtasks">
        <div class="subtasks__heading">
          <div>
            <p class="eyebrow">留在这个便签内</p>
            <h2>子任务</h2>
          </div>
        </div>
        <TaskComposer
          :key="composerKey"
          :submitting="collection.saving.value"
          :error="pageError || collection.error.value"
          @submit="createSubtask"
        />
        <div class="subtasks__lists">
          <TaskSection
            title="今日任务"
            :tasks="collection.todayTask.value"
            :actions="['complete', 'return-to-backlog']"
            :loading="collection.loading.value"
            :pending-ids="collection.pendingIds.value"
            :active-clock-item-id="activeTomato?.itemId"
            :active-clock-title="activeTomato ? '番茄钟进行中' : ''"
            empty-text="这个便签还没有今日子任务。"
            @action="handleAction"
          />
          <TaskSection
            title="活动清单"
            :tasks="collection.activeTask.value"
            :actions="['complete', 'increase-estimate', 'move-to-today', 'remove']"
            :loading="collection.loading.value"
            :pending-ids="collection.pendingIds.value"
            :active-clock-item-id="activeTomato?.itemId"
            :active-clock-title="activeTomato ? '番茄钟进行中' : ''"
            empty-text="暂时没有待执行的子任务。"
            @action="handleAction"
          />
        </div>
      </section>

      <div class="editor-wrap">
        <NoteEditor
          v-model="content"
          :saving="saving"
          :readonly="versionConflict"
          @save="manualSave"
        />
      </div>
    </template>
  </div>

  <Teleport to="body">
    <div v-if="saveNotice" class="save-toast-layer">
      <div
        class="save-toast"
        :class="`save-toast--${saveNotice.kind}`"
        :role="saveNotice.kind === 'error' ? 'alert' : 'status'"
        :aria-live="saveNotice.kind === 'error' ? 'assertive' : 'polite'"
      >
        <span>{{ saveNotice.message }}</span>
        <button
          v-if="saveNotice.kind === 'error'"
          type="button"
          aria-label="关闭保存提示"
          @click="clearSaveNotice"
        >
          ×
        </button>
      </div>
    </div>
  </Teleport>

  <Teleport to="body">
    <div
      v-if="versionConflict && showConflictDialog"
      class="note-conflict-layer"
      @click.self="closeConflictDialog"
      @keydown.esc="closeConflictDialog"
    >
      <section
        class="note-conflict-dialog"
        role="alertdialog"
        aria-modal="true"
        aria-labelledby="note-conflict-title"
        aria-describedby="note-conflict-description"
      >
        <h2 id="note-conflict-title">便签已被其他端更新</h2>
        <p id="note-conflict-description">
          当前修改无法保存，请刷新页面后再继续。刷新会丢失本页尚未保存的修改。
        </p>
        <div class="note-conflict-dialog__actions">
          <button type="button" class="note-conflict-dialog__primary" @click="refreshConflictedNote()">
            刷新页面
          </button>
          <button ref="conflictDismissButton" type="button" @click="closeConflictDialog">
            稍后刷新
          </button>
        </div>
      </section>
    </div>
  </Teleport>
</template>

<style scoped>
.note-page {
  width: min(1040px, calc(100% - 32px));
  margin: 0 auto;
  padding: 30px 0 50px;
}

.note-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  margin-bottom: 20px;
  gap: 20px;
}

.back-link {
  display: inline-block;
  margin-bottom: 14px;
  color: var(--color-text-muted);
  font-size: 13px;
  text-decoration: none;
}

.back-link:hover {
  color: var(--color-accent-strong);
}

.eyebrow {
  margin: 0 0 5px;
  color: var(--color-accent);
  font-size: 12px;
  font-weight: 750;
  letter-spacing: 0.12em;
}

.note-heading h1 {
  margin: 0;
  font-size: clamp(24px, 3vw, 33px);
  letter-spacing: -0.03em;
  line-height: 1.3;
}

.save-state {
  flex: 0 0 auto;
  padding: 7px 10px;
  border-radius: var(--radius-pill);
  font-size: 12px;
  font-weight: 600;
}

.save-state__dirty {
  color: var(--color-warning);
  background: var(--color-warning-soft);
}

.save-state__saved {
  color: var(--color-success);
  background: var(--color-success-soft);
}

.page-error,
.page-notice {
  margin: -8px 0 16px;
  padding: 9px 12px;
  border-radius: var(--radius-sm);
  font-size: 13px;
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

.page-notice {
  color: var(--color-success);
  background: var(--color-success-soft);
}

.version-conflict {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: -4px 0 18px;
  padding: 14px 16px;
  color: var(--color-danger);
  border: 1px solid #e4baba;
  border-radius: var(--radius-md);
  background: var(--color-danger-soft);
  gap: 18px;
}

.version-conflict strong {
  font-size: 14px;
}

.version-conflict p {
  margin: 3px 0 0;
  color: var(--color-text);
  font-size: 13px;
}

.version-conflict button {
  flex: 0 0 auto;
  padding: 8px 12px;
  color: var(--color-danger);
  border: 1px solid #d9a5a5;
  border-radius: var(--radius-sm);
  background: var(--color-surface);
  cursor: pointer;
  font-size: 13px;
  font-weight: 650;
}

.version-conflict button:hover {
  border-color: var(--color-danger);
}

.note-conflict-layer {
  position: fixed;
  z-index: 140;
  inset: 0;
  display: grid;
  padding: 20px;
  place-items: center;
  background: rgba(22, 34, 44, 0.42);
}

.note-conflict-dialog {
  width: min(380px, 100%);
  padding: 22px;
  color: var(--color-text);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  box-shadow: var(--shadow-lg);
}

.note-conflict-dialog h2 {
  margin: 0;
  font-size: 19px;
  line-height: 1.4;
}

.note-conflict-dialog p {
  margin: 8px 0 0;
  color: var(--color-text-muted);
  font-size: 14px;
  line-height: 1.65;
}

.note-conflict-dialog__actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 18px;
  gap: 8px;
}

.note-conflict-dialog button {
  padding: 8px 12px;
  color: var(--color-text-muted);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-sm);
  background: var(--color-surface);
  cursor: pointer;
  font-size: 13px;
  font-weight: 650;
}

.note-conflict-dialog button:hover {
  color: var(--color-text);
  border-color: var(--color-border-strong);
}

.note-conflict-dialog .note-conflict-dialog__primary {
  color: #fff;
  border-color: var(--color-danger);
  background: var(--color-danger);
}

.loading-panel {
  padding: 38px;
  color: var(--color-text-muted);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  text-align: center;
}

.subtasks {
  margin-top: 0;
}

.editor-wrap {
  margin-top: 30px;
}

.subtasks__heading h2 {
  margin: 0 0 12px;
  font-size: 22px;
  letter-spacing: -0.025em;
}

.subtasks__lists {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  align-items: start;
  margin-top: 14px;
  gap: 16px;
}

.save-toast-layer {
  position: fixed;
  z-index: 120;
  inset: 0;
  display: grid;
  padding: 20px;
  place-items: center;
  pointer-events: none;
}

.save-toast {
  display: flex;
  align-items: center;
  max-width: min(360px, 100%);
  padding: 12px 16px;
  gap: 12px;
  color: var(--color-success);
  border: 1px solid #b8d6c2;
  border-radius: var(--radius-md);
  background: var(--color-surface);
  box-shadow: var(--shadow-lg);
  font-size: 14px;
  font-weight: 650;
  pointer-events: auto;
}

.save-toast--error {
  color: var(--color-danger);
  border-color: #e4baba;
}

.save-toast button {
  width: 26px;
  height: 26px;
  padding: 0;
  color: inherit;
  border: 0;
  border-radius: 50%;
  background: transparent;
  cursor: pointer;
  font-size: 20px;
  line-height: 1;
}

@media (max-width: 820px) {
  .subtasks__lists {
    grid-template-columns: 1fr;
  }
}

@media (max-width: 620px) {
  .note-page {
    width: calc(100% - 20px);
    padding-top: 20px;
  }

  .note-heading {
    align-items: flex-start;
    flex-direction: column;
    gap: 10px;
  }

  .note-heading .eyebrow,
  .subtasks__heading .eyebrow {
    display: none;
  }

  .back-link {
    margin-bottom: 8px;
  }

  .version-conflict {
    align-items: flex-start;
    flex-direction: column;
  }
}
</style>
