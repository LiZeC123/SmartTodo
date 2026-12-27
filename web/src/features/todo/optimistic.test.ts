import { describe, expect, it } from 'vitest'
import { applyOptimisticTaskAction } from './optimistic'
import type { TaskItem } from './types'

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
    tomato_type: 'today',
    expected_tomato: 1,
    used_tomato: 0,
    ...overrides
  }
}

describe('immediate task updates', () => {
  it('completes a task in place without needing the response', () => {
    const today = [task()]
    const result = applyOptimisticTaskAction(today, [], 'complete', task())
    expect(result.todayTask[0]).toMatchObject({ used_tomato: 1, expected_tomato: 1 })
  })

  it('moves a task between lists immediately', () => {
    const item = task({ tomato_type: 'activate' })
    const moved = applyOptimisticTaskAction([], [item], 'move-to-today', item)
    expect(moved.activeTask).toHaveLength(0)
    expect(moved.todayTask[0]).toMatchObject({ id: item.id, tomato_type: 'today' })

    const returned = applyOptimisticTaskAction(moved.todayTask, [], 'return-to-backlog', item)
    expect(returned.todayTask).toHaveLength(0)
    expect(returned.activeTask[0]).toMatchObject({ id: item.id, tomato_type: 'activate' })
  })

  it('removes and adjusts estimate immediately', () => {
    const item = task({ expected_tomato: 2 })
    const increased = applyOptimisticTaskAction([item], [], 'increase-estimate', item)
    expect(increased.todayTask[0].expected_tomato).toBe(3)
    expect(applyOptimisticTaskAction([item], [], 'remove', item).todayTask).toHaveLength(0)
  })
})
