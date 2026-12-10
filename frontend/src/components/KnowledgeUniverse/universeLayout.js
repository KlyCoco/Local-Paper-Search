import { forceCollide, forceRadial } from 'd3-force-3d';
import { sceneConfig } from './universeConfig.js';

const goldenAngle = Math.PI * (3 - Math.sqrt(5));

export function seedFor(text) {
  let hash = 2166136261;
  for (const symbol of text) {
    hash = Math.imul(hash ^ symbol.codePointAt(0), 16777619);
  }
  return (hash >>> 0) / 4294967296;
}

function sphericalPosition(height, angle, radius) {
  const width = Math.sqrt(1 - height * height);
  return {
    x: radius * width * Math.cos(angle),
    y: radius * height,
    z: radius * width * Math.sin(angle)
  };
}

function seededPosition(id, radius) {
  return sphericalPosition(
    2 * seedFor('latitude/' + id) - 1, Math.PI * 2 * seedFor('longitude/' + id), radius
  );
}

// Require repeated co-occurrence before applying a local directional attraction.
function detectCommunities(nodes, links) {
  const parent = new Map(nodes.map(node => [node.id, node.id]));
  const find = id => {
    while (id !== parent.get(id)) id = parent.get(id);
    return id;
  };
  for (const link of links) {
    if (link.count >= 2 && link.strength >= 0.2) parent.set(find(link.target), find(link.source));
  }
  const groups = new Map();
  for (const node of nodes) {
    const root = find(node.id);
    if (!groups.has(root)) groups.set(root, []);
    groups.get(root).push(node.id);
  }
  const anchors = new Map();
  for (const ids of groups.values()) {
    if (ids.length < 3) continue;
    const anchor = seededPosition(ids.slice().sort()[0], 1);
    for (const id of ids) anchors.set(id, anchor);
  }
  return anchors;
}

export function buildLayout(snapshot, previous = []) {
  const oldNodes = new Map(previous.map(node => [node.id, node]));
  const anchors = detectCommunities(snapshot.nodes, snapshot.links);
  const highest = snapshot.core_frequency;
  const nextHighest = snapshot.nodes.find(node => node.count < highest)?.count;
  const bands = { core: [], inner: [], outer: [] };

  for (const item of snapshot.nodes) {
    const layer = item.count === highest ? 'core'
      : item.count > 1 || (item.count === nextHighest && snapshot.nodes.length < 12) ? 'inner' : 'outer';
    bands[layer].push(item);
  }

  const nodes = [];
  for (const [layer, items] of Object.entries(bands)) {
    const [inner, outer] = sceneConfig.radiusBands[layer];
    const order = [...items].sort((a, b) => seedFor('direction/' + a.id) - seedFor('direction/' + b.id));
    const spin = seedFor(layer) * 2 * Math.PI;
    for (const [index, item] of order.entries()) {
      const coverage = (item.count - 1) / Math.max(1, highest - 1);
      const variation = seedFor('radius/' + item.id);
      const reach = layer === 'core' ? Math.min(outer, 26 + 17 * Math.cbrt(items.length)) : outer;
      const radius = layer === 'core' && items.length === 1 ? inner
        : inner + (reach - inner) * Math.cbrt(0.13 + 0.87 * variation);
      const size = (highest === 1 ? 5.1 : 2.75 + 10.2 * Math.sqrt(coverage));
      const old = oldNodes.get(item.id);
      const position = old && [old.x, old.y, old.z].every(Number.isFinite)
        ? { x: old.x, y: old.y, z: old.z }
        : previous.length ? seededPosition(item.id, radius)
        : sphericalPosition(1 - (2 * index + 1) / items.length, spin + index * goldenAngle, radius);
      nodes.push({ ...item, ...position, radius, size, layer, anchor: anchors.get(item.id) });
    }
  }
  const rank = new Map(snapshot.nodes.map((node, index) => [node.id, index]));
  nodes.sort((a, b) => rank.get(a.id) - rank.get(b.id));

  const links = snapshot.links.map(link => {
    const orientation = seedFor(link.source + '/' + link.target);
    return {
      ...link,
      curvature: (0.19 + 0.18 * orientation) * (orientation > 0.5 ? -1 : 1),
      rotation: Math.PI * orientation * 2
    };
  });
  return { nodes, links };
}

export function configureForces(graph) {
  graph.d3Force('center', null);
  graph.d3Force('charge').strength(-29).distanceMax(165);
  graph.d3Force('link')
    .distance(link => 111 + (1 - link.strength) * 105)
    .strength(link => (link.count > 1 ? 0.029 : 0.009) + 0.029 * link.strength);
  graph.d3Force('radial', forceRadial(node => node.radius).strength(0.73));
  graph.d3Force('collision', forceCollide(node => node.size + 7.5).strength(0.9).iterations(2));
  let nodes = [];
  const community = alpha => {
    for (const node of nodes) {
      if (!node.anchor || node.layer === 'core') continue;
      const influence = alpha * 0.012;
      node.vx += (node.radius * node.anchor.x - node.x) * influence;
      node.vy += (node.radius * node.anchor.y - node.y) * influence;
      node.vz += (node.radius * node.anchor.z - node.z) * influence;
    }
  };
  community.initialize = values => { nodes = values; };
  graph.d3Force('community', community);
}
