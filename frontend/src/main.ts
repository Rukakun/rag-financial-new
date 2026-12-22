import { createApp } from 'vue'
import { createPinia } from 'pinia'
import 'element-plus/es/components/button/style/css'
import './styles/base.css'
import './styles/workspace.css'
import './styles/knowledge.css'
import App from './App.vue'
import { router } from './router'

createApp(App).use(createPinia()).use(router).mount('#app')
