<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import { useClockRuntime } from '@/features/clocks/runtime'

const runtime = useClockRuntime()
const hasActiveClock = computed(() => runtime.active.value !== null)

const navigation = [
  { label: '待办', to: '/todo', section: 'todo' },
  { label: '私人助理', to: '/assistant', section: 'assistant' },
  { label: '番茄钟', to: '/tomato', section: 'tomato' },
  { label: '节律', to: '/rhythm', section: 'rhythm' },
  { label: '运动', to: '/exercise', section: 'exercise' },
  { label: '打卡', to: '/checkin', section: 'checkin' },
  { label: '体重', to: '/weight/record', section: 'weight' },
  { label: '数据分析', to: '/analytics', section: 'analytics' },
  { label: '设置', to: '/settings', section: 'settings' }
]
</script>

<template>
  <div class="app-shell" :class="{ 'app-shell--fill': $route.meta.fullViewport === true }">
    <header class="app-header">
      <div class="app-header__inner">
        <RouterLink to="/todo" class="brand" aria-label="SmartTodo 待办首页">
          <span class="brand__mark" aria-hidden="true">S</span>
          <span>SmartTodo</span>
        </RouterLink>
        <nav class="app-nav" aria-label="主导航">
          <RouterLink
            v-for="item in navigation"
            :key="item.to"
            :to="item.to"
            class="app-nav__link"
            :class="{ 'is-active': $route.meta.section === item.section }"
          >
            {{ item.label }}
          </RouterLink>
        </nav>
        <RouterLink to="/index" class="app-nav__more">全部功能</RouterLink>
      </div>
    </header>
    <main class="app-content" :class="{ 'has-active-clock': hasActiveClock }">
      <slot />
    </main>
  </div>
</template>

<style scoped>
.app-shell {
  min-height: 100vh;
}

.app-header {
  position: sticky;
  z-index: 30;
  top: 0;
  border-bottom: 1px solid rgba(197, 211, 220, 0.76);
  background: rgba(255, 255, 255, 0.94);
  -webkit-backdrop-filter: blur(14px);
  backdrop-filter: blur(14px);
}

.app-header__inner {
  display: flex;
  align-items: center;
  width: min(1180px, calc(100% - 32px));
  min-height: 62px;
  margin: 0 auto;
  gap: 22px;
}

.brand {
  display: inline-flex;
  flex: 0 0 auto;
  align-items: center;
  gap: 9px;
  color: var(--color-text);
  font-size: 16px;
  font-weight: 750;
  letter-spacing: -0.02em;
  text-decoration: none;
}

.brand__mark {
  display: grid;
  width: 28px;
  height: 28px;
  place-items: center;
  color: white;
  border-radius: 9px;
  background: var(--color-accent);
  font-size: 15px;
  font-weight: 800;
}

.app-nav {
  display: flex;
  flex: 1;
  align-items: center;
  min-width: 0;
  gap: 2px;
}

.app-nav__link,
.app-nav__more {
  flex: 0 0 auto;
  padding: 7px 11px;
  color: var(--color-text-muted);
  border-radius: var(--radius-sm);
  font-size: 14px;
  font-weight: 550;
  text-decoration: none;
  white-space: nowrap;
  transition:
    color 140ms ease,
    background 140ms ease;
}

.app-nav__link:hover,
.app-nav__more:hover {
  color: var(--color-text);
  background: var(--color-surface-subtle);
}

.app-nav__link.is-active {
  color: var(--color-accent-strong);
  background: var(--color-accent-soft);
  font-weight: 650;
}

.app-nav__more {
  flex: 0 0 auto;
  color: var(--color-text-muted);
  font-size: 13px;
}

.app-content {
  width: 100%;
  padding-bottom: 88px;
}

.app-content.has-active-clock {
  padding-bottom: 210px;
}

.app-shell--fill {
  display: flex;
  height: 100dvh;
  min-height: 0;
  flex-direction: column;
  overflow: hidden;
}

.app-shell--fill .app-header {
  flex: 0 0 auto;
}

.app-shell--fill .app-content {
  display: flex;
  flex: 1;
  min-height: 0;
  padding-bottom: 0;
  flex-direction: column;
  overflow: hidden;
}

.app-shell--fill .app-content.has-active-clock {
  padding-right: max(0px, calc(1580px - 100vw));
  padding-bottom: 0;
}

@media (max-width: 960px) {
  .app-header__inner {
    width: calc(100% - 20px);
    min-height: 54px;
    gap: 12px;
  }

  .app-nav {
    display: none;
  }

  .app-nav__more {
    margin-left: auto;
    padding: 7px 12px;
    color: var(--color-accent-strong);
    border: 1px solid var(--color-border-strong);
    border-radius: var(--radius-pill);
    background: var(--color-surface);
    font-weight: 650;
  }
}

@media (max-width: 380px) {
  .app-header__inner {
    gap: 6px;
  }

  .brand {
    gap: 6px;
    font-size: 15px;
  }
}

@media (max-width: 1120px) {
  .app-content.has-active-clock {
    padding-top: 180px;
    padding-bottom: 88px;
  }

  .app-shell--fill .app-content.has-active-clock {
    padding-top: 180px;
    padding-right: 0;
    padding-bottom: 0;
  }
}

@media (max-width: 520px) {
  .app-content.has-active-clock,
  .app-shell--fill .app-content.has-active-clock {
    padding-top: 145px;
  }
}
</style>
