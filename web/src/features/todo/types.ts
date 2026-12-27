export type TaskItemType = 'single' | 'file' | 'note'
export type TaskPriority = 'p0' | 'p1' | 'p2'

export interface TaskItem {
  id: number
  name: string
  item_type: TaskItemType
  create_time: string
  update_time: string
  deadline: string | null
  url: string | null
  repeatable: boolean
  specific: number
  priority: TaskPriority
  parent: number | null
  tomato_type: 'activate' | 'today'
  expected_tomato: number
  used_tomato: number
}

export interface TaskCollection {
  todayTask: TaskItem[]
  activeTask: TaskItem[]
}

export interface TaskGroups {
  self: TaskItem
  children: TaskItem[]
}

export interface CreateTaskInput {
  name: string
  itemType: TaskItemType
  priority: TaskPriority
  repeatable?: boolean
  parent?: number
  deadline?: number
  tomato_count?: number
  specific?: number
}

export type TaskAction =
  | 'complete'
  | 'return-to-backlog'
  | 'remove'
  | 'move-to-today'
  | 'increase-estimate'
  | 'start-tomato'
