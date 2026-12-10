<template>
  <div v-show="open" class="lw lw-drawer" role="presentation">
    <div class="lw-drawer__backdrop" aria-hidden="true" @click="close" />
    <section
      ref="panel"
      class="lw-drawer__panel"
      :style="{ '--lw-drawer-width': typeof width === 'number' ? `${width}px` : width }"
      role="dialog"
      aria-modal="true"
      :aria-labelledby="headingId"
      tabindex="-1"
    >
      <header class="lw-drawer__head">
        <div>
          <h2 :id="headingId">{{ title }}</h2>
          <p v-if="subtitle">{{ subtitle }}</p>
        </div>
        <button type="button" class="lw-btn lw-btn--ghost lw-btn--icon" aria-label="关闭面板" @click="close">
          <LwIcon name="x" :size="17" />
        </button>
      </header>
      <div class="lw-drawer__body">
        <slot />
      </div>
      <footer v-if="$slots.footer" class="lw-drawer__foot">
        <slot name="footer" />
      </footer>
    </section>
  </div>
</template>

<script setup>
import { nextTick, onBeforeUnmount, ref, watch } from 'vue';
import LwIcon from './LwIcon.vue';

let drawerSequence = 0;

const props = defineProps({
  open: Boolean,
  title: { type: String, required: true },
  subtitle: { type: String, default: '' },
  width: { type: [Number, String], default: 620 }
});
const emit = defineEmits(['update:open', 'close']);
const panel = ref(null);
const headingId = `lw-drawer-title-${++drawerSequence}`;
let returnFocus = null;

function close() {
  emit('update:open', false);
  emit('close');
}

function onKeydown(event) {
  if (event.key === 'Escape') {
    event.preventDefault();
    close();
  }
}

watch(() => props.open, async (open) => {
  if (open) {
    returnFocus = document.activeElement;
    await nextTick();
    panel.value?.focus();
    window.addEventListener('keydown', onKeydown);
  } else {
    window.removeEventListener('keydown', onKeydown);
    if (returnFocus && typeof returnFocus.focus === 'function') returnFocus.focus();
    returnFocus = null;
  }
});

onBeforeUnmount(() => window.removeEventListener('keydown', onKeydown));
</script>
