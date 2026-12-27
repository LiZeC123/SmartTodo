import type { TaskItem } from './types'

const DAY_MS = 24 * 60 * 60 * 1000

function parseDateValue(value: string): number {
  return new Date(value.replace(' ', 'T')).getTime()
}

export function sortByPriority(tasks: TaskItem[], time = Date.now()): TaskItem[] {
  const value = (item: TaskItem): number => {
    let score = parseDateValue(item.create_time)
    if (item.deadline) {
      score = time + 7 * DAY_MS - (parseDateValue(item.deadline) - time)
    }
    if (item.expected_tomato === item.used_tomato) score -= 100 * DAY_MS
    return score
  }
  return [...tasks].sort((a, b) => value(b) - value(a))
}

export function sortByUpdateTime(tasks: TaskItem[]): TaskItem[] {
  return [...tasks].sort(
    (a, b) => parseDateValue(a.update_time) - parseDateValue(b.update_time)
  )
}

export function isTaskDone(item: TaskItem): boolean {
  return item.expected_tomato > 0 && item.used_tomato >= item.expected_tomato
}

export function taskKindLabel(item: TaskItem): string {
  if (item.item_type === 'note') return '便签'
  if (item.item_type === 'file') return '文件'
  if (item.url) return '链接'
  return ''
}

export type TaskRowTone =
  | 'normal'
  | 'repeat'
  | 'urgent-1'
  | 'urgent-2'
  | 'urgent-3'
  | 'urgent-4'
  | 'done'

export type TaskBadgeTone = 'normal' | 'repeat' | 'danger' | 'warning' | 'attention' | 'info' | 'muted'

export interface TaskBadge {
  key: string
  text: string
  tone: TaskBadgeTone
}

export interface TaskPresentation {
  tone: TaskRowTone
  badges: TaskBadge[]
}

function deadlineTimestamp(item: TaskItem): number | null {
  if (!item.deadline) return null
  const target = parseDateValue(item.deadline)
  return Number.isFinite(target) ? target : null
}

function rowTone(item: TaskItem, now: number): TaskRowTone {
  if (isTaskDone(item)) return 'done'
  if (item.repeatable) return 'repeat'
  const target = deadlineTimestamp(item)
  if (target === null) return 'normal'
  const days = Math.ceil((target - now) / DAY_MS)
  if (days <= 1) return 'urgent-1'
  if (days <= 2) return 'urgent-2'
  if (days <= 3) return 'urgent-3'
  if (days <= 4) return 'urgent-4'
  return 'normal'
}

function compactHours(hours: number): string {
  const rounded = Math.max(0, hours)
  return rounded >= 10 ? String(Math.round(rounded)) : rounded.toFixed(1).replace(/\.0$/, '')
}

/**
 * Restores the original "one glance" task language: a semantic colored edge
 * plus the bracketed text markers that explain that color without relying on
 * it.  The exact hues live in the active theme tokens.
 */
export function taskPresentation(item: TaskItem, now = Date.now()): TaskPresentation {
  const tone = rowTone(item, now)
  const badges: TaskBadge[] = []

  if (item.expected_tomato > 1) {
    badges.push({
      key: 'tomato',
      text: `${item.used_tomato}/${item.expected_tomato}`,
      tone: 'normal'
    })
  }

  const target = deadlineTimestamp(item)
  if (target !== null) {
    const remaining = target - now
    const hours = remaining / 3_600_000
    if (remaining < 0) {
      badges.push({
        key: 'deadline-state',
        text: Math.abs(hours) < 48 ? `已逾期${compactHours(Math.abs(hours))}小时` : '已逾期',
        tone: 'danger'
      })
    } else if (remaining < 48 * 3_600_000) {
      badges.push({
        key: 'deadline-state',
        text: `剩余${compactHours(hours)}小时`,
        tone: hours <= 24 ? 'warning' : 'attention'
      })
    }

    if (!(remaining >= 0 && remaining < 18 * 3_600_000)) {
      const date = new Date(target)
      badges.push({
        key: 'deadline-date',
        text: `${String(date.getMonth() + 1).padStart(2, '0')}-${String(date.getDate()).padStart(2, '0')}`,
        tone: 'info'
      })
    }
  }

  if (item.specific > 0) badges.push({ key: 'specific', text: '周期', tone: 'attention' })
  if (item.repeatable) badges.push({ key: 'repeat', text: '每日', tone: 'repeat' })
  const kind = taskKindLabel(item)
  if (kind) badges.push({ key: 'type', text: kind, tone: 'info' })

  return { tone, badges }
}
