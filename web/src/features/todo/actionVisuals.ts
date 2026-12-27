import type { Component } from 'vue'
import {
  Calculator,
  CalendarPlus,
  Check,
  CornerLeftDown,
  Play,
  Trash2
} from '@lucide/vue'
import type { TaskAction } from './types'

export interface TaskActionVisual {
  label: string
  icon: Component
  tone?: 'danger' | 'accent'
}

export const taskActionVisuals: Record<TaskAction, TaskActionVisual> = {
  complete: { label: '标记完成', icon: Check },
  'return-to-backlog': { label: '退回活动清单', icon: CornerLeftDown },
  remove: { label: '删除任务', icon: Trash2, tone: 'danger' },
  'move-to-today': { label: '加入今日任务', icon: CalendarPlus, tone: 'accent' },
  'increase-estimate': { label: '增加预计番茄数', icon: Calculator },
  'start-tomato': { label: '开始番茄钟', icon: Play, tone: 'accent' }
}

export function availableTaskActions(actions: TaskAction[], done: boolean): TaskAction[] {
  return actions.filter(
    (action) =>
      action !== 'complete' &&
      !(done && ['start-tomato', 'move-to-today', 'increase-estimate'].includes(action))
  )
}
