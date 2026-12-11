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

// The universe is an orbital disk rather than a shell: keywords orbit the core in a
// broad plane, with only a gentle vertical scatter to keep real depth.
function diskPosition(id, radius, thickness) {
  const angle = Math.PI * 2 * seedFor('longitude/' + id);
  return {
    x: Math.cos(angle) * radius,
    y: (seedFor('latitude/' + id) * 2 - 1) * thickness,
    z: Math.sin(angle) * radius
  };
}

function corePosition(id, items) {
  const angle = Math.PI * 2 * seedFor('longitude/' + id);
  const height = seedFor('latitude/' + id) * 2 - 1;
  const orbit = 9 + 9 * seedFor('radius/' + id);
  const width = Math.sqrt(Math.max(0, 1 - height * height));
  return {
    x: width * Math.cos(angle) * orbit,
    y: height * orbit,
    z: width * Math.sin(angle) * orbit
  };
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
    const anchor = diskPosition(ids.slice().sort()[0], 1, 0);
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

  for (const [index, item] of snapshot.nodes.entries()) {
    const layer = item.count === highest && (highest > 1 || index === 0) ? 'core'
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
      const reach = layer === 'core' ? inner : outer;
      const radius = layer === 'core' ? (items.length === 1 ? 0 : 9 + 9 * variation)
        : inner + (reach - inner) * Math.sqrt(variation);
      const size = layer === 'core' ? 20.5 + 1.8 * Math.sqrt(coverage)
        : layer === 'inner' ? 9.6 + 3.4 * Math.sqrt(coverage) + variation * 0.9
        : 3.5 + 3.5 * Math.sqrt(coverage) + variation * 0.8;
      const old = oldNodes.get(item.id);
      let position;
      if (old && [old.x, old.y, old.z].every(Number.isFinite)) {
        position = { x: old.x, y: old.y, z: old.z };
      } else if (layer === 'core') {
        position = items.length === 1 && index === 0 ? { x: 0, y: 0, z: 0 } : corePosition(item.id, items);
      } else if (layer === 'inner') {
        const angle = spin + Math.PI * 2 * index / items.length + (seedFor('jitter/' + item.id) - 0.5) * 0.9;
        const thickness = 6 + radius * 0.055;
        position = {
          x: Math.cos(angle) * radius,
          y: (seedFor('height/' + item.id) * 2 - 1) * thickness,
          z: Math.sin(angle) * radius
        };
      } else {
        const angle = spin + index * goldenAngle + (seedFor('jitter/' + item.id) - 0.5) * 0.32;
        const thickness = 15 + radius * 0.078;
        position = {
          x: Math.cos(angle) * radius,
          y: (seedFor('height/' + item.id) + seedFor('height2/' + item.id) - 1) * thickness,
          z: Math.sin(angle) * radius
        };
      }
      nodes.push({ ...item, ...position, radius, size, layer, coverage, anchor: anchors.get(item.id) });
    }
  }
  const degree = new Map();
  for (const link of snapshot.links) {
    degree.set(link.source, (degree.get(link.source) ?? 0) + link.count);
    degree.set(link.target, (degree.get(link.target) ?? 0) + link.count);
  }
  nodes.forEach(node => { node.degree = degree.get(node.id) ?? 0; });
  const rank = new Map(snapshot.nodes.map((node, index) => [node.id, index]));
  nodes.sort((a, b) => rank.get(a.id) - rank.get(b.id));

  const links = snapshot.links.map(link => {
    const orientation = seedFor(link.source + '/' + link.target);
    return {
      ...link,
      curvature: (0.16 + 0.2 * orientation) * (orientation > 0.5 ? -1 : 1),
      rotation: Math.PI * orientation * 2
    };
  });
  return { nodes, links };
}

export function configureForces(graph) {
  graph.d3Force('center', null);
  graph.d3Force('charge').strength(-24).distanceMax(210);
  graph.d3Force('link')
    .distance(link => 94 + (1 - link.strength) * 88)
    .strength(link => (link.count > 1 ? 0.023 : 0.006) + 0.016 * link.strength);
  graph.d3Force('radial', forceRadial(node => node.radius).strength(0.79));
  graph.d3Force('collision', forceCollide(node => node.size + 7).strength(0.9).iterations(2));
  let nodes = [];
  const community = alpha => {
    for (const node of nodes) {
      if (!node.anchor || node.layer === 'core') continue;
      const influence = alpha * 0.009;
      node.vx += (node.radius * node.anchor.x - node.x) * influence;
      node.vz += (node.radius * node.anchor.z - node.z) * influence;
    }
  };
  community.initialize = values => { nodes = values; };
  graph.d3Force('community', community);
  // Keep the orbital plane thin: real depth comes from the star field, not from
  // randomly scattering the planets into a ball.
  const plane = alpha => {
    for (const node of nodes) {
      node.vy -= node.y * 0.055 * alpha;
    }
  };
  plane.initialize = values => { nodes = values; };
  graph.d3Force('plane', plane);
}
