<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import TaskActions from './TaskActions.vue'
import { isTaskDone, taskPresentation } from '@/features/todo/model'
import type { TaskAction, TaskItem } from '@/features/todo/types'

const props = withDefaults(
  defineProps<{
    item: TaskItem
    actions?: TaskAction[]
    pending?: boolean
    disableCheckbox?: boolean
    activeClockTitle?: string
  }>(),
  { actions: () => [], pending: false, disableCheckbox: false }
)

const emit = defineEmits<{
  (e: 'action', action: TaskAction, item: TaskItem): void
}>()

const router = useRouter()
const done = computed(() => isTaskDone(props.item))
const presentation = computed(() => taskPresentation(props.item))
const showCheckbox = computed(() => props.actions.includes('complete'))
const notePath = computed(() => {
  if (props.item.item_type !== 'note' || !props.item.url) return null
  return props.item.url.startsWith('note/') ? `/${props.item.url}` : null
})
const externalUrl = computed(() => {
  if (notePath.value) return null
  return props.item.url && /^(https?:|\/)/.test(props.item.url) ? props.item.url : null
})
const hasTarget = computed(() => Boolean(notePath.value || externalUrl.value))

function complete(event: Event): void {
  // The checkbox is controlled by server-backed state, so a failed request
  // must not leave a checked box behind in the browser.
  const input = event.target as HTMLInputElement
  input.checked = done.value
  emit('action', 'complete', props.item)
}

function handleAction(action: TaskAction): void {
  emit('action', action, props.item)
}

function handleRowClick(event: MouseEvent): void {
  if (!hasTarget.value) return
  const target = event.target as HTMLElement | null
  if (target?.closest('a, button, input, label')) return
  if (window.getSelection()?.toString()) return

  if (notePath.value) {
    void router.push(notePath.value)
  } else if (externalUrl.value) {
    window.open(externalUrl.value, '_blank', 'noopener,noreferrer')
  }
}
</script>

<template>
  <li class="task-row" :class="{ 'is-done': done, 'has-target': hasTarget }" @click="handleRowClick">
    <label v-if="showCheckbox" class="task-check">
      <input
        type="checkbox"
        :checked="done"
        :disabled="done || pending || disableCheckbox"
        :aria-label="done ? `${item.name} 已完成` : `完成 ${item.name}`"
        @change="complete"
      />
      <span aria-hidden="true"></span>
    </label>

    <div class="task-main">
      <div class="task-title-line">
        <span
          v-for="badge in presentation.badges"
          :key="badge.key"
          class="task-tag"
          :class="`task-tag--${badge.tone}`"
        >
          【{{ badge.text }}】
        </span>
        <span v-if="disableCheckbox && !done" class="task-tag task-tag--normal">
          【{{ activeClockTitle || '番茄钟进行中' }}】
        </span>

        <RouterLink v-if="notePath" :to="notePath" class="task-title task-link">
          {{ item.name }}
        </RouterLink>
        <a
          v-else-if="externalUrl"
          :href="externalUrl"
          class="task-title task-link"
          target="_blank"
          rel="noopener noreferrer"
        >
          {{ item.name }}
        </a>
        <span v-else class="task-title">{{ item.name }}</span>
      </div>
    </div>

    <TaskActions :actions="actions" :done="done" :pending="pending" @action="handleAction" />
  </li>
</template>

<style scoped>
.task-row {
  display: flex;
  align-items: flex-start;
  width: 100%;
  min-width: 0;
  min-height: 58px;
  padding: 10px 8px 10px 11px;
  gap: 9px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  transition:
    background 140ms ease,
    border-color 140ms ease;
}

.task-row:hover {
  border-color: var(--color-border-strong);
  background: var(--color-surface-subtle);
}

.task-row.has-target {
  cursor: pointer;
}

.task-row.is-done {
  opacity: 0.65;
}

.task-row.is-done .task-title {
  text-decoration: line-through;
}

.task-check {
  position: relative;
  flex: 0 0 auto;
  display: grid;
  width: 22px;
  height: 24px;
  cursor: pointer;
  place-items: center;
}

.task-check input {
  position: absolute;
  width: 22px;
  height: 22px;
  margin: 0;
  cursor: pointer;
  opacity: 0;
}

.task-check span {
  display: grid;
  width: 18px;
  height: 18px;
  place-items: center;
  border: 1.5px solid var(--color-border-strong);
  border-radius: 6px;
  background: var(--color-surface);
  transition:
    border-color 140ms ease,
    background 140ms ease;
}

.task-check input:checked + span {
  border-color: var(--color-accent);
  background: var(--color-accent);
}

.task-check input:checked + span::after {
  width: 8px;
  height: 4px;
  content: '';
  border-bottom: 2px solid white;
  border-left: 2px solid white;
  transform: translateY(-1px) rotate(-45deg);
}

.task-check input:focus-visible + span {
  outline: 3px solid rgba(40, 107, 101, 0.28);
  outline-offset: 2px;
}

.task-check input:disabled {
  cursor: not-allowed;
}

.task-main {
  min-width: 0;
  flex: 1;
}

.task-title-line {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 2px 5px;
  line-height: 1.6;
}

.task-title {
  overflow-wrap: anywhere;
  color: var(--color-text);
  font-size: 15px;
  font-weight: 580;
}

.task-link {
  text-decoration: none;
}

.task-link:hover {
  color: var(--color-accent-strong);
  text-decoration: underline;
  text-underline-offset: 3px;
}

.task-tag {
  color: var(--task-tone-normal);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
  font-weight: 700;
  line-height: 1.55;
  white-space: nowrap;
}

.task-tag--repeat {
  color: var(--task-tone-repeat);
}

.task-tag--danger {
  color: var(--task-tone-urgent-1);
}

.task-tag--warning {
  color: var(--task-tone-urgent-2);
}

.task-tag--attention {
  color: var(--task-tone-urgent-3);
}

.task-tag--info {
  color: var(--task-tone-urgent-4);
}

.task-tag--muted {
  color: var(--color-text-muted);
}

@media (max-width: 620px) {
  .task-row {
    padding: 10px 5px 10px 8px;
    gap: 6px;
  }

  .task-title {
    font-size: 14px;
  }
}
</style>
