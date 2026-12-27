<script setup lang="ts">
withDefaults(
  defineProps<{
    type?: 'button' | 'submit' | 'reset'
    variant?: 'primary' | 'secondary' | 'ghost' | 'danger'
    size?: 'small' | 'medium'
  }>(),
  { type: 'button', variant: 'secondary', size: 'medium' }
)
</script>

<template>
  <button
    :type="type"
    class="ui-button"
    :class="[`ui-button--${variant}`, `ui-button--${size}`]"
  >
    <slot />
  </button>
</template>

<style scoped>
.ui-button {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 38px;
  padding: 7px 14px;
  gap: 7px;
  border: 1px solid transparent;
  border-radius: var(--radius-sm);
  cursor: pointer;
  font-size: 14px;
  font-weight: 650;
  line-height: 1.2;
  text-decoration: none;
  transition:
    background 140ms ease,
    border-color 140ms ease,
    color 140ms ease,
    transform 140ms ease;
}

.ui-button:hover:not(:disabled) {
  transform: translateY(-1px);
}

.ui-button:disabled {
  cursor: not-allowed;
  opacity: 0.52;
}

.ui-button--small {
  min-height: 32px;
  padding: 5px 10px;
  font-size: 13px;
}

.ui-button--primary {
  color: white;
  background: var(--color-accent);
}

.ui-button--primary:hover:not(:disabled) {
  background: var(--color-accent-strong);
}

.ui-button--secondary {
  color: var(--color-text);
  border-color: var(--color-border-strong);
  background: var(--color-surface);
}

.ui-button--secondary:hover:not(:disabled) {
  border-color: var(--color-accent);
  color: var(--color-accent-strong);
}

.ui-button--ghost {
  color: var(--color-text-muted);
  background: transparent;
}

.ui-button--ghost:hover:not(:disabled) {
  color: var(--color-text);
  background: var(--color-surface-strong);
}

.ui-button--danger {
  color: var(--color-danger);
  border-color: #e7baba;
  background: var(--color-surface);
}

.ui-button--danger:hover:not(:disabled) {
  background: var(--color-danger-soft);
}
</style>
