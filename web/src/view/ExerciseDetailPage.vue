<script setup lang="ts">
import axios from 'axios'
import dayjs from 'dayjs'
import { computed, onMounted, ref } from 'vue'
import { RouterLink, useRoute } from 'vue-router'

import { formatElapsedDuration } from '@/features/clocks/model'
import {
  deleteExerciseTrackDetails,
  fetchExerciseTrack,
  type ExerciseTrackDetailResponse
} from '@/features/exercise/api'

const route = useRoute()
const recordId = Number(route.params.id)
const detail = ref<ExerciseTrackDetailResponse | null>(null)
const loading = ref(true)
const error = ref('')
const notice = ref('')
const deleting = ref(false)

const track = computed(() => detail.value?.track ?? null)
const record = computed(() => detail.value?.record ?? null)
const hasShape = computed(
  () => Boolean(track.value?.hasDetails && track.value.shapeSegments.length)
)

function getErrorMessage(cause: unknown): string {
  if (axios.isAxiosError<{ message?: string }>(cause)) {
    return cause.response?.data?.message || '请求失败，请稍后重试。'
  }
  return cause instanceof Error ? cause.message : '请求失败，请稍后重试。'
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    detail.value = await fetchExerciseTrack(recordId)
  } catch (cause) {
    error.value = getErrorMessage(cause)
  } finally {
    loading.value = false
  }
}

function formatDateTime(value: number): string {
  return dayjs(value).format('YYYY-MM-DD HH:mm')
}

function formatDuration(value: number): string {
  return formatElapsedDuration(Math.floor(value / 1000))
}

function formatPace(value: number | null): string {
  if (value === null) return '—'
  const total = Math.round(value)
  const minutes = Math.floor(total / 60)
  const seconds = total % 60
  return `${minutes}:${String(seconds).padStart(2, '0')} /km`
}

function polylinePoints(points: number[][]): string {
  return points.map(([x, y]) => `${x},${y}`).join(' ')
}

async function deleteDetails(): Promise<void> {
  if (!detail.value || deleting.value || !detail.value.track.hasDetails) return
  const confirmed = window.confirm(
    '删除后将只保留运动摘要、运动量和上传去重记录；原始数据、原始点、派生点和事件都会删除，手机重复上传也不会恢复。删除后无法撤销，确定继续吗？'
  )
  if (!confirmed) return

  deleting.value = true
  error.value = ''
  notice.value = ''
  try {
    detail.value = await deleteExerciseTrackDetails(recordId)
    notice.value = '轨迹详细数据已删除，仅保留运动摘要。'
  } catch (cause) {
    error.value = getErrorMessage(cause)
  } finally {
    deleting.value = false
  }
}

onMounted(() => {
  document.title = '运动详情'
  void load()
})
</script>

<template>
  <main class="exercise-detail-page">
    <RouterLink to="/exercise" class="back-link">← 返回运动记录</RouterLink>

    <section v-if="loading" class="state-panel" aria-live="polite">正在加载运动详情…</section>

    <section v-else-if="!detail" class="state-panel">
      <h1>无法查看这条运动记录</h1>
      <p>{{ error || '未找到对应的 PhoneDock 轨迹。' }}</p>
      <RouterLink to="/exercise">返回运动记录</RouterLink>
    </section>

    <template v-else>
      <header class="page-heading">
        <div>
          <p class="eyebrow">PhoneDock 轨迹</p>
          <h1>{{ record?.activity }}</h1>
          <p class="heading-copy">无地图轨迹摘要；路径形状仅按平滑后的有效轨迹点绘制。</p>
        </div>
        <span v-if="record?.workload" class="workload-chip">{{ record.workload }}</span>
      </header>

      <p v-if="notice" class="page-notice" role="status">{{ notice }}</p>
      <p v-if="error" class="page-error" role="alert">{{ error }}</p>

      <div class="detail-grid">
        <section class="shape-panel" aria-labelledby="shape-title">
          <h2 id="shape-title">轨迹形状</h2>
          <div v-if="hasShape" class="shape-wrap">
            <svg
              viewBox="-4 -4 108 108"
              preserveAspectRatio="xMidYMid meet"
              role="img"
              aria-label="PhoneDock 轨迹形状，不含地图底图"
            >
              <polyline
                v-for="(segment, index) in track?.shapeSegments"
                :key="index"
                :points="polylinePoints(segment)"
                fill="none"
                stroke="currentColor"
                stroke-width="1.4"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
          </div>
          <p v-else class="shape-empty">
            {{
              track?.hasDetails
                ? '没有足够的有效轨迹点可供绘制。'
                : '轨迹详细数据已删除，当前仅保留摘要。'
            }}
          </p>
          <p class="shape-note">不含地图、道路和地理标注，仅用于查看轨迹形状。</p>
        </section>

        <section class="summary-panel" aria-labelledby="summary-title">
          <h2 id="summary-title">运动摘要</h2>
          <dl>
            <div>
              <dt>开始</dt>
              <dd>{{ track ? formatDateTime(track.startedAtMs) : '—' }}</dd>
            </div>
            <div>
              <dt>有效运动时长</dt>
              <dd>{{ track ? formatDuration(track.activeDurationMs) : '—' }}</dd>
            </div>
            <div>
              <dt>运动量</dt>
              <dd>{{ record?.workload || '—' }}</dd>
            </div>
            <div>
              <dt>平均配速</dt>
              <dd>{{ formatPace(track?.averagePaceSecPerKm ?? null) }}</dd>
            </div>
            <div>
              <dt>轨迹点</dt>
              <dd>{{ track?.rawPointCount ?? 0 }} 个原始点</dd>
            </div>
            <div>
              <dt>详细数据</dt>
              <dd>{{ track?.hasDetails ? '已保存' : '已删除' }}</dd>
            </div>
          </dl>
          <p class="source-note">
            来源：PhoneDock · 上传标识 {{ track?.uploadId.slice(0, 8) }}…
          </p>
        </section>
      </div>

      <section class="detail-actions">
        <div>
          <h2>详细数据</h2>
          <p v-if="track?.hasDetails">
            原始数据、原始点、派生点和事件已保存。删除后只保留摘要与去重记录，且手机重传不会恢复。
          </p>
          <p v-else>详细数据已删除，摘要和来源记录仍保留，重复上传会被识别为 duplicate。</p>
        </div>
        <button
          v-if="track?.hasDetails"
          type="button"
          class="danger-button"
          :disabled="deleting"
          @click="deleteDetails"
        >
          {{ deleting ? '正在删除…' : '删除轨迹详细数据' }}
        </button>
      </section>
    </template>
  </main>
</template>

<style scoped>
.exercise-detail-page {
  width: min(1000px, calc(100% - 32px));
  margin: 0 auto;
  padding: 30px 0 48px;
}

.back-link {
  display: inline-block;
  margin-bottom: 16px;
  color: var(--color-text-muted);
  font-size: 13px;
  text-decoration: none;
}

.back-link:hover {
  color: var(--color-accent-strong);
}

.page-heading {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  margin-bottom: 18px;
  gap: 20px;
}

.eyebrow {
  margin: 0 0 5px;
  color: var(--color-accent);
  font-size: 11px;
  font-weight: 750;
  letter-spacing: 0.11em;
}

.page-heading h1 {
  margin: 0;
  font-size: clamp(26px, 3.2vw, 35px);
  letter-spacing: -0.035em;
}

.heading-copy {
  margin: 8px 0 0;
  color: var(--color-text-muted);
}

.workload-chip {
  flex: 0 0 auto;
  padding: 7px 12px;
  color: var(--color-accent-strong);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-pill);
  background: var(--color-surface);
  font-size: 14px;
  font-weight: 700;
}

.state-panel,
.page-notice,
.page-error {
  margin: 14px 0;
  padding: 14px 16px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background: var(--color-surface);
  color: var(--color-text-muted);
}

.state-panel h1 {
  margin: 0 0 7px;
  color: var(--color-text);
  font-size: 20px;
}

.state-panel p {
  margin: 0 0 10px;
}

.page-error {
  color: var(--color-danger);
  border-color: #e4baba;
  background: var(--color-danger-soft);
}

.page-notice {
  color: var(--color-success);
  border-color: #b8d6c2;
  background: var(--color-success-soft);
}

.detail-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.15fr) minmax(280px, 0.85fr);
  gap: 16px;
}

.shape-panel,
.summary-panel,
.detail-actions {
  padding: 20px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  box-shadow: var(--shadow-sm);
}

.shape-panel h2,
.summary-panel h2,
.detail-actions h2 {
  margin: 0 0 12px;
  font-size: 18px;
}

.shape-wrap {
  display: grid;
  height: 330px;
  place-items: center;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
  background:
    linear-gradient(rgba(40, 107, 101, 0.045) 1px, transparent 1px),
    linear-gradient(90deg, rgba(40, 107, 101, 0.045) 1px, transparent 1px),
    var(--color-surface-subtle);
  background-size: 24px 24px;
  color: var(--color-accent-strong);
}

.shape-wrap svg {
  width: 100%;
  height: 100%;
  padding: 16px;
}

.shape-empty {
  display: grid;
  min-height: 180px;
  margin: 0;
  place-items: center;
  color: var(--color-text-muted);
  border: 1px dashed var(--color-border-strong);
  border-radius: var(--radius-md);
  background: var(--color-surface-subtle);
  text-align: center;
}

.shape-note,
.source-note {
  margin: 9px 0 0;
  color: var(--color-text-soft);
  font-size: 12px;
}

.summary-panel dl {
  display: grid;
  margin: 0;
  gap: 0;
}

.summary-panel dl div {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  padding: 9px 0;
  gap: 12px;
  border-top: 1px solid var(--color-border);
}

.summary-panel dt {
  color: var(--color-text-muted);
  font-size: 12px;
}

.summary-panel dd {
  margin: 0;
  color: var(--color-text);
  font-size: 14px;
  font-variant-numeric: tabular-nums;
  font-weight: 650;
  text-align: right;
}

.detail-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 16px;
  gap: 20px;
}

.detail-actions h2 {
  margin-bottom: 5px;
}

.detail-actions p {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13px;
  line-height: 1.65;
}

.danger-button {
  flex: 0 0 auto;
  padding: 9px 13px;
  color: var(--color-danger);
  border: 1px solid #d9a5a5;
  border-radius: var(--radius-sm);
  background: var(--color-surface);
  cursor: pointer;
  font-size: 13px;
  font-weight: 650;
}

.danger-button:hover:not(:disabled) {
  border-color: var(--color-danger);
  background: var(--color-danger-soft);
}

.danger-button:disabled {
  cursor: wait;
  opacity: 0.6;
}

@media (max-width: 760px) {
  .exercise-detail-page {
    width: calc(100% - 20px);
    padding-top: 20px;
  }

  .page-heading,
  .detail-actions {
    align-items: flex-start;
    flex-direction: column;
  }

  .detail-grid {
    grid-template-columns: 1fr;
  }

  .shape-wrap {
    height: 280px;
  }
}
</style>
