import { describe, expect, it } from 'vitest';
import { buildLayout } from '../components/KnowledgeUniverse/universeLayout.js';

const node = (id, count) => ({ id, label: id, count });
const radius = ({ x, y, z }) => Math.hypot(x, y, z);

describe('knowledge universe layout', () => {
  it('places tied high-frequency keywords at equal sizes in a shared 3D core', () => {
    const snapshot = {
      core_frequency: 8,
      nodes: [node('a', 8), node('b', 8), node('c', 3), node('d', 1), node('e', 1)],
      links: [{ source: 'a', target: 'b', count: 2, strength: 2 / 14 }]
    };
    const layout = buildLayout(snapshot);
    const [a, b, c, d, e] = layout.nodes;
    expect([a.layer, b.layer, c.layer, d.layer, e.layer]).toEqual(['core', 'core', 'inner', 'outer', 'outer']);
    expect(a.size).toBe(b.size);
    expect(a.size).toBeGreaterThan(c.size);
    expect(c.size).toBeGreaterThan(d.size);
    expect(Math.max(radius(a), radius(b))).toBeLessThan(radius(c));
    expect(radius(c)).toBeLessThan(Math.min(radius(d), radius(e)));
    expect(new Set(layout.nodes.map(item => item.z)).size).toBe(5);
    expect(layout.links).toHaveLength(1);
    expect(layout.links[0]).toMatchObject({ source: 'a', target: 'b', count: 2 });
    expect(Math.abs(layout.links[0].curvature)).toBeGreaterThan(0);
  });

  it('preserves existing settled coordinates and builds only supported communities on refresh', () => {
    const before = {
      core_frequency: 3,
      nodes: [node('a', 3), node('b', 2), node('c', 2)],
      links: [{ source: 'a', target: 'b', count: 1, strength: 0.25 }]
    };
    const first = buildLayout(before);
    expect(first.nodes.every(item => item.anchor === undefined)).toBe(true);
    Object.assign(first.nodes[1], { x: 7, y: -25, z: 60 });
    const grown = buildLayout({
      core_frequency: 4,
      nodes: [...before.nodes.map(item => node(item.id, item.count + 1)), node('d', 1)],
      links: [
        { source: 'a', target: 'b', count: 2, strength: 0.4 },
        { source: 'b', target: 'c', count: 2, strength: 0.5 }
      ]
    }, first.nodes);
    expect(grown.nodes[1]).toMatchObject({ x: 7, y: -25, z: 60, count: 3 });
    expect(grown.nodes[0].anchor).toBe(grown.nodes[2].anchor);
    expect(grown.nodes[3].anchor).toBeUndefined();
  });
});
