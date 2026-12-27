import { describe, expect, it } from 'vitest'
import { availableTaskActions } from './actionVisuals'
import { isTaskDone, sortByPriority, taskKindLabel, taskPresentation } from './model'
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
  it('keeps completed tasks out of the active-work emphasis', () => {
    expect(isTaskDone(task({ used_tomato: 1 }))).toBe(true)
    const active = task({ id: 1, create_time: '2026-03-01 08:00:00' })
    const done = task({ id: 2, create_time: '2026-03-02 08:00:00', used_tomato: 1, expected_tomato: 1 })
    expect(sortByPriority([done, active], NOW)[0].id).toBe(1)
  })

  it('restores semantic urgency tones and bracketed deadline text', () => {
    expect(taskPresentation(task({ deadline: '2026-03-01 18:00:00' }), NOW)).toMatchObject({
      tone: 'urgent-1'
    })
    expect(taskPresentation(task({ deadline: '2026-03-02 18:00:00' }), NOW).tone).toBe('urgent-2')
    expect(taskPresentation(task({ deadline: '2026-03-03 18:00:00' }), NOW).tone).toBe('urgent-3')
    expect(taskPresentation(task({ deadline: '2026-03-04 18:00:00' }), NOW).tone).toBe('urgent-4')
    expect(taskPresentation(task({ deadline: '2026-03-20 12:00:00' }), NOW).tone).toBe('normal')

    const overdue = taskPresentation(task({ deadline: '2026-02-27 12:00:00' }), NOW)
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
    expect(presentation.tone).toBe('repeat')
    expect(presentation.badges.map((badge) => badge.text)).toEqual(
      expect.arrayContaining(['1/3', '周期', '每日', '便签'])
    )
  })

  it('uses grey as the only completed row tone', () => {
    expect(taskPresentation(task({ used_tomato: 1 }), NOW).tone).toBe('done')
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
