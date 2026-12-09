<template>
  <SearchView ref="searchView" auto-search intercept-preview @open-detail="openDetail" @open-preview="openPreview" />
</template>

<script setup>
import { onActivated, ref } from 'vue';
import { useRouter } from 'vue-router';
import SearchView from './SearchView.vue';

const router = useRouter();
const searchView = ref(null);
let visited = false;

onActivated(() => {
  if (visited) searchView.value?.executeSearch();
  visited = true;
});

function openDetail(hit) {
  router.push({ name: 'paper', params: { paperId: hit.paper_id } });
}

function openPreview(hit) {
  router.push({
    name: 'paper',
    params: { paperId: hit.paper_id },
    query: { preview: hit.preview_url, kind: hit.location?.kind }
  });
}
</script>
