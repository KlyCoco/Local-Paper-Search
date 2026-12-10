<template>
  <div class="library-app ps-scope">
    <header class="library-header">
      <div class="library-header__inner">
        <RouterLink class="library-brand" :to="{ name: 'search' }">
          <span class="library-brand__mark" aria-hidden="true">文</span>
          本地文献库
        </RouterLink>
        <nav class="library-nav" aria-label="主导航">
          <RouterLink :to="{ name: 'search' }" :class="{ 'library-nav__active': $route.name === 'paper' }">文献检索</RouterLink>
          <RouterLink :to="{ name: 'library' }">文献管理</RouterLink>
          <RouterLink :to="{ name: 'recommendations' }">RSS 推荐</RouterLink>
          <RouterLink :to="{ name: 'stats' }" :class="{ 'library-nav__active': $route.name === 'universe' }">统计分析</RouterLink>
        </nav>
      </div>
    </header>
    <main class="library-main">
      <RouterView v-slot="{ Component }">
        <KeepAlive include="SearchPage">
          <component :is="Component" />
        </KeepAlive>
      </RouterView>
    </main>
  </div>
</template>
