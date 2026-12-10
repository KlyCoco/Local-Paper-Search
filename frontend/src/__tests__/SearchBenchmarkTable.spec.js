import { afterEach, describe, expect, it, vi } from 'vitest';
import { flushPromises, mount } from '@vue/test-utils';
import SearchBenchmarkTable from '../components/SearchBenchmarkTable.vue';
import {
  BENCHMARK_FIXTURE_ANOMALIES,
  BENCHMARK_FIXTURE_ERROR,
  BENCHMARK_FIXTURE_SUCCESS
} from '../fixtures/benchmarkFixtures.js';
import { ApiError } from '../api/client.js';

describe('SearchBenchmarkTable.vue', () => {
  // ResearchChart loads ECharts asynchronously and needs the mounted DOM until it settles.
  afterEach(() => vi.dynamicImportSettled());

  it('runs benchmark once, blocks duplicate submissions while running, and renders summary + 6-column table', async () => {
    let resolveBench;
    const runBenchmarkApi = vi.fn(
      () =>
        new Promise((resolve) => {
          resolveBench = resolve;
        })
    );

    const wrapper = mount(SearchBenchmarkTable, { props: { runBenchmarkApi } });
    const runBtn = wrapper.find('[data-test="benchmark-run-btn"]');

    expect(wrapper.find('[data-test="benchmark-idle"]').exists()).toBe(true);

    // Click twice rapidly -> must only invoke API once
    await runBtn.trigger('click');
    await runBtn.trigger('click');
    expect(runBenchmarkApi).toHaveBeenCalledTimes(1);
    expect(runBtn.attributes('disabled')).toBeDefined();
    expect(wrapper.find('[data-test="benchmark-running"]').exists()).toBe(true);

    resolveBench(BENCHMARK_FIXTURE_SUCCESS);
    await flushPromises();

    expect(runBtn.attributes('disabled')).toBeUndefined();
    expect(wrapper.find('[data-test="benchmark-doc-count"]').text()).toContain('10,000');
    expect(wrapper.find('[data-test="benchmark-build-ms"]').text()).toContain('182.4 ms');
    expect(wrapper.find('[data-test="benchmark-consistency-summary"]').text()).toContain('全部一致 (4/4)');

    const rows = wrapper.findAll('[data-test="benchmark-row"]');
    expect(rows).toHaveLength(4);
    expect(rows[0].text()).toContain('队列');
    expect(rows[0].text()).toContain('19.63x');
    expect(wrapper.emitted('completed')?.[0]?.[0]).toEqual(BENCHMARK_FIXTURE_SUCCESS);
  });

  it('displays explicit reasons when same_ids is false or speedup is null', async () => {
    const runBenchmarkApi = vi.fn().mockResolvedValue(BENCHMARK_FIXTURE_ANOMALIES);
    const wrapper = mount(SearchBenchmarkTable, { props: { runBenchmarkApi } });

    await wrapper.find('[data-test="benchmark-run-btn"]').trigger('click');
    await flushPromises();

    expect(wrapper.find('[data-test="benchmark-consistency-summary"]').text()).toContain('存在差异 (1/2)');
    const rows = wrapper.findAll('[data-test="benchmark-row"]');
    expect(rows[0].find('[data-test="benchmark-same-ids"]').text()).toBe('不一致');
    expect(rows[0].find('[data-test="benchmark-speedup"]').text()).toContain('集合不一致');
    expect(rows[1].find('[data-test="benchmark-same-ids"]').text()).toBe('一致');
    expect(rows[1].find('[data-test="benchmark-speedup"]').text()).toContain('索引耗时为 0');
  });

  it('shows error banner and allows retrying after failure', async () => {
    const runBenchmarkApi = vi
      .fn()
      .mockRejectedValueOnce(new ApiError(BENCHMARK_FIXTURE_ERROR))
      .mockResolvedValueOnce(BENCHMARK_FIXTURE_SUCCESS);

    const wrapper = mount(SearchBenchmarkTable, { props: { runBenchmarkApi } });
    await wrapper.find('[data-test="benchmark-run-btn"]').trigger('click');
    await flushPromises();

    expect(wrapper.find('[data-test="benchmark-error"]').text()).toContain('性能对比实验执行失败');

    await wrapper.find('[data-test="benchmark-retry"]').trigger('click');
    await flushPromises();

    expect(runBenchmarkApi).toHaveBeenCalledTimes(2);
    expect(wrapper.find('[data-test="benchmark-result"]').exists()).toBe(true);
  });
});
