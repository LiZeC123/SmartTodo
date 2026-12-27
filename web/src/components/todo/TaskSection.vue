<script setup lang="ts">
import TaskRow from './TaskRow.vue'
import type { TaskAction, TaskItem } from '@/features/todo/types'

withDefaults(
  defineProps<{
    title: string
    description?: string
    tasks: TaskItem[]
    actions: TaskAction[]
    loading?: boolean
    emptyText?: string
    pendingIds?: number[]
    activeClockItemId?: number | null
    activeClockTitle?: string
  }>(),
  { description: '', loading: false, emptyText: '暂时没有任务', pendingIds: () => [] }
)

defineEmits<{
  (e: 'action', action: TaskAction, item: TaskItem): void
}>()
</script>

<template>
  <section class="task-section">
    <header class="task-section__heading">
      <div>
        <h2>{{ title }} <span>{{ tasks.length }}</span></h2>
        <p v-if="description">{{ description }}</p>
      </div>
      <slot name="actions" />
    </header>
    <div v-if="loading && tasks.length === 0" class="task-section__empty" aria-live="polite">
      正在加载任务…
    </div>
    <div v-else-if="tasks.length === 0" class="task-section__empty">{{ emptyText }}</div>
    <ul v-else class="task-section__list">
      <TaskRow
        v-for="item in tasks"
        :key="item.id"
        :item="item"
        :actions="actions"
        :pending="pendingIds.includes(item.id)"
        :disable-checkbox="
          activeClockItemId === item.id && activeClockItemId != null
        "
        :active-clock-title="activeClockTitle"
        @action="(action, task) => $emit('action', action, task)"
      />
    </ul>
  </section>
</template>

<style scoped>
.task-section {
  padding: 20px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  box-shadow: var(--shadow-sm);
}

.task-section__heading {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  margin-bottom: 10px;
  gap: 12px;
}

.task-section__heading h2 {
  display: flex;
  align-items: baseline;
  margin: 0;
  gap: 8px;
  font-size: 17px;
  letter-spacing: -0.015em;
}

.task-section__heading h2 span {
  color: var(--color-text-soft);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
  font-weight: 500;
}

.task-section__heading p {
  margin: 3px 0 0;
  color: var(--color-text-muted);
  font-size: 13px;
}

.task-section__list {
  display: flex;
  flex-direction: column;
  margin: 0 -10px;
  padding: 0;
  gap: 8px;
  list-style: none;
}

.task-section__empty {
  padding: 26px 10px;
  color: var(--color-text-muted);
  border: 1px dashed var(--color-border-strong);
  border-radius: var(--radius-md);
  background: var(--color-surface-subtle);
  font-size: 14px;
  text-align: center;
}

@media (max-width: 620px) {
  .task-section {
    padding: 15px 12px;
  }

  .task-section__heading p {
    display: none;
  }

  .task-section__heading h2 {
    font-size: 16px;
  }

  .task-section__list {
    gap: 6px;
  }
}
</style>
