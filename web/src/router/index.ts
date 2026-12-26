import { createRouter, createWebHistory } from 'vue-router'
import Index from '@/view/IndexPage.vue'

const Login = () => import('@/view/LoginPage.vue')
const Todo = () => import('@/view/TodoPage.vue')
const Message = () => import('@/view/MessagePage.vue')
const TomatoPage = () => import('@/view/TomatoPage.vue')
const WeightRecordPage = () => import('@/view/WeightRecordPage.vue')
const Checkin = () => import('@/view/CheckinPage.vue')
const Assistant = () => import('@/view/AssistantPage.vue')
const RhythmClockPage = () => import('@/view/RhythmClockPage.vue')
const ExercisePage = () => import('@/view/ExercisePage.vue')
const WeightPlanPage = () => import('@/view/WeightPlanPage.vue')
const TodaySummaryPage = () => import('@/view/TodaySummaryPage.vue')
const LongSummaryPage = () => import('@/view/LongSummaryPage.vue')

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', redirect: '/index' },
    { path: '/index', component: Index },
    { path: '/login', component: Login },
    { path: '/todo', component: Todo },
    { path: '/note/:id', component: Todo },
    { path: '/log/', component: Message },
    { path: '/tomato', component: TomatoPage },
    { path: '/assistant', component: Assistant },
    { path: '/checkin', component: Checkin },
    { path: '/summary/today', component: TodaySummaryPage },
    { path: '/summary/longterm', component: LongSummaryPage },
    { path: '/weight/plan', component: WeightPlanPage },
    { path: '/weight/record', component: WeightRecordPage },
    { path: '/rhythm', component: RhythmClockPage },
    { path: '/exercise', component: ExercisePage }
  ]
})

export default router
