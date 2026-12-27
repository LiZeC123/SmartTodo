import { describe, expect, it } from 'vitest'
import { availableTaskActions } from './actionVisuals'
import { isTaskDone, taskKindLabel, taskPresentation } from './model'
import type { TaskItem } from './types'

const NOW = new Date('2026-03-01T12:00:00').getTime()

function task(overrides: Partial<TaskItem> = {}): TaskItem {
  return {
    id: 1,
    name: '任务',
    item_type: 'single',
    create_time: '2026-03-01 08:00:00',
    update_time: '2026-03-01 08:00:00',
    deadline: null,
    url: null,
    repeatable: false,
    specific: 0,
    priority: 'p1',
    parent: null,
    tomato_type: 'activate',
    expected_tomato: 1,
    used_tomato: 0,
    ...overrides
  }
}

describe('task presentation rules', () => {
  it('recognizes completed tasks', () => {
    expect(isTaskDone(task({ used_tomato: 1 }))).toBe(true)
  })

  it('keeps urgency as colored bracketed text', () => {
    const tone = (deadline: string) =>
      taskPresentation(task({ deadline }), NOW).badges.find(
        (badge) => badge.key === 'deadline-state' || badge.key === 'deadline-date'
      )?.tone
    expect(tone('2026-03-01 18:00:00')).toBe('danger')
    expect(tone('2026-03-02 18:00:00')).toBe('warning')
    expect(tone('2026-03-03 18:00:00')).toBe('attention')
    expect(tone('2026-03-04 18:00:00')).toBe('info')
    expect(tone('2026-03-20 12:00:00')).toBe('normal')

    const overdue = taskPresentation(task({ deadline: '2026-02-27 12:00:00' }), NOW)
    expect(overdue.badges.find((badge) => badge.key === 'deadline-state')?.tone).toBe('danger')
    expect(overdue.badges.map((badge) => badge.text)).toContain('已逾期')
    expect(overdue.badges.map((badge) => badge.text)).toContain('02-27')
  })

  it('restores tomato progress, type, period and repeat markers', () => {
    const presentation = taskPresentation(
      task({
        item_type: 'note',
        expected_tomato: 3,
        used_tomato: 1,
        specific: 7,
        repeatable: true
      }),
      NOW
    )
    expect(presentation.badges.map((badge) => badge.text)).toEqual(
      expect.arrayContaining(['1/3', '周期', '每日', '便签'])
    )
  })

  it('derives the type label from task data', () => {
    expect(taskKindLabel(task({ item_type: 'note' }))).toBe('便签')
    expect(taskKindLabel(task({ url: '/file/demo.pdf' }))).toBe('链接')
    expect(taskKindLabel(task())).toBe('')
  })

  it('keeps task operations directly available instead of moving them into a menu', () => {
    const actions = [
      'complete',
      'move-to-today',
      'increase-estimate',
      'remove'
    ] as const
    expect(availableTaskActions([...actions], false)).toEqual([
      'move-to-today',
      'increase-estimate',
      'remove'
    ])
    expect(availableTaskActions([...actions], true)).toEqual(['remove'])
  })
})
