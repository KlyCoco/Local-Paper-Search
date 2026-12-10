import { forceCollide, forceRadial } from 'd3-force-3d';
import { sceneConfig } from './universeConfig.js';

export function seedFor(text) {
  let hash = 2166136261;
  for (const symbol of text) {
    hash = Math.imul(hash ^ symbol.codePointAt(0), 16777619);
  }
  return (hash >>> 0) / 4294967296;
}

function seededPosition(id, radius) {
  const height = 2 * seedFor('latitude/' + id) - 1;
  const angle = Math.PI * 2 * seedFor('longitude/' + id);
  const width = Math.sqrt(1 - height * height);
  return {
    x: radius * width * Math.cos(angle),
    y: radius * height,
    z: radius * width * Math.sin(angle)
  };
}

// Require repeated co-occurrence before showing a spatial cluster.
function detectCommunities(nodes, links) {
  const parent = new Map(nodes.map(node => [node.id, node.id]));
  const find = id => {
    while (id !== parent.get(id)) id = parent.get(id);
    return id;
  };
  for (const link of links) {
    if (link.count >= 2 && link.strength >= 0.2) {
      parent.set(find(link.target), find(link.source));
    }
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
  const tied = snapshot.nodes.filter(node => node.count === highest).length;
  const nextHighest = snapshot.nodes.find(node => node.count < highest)?.count;
  const nodes = snapshot.nodes.map(item => {
    const core = item.count === highest;
    const inner = !core && (item.count > 1 || item.count === nextHighest && snapshot.nodes.length < 12);
    const layer = core ? 'core' : inner ? 'inner' : 'outer';
    const variation = seedFor('radius/' + item.id);
    const coreSpread = Math.min(118, 38 + Math.cbrt(tied) * 16);
    const radius = core ? (tied === 1 ? 12 : coreSpread * (0.58 + 0.42 * variation))
      : inner ? 102 + 48 * variation : 149 + (sceneConfig.radius - 149) * variation;
    const size = 2.35 + 6.5 * Math.sqrt((item.count - 1) / Math.max(1, highest - 1));
    const old = oldNodes.get(item.id);
    const position = old && Number.isFinite(old.x) && Number.isFinite(old.y) && Number.isFinite(old.z)
      ? { x: old.x, y: old.y, z: old.z } : seededPosition(item.id, radius);
    return { ...item, ...position, radius, size, layer, anchor: anchors.get(item.id) };
  });

  const links = snapshot.links.map(link => {
    const orientation = seedFor(link.source + '/' + link.target);
    return {
      ...link, curvature: (0.14 + 0.21 * orientation) * (orientation > 0.5 ? -1 : 1),
      rotation: Math.PI * orientation * 2
    };
  });
  return { nodes, links };
}

export function configureForces(graph) {
  graph.d3Force('center', null);
  graph.d3Force('charge').strength(-23).distanceMax(260);
  graph.d3Force('link')
    .distance(link => 75 + (1 - link.strength) * 76)
    .strength(link => 0.023 + 0.078 * link.strength);
  graph.d3Force('radial', forceRadial(node => node.radius).strength(0.36));
  graph.d3Force('collision', forceCollide(node => node.size + 5).strength(0.8).iterations(2));
  let nodes = [];
  const community = alpha => {
    for (const node of nodes) {
      if (!node.anchor || node.layer === 'core') continue;
      const influence = alpha * 0.015;
      node.vx += (node.radius * node.anchor.x - node.x) * influence;
      node.vy += (node.radius * node.anchor.y - node.y) * influence;
      node.vz += (node.radius * node.anchor.z - node.z) * influence;
    }
  };
  community.initialize = values => { nodes = values; };
  graph.d3Force('community', community);
}
