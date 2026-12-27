<script setup lang="ts">
import { computed, nextTick, ref } from 'vue'
import UiButton from '@/components/ui/UiButton.vue'
import {
  parseTaskInput,
  type InferenceKey,
  type InferenceQuestion,
  type ParseTaskResult
} from '@/features/todo/parseTaskInput'
import type { CreateTaskInput, TaskItemType, TaskPriority } from '@/features/todo/types'

const props = withDefaults(
  defineProps<{
    submitting?: boolean
    error?: string
  }>(),
  { submitting: false, error: '' }
)

const emit = defineEmits<{
  (e: 'submit', input: CreateTaskInput): void
}>()

const title = ref('')
const titleInputRef = ref<HTMLInputElement | null>(null)
const priority = ref<TaskPriority>('p1')
const localError = ref('')

// 高级设置是显式覆盖；不填写时保持原来的自动推断。
const typeOverride = ref<'' | TaskItemType>('')
const repeatOverride = ref<'auto' | 'yes' | 'no'>('auto')
const tomatoOverride = ref<number | null>(null)
const deadlineOverride = ref('')

const promptOpen = ref(false)
const dialogRef = ref<HTMLElement | null>(null)
const prompts = ref<InferenceQuestion[]>([])
const accepted = ref<Partial<Record<InferenceKey, boolean>>>({})

const showError = computed(() => localError.value || props.error)

function overrides() {
  return {
    itemType: typeOverride.value || undefined,
    repeatable:
      repeatOverride.value === 'auto' ? undefined : repeatOverride.value === 'yes',
    tomato_count: tomatoOverride.value ?? undefined,
    deadline: deadlineOverride.value
      ? new Date(deadlineOverride.value).getTime()
      : undefined
  }
}

function parse(): ParseTaskResult {
  return parseTaskInput(title.value, {
    priority: priority.value,
    accepted: accepted.value,
    overrides: overrides()
  })
}

function finish(parsed: ParseTaskResult): void {
  if (!parsed.ok) {
    localError.value = parsed.error
    return
  }
  if (parsed.questions.length > 0) {
    prompts.value = parsed.questions
    for (const question of parsed.questions) {
      if (accepted.value[question.key] === undefined) accepted.value[question.key] = true
    }
    promptOpen.value = true
    void nextTick(() => dialogRef.value?.focus())
    return
  }
  localError.value = ''
  promptOpen.value = false
  emit('submit', parsed.data)
}

function submit(): void {
  localError.value = ''
  accepted.value = {}
  finish(parse())
}

function confirmInference(): void {
  finish(parse())
}

function dismissInference(): void {
  promptOpen.value = false
  accepted.value = {}
  void nextTick(() => titleInputRef.value?.focus())
}
</script>

<template>
  <form class="composer" @submit.prevent="submit">
    <div class="composer__title-row">
      <label class="sr-only" for="task-priority">优先级</label>
      <select id="task-priority" v-model="priority" class="composer__priority">
        <option value="p0">高优</option>
        <option value="p1">普通</option>
        <option value="p2">低优</option>
      </select>
      <label class="sr-only" for="task-title-input">待办内容</label>
      <input
        id="task-title-input"
        ref="titleInputRef"
        v-model="title"
        class="composer__title"
        placeholder="添加待办，支持 3 个番茄、-dl 11.12、-sp 7"
        autocomplete="off"
      />
      <UiButton type="submit" variant="primary" :disabled="submitting">
        {{ submitting ? '正在添加…' : '添加任务' }}
      </UiButton>
    </div>

    <details class="composer__options">
      <summary>更多设置（可选）</summary>
      <p class="composer__hint">
        不填写时按快捷输入自动推断；包含“每日”或笔记关键词、文件链接时会先让你确认。
      </p>
      <div class="composer__grid">
        <label>
          类型
          <select v-model="typeOverride">
            <option value="">自动识别</option>
            <option value="single">普通任务或网页</option>
            <option value="note">便签</option>
            <option value="file">离线文件</option>
          </select>
        </label>
        <label>
          预计番茄数
          <select v-model="tomatoOverride">
            <option :value="null">自动识别</option>
            <option v-for="count in [1, 2, 3, 4]" :key="count" :value="count">
              {{ count }} 个
            </option>
          </select>
        </label>
        <label>
          每日重复
          <select v-model="repeatOverride">
            <option value="auto">自动识别</option>
            <option value="yes">是</option>
            <option value="no">否</option>
          </select>
        </label>
        <label>
          截止时间
          <input v-model="deadlineOverride" type="datetime-local" />
        </label>
      </div>
    </details>

    <p v-if="showError" class="composer__error" role="alert">{{ showError }}</p>
  </form>

  <Teleport to="body">
    <div v-if="promptOpen" class="dialog-backdrop" @click.self="dismissInference">
      <section
        ref="dialogRef"
        class="dialog"
        role="dialog"
        aria-modal="true"
        aria-labelledby="inference-title"
        tabindex="-1"
        @keydown.esc.stop="dismissInference"
      >
        <h2 id="inference-title">确认自动识别的属性</h2>
        <p>可以直接确认，也可以取消不需要的推断：</p>
        <label v-for="question in prompts" :key="question.key" class="inference-option">
          <input v-model="accepted[question.key]" type="checkbox" />
          <span>
            <strong>{{ question.label }}</strong>
            <small>{{ question.description }}</small>
          </span>
        </label>
        <p v-if="localError" class="dialog__error" role="alert">{{ localError }}</p>
        <div class="dialog__actions">
          <UiButton variant="ghost" @click="dismissInference">不创建</UiButton>
          <UiButton variant="primary" @click="confirmInference">确认并添加</UiButton>
        </div>
      </section>
    </div>
  </Teleport>
</template>

<style scoped>
.composer {
  padding: 16px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  box-shadow: var(--shadow-sm);
}

.composer__title-row {
  display: flex;
  gap: 9px;
}

.composer__priority {
  flex: 0 0 auto;
  padding: 0 8px;
  color: var(--color-text);
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-sm);
  background: var(--color-surface-subtle);
  font-size: 13px;
}

.composer__title {
  min-width: 0;
  flex: 1;
  padding: 10px 13px;
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-sm);
  background: var(--color-surface);
  transition:
    border-color 140ms ease,
    box-shadow 140ms ease;
}

.composer__title:focus {
  border-color: var(--color-accent);
  box-shadow: 0 0 0 3px rgba(40, 107, 101, 0.1);
}

.composer__options {
  margin-top: 11px;
}

.composer__options summary {
  width: fit-content;
  color: var(--color-text-muted);
  cursor: pointer;
  font-size: 13px;
}

.composer__options summary:hover {
  color: var(--color-accent-strong);
}

.composer__hint {
  margin: 9px 0 0;
  color: var(--color-text-soft);
  font-size: 12px;
}

.composer__grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  margin-top: 12px;
  gap: 12px;
}

.composer__grid label {
  display: flex;
  flex-direction: column;
  gap: 4px;
  color: var(--color-text-muted);
  font-size: 12px;
  font-weight: 600;
}

.composer__grid select,
.composer__grid input[type='datetime-local'] {
  width: 100%;
  min-height: 36px;
  padding: 6px 8px;
  color: var(--color-text);
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-sm);
  background: var(--color-surface);
  font-size: 13px;
}

.composer__error {
  margin: 10px 0 0;
  color: var(--color-danger);
  font-size: 13px;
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
  width: min(440px, 100%);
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

.dialog > p {
  margin: 0 0 14px;
  color: var(--color-text-muted);
  font-size: 14px;
}

.inference-option {
  display: flex;
  align-items: flex-start;
  padding: 9px 0;
  gap: 10px;
  cursor: pointer;
}

.inference-option input {
  width: 18px;
  height: 18px;
  margin: 2px 0 0;
  accent-color: var(--color-accent);
}

.inference-option span {
  display: flex;
  flex-direction: column;
}

.inference-option strong {
  font-size: 14px;
}

.inference-option small {
  color: var(--color-text-muted);
  font-size: 12px;
}

.dialog__actions {
  display: flex;
  justify-content: flex-end;
  margin-top: 16px;
  gap: 8px;
}

.dialog__error {
  margin: 8px 0 0;
  color: var(--color-danger);
  font-size: 13px;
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
  .composer__title-row {
    display: grid;
    grid-template-columns: auto minmax(0, 1fr);
  }

  .composer__priority {
    min-height: 38px;
  }

  .composer__title {
    min-height: 38px;
  }

  .composer__title-row > :last-child {
    grid-column: 1 / -1;
  }

  .composer__grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}
</style>
