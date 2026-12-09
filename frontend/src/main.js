import { createApp } from 'vue';
import App from './App.vue';
import router from './router.js';
import './styles/search-tokens.css';
import './styles/app.css';

createApp(App).use(router).mount('#app');
