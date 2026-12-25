<template>
    <h2>事件时间轴</h2>
    <li v-for="(item, index) in items" :key="`${index}-${item.time}-${item.content}`">{{ item.time }}  {{ item.content }}</li>
</template>

<script setup lang="ts">
import type { EventItem } from './types';


defineProps<{
    items: EventItem[]
}>()
</script>


<style scoped>
li {
    font-family:monospace;
}
</style>
