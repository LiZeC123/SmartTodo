<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  progress: number
  time: string
  caption: string
  phase: 'focus' | 'rest'
}>()

const radius = 52
const circumference = 2 * Math.PI * radius
const offset = computed(() => circumference * (1 - Math.min(1, Math.max(0, props.progress))))
</script>

<template>
  <div class="clock-ring" :class="`clock-ring--${phase}`">
    <svg viewBox="0 0 128 128" aria-hidden="true">
      <circle class="clock-ring__track" cx="64" cy="64" :r="radius" />
      <circle
        class="clock-ring__value"
        cx="64"
        cy="64"
        :r="radius"
        :stroke-dasharray="circumference"
        :stroke-dashoffset="offset"
      />
    </svg>
    <div class="clock-ring__center">
      <strong>{{ time }}</strong>
      <span>{{ caption }}</span>
    </div>
  </div>
</template>

<style scoped>
.clock-ring {
  position: relative;
  width: 196px;
  height: 196px;
  flex: 0 0 auto;
}

.clock-ring svg {
  width: 100%;
  height: 100%;
  transform: rotate(-90deg);
}

.clock-ring circle {
  fill: none;
  stroke-width: 7;
}

.clock-ring__track {
  stroke: var(--color-surface-strong);
}

.clock-ring__value {
  stroke: var(--color-accent);
  stroke-linecap: round;
  transition: stroke-dashoffset 250ms linear;
}

.clock-ring--rest .clock-ring__value {
  stroke: var(--color-warning);
}

.clock-ring__center {
  position: absolute;
  inset: 0;
  display: flex;
  align-items: center;
  justify-content: center;
  flex-direction: column;
}

.clock-ring__center strong {
  font-size: 34px;
  font-variant-numeric: tabular-nums;
  letter-spacing: -0.045em;
  line-height: 1.1;
}

.clock-ring__center span {
  margin-top: 5px;
  color: var(--color-text-muted);
  font-size: 12px;
}

@media (max-width: 520px) {
  .clock-ring {
    width: 164px;
    height: 164px;
  }

  .clock-ring__center strong {
    font-size: 29px;
  }
}
</style>
