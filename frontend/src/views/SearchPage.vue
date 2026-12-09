<template>
  <SearchView auto-search intercept-preview @open-detail="openDetail" @open-preview="openPreview" />
</template>

<script setup>
import { useRouter } from 'vue-router';
import SearchView from './SearchView.vue';

const router = useRouter();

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
