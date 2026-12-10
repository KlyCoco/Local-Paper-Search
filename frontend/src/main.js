import { createApp } from 'vue';
import App from './App.vue';
import router from './router.js';
import './styles/search-tokens.css';
import './styles/app.css';
import './styles/library-ui.css';

createApp(App).use(router).mount('#app');
