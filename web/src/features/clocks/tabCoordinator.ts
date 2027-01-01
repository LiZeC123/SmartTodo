interface LockManagerLike {
  request(
    name: string,
    options: { mode: 'exclusive'; ifAvailable?: boolean },
    callback: (lock: unknown | null) => Promise<void>
  ): Promise<void>
}

const LEADER_LOCK = 'smarttodo:clock-effects'
const FALLBACK_LEASE = 'smarttodo:clock-effects:lease'
const LEASE_MS = 4000

/**
 * Coordinates which tab may play a sound.  Clock state never depends on this
 * leader; every tab reads the server and computes the same countdown.  The
 * leader keeps the role while hidden so a hidden tab can still play its
 * boundary sound; the browser releases a Web Lock when the document unloads.
 */
export class ClockTabCoordinator {
  private channel: BroadcastChannel | null = null
  private acquiring = false
  private leaseId = crypto.randomUUID()
  private leaseTimer: number | undefined
  private lockPollTimer: number | undefined
  private leader = false

  constructor(
    private readonly onInvalidate: () => void,
    private readonly onLeaderChange: (value: boolean) => void
  ) {}

  start(): void {
    if (typeof BroadcastChannel !== 'undefined') {
      this.channel = new BroadcastChannel('smarttodo:clocks')
      this.channel.addEventListener('message', (event) => {
        if (event.data === 'clock-changed') this.onInvalidate()
      })
    }
    document.addEventListener('visibilitychange', this.onVisibilityChange)
    if (this.locks) {
      this.lockPollTimer = window.setInterval(() => void this.acquire(), 1000)
    }
    void this.acquire()
  }

  notifyStateChanged(): void {
    this.channel?.postMessage('clock-changed')
  }

  private readonly onVisibilityChange = (): void => {
    if (document.visibilityState === 'visible') void this.acquire()
  }

  private setLeader(value: boolean): void {
    if (this.leader === value) return
    this.leader = value
    this.onLeaderChange(value)
  }

  private get locks(): LockManagerLike | undefined {
    return (navigator as unknown as { locks?: LockManagerLike }).locks
  }

  private async acquire(): Promise<void> {
    if (this.acquiring || this.leader) return
    this.acquiring = true
    const locks = this.locks
    if (!locks) {
      this.acquiring = false
      this.startFallbackLease()
      return
    }

    try {
      await locks.request(LEADER_LOCK, { mode: 'exclusive', ifAvailable: true }, async (lock) => {
        this.acquiring = false
        if (!lock) return
        this.setLeader(true)
        // Hold the lock for the lifetime of the document. Hiding a tab must
        // not hand playback over to a tab that may not be able to play sound.
        await new Promise<void>(() => undefined)
      })
    } catch {
      this.setLeader(false)
    } finally {
      this.acquiring = false
    }
  }

  private startFallbackLease(): void {
    if (this.leaseTimer !== undefined) return
    const refresh = () => {
      const now = Date.now()
      const current = localStorage.getItem(FALLBACK_LEASE)
      const [owner, expiresText] = (current ?? '').split('|')
      const expires = Number(expiresText || 0)
      if (owner !== this.leaseId && expires > now) {
        this.setLeader(false)
        return
      }
      localStorage.setItem(FALLBACK_LEASE, `${this.leaseId}|${now + LEASE_MS}`)
      const confirmed = localStorage.getItem(FALLBACK_LEASE)?.startsWith(`${this.leaseId}|`)
      this.setLeader(Boolean(confirmed))
    }
    refresh()
    this.leaseTimer = window.setInterval(refresh, 1000)
  }
}
