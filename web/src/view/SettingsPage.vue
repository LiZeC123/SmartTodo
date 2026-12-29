<script setup lang="ts">
import { onMounted, ref } from 'vue'
import UiButton from '@/components/ui/UiButton.vue'
import {
  clearWeatherSettings,
  fetchWeatherSettings,
  getSettingsErrorMessage,
  saveWeatherSettings
} from '@/features/settings/api'

const loading = ref(true)
const saving = ref(false)
const clearing = ref(false)
const enabled = ref(false)
const cityCode = ref('')
const apiKey = ref('')
const hasApiKey = ref(false)
const error = ref('')
const notice = ref('')

function validate(): string {
  const city = cityCode.value.trim()
  if (city && !/^\d{6}$/.test(city)) return '城市编码必须是 6 位数字 adcode'
  if (enabled.value && !city) return '启用天气功能前请填写城市编码'
  if (enabled.value && !hasApiKey.value && !apiKey.value.trim()) {
    return '启用天气功能前请填写高德 Web 服务 Key'
  }
  return ''
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const settings = await fetchWeatherSettings()
    enabled.value = settings.enabled
    cityCode.value = settings.cityCode
    hasApiKey.value = settings.hasApiKey
  } catch (cause) {
    error.value = getSettingsErrorMessage(cause)
  } finally {
    loading.value = false
  }
}

async function save(): Promise<void> {
  notice.value = ''
  error.value = validate()
  if (error.value || saving.value) return

  saving.value = true
  try {
    const settings = await saveWeatherSettings({
      enabled: enabled.value,
      cityCode: cityCode.value.trim(),
      apiKey: apiKey.value.trim() || undefined
    })
    enabled.value = settings.enabled
    cityCode.value = settings.cityCode
    hasApiKey.value = settings.hasApiKey
    apiKey.value = ''
    notice.value = '设置已保存'
  } catch (cause) {
    error.value = getSettingsErrorMessage(cause)
  } finally {
    saving.value = false
  }
}

async function clearAll(): Promise<void> {
  if (!window.confirm('确定清除天气设置吗？高德 Key 会被删除，天气功能将同时停用。')) return
  clearing.value = true
  notice.value = ''
  error.value = ''
  try {
    const settings = await clearWeatherSettings()
    enabled.value = settings.enabled
    cityCode.value = settings.cityCode
    hasApiKey.value = settings.hasApiKey
    apiKey.value = ''
    notice.value = '天气设置已清除'
  } catch (cause) {
    error.value = getSettingsErrorMessage(cause)
  } finally {
    clearing.value = false
  }
}

onMounted(() => {
  document.title = '设置'
  void load()
})
</script>

<template>
  <div class="settings-page">
    <header class="settings-heading">
      <h1>设置</h1>
      <p>天气信息按当前登录用户保存；启用后由服务端每天 08:00 注入一次。</p>
    </header>

    <section class="settings-card" aria-labelledby="weather-settings-title">
      <div class="settings-card__head">
        <div>
          <h2 id="weather-settings-title">天气信息</h2>
          <p>使用高德开放平台的 Web 服务 API Key，按城市 adcode 查询当天天气预报。</p>
        </div>
      </div>

      <p v-if="loading" class="settings-message">正在加载天气设置…</p>

      <form v-else class="settings-form" @submit.prevent="save">
        <label class="settings-switch">
          <input v-model="enabled" type="checkbox" :disabled="saving" />
          <span>
            <strong>启用天气信息注入</strong>
            <small>启用后，每天 08:00 获取一次当天天气并写入事件日志。</small>
          </span>
        </label>

        <div class="settings-field">
          <label for="weather-api-key">高德 Web 服务 API Key</label>
          <input
            id="weather-api-key"
            v-model="apiKey"
            type="password"
            autocomplete="new-password"
            spellcheck="false"
            :disabled="saving"
            :placeholder="hasApiKey ? '已配置（不可查看），输入新 Key 可替换' : '请输入高德 Web 服务 API Key'"
          />
          <p class="settings-hint">
            {{ hasApiKey ? 'Key 已配置且只写：保存后不会再显示在页面或接口中。' : 'Key 仅保存在服务端，保存后不会回显。' }}
            请使用「Web服务」类型的 Key，而不是 Web 端（JS）Key。
          </p>
        </div>

        <div class="settings-field">
          <label for="weather-city-code">城市编码（adcode）</label>
          <input
            id="weather-city-code"
            v-model="cityCode"
            type="text"
            inputmode="numeric"
            maxlength="6"
            autocomplete="off"
            :disabled="saving"
            placeholder="例如：110101"
          />
          <p class="settings-hint">
            填写 6 位城市编码，不填城市名称。
            <a href="https://lbs.amap.com/api/webservice/download" target="_blank" rel="noreferrer">
              查询高德城市编码表
            </a>
            <a href="https://lbs.amap.com/api/webservice/guide/api-advanced/weatherinfo" target="_blank" rel="noreferrer">
              查看天气 API 文档
            </a>
          </p>
        </div>

        <p v-if="error" class="settings-message settings-message--error" role="alert">{{ error }}</p>
        <p v-if="notice" class="settings-message settings-message--success" role="status">{{ notice }}</p>

        <div class="settings-actions">
          <UiButton type="submit" variant="primary" :disabled="saving">
            {{ saving ? '正在保存…' : '保存设置' }}
          </UiButton>
          <UiButton
            type="button"
            variant="ghost"
            :disabled="saving || clearing"
            @click="clearAll"
          >
            {{ clearing ? '正在清除…' : '清除配置并停用' }}
          </UiButton>
        </div>
      </form>

      <div class="settings-debug">
        <h3>测试天气拉取</h3>
        <p>
          在私人助理页面输入 <code>/debug_weather</code>，会完整执行一次高德天气拉取并返回数据。
          该指令只用于调试，不写入事件日志，也不会写入助理对话历史。
        </p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.settings-page {
  width: min(760px, calc(100% - 32px));
  margin: 0 auto;
  padding: 30px 0 40px;
}

.settings-heading h1 {
  margin: 0 0 8px;
  font-size: clamp(25px, 3vw, 32px);
  letter-spacing: -0.03em;
}

.settings-heading p {
  margin: 0 0 22px;
  color: var(--color-text-muted);
}

.settings-card {
  padding: 22px;
  border: 1px solid var(--color-border);
  border-radius: var(--radius-lg);
  background: var(--color-surface);
  box-shadow: var(--shadow-sm);
}

.settings-card__head {
  display: flex;
  align-items: flex-start;
  padding-bottom: 16px;
  border-bottom: 1px solid var(--color-border);
}

.settings-card__head h2 {
  margin: 0 0 6px;
  font-size: 20px;
}

.settings-card__head p {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 14px;
}

.settings-form {
  display: grid;
  padding-top: 18px;
  gap: 18px;
}

.settings-switch {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  cursor: pointer;
}

.settings-switch input {
  width: 18px;
  height: 18px;
  margin-top: 2px;
  accent-color: var(--color-accent);
}

.settings-switch span {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.settings-switch small {
  color: var(--color-text-muted);
  font-size: 13px;
}

.settings-field {
  display: grid;
  gap: 6px;
}

.settings-field label {
  color: var(--color-text);
  font-size: 14px;
  font-weight: 650;
}

.settings-field input {
  width: 100%;
  padding: 10px 12px;
  color: var(--color-text);
  border: 1px solid var(--color-border-strong);
  border-radius: var(--radius-sm);
  background: var(--color-surface);
  font-family: inherit;
  font-size: 15px;
}

.settings-field input:focus {
  border-color: var(--color-accent);
  outline: none;
}

.settings-hint {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 1.7;
}

.settings-hint a {
  margin-left: 8px;
  color: var(--color-accent-strong);
}

.settings-message {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13px;
}

.settings-message--error {
  color: var(--color-danger);
}

.settings-message--success {
  color: var(--color-accent-strong);
}

.settings-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.settings-debug {
  margin-top: 22px;
  padding-top: 16px;
  border-top: 1px solid var(--color-border);
}

.settings-debug h3 {
  margin: 0 0 6px;
  font-size: 14px;
}

.settings-debug p {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13px;
  line-height: 1.8;
}

.settings-debug code {
  padding: 1px 5px;
  border-radius: 4px;
  background: var(--color-surface-strong);
  color: var(--color-text);
}

@media (max-width: 560px) {
  .settings-page {
    width: calc(100% - 20px);
    padding-top: 18px;
  }

  .settings-card {
    padding: 16px;
  }

  .settings-card__head {
    flex-direction: column;
  }
}
</style>
