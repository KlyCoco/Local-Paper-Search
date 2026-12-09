import { describe, expect, it } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import SearchPlayground from '../views/SearchPlayground.vue';

describe('SearchPlayground.vue', () => {
  it('mounts independently and switches across search, related, and benchmark tabs', async () => {
    const wrapper = mount(SearchPlayground);
    await flushPromises();

    expect(wrapper.find('[data-test="playground-source"]').exists()).toBe(true);

    // Switch to RelatedPapers tab
    await wrapper.find('[data-test="tab-related"]').trigger('click');
    await flushPromises();
    expect(wrapper.find('[data-test="related-loaded"]').exists()).toBe(true);

    // Switch to Benchmark tab
    await wrapper.find('[data-test="tab-benchmark"]').trigger('click');
    await flushPromises();
    expect(wrapper.find('[data-test="benchmark-idle"]').exists()).toBe(true);
  });
});
