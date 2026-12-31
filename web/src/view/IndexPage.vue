<script setup lang="ts">
import axios from 'axios'
import { onMounted, ref } from 'vue'

interface NavItem {
  title: string
  to: string
}

const groups: { title: string; items: NavItem[] }[] = [
  {
    title: '任务与专注',
    items: [
      { title: '待办事项', to: '/todo' },
      { title: '番茄钟', to: '/tomato' },
      { title: '节律时钟', to: '/rhythm' }
    ]
  },
  {
    title: '记录与助理',
    items: [
      { title: '私人助理', to: '/assistant' },
      { title: '运动记录', to: '/exercise' },
      { title: '打卡记录', to: '/checkin' }
    ]
  },
  {
    title: '健康',
    items: [
      { title: '体重记录', to: '/weight/record' },
      { title: '体重计划', to: '/weight/plan' }
    ]
  },
  {
    title: '数据',
    items: [
      { title: '数据分析', to: '/analytics' },
      { title: '系统日志', to: '/log' },
      { title: '设置', to: '/settings' }
    ]
  }
]

const recentNotes = ref<NavItem[]>([
  {title: "加载中...", to: "/"},
  {title: "加载中...", to: "/"},
  {title: "加载中...", to: "/"},
  {title: "加载中...", to: "/"}
])

onMounted(async () => {
  document.title = '全部功能'
  try {
    const response = await axios.post<{ title: string; path: string }[]>('/item/recentNote')
    recentNotes.value = response.data.map((note) => ({
      title: note.title,
      to: `/${note.path.replace(/^\/+/, '')}`
    }))
  } catch {
    recentNotes.value = []
  }
})
</script>

<template>
  <div class="nav-page">
    <header class="nav-heading">
      <h1>全部功能</h1>
    </header>

    <section v-if="recentNotes.length" class="nav-group" aria-labelledby="recent-notes-title">
      <h2 id="recent-notes-title">最近便签</h2>
      <div class="nav-grid">
        <RouterLink
          v-for="note in recentNotes"
          :key="note.to"
          :to="note.to"
          class="nav-card nav-card--recent"
        >
          {{ note.title }}
        </RouterLink>
      </div>
    </section>

    <section
      v-for="group in groups"
      :key="group.title"
      class="nav-group"
      :aria-labelledby="`nav-${group.title}`"
    >
      <h2 :id="`nav-${group.title}`">{{ group.title }}</h2>
      <div class="nav-grid">
        <RouterLink
          v-for="item in group.items"
          :key="item.to"
          :to="item.to"
          class="nav-card"
        >
          {{ item.title }}
        </RouterLink>
      </div>
    </section>
  </div>
</template>

<style scoped>
.nav-page {
  width: min(880px, calc(100% - 32px));
  margin: 0 auto;
  padding: 30px 0 40px;
}

.nav-heading h1 {
  margin: 0 0 25px;
  font-size: clamp(25px, 3vw, 32px);
  letter-spacing: -0.03em;
}

.nav-group + .nav-group {
  margin-top: 25px;
}

.nav-group h2 {
  margin: 0 0 9px;
  color: var(--color-text-muted);
  font-size: 13px;
  font-weight: 700;
  letter-spacing: 0.04em;
}

.nav-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px;
}

.nav-card {
  display: flex;
  align-items: center;
  min-height: 58px;
  padding: 12px 16px;
  color: var(--color-text);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  box-shadow: var(--shadow-sm);
  font-size: 15px;
  font-weight: 650;
  text-decoration: none;
  transition:
    border-color 140ms ease,
    color 140ms ease,
    transform 140ms ease;
}

.nav-card:hover {
  color: var(--color-accent-strong);
  border-color: #a9cdc7;
  transform: translateY(-1px);
}

.nav-card--recent {
  overflow: hidden;
  border-left: 3px solid var(--color-accent);
  text-overflow: ellipsis;
  white-space: nowrap;
}

@media (max-width: 720px) {
  .nav-page {
    width: calc(100% - 24px);
    padding-top: 20px;
  }

  .nav-heading h1 {
    margin-bottom: 18px;
  }

  .nav-group + .nav-group {
    margin-top: 19px;
  }

  .nav-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 8px;
  }

  .nav-card {
    min-height: 52px;
    padding: 10px 12px;
    font-size: 14px;
  }
}
</style>
