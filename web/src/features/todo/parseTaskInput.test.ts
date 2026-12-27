import { describe, expect, it } from 'vitest'
import { parseTaskInput } from './parseTaskInput'

const NOW = new Date(2026, 2, 1, 12, 0, 0)

function parse(content: string, priority: 'p0' | 'p1' | 'p2' = 'p1', accepted = {}) {
  return parseTaskInput(content, { priority, now: NOW, accepted })
}

describe('legacy quick-input inference', () => {
  it('restores multi-part names, tomato counts, deadline dates and periods', () => {
    const result = parse('写 周报 3 -dl 11.12 -sp 7')
    expect(result.ok).toBe(true)
    if (!result.ok) return
    expect(result.data).toMatchObject({
      name: '写 周报',
      tomato_count: 3,
      specific: 7,
      itemType: 'single'
    })
    expect(result.data.deadline).toBe(new Date(2026, 10, 12, 10, 0, 0).getTime())
    expect(result.questions).toEqual([])
  })

  it('keeps priority-based default deadlines', () => {
    const high = parse('写报告', 'p0')
    const normal = parse('写报告', 'p1')
    const low = parse('写报告', 'p2')
    expect(high.ok && high.data.deadline).toBe(new Date(2026, 2, 1, 23, 59, 59, 999).getTime())
    expect(normal.ok && normal.data.deadline).toBe(NOW.getTime() + 3 * 86_400_000)
    expect(low.ok && low.data.deadline).toBe(NOW.getTime() + 7 * 86_400_000)
  })

  it('asks before turning keyword titles into notes or repeated tasks', () => {
    const note = parse('项目计划')
    expect(note.ok && note.questions.map((question) => question.key)).toEqual(['note'])
    expect(note.ok && note.data.itemType).toBe('note')
    const noteRejected = parse('项目计划', 'p1', { note: false })
    expect(noteRejected.ok && noteRejected.data.itemType).toBe('single')

    const daily = parse('每日复盘')
    expect(daily.ok && daily.questions.map((question) => question.key)).toEqual(['repeatable'])
    expect(daily.ok && daily.data.repeatable).toBe(true)
    expect(daily.ok && daily.data.deadline).toBeUndefined()
    const dailyRejected = parse('每日复盘', 'p1', { repeatable: false })
    expect(dailyRejected.ok && dailyRejected.data.repeatable).toBeUndefined()
    expect(dailyRejected.ok && dailyRejected.data.deadline).toBeTypeOf('number')
  })

  it('infers downloadable file URLs only after confirmation', () => {
    const result = parse('https://example.com/资料.PDF')
    expect(result.ok).toBe(true)
    if (!result.ok) return
    expect(result.questions.map((question) => question.key)).toEqual(['file'])
    expect(result.data.itemType).toBe('file')
    const rejected = parse('https://example.com/资料.PDF', 'p1', { file: false })
    expect(rejected.ok && rejected.data.itemType).toBe('single')
  })

  it('supports weekday deadlines and reports malformed shorthand', () => {
    const weekly = parse('整理资料 -dl W5')
    expect(weekly.ok).toBe(true)
    if (weekly.ok && weekly.data.deadline) {
      expect(new Date(weekly.data.deadline).getDay()).toBe(5)
      expect(weekly.data.deadline).toBeGreaterThan(NOW.getTime())
    }
    const invalid = parse('整理资料 -dl 明天')
    expect(invalid.ok).toBe(false)
  })

  it('lets explicit advanced options override inference', () => {
    const result = parseTaskInput('每日项目计划 https://example.com/a.pdf', {
      priority: 'p1',
      now: NOW,
      overrides: { itemType: 'single', repeatable: false, tomato_count: 2 }
    })
    expect(result.ok).toBe(true)
    if (!result.ok) return
    expect(result.questions).toEqual([])
    expect(result.data).toMatchObject({
      itemType: 'single',
      tomato_count: 2
    })
    expect(result.data.repeatable).toBeUndefined()
  })
})
