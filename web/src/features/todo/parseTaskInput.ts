import type { CreateTaskInput, TaskItemType, TaskPriority } from './types'

const DAY_MS = 24 * 60 * 60 * 1000
const NOTE_SUFFIXES = ['计划', '规划', '事项', '分析', '笔记']
const FILE_SUFFIXES = [
  'zip',
  'rar',
  'tar',
  'gz',
  '7z',
  'jpg',
  'jpeg',
  'png',
  'gif',
  'exe',
  'msi',
  'pdf',
  'xls',
  'xlsx',
  'doc',
  'docx',
  'ppt',
  'pptx',
  'txt'
]

export type InferenceKey = 'file' | 'note' | 'repeatable'

export interface InferenceQuestion {
  key: InferenceKey
  label: string
  description: string
}

export interface ParseTaskOptions {
  priority: TaskPriority
  now?: Date
  accepted?: Partial<Record<InferenceKey, boolean>>
  overrides?: {
    itemType?: TaskItemType
    repeatable?: boolean
    tomato_count?: number
    deadline?: number
  }
}

export type ParseTaskResult =
  | { ok: true; data: CreateTaskInput; questions: InferenceQuestion[] }
  | { ok: false; error: string }

const questions: Record<InferenceKey, InferenceQuestion> = {
  file: {
    key: 'file',
    label: '离线文件',
    description: '检测到文件链接，按离线文件创建。'
  },
  note: {
    key: 'note',
    label: '便签',
    description: '标题以便签关键词结尾，按带详细页的便签创建。'
  },
  repeatable: {
    key: 'repeatable',
    label: '每日重复',
    description: '标题包含“每日”，每天重新出现。'
  }
}

function isFileUrl(value: string): boolean {
  if (!/^https?:\/\//i.test(value)) return false
  const path = value.split(/[?#]/)[0]
  const dot = path.lastIndexOf('.')
  return dot >= 0 && FILE_SUFFIXES.includes(path.slice(dot + 1).toLowerCase())
}

function isNoteTitle(value: string): boolean {
  return NOTE_SUFFIXES.some((suffix) => value.endsWith(suffix))
}

function defaultDeadline(priority: TaskPriority, now: Date): number {
  if (priority === 'p0') {
    return new Date(now.getFullYear(), now.getMonth(), now.getDate(), 23, 59, 59, 999).getTime()
  }
  return now.getTime() + (priority === 'p1' ? 3 : 7) * DAY_MS
}

function parseExplicitDeadline(value: string, now: Date): number | null {
  const dateMatch = /^(\d{1,2})\.(\d{1,2})(?::(\d{1,2}))?$/.exec(value)
  if (dateMatch) {
    const month = Number(dateMatch[1])
    const day = Number(dateMatch[2])
    const hour = dateMatch[3] === undefined ? 10 : Number(dateMatch[3])
    if (month < 1 || month > 12 || day < 1 || day > 31 || hour > 23) return null

    let candidate = new Date(now.getFullYear(), month - 1, day, hour, 0, 0, 0)
    if (candidate.getMonth() !== month - 1 || candidate.getDate() !== day) return null
    if (candidate.getTime() < now.getTime()) {
      candidate = new Date(now.getFullYear() + 1, month - 1, day, hour, 0, 0, 0)
    }
    return candidate.getTime()
  }

  const weekMatch = /^[Ww](\d)$/.exec(value)
  if (weekMatch) {
    const targetWeekday = Number(weekMatch[1]) % 7
    let days = targetWeekday - now.getDay()
    if (days <= 0) days += 7
    return now.getTime() + days * DAY_MS
  }
  return null
}

export function parseTaskInput(raw: string, options: ParseTaskOptions): ParseTaskResult {
  const content = raw.trim()
  if (!content) return { ok: false, error: '请输入任务内容。' }
  const now = options.now ?? new Date()
  const accepted = options.accepted ?? {}

  const tokens = content.split(/\s+/)
  const nameParts: string[] = []
  let tomatoCount: number | undefined
  let deadlineValue: string | undefined
  let specific: number | undefined

  for (let i = 0; i < tokens.length; i++) {
    const token = tokens[i]!
    if (token === '-dl') {
      const value = tokens[++i]
      if (!value) return { ok: false, error: '请在 -dl 后面填写截止时间，例如 11.12 或 W5。' }
      deadlineValue = value
      continue
    }
    if (token === '-sp') {
      const value = tokens[++i]
      if (!value || !/^\d+$/.test(value) || Number(value) < 1) {
        return { ok: false, error: '请在 -sp 后面填写大于 0 的周期天数。' }
      }
      specific = Number(value)
      continue
    }
    if (tomatoCount === undefined && /^[1-4]$/.test(token) && nameParts.length > 0) {
      tomatoCount = Number(token)
      continue
    }
    nameParts.push(token)
  }

  const name = nameParts.join(' ').trim()
  if (!name) return { ok: false, error: '请输入任务名称。' }

  const pendingQuestions: InferenceQuestion[] = []
  const overrides = options.overrides ?? {}
  const fileCandidate = isFileUrl(name)
  const noteCandidate = isNoteTitle(name)
  const repeatCandidate = name.includes('每日')
  let itemType: TaskItemType = 'single'

  if (overrides.itemType !== undefined) {
    itemType = overrides.itemType
  } else if (fileCandidate) {
    if (accepted.file === undefined) pendingQuestions.push(questions.file)
    if (accepted.file !== false) itemType = 'file'
  }
  if (overrides.itemType === undefined && itemType !== 'file' && noteCandidate) {
    if (accepted.note === undefined) pendingQuestions.push(questions.note)
    if (accepted.note !== false) itemType = 'note'
  }

  let repeatable = false
  if (overrides.repeatable !== undefined) {
    repeatable = overrides.repeatable
  } else if (repeatCandidate) {
    if (accepted.repeatable === undefined) pendingQuestions.push(questions.repeatable)
    repeatable = accepted.repeatable !== false
  }
  if (itemType === 'file' && !/^https?:\/\//i.test(name)) {
    return { ok: false, error: '文件类型需要填写 http(s) 地址作为任务内容。' }
  }

  let deadline: number | undefined
  if (overrides.deadline !== undefined) {
    deadline = overrides.deadline
  } else if (deadlineValue !== undefined) {
    const parsed = parseExplicitDeadline(deadlineValue, now)
    if (parsed === null) {
      return { ok: false, error: `无法识别截止时间“${deadlineValue}”，请使用 11.12、11.12:18 或 W5。` }
    }
    deadline = parsed
  } else {
    deadline = defaultDeadline(options.priority, now)
  }
  if (overrides.deadline === undefined && (repeatable || itemType === 'note')) deadline = undefined

  const data: CreateTaskInput = {
    name,
    itemType,
    priority: options.priority
  }
  if (repeatable) data.repeatable = true
  if (deadline !== undefined) data.deadline = deadline
  if (overrides.tomato_count !== undefined) data.tomato_count = overrides.tomato_count
  else if (tomatoCount !== undefined) data.tomato_count = tomatoCount
  if (specific !== undefined) data.specific = specific

  return { ok: true, data, questions: pendingQuestions }
}
