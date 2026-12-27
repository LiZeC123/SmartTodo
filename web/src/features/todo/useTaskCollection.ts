import { ref } from 'vue'
import * as api from './api'
import { sortByPriority, sortByUpdateTime } from './model'
import { applyOptimisticTaskAction } from './optimistic'
import type { CreateTaskInput, TaskAction, TaskItem } from './types'

export function useTaskCollection(parentId?: number) {
  const todayTask = ref<TaskItem[]>([])
  const activeTask = ref<TaskItem[]>([])
  const loading = ref(false)
  const saving = ref(false)
  const pendingIds = ref<number[]>([])
  const error = ref('')

  async function load(): Promise<void> {
    loading.value = true
    try {
      const data = await api.fetchTaskCollection(parentId)
      todayTask.value = sortByUpdateTime(data.todayTask)
      activeTask.value = sortByPriority(data.activeTask)
      error.value = ''
    } catch {
      error.value = '任务加载失败，请稍后重试。'
    } finally {
      loading.value = false
    }
  }

  async function create(input: CreateTaskInput): Promise<boolean> {
    saving.value = true
    try {
      await api.createTask({ ...input, parent: parentId })
      error.value = ''
      await load()
      return true
    } catch {
      error.value = '创建任务失败，请检查输入后重试。'
      return false
    } finally {
      saving.value = false
    }
  }

  async function perform(action: Exclude<TaskAction, 'start-tomato'>, item: TaskItem): Promise<boolean> {
    if (pendingIds.value.includes(item.id)) return false
    if (action === 'increase-estimate' && item.expected_tomato >= 4) {
      error.value = '预计番茄数最多为 4 个。'
      return false
    }
    pendingIds.value = [...pendingIds.value, item.id]
    error.value = ''

    const next = applyOptimisticTaskAction(todayTask.value, activeTask.value, action, item)
    todayTask.value = next.todayTask
    activeTask.value = next.activeTask

    try {
      let success = true
      if (action === 'complete') success = await api.completeTask(item.id)
      if (action === 'return-to-backlog') success = await api.returnTaskToBacklog(item.id)
      if (action === 'remove') success = await api.removeTask(item.id)
      if (action === 'move-to-today') success = await api.moveTaskToToday(item.id)
      if (action === 'increase-estimate') success = await api.increaseTaskEstimate(item.id)
      if (!success) error.value = '操作失败，界面可能已过期，请刷新列表确认最新状态。'
      return success
    } catch {
      error.value = '操作失败或请求超时，请刷新列表确认最新状态。'
      return false
    } finally {
      pendingIds.value = pendingIds.value.filter((id) => id !== item.id)
    }
  }

  return { todayTask, activeTask, loading, saving, pendingIds, error, load, create, perform }
}
