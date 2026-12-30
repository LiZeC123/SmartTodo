import { createRouter, createWebHistory } from 'vue-router'
import Index from '@/view/IndexPage.vue'

const Login = () => import('@/view/LoginPage.vue')
const Todo = () => import('@/view/TodoPage.vue')
const Note = () => import('@/view/NotePage.vue')
const Message = () => import('@/view/MessagePage.vue')
const TomatoPage = () => import('@/view/TomatoPage.vue')
const WeightRecordPage = () => import('@/view/WeightRecordPage.vue')
const Checkin = () => import('@/view/CheckinPage.vue')
const Assistant = () => import('@/view/AssistantPage.vue')
const RhythmClockPage = () => import('@/view/RhythmClockPage.vue')
const ExercisePage = () => import('@/view/ExercisePage.vue')
const ExerciseDetailPage = () => import('@/view/ExerciseDetailPage.vue')
const WeightPlanPage = () => import('@/view/WeightPlanPage.vue')
const AnalyticsPage = () => import('@/view/AnalyticsPage.vue')
const SettingsPage = () => import('@/view/SettingsPage.vue')

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', redirect: '/index' },
    { path: '/index', component: Index, meta: { section: 'home' } },
    { path: '/login', component: Login, meta: { public: true } },
    { path: '/todo', component: Todo, meta: { section: 'todo' } },
    { path: '/note/:id', component: Note, meta: { section: 'todo' } },
    { path: '/log/', component: Message, meta: { section: 'summary' } },
    { path: '/tomato', component: TomatoPage, meta: { section: 'tomato' } },
    {
      path: '/assistant',
      component: Assistant,
      meta: { section: 'assistant', fullViewport: true }
    },
    { path: '/checkin', component: Checkin, meta: { section: 'checkin' } },
    { path: '/analytics', component: AnalyticsPage, meta: { section: 'analytics' } },
    { path: '/weight/plan', component: WeightPlanPage, meta: { section: 'weight' } },
    { path: '/weight/record', component: WeightRecordPage, meta: { section: 'weight' } },
    { path: '/rhythm', component: RhythmClockPage, meta: { section: 'rhythm' } },
    { path: '/exercise', component: ExercisePage, meta: { section: 'exercise' } },
    { path: '/exercise/:id(\\d+)', component: ExerciseDetailPage, meta: { section: 'exercise' } },
    { path: '/settings', component: SettingsPage, meta: { section: 'settings' } }
  ]
})

export default router
