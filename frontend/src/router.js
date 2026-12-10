import { createRouter, createWebHistory } from 'vue-router';
import SearchPage from './views/SearchPage.vue';

export default createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes: [
    { path: '/', redirect: { name: 'search' } },
    { path: '/search', name: 'search', component: SearchPage },
    { path: '/papers/:paperId(\\d+)', name: 'paper', component: () => import('./views/PaperDetail.vue'), props: true },
    { path: '/stats', name: 'stats', component: () => import('./views/StatsView.vue') },
    { path: '/universe', name: 'universe', component: () => import('./components/KnowledgeUniverse/KnowledgeUniverse.vue') },
    { path: '/recommendations', name: 'recommendations', component: () => import('./views/RecommendationsView.vue') },
    { path: '/library', name: 'library', component: () => import('./views/LibraryView.vue') },
    { path: '/trash', name: 'trash', component: () => import('./views/TrashView.vue') },
    { path: '/playground', name: 'playground', component: () => import('./views/SearchPlayground.vue') },
    { path: '/:pathMatch(.*)*', redirect: { name: 'search' } }
  ],
  scrollBehavior(to, from, savedPosition) {
    if (to.name === from.name && to.params.paperId === from.params.paperId) return false;
    return savedPosition || { top: 0 };
  }
});
