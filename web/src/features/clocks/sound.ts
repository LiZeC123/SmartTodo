import focusEndSoundUrl from '@/components/tomato/M01.mp3'
import shortSoundUrl from '@/components/tomato/S01.mp3'

let focusAudio: HTMLAudioElement | undefined
let shortAudio: HTMLAudioElement | undefined

function audioFor(kind: 'focus-end' | 'short'): HTMLAudioElement {
  if (kind === 'focus-end') {
    focusAudio ||= new Audio(focusEndSoundUrl)
    return focusAudio
  }
  shortAudio ||= new Audio(shortSoundUrl)
  return shortAudio
}

export function playClockSound(kind: 'focus-end' | 'short'): void {
  const audio = audioFor(kind)
  audio.currentTime = 0
  audio.volume = kind === 'focus-end' ? 0.65 : 0.5
  void audio.play().catch(() => undefined)
}

/** Called from a user gesture so later boundary sounds are allowed by autoplay policy. */
export function prepareClockAudio(): void {
  for (const kind of ['focus-end', 'short'] as const) {
    const audio = audioFor(kind)
    audio.muted = true
    void audio
      .play()
      .then(() => {
        audio.pause()
        audio.currentTime = 0
      })
      .catch(() => undefined)
      .finally(() => {
        audio.muted = false
      })
  }
}
