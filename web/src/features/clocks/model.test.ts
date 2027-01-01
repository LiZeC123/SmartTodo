import { describe, expect, it } from 'vitest'
import {
  SOUND_MAX_LATENESS_MS,
  formatElapsedDuration,
  getClockPageMode,
  transitionSound
} from './model'
import type { CountdownClock, ExerciseClock } from './types'

function clock(overrides: Partial<CountdownClock> = {}): CountdownClock {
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

  it('announces a boundary within two minutes but drops a stale one', () => {
    const rest = clock({ phaseId: 11, phase: 'rest' })
    expect(transitionSound(clock(), rest, 2000 + SOUND_MAX_LATENESS_MS)).toBe('focus-end')
    expect(transitionSound(clock(), rest, 2000 + SOUND_MAX_LATENESS_MS + 1)).toBeNull()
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

describe('exercise count-up clock', () => {
  const exercise: ExerciseClock = {
    id: 1,
    kind: 'exercise',
    mode: 'countup',
    title: '跑步',
    exerciseRecordId: 7,
    startedAtMs: 1000,
    elapsedMs: 0,
    revision: 1
  }

  it('formats elapsed time with hours and never rounds upward', () => {
    expect(formatElapsedDuration(0)).toBe('00:00:00')
    expect(formatElapsedDuration(3661.9)).toBe('01:01:01')
    expect(formatElapsedDuration(90061)).toBe('25:01:01')
  })

  it('does not produce tomato/rhythm boundary sounds', () => {
    expect(transitionSound(null, exercise, 5000)).toBeNull()
    expect(transitionSound(exercise, null, 5000)).toBeNull()
    expect(transitionSound(exercise, exercise, 5000)).toBeNull()
  })
})

describe('clock page mode', () => {
  it('never treats an unconfirmed snapshot as idle', () => {
    expect(getClockPageMode('tomato', null, false)).toBe('loading')
  })

  it('distinguishes own and occupied clocks for every page kind', () => {
    const tomatoes = clock()
    const rhythm = clock({ id: 2, kind: 'rhythm' })
    const exercise = {
      id: 3,
      kind: 'exercise' as const,
      mode: 'countup' as const,
      title: '跑步',
      exerciseRecordId: 8,
      startedAtMs: 1000,
      elapsedMs: 0,
      revision: 1
    }
    expect(getClockPageMode('tomato', tomatoes, true)).toBe('own')
    expect(getClockPageMode('rhythm', tomatoes, true)).toBe('occupied')
    expect(getClockPageMode('exercise', tomatoes, true)).toBe('occupied')
    expect(getClockPageMode('tomato', rhythm, true)).toBe('occupied')
    expect(getClockPageMode('rhythm', rhythm, true)).toBe('own')
    expect(getClockPageMode('exercise', exercise, true)).toBe('own')
    expect(getClockPageMode('tomato', null, true)).toBe('idle')
  })
})
