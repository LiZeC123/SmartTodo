<script setup lang="ts">
import { computed } from 'vue'
import { availableTaskActions, taskActionVisuals } from '@/features/todo/actionVisuals'
import type { TaskAction } from '@/features/todo/types'

const props = withDefaults(
  defineProps<{
    actions: TaskAction[]
    done?: boolean
    pending?: boolean
  }>(),
  { done: false, pending: false }
)

const emit = defineEmits<{
  (e: 'action', action: TaskAction): void
}>()

const visibleActions = computed(() => availableTaskActions(props.actions, props.done))
</script>

<template>
  <div v-if="visibleActions.length" class="task-actions" aria-label="任务操作">
    <button
      v-for="action in visibleActions"
      :key="action"
      type="button"
      class="task-action"
      :class="
        taskActionVisuals[action].tone ? `task-action--${taskActionVisuals[action].tone}` : ''
      "
      :title="taskActionVisuals[action].label"
      :aria-label="taskActionVisuals[action].label"
      :disabled="pending"
      @click="emit('action', action)"
    >
      <component
        :is="taskActionVisuals[action].icon"
        :size="18"
        :stroke-width="1.8"
        aria-hidden="true"
      />
    </button>
  </div>
</template>

<style scoped>
.task-actions {
  position: relative;
  z-index: 2;
  display: flex;
  flex: 0 0 auto;
  align-items: center;
  justify-content: flex-end;
  gap: 3px;
}

.task-action {
  display: grid;
  width: 34px;
  height: 34px;
  padding: 0;
  place-items: center;
  color: var(--color-text-muted);
  border: 0;
  border-radius: var(--radius-sm);
  background: transparent;
  cursor: pointer;
  transition:
    color 140ms ease,
    background 140ms ease;
}

.task-action:hover:not(:disabled) {
  color: var(--color-text);
  background: var(--color-surface-strong);
}

.task-action--accent:hover:not(:disabled) {
  color: var(--color-accent-strong);
  background: var(--color-accent-soft);
}

.task-action--danger:hover:not(:disabled) {
  color: var(--color-danger);
  background: var(--color-danger-soft);
}

.task-action:disabled {
  cursor: wait;
  opacity: 0.45;
}

@media (max-width: 620px) {
  .task-actions {
    justify-content: flex-start;
    gap: 2px;
  }

  .task-action {
    width: 40px;
    height: 40px;
  }
}
</style>
