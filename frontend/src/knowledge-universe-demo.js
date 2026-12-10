import { createApp } from 'vue';
import { createRouter } from 'vue-router';
import App from './App.vue';
import libraryRouter from './router.js';
import './styles/search-tokens.css';
import './styles/app.css';

const router = createRouter({
  ...libraryRouter.options,
  routes: [
    ...libraryRouter.options.routes,
    {
      path: '/knowledge-universe.html',
      name: 'knowledge-universe-demo',
      component: () => import('./components/KnowledgeUniverse/KnowledgeUniverse.vue')
    }
  ]
});

createApp(App).use(router).mount('#app');
