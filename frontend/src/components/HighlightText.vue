<template>
  <span class="ps-highlight-text">
    <template v-for="(segment, index) in segments" :key="index">
      <mark v-if="segment.matched" :class="markClass">{{ segment.text }}</mark>
      <template v-else>{{ segment.text }}</template>
    </template>
  </span>
</template>

<script setup>
import { computed } from 'vue';
import { splitHighlightSegments } from '../utils/highlight.js';

const props = defineProps({
  text: {
    type: String,
    default: ''
  },
  terms: {
    type: Array,
    default: () => []
  },
  markClass: {
    type: String,
    default: 'ps-mark'
  }
});

const segments = computed(() => splitHighlightSegments(props.text, props.terms));
</script>
