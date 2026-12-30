<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { doAction, note, tab } from '@/components/editor/editor'

const props = defineProps<{
  modelValue: string
  saving?: boolean
  readonly?: boolean
}>()

const emit = defineEmits<{
  (e: 'update:modelValue', value: string): void
  (e: 'save'): void
}>()

const editor = ref<HTMLDivElement | null>(null)

function syncFromDom(): void {
  if (editor.value) emit('update:modelValue', editor.value.innerHTML)
}

function runFormat(command: string): void {
  if (props.readonly) return
  doAction(command)
  syncFromDom()
}

function insertLine(): void {
  if (!editor.value || props.readonly) return
  editor.value.focus()
  document.execCommand('insertHorizontalRule')
  syncFromDom()
}

function onKeydown(event: KeyboardEvent): void {
  if (props.readonly) return
  const ctrl = event.ctrlKey || event.metaKey
  if (ctrl && event.key.toLowerCase() === 's') {
    event.preventDefault()
    emit('save')
  } else if (ctrl && ['b', 'i', 'u', 'd'].includes(event.key.toLowerCase())) {
    event.preventDefault()
    const commands: Record<string, string> = {
      b: 'bold',
      i: 'italic',
      u: 'underline',
      d: 'strikeThrough'
    }
    runFormat(commands[event.key.toLowerCase()])
  } else if (ctrl && (event.key === '1' || event.key === '2')) {
    event.preventDefault()
    runFormat(event.key === '1' ? 'h1' : 'h2')
  } else if (ctrl && event.key.toLowerCase() === 'h') {
    insertLine()
  } else if (ctrl && event.key.toLowerCase() === 'o') {
    note(event)
    syncFromDom()
  } else if (event.key === 'Tab') {
    tab(event)
    syncFromDom()
  }
}

watch(
  () => props.modelValue,
  (value) => {
    if (editor.value && editor.value.innerHTML !== value) editor.value.innerHTML = value
  }
)

onMounted(() => {
  if (editor.value) editor.value.innerHTML = props.modelValue
})
</script>

<template>
  <section class="note-editor">
    <div class="note-toolbar" aria-label="便签编辑工具栏">
      <div class="note-toolbar__formats" :aria-disabled="readonly ? 'true' : undefined">
        <button type="button" title="加粗 (Ctrl/⌘ + B)" :disabled="readonly" @mousedown.prevent="runFormat('bold')">
          <strong>B</strong>
        </button>
        <button type="button" title="斜体 (Ctrl/⌘ + I)" :disabled="readonly" @mousedown.prevent="runFormat('italic')">
          <em>I</em>
        </button>
        <button type="button" title="下划线 (Ctrl/⌘ + U)" :disabled="readonly" @mousedown.prevent="runFormat('underline')">
          <span class="underline">U</span>
        </button>
        <button type="button" title="一级标题 (Ctrl/⌘ + 1)" :disabled="readonly" @mousedown.prevent="runFormat('h1')">
          H1
        </button>
        <button type="button" title="二级标题 (Ctrl/⌘ + 2)" :disabled="readonly" @mousedown.prevent="runFormat('h2')">
          H2
        </button>
        <button type="button" title="插入分割线 (Ctrl/⌘ + H)" :disabled="readonly" @mousedown.prevent="insertLine">
          —
        </button>
      </div>
      <button class="note-toolbar__save" type="button" :disabled="saving || readonly" @click="$emit('save')">
        {{ saving ? '正在保存…' : '保存文档' }}
      </button>
    </div>
    <div
      ref="editor"
      class="note-editor__content"
      :contenteditable="readonly ? 'false' : 'true'"
      role="textbox"
      aria-multiline="true"
      aria-label="便签正文"
      :aria-readonly="readonly ? 'true' : 'false'"
      data-placeholder="在这里记录想法、计划或资料……"
      spellcheck="false"
      @input="syncFromDom"
      @keydown="onKeydown"
    ></div>
    <p class="note-editor__shortcuts">
      快捷键：Ctrl/⌘ + B 加粗，I 斜体，U 下划线，D 删除线，1/2 标题，H 分割线，O 引用。
    </p>
  </section>
</template>

<style scoped>
.note-editor {
  overflow: hidden;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-note-surface);
  box-shadow: var(--shadow-sm);
}

.note-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 12px;
  border-bottom: 1px solid var(--color-border);
  background: var(--color-note-toolbar);
  gap: 12px;
}

.note-toolbar__formats {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.note-toolbar button {
  min-width: 32px;
  height: 30px;
  padding: 0 8px;
  color: var(--color-text-muted);
  border: 0;
  border-radius: 6px;
  background: transparent;
  cursor: pointer;
  font-size: 13px;
}

.note-toolbar button:hover:not(:disabled) {
  color: var(--color-text);
  background: rgba(255, 255, 255, 0.72);
}

.note-toolbar button:disabled {
  cursor: wait;
  opacity: 0.6;
}

.note-toolbar__save {
  color: var(--color-accent-strong) !important;
  font-weight: 650;
  white-space: nowrap;
}

.underline {
  text-decoration: underline;
}

.note-editor__content {
  min-height: 440px;
  padding: 26px 30px;
  outline: none;
  font-size: 16px;
  line-height: 1.85;
}

.note-editor__content[contenteditable='false'] {
  cursor: default;
}

.note-editor__content:empty::before {
  color: var(--color-text-soft);
  content: attr(data-placeholder);
  pointer-events: none;
}

.note-editor__content:focus {
  box-shadow: inset 0 0 0 2px rgba(40, 107, 101, 0.13);
}

.note-editor__content :deep(h1) {
  margin: 0.9em 0 0.45em;
  font-size: 1.75em;
  letter-spacing: -0.025em;
  line-height: 1.3;
}

.note-editor__content :deep(h2) {
  margin: 1em 0 0.4em;
  font-size: 1.3em;
  line-height: 1.35;
}

.note-editor__content :deep(p) {
  margin: 0.65em 0;
}

.note-editor__content :deep(blockquote) {
  margin: 1em 0;
  padding: 8px 14px;
  color: var(--color-text-muted);
  border-left: 3px solid var(--color-accent);
  background: var(--color-accent-soft);
}

.note-editor__content :deep(hr) {
  margin: 1.7em 0;
  border: 0;
  border-top: 1px solid var(--color-border);
}

.note-editor__shortcuts {
  margin: 0;
  padding: 10px 16px;
  color: var(--color-text-soft);
  border-top: 1px solid var(--color-border);
  background: var(--color-note-toolbar);
  font-size: 11px;
}

@media (max-width: 640px) {
  .note-toolbar {
    flex-wrap: wrap;
  }

  .note-editor__content {
    min-height: 360px;
    padding: 19px 17px;
  }

  .note-editor__shortcuts {
    display: none;
  }
}
</style>
