import { createApp } from 'vue'

import App from './App.vue'
import router from './router'
import axios from 'axios'
import './styles/tokens.css'
import './styles/base.css'
import './styles/clocks.css'

// axios相关配置
axios.defaults.baseURL = '/api'
axios.defaults.timeout = 30_000

axios.interceptors.response.use(
  (res) => {
    return res
  },
  async (error) => {
    if (error.response?.status === 401) {
      if (router.currentRoute.value.path !== '/login') {
        await router.push({ path: '/login' })
      }
    } else {
      console.log('返回错误代码:', error.response?.status)
    }
    return Promise.reject(error)
  }
)

const app = createApp(App)

app.use(router)
app.mount('#app')
