import { ref } from 'vue'
import * as api from './api'
import { sortByPriority, sortByUpdateTime } from './model'
import type { CreateTaskInput, TaskAction, TaskItem } from './types'

export function useTaskCollection(parentId?: number) {
  const todayTask = ref<TaskItem[]>([])
  const activeTask = ref<TaskItem[]>([])
  const loading = ref(false)
  const saving = ref(false)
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
    saving.value = true
    try {
      let success = true
      if (action === 'complete') success = await api.completeTask(item.id)
      if (action === 'return-to-backlog') success = await api.returnTaskToBacklog(item.id)
      if (action === 'remove') success = await api.removeTask(item.id)
      if (action === 'move-to-today') success = await api.moveTaskToToday(item.id)
      if (action === 'increase-estimate') success = await api.increaseTaskEstimate(item.id)
      if (!success) error.value = '操作没有生效，任务状态可能已经变化，已为你刷新。'
      await load()
      return success
    } catch {
      error.value = '操作失败，请稍后重试。'
      return false
    } finally {
      saving.value = false
    }
  }

  return { todayTask, activeTask, loading, saving, error, load, create, perform }
}
