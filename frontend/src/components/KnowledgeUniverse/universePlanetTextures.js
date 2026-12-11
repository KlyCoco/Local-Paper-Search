import { CanvasTexture, RepeatWrapping, SRGBColorSpace } from 'three';

// Equirectangular planet maps generated once at start-up. They are shared by every
// keyword planet, so the whole universe costs eight textures instead of a hundred.
const WIDTH = 384;
const HEIGHT = 192;

function hash(x, y, seed) {
  let h = Math.imul(x, 374761393) ^ Math.imul(y, 668265263) ^ Math.imul(seed, 69069);
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  h ^= h >>> 16;
  return (h >>> 0) / 4294967296;
}

// Value noise that wraps horizontally, so the map stays seamless around the globe.
function noise(x, y, period, seed) {
  const xi = Math.floor(x);
  const yi = Math.floor(y);
  const xf = x - xi;
  const yf = y - yi;
  const x0 = ((xi % period) + period) % period;
  const x1 = (x0 + 1) % period;
  const u = xf * xf * (3 - 2 * xf);
  const v = yf * yf * (3 - 2 * yf);
  const top = hash(x0, yi, seed) + (hash(x1, yi, seed) - hash(x0, yi, seed)) * u;
  const bottom = hash(x0, yi + 1, seed) + (hash(x1, yi + 1, seed) - hash(x0, yi + 1, seed)) * u;
  return top + (bottom - top) * v;
}

function fbm(u, v, base, octaves, seed) {
  let total = 0;
  let amplitude = 0.5;
  let norm = 0;
  for (let octave = 0; octave < octaves; octave++) {
    const period = base * 2 ** octave;
    total += amplitude * noise(u * period, v * period * 0.56, period, seed + octave * 131);
    norm += amplitude;
    amplitude *= 0.5;
  }
  return total / norm;
}

const clamp = value => value < 0 ? 0 : value > 1 ? 1 : value;
const smooth = (edge0, edge1, value) => {
  const t = clamp((value - edge0) / (edge1 - edge0));
  return t * t * (3 - 2 * t);
};
const mix = (a, b, t) => [a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t];
const shade = (color, factor) => [color[0] * factor, color[1] * factor, color[2] * factor];
const hex = value => [parseInt(value.slice(1, 3), 16), parseInt(value.slice(3, 5), 16), parseInt(value.slice(5, 7), 16)];

function canvas() {
  const element = document.createElement('canvas');
  element.width = WIDTH;
  element.height = HEIGHT;
  return element;
}

function paint(seed, pixel) {
  const element = canvas();
  const context = element.getContext('2d');
  const image = context.createImageData(WIDTH, HEIGHT);
  const data = image.data;
  for (let y = 0; y < HEIGHT; y++) {
    const v = (y + 0.5) / HEIGHT;
    const latitude = Math.abs(v * 2 - 1);
    for (let x = 0; x < WIDTH; x++) {
      const u = (x + 0.5) / WIDTH;
      const color = pixel(u, v, latitude);
      const index = (y * WIDTH + x) * 4;
      data[index] = clamp(color[0] / 255) * 255;
      data[index + 1] = clamp(color[1] / 255) * 255;
      data[index + 2] = clamp(color[2] / 255) * 255;
      data[index + 3] = 255;
    }
  }
  context.putImageData(image, 0, 0);
  return { element, context };
}

function crater(context, x, y, radius, strength, random) {
  const gradient = context.createRadialGradient(x, y, radius * 0.12, x, y, radius);
  gradient.addColorStop(0, `rgba(12, 9, 6, ${0.3 * strength})`);
  gradient.addColorStop(0.55, `rgba(20, 15, 10, ${0.12 * strength})`);
  gradient.addColorStop(0.82, `rgba(235, 222, 200, ${0.22 * strength})`);
  gradient.addColorStop(1, 'rgba(0, 0, 0, 0)');
  context.fillStyle = gradient;
  context.beginPath();
  context.arc(x, y, radius, 0, Math.PI * 2);
  context.fill();
  context.fillStyle = `rgba(10, 8, 6, ${0.16 * strength})`;
  context.beginPath();
  context.ellipse(x + radius * 0.18, y + radius * 0.22, radius * 0.44, radius * 0.32, random() * Math.PI, 0, Math.PI * 2);
  context.fill();
}

function seededRandom(seed) {
  let state = seed >>> 0;
  return () => {
    state = (Math.imul(state, 1664525) + 1013904223) >>> 0;
    return state / 4294967296;
  };
}

function terran(seed, palette, seaLevel, cloudAmount) {
  const { deep, shallow, coast, land, desert, mountain, snow } = palette;
  const { element, context } = paint(seed, (u, v, latitude) => {
    const warp = fbm(u, v, 3, 4, seed + 41);
    const elevation = fbm(u, v, 5, 6, seed) * 0.72 + warp * 0.28;
    let color;
    if (elevation < seaLevel) {
      const depth = clamp((seaLevel - elevation) / seaLevel) ** 0.55;
      color = mix(shallow, deep, depth);
      const glint = smooth(0.68, 0.82, fbm(u + 0.2, v, 9, 3, seed + 77));
      color = mix(color, shade(shallow, 1.35), glint * 0.3);
    } else {
      const height = (elevation - seaLevel) / (1 - seaLevel);
      color = mix(coast, land, smooth(0, 0.24, height));
      const dry = smooth(0.4, 0.78, fbm(u + 0.4, v * 1.2, 4, 4, seed + 53));
      color = mix(color, desert, dry * 0.62);
      color = mix(color, mountain, smooth(0.52, 0.88, height));
      color = mix(color, snow, smooth(0.8, 0.97, height));
    }
    color = mix(color, snow, smooth(0.78, 0.96, latitude) * 0.9);
    const cloud = smooth(0.56, 0.78, fbm(u + 0.13, v * 0.92, 6, 5, seed + 29)) * cloudAmount;
    return mix(color, [246, 250, 255], cloud);
  });
  const random = seededRandom(seed + 991);
  for (let i = 0; i < 42; i++) {
    crater(context, random() * WIDTH, random() * HEIGHT, 1.2 + random() * 3.4, 0.35, random);
  }
  return element;
}

function gas(seed, palette, bands, stormStrength) {
  const [dark, mid, light, highlight] = palette.map(hex);
  const stormColor = mix(mid, dark, 0.35);
  return paint(seed, (u, v, latitude) => {
    const t = v * 2 - 1;
    const warp = (fbm(u, v, 2, 4, seed + 17) - 0.5) * 0.7;
    const wave = Math.sin(t * Math.PI * bands + warp * 5.2) * 0.5 + 0.5;
    const detail = fbm(u * 2.2, v * 8.5, 3, 5, seed + 5);
    let color = mix(dark, mid, smooth(0.08, 0.55, wave));
    color = mix(color, light, smooth(0.45, 0.82, wave));
    color = mix(color, highlight, smooth(0.78, 0.98, detail * wave));
    const storm = smooth(0.66, 0.88, fbm(u * 2.4 + 0.2, v * 4.2, 3, 5, seed + 61))
      * (0.35 + 0.65 * (1 - Math.abs(t)));
    color = mix(color, stormColor, storm * stormStrength);
    const ribbons = smooth(0.6, 0.94, fbm(u * 5, v * 19 + t * 2, 5, 4, seed + 89));
    color = mix(color, highlight, ribbons * 0.22);
    const polar = smooth(0.72, 1, Math.abs(t));
    return mix(color, shade(light, 0.55), polar * 0.55);
  }).element;
}

function ice(seed) {
  const deep = hex('#3f6f96');
  const mid = hex('#8fc6e6');
  const light = hex('#eefaff');
  return paint(seed, (u, v, latitude) => {
    const base = fbm(u, v, 5, 5, seed);
    const ridge = 1 - Math.abs(2 * fbm(u + 0.21, v, 7, 5, seed + 19) - 1);
    let color = mix(deep, mid, smooth(0.15, 0.7, base));
    color = mix(color, light, smooth(0.45, 0.9, base * 0.55 + ridge * 0.45));
    color = mix(color, deep, smooth(0.86, 0.99, ridge) * 0.62);
    color = mix(color, light, smooth(0.82, 0.99, latitude) * 0.8);
    return color;
  }).element;
}

function rocky(seed, palette, craters) {
  const dark = hex(palette.dark);
  const mid = hex(palette.mid);
  const light = hex(palette.light);
  const { element, context } = paint(seed, (u, v, latitude) => {
    const base = fbm(u, v, 6, 5, seed);
    const ridge = 1 - Math.abs(2 * fbm(u + 0.33, v, 8, 5, seed + 23) - 1);
    let color = mix(dark, mid, smooth(0.2, 0.62, base));
    color = mix(color, light, smooth(0.55, 0.9, base * 0.6 + ridge * 0.4));
    color = mix(color, dark, smooth(0.88, 0.99, ridge) * 0.55);
    color = mix(color, light, smooth(0.86, 0.99, latitude) * palette.ice);
    return color;
  });
  const random = seededRandom(seed + 313);
  for (let i = 0; i < craters; i++) {
    const radius = 1 + random() * random() * 9;
    crater(context, random() * WIDTH, random() * HEIGHT, radius, 0.5 + random() * 0.5, random);
  }
  return element;
}

// Smooth animated-looking granulation for the core star. The shader samples the
// red channel and re-colours it, so this map only carries heat variation.
function sunSurface(seed) {
  return paint(seed, (u, v) => {
    const warp = fbm(u + 0.17, v * 0.8, 3, 4, seed + 11);
    const granule = fbm(u * 1.4, v * 1.1, 11, 4, seed + 3);
    const vein = 1 - Math.abs(2 * fbm(u + 0.41, v + 0.23, 6, 5, seed + 29) - 1);
    let heat = 0.42 + 0.38 * warp + 0.22 * granule + 0.16 * vein;
    const spot = smooth(0.74, 0.86, fbm(u * 1.2 + 0.6, v * 1.7, 4, 4, seed + 47));
    heat *= 1 - spot * 0.52;
    const value = Math.round(clamp(heat) * 255);
    return [value, Math.round(value * 0.72), Math.round(value * 0.42)];
  }).element;
}

function texture(element) {
  const map = new CanvasTexture(element);
  map.colorSpace = SRGBColorSpace;
  map.wrapS = RepeatWrapping;
  map.wrapT = RepeatWrapping;
  map.anisotropy = 4;
  return map;
}

export const PLANET_SURFACES = [
  { key: 'terran', rim: '#6fb6ff', bump: 0.5 },
  { key: 'ocean', rim: '#69e2ff', bump: 0.35 },
  { key: 'gasAmber', rim: '#ffcf8f', bump: 0.16 },
  { key: 'gasViolet', rim: '#c9a6ff', bump: 0.16 },
  { key: 'gasTeal', rim: '#7ff0d8', bump: 0.16 },
  { key: 'ice', rim: '#c8ecff', bump: 0.3 },
  { key: 'rockyWarm', rim: '#e0b896', bump: 0.55 },
  { key: 'rockyCool', rim: '#b8c4d8', bump: 0.55 }
];

export function createPlanetTextures() {
  const maps = {};
  maps.terran = texture(terran(1301, {
    deep: hex('#04152e'), shallow: hex('#0b4f78'), coast: hex('#2a8c9c'),
    land: hex('#2f5a35'), desert: hex('#b99a62'), mountain: hex('#8b7d68'), snow: hex('#eef6ff')
  }, 0.53, 0.62));
  maps.ocean = texture(terran(2711, {
    deep: hex('#052a44'), shallow: hex('#0b7c9c'), coast: hex('#3fc6cf'),
    land: hex('#3a6a5a'), desert: hex('#7fae8a'), mountain: hex('#9fc4bb'), snow: hex('#f0fbff')
  }, 0.36, 0.42));
  maps.gasAmber = texture(gas(3301, ['#3b2412', '#a06a32', '#e8c489', '#fff3cf'], 7, 0.55));
  maps.gasViolet = texture(gas(4703, ['#1c1836', '#5e4a96', '#b9a2e8', '#f1e6ff'], 9, 0.42));
  maps.gasTeal = texture(gas(5903, ['#0b2a33', '#2c7f86', '#7fc9c0', '#e2fbf4'], 8, 0.48));
  maps.ice = texture(ice(6701));
  maps.rockyWarm = texture(rocky(7907, { dark: '#352a21', mid: '#77624a', light: '#c9b08c', ice: 0.35 }, 64));
  maps.rockyCool = texture(rocky(8803, { dark: '#2b2f38', mid: '#5f6878', light: '#b9c2cf', ice: 0.55 }, 82));
  maps.sun = texture(sunSurface(9929));
  maps.sun.wrapT = RepeatWrapping;
  return maps;
}

export function disposePlanetTextures(maps) {
  Object.values(maps).forEach(map => map.dispose());
}
