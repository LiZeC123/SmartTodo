import { describe, expect, it } from 'vitest'
import { transitionSound } from './model'
import type { ActiveClock } from './types'

function clock(overrides: Partial<ActiveClock> = {}): ActiveClock {
  return {
    id: 1,
    kind: 'tomato',
    title: '测试任务',
    itemId: 2,
    phaseId: 10,
    phase: 'focus',
    round: 1,
    totalRounds: 2,
    focusSeconds: 1500,
    restSeconds: 300,
    phaseSeconds: 1500,
    phaseStartedAtMs: 1000,
    phaseEndsAtMs: 2000,
    clockEndsAtMs: 5000,
    remainingMs: 1000,
    revision: 1,
    ...overrides
  }
}

describe('transitionSound', () => {
  it('does not announce before the planned boundary', () => {
    expect(transitionSound(clock(), clock({ phaseId: 11, phase: 'rest' }), 1999)).toBeNull()
  })

  it('announces focus to rest and rest to the next focus', () => {
    expect(transitionSound(clock(), clock({ phaseId: 11, phase: 'rest' }), 2000)).toBe(
      'focus-end'
    )
    expect(
      transitionSound(clock({ phaseId: 11, phase: 'rest' }), clock({ phaseId: 12, phase: 'focus' }), 2000)
    ).toBe('short')
  })

  it('does not mistake a command or a new clock for a boundary transition', () => {
    expect(transitionSound(clock(), clock({ phaseId: 11, phase: 'rest' }), 1500)).toBeNull()
    expect(transitionSound(clock(), clock({ id: 9, phaseId: 12 }), 3000)).toBeNull()
    expect(transitionSound(clock(), null, 2000)).toBe('short')
  })
})
