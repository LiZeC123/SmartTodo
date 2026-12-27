<script setup lang="ts">
import { computed, onMounted, watch } from 'vue'
import { useRoute } from 'vue-router'
import { RouterView } from 'vue-router'
import AppShell from '@/components/layout/AppShell.vue'
import ClockDock from '@/components/clocks/ClockDock.vue'
import {
  initializeClockRuntime,
  resetClockState,
  setClockRuntimeEnabled,
  syncClock,
  useClockRuntime
} from '@/features/clocks/runtime'

const route = useRoute()
const isPublic = computed(() => route.meta.public === true)
initializeClockRuntime()

const runtime = useClockRuntime()

function stopShowingStaleClock(): void {
  resetClockState()
  runtime.clearError()
}

watch(isPublic, (publicPage) => {
  if (publicPage) {
    setClockRuntimeEnabled(false)
    stopShowingStaleClock()
  } else {
    setClockRuntimeEnabled(true)
    void syncClock(false)
  }
})

onMounted(() => {
  setClockRuntimeEnabled(!isPublic.value)
  if (!isPublic.value) void syncClock(false)
})
</script>

<template>
  <template v-if="isPublic">
    <RouterView :key="route.path" />
  </template>
  <AppShell v-else>
    <RouterView :key="route.path" />
    <ClockDock />
  </AppShell>
</template>
