import { sortByPriority, sortByUpdateTime } from './model'
import type { TaskAction, TaskItem } from './types'

type ImmediateTaskAction = Exclude<TaskAction, 'start-tomato'>

/**
 * Mirrors the backend's immediate effect so the task list can update before
 * the request finishes.  Failures intentionally keep this local view until
 * the user refreshes; there is no automatic undo.
 */
export function applyOptimisticTaskAction(
  todayTask: TaskItem[],
  activeTask: TaskItem[],
  action: ImmediateTaskAction,
  item: TaskItem,
  now = new Date().toISOString()
): { todayTask: TaskItem[]; activeTask: TaskItem[] } {
  const replace = (task: TaskItem, change: Partial<TaskItem>): TaskItem => ({ ...task, ...change })

  if (action === 'remove') {
    return {
      todayTask: todayTask.filter((task) => task.id !== item.id),
      activeTask: activeTask.filter((task) => task.id !== item.id)
    }
  }

  if (action === 'increase-estimate') {
    const increase = (task: TaskItem): TaskItem =>
      task.id === item.id && task.expected_tomato < 4
        ? replace(task, { expected_tomato: task.expected_tomato + 1 })
        : task
    return {
      todayTask: todayTask.map(increase),
      activeTask: activeTask.map(increase)
    }
  }

  if (action === 'complete') {
    const complete = (task: TaskItem): TaskItem => {
      if (task.id !== item.id) return task
      if (task.expected_tomato === 1) {
        return replace(task, { used_tomato: 1, update_time: now })
      }
      if (task.used_tomato === 0) {
        return replace(task, { used_tomato: 1, expected_tomato: 1 })
      }
      return replace(task, { expected_tomato: task.used_tomato })
    }
    return {
      todayTask: sortByUpdateTime(todayTask.map(complete)),
      activeTask: sortByPriority(activeTask.map(complete))
    }
  }

  if (action === 'return-to-backlog') {
    const task = todayTask.find((candidate) => candidate.id === item.id) ?? item
    return {
      todayTask: todayTask.filter((candidate) => candidate.id !== item.id),
      activeTask: sortByPriority([
        ...activeTask.filter((candidate) => candidate.id !== item.id),
        replace(task, { tomato_type: 'activate', update_time: now })
      ])
    }
  }

  if (action === 'move-to-today') {
    const task = activeTask.find((candidate) => candidate.id === item.id) ?? item
    return {
      todayTask: sortByUpdateTime([
        ...todayTask.filter((candidate) => candidate.id !== item.id),
        replace(task, { tomato_type: 'today', update_time: now })
      ]),
      activeTask: activeTask.filter((candidate) => candidate.id !== item.id)
    }
  }

  return { todayTask, activeTask }
}
