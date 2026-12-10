<template>
  <p v-if="!words.length" class="library-muted">暂无关键词数据</p>
  <div v-else class="keyword-cloud-shell">
    <div ref="host" class="keyword-cloud" role="group" aria-label="研究热点词云">
      <svg
        v-if="mapOverlay"
        class="keyword-cloud__geo"
        :viewBox="`0 0 ${containerSize.width} ${containerSize.height}`"
        aria-hidden="true"
        focusable="false"
      >
        <defs>
          <clipPath :id="scsClipId">
            <rect
              :x="mapOverlay.inset.x + 0.5"
              :y="mapOverlay.inset.y + 0.5"
              :width="Math.max(1, mapOverlay.inset.width - 1)"
              :height="Math.max(1, mapOverlay.inset.height - 1)"
              rx="2.5"
            />
          </clipPath>
        </defs>
        <!-- Independent geographic layer: Taiwan, Hainan, and Diaoyu Islands -->
        <g class="keyword-cloud__islands">
          <path :d="mapOverlay.islands.hainanPath" class="keyword-cloud__island" data-geo="hainan" />
          <path :d="mapOverlay.islands.taiwanPath" class="keyword-cloud__island" data-geo="taiwan" />
          <circle
            v-for="(pt, idx) in mapOverlay.islands.diaoyuPoints"
            :key="`dy-${idx}`"
            :cx="pt.cx"
            :cy="pt.cy"
            :r="pt.r"
            class="keyword-cloud__island-dot"
            data-geo="diaoyu"
          />
        </g>
        <!-- South China Sea inset (南海诸岛附图) with verified 10-segment Ten-Dash Line -->
        <g class="keyword-cloud__scs" data-geo="south-china-sea-inset">
          <rect
            :x="mapOverlay.inset.x"
            :y="mapOverlay.inset.y"
            :width="mapOverlay.inset.width"
            :height="mapOverlay.inset.height"
            rx="3"
            class="keyword-cloud__scs-frame"
          />
          <g :clip-path="`url(#${scsClipId})`">
            <path :d="mapOverlay.scs.coastPath" class="keyword-cloud__scs-land" />
            <path :d="mapOverlay.scs.hainanPath" class="keyword-cloud__scs-island" />
            <path :d="mapOverlay.scs.taiwanPath" class="keyword-cloud__scs-island" />
            <circle
              v-for="(dot, idx) in mapOverlay.scs.islandDots"
              :key="`reef-${idx}`"
              :cx="dot.cx"
              :cy="dot.cy"
              :r="dot.r"
              class="keyword-cloud__scs-reef"
            />
            <path
              v-for="(dash, idx) in mapOverlay.scs.dashPaths"
              :key="`dash-${idx}`"
              :d="dash"
              class="keyword-cloud__scs-dash"
              :class="{ 'keyword-cloud__scs-dash--compact': mapOverlay.inset.width < 90 }"
              data-geo="ten-dash-segment"
            />
          </g>
          <text
            :x="mapOverlay.scs.titleX"
            :y="mapOverlay.scs.titleY"
            :font-size="mapOverlay.scs.titleFontSize"
            text-anchor="middle"
            class="keyword-cloud__scs-title"
          >
            南海诸岛
          </text>
        </g>
      </svg>
      <button
        v-for="(word, index) in words"
        :key="word.keyword"
        type="button"
        class="keyword-cloud__word"
        :class="{
          'keyword-cloud__word--placed': Boolean(placements[index]),
          'keyword-cloud__word--vertical': Boolean(placements[index]?.vertical)
        }"
        :style="wordStyle(word, index)"
        :title="description(word)"
        :aria-label="description(word)"
        :aria-hidden="placements[index] ? undefined : 'true'"
        :tabindex="placements[index] ? 0 : -1"
        @click="emit('select', word)"
      >
        {{ word.keyword }}
      </button>
    </div>
  </div>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue';
import { CHINA_ANCHORS, buildChinaMapOverlay, buildChinaMask } from './chinaMapSilhouette.js';

const props = defineProps({ keywords: { type: Array, required: true } });
const emit = defineEmits(['select', 'layout']);

// Rich multi-hue palette on white background (all >= 4.8:1 WCAG contrast).
const PALETTE = [
  '#15803d', // emerald green
  '#0f766e', // deep teal
  '#0369a1', // lake blue
  '#5b21b6', // deep violet
  '#1d4ed8', // royal blue
  '#c2410c', // warm burnt orange
  '#0e7490', // cyan blue
  '#6d28d9', // purple
  '#047857', // forest teal
  '#1e40af', // cobalt blue
  '#b45309', // deep amber
  '#4d7c0f'  // olive green
];

const MAX_WORDS = 200;
const CELL_SIZE = 2;
let clipSeed = 0;

const host = ref(null);
const placements = ref([]);
const containerSize = ref({ width: 520, height: 380 });
const scsClipId = `scs-inset-clip-${++clipSeed}`;
const mapOverlay = computed(() =>
  buildChinaMapOverlay(containerSize.value.width, containerSize.value.height, 4)
);

const words = computed(() => [...props.keywords]
  .sort((a, b) => b.count - a.count || a.keyword.localeCompare(b.keyword))
  .slice(0, MAX_WORDS));

let observer;
let layoutToken = 0;
let scratchCanvas = null;
let scratchCtx = null;

function getScratchContext() {
  if (scratchCtx !== null) return scratchCtx;
  if (typeof document === 'undefined') {
    scratchCtx = false;
    return false;
  }
  try {
    const canvas = document.createElement('canvas');
    const ctx = canvas.getContext('2d', { willReadFrequently: true });
    if (ctx && typeof ctx.measureText === 'function' && typeof ctx.getImageData === 'function') {
      scratchCanvas = canvas;
      scratchCtx = ctx;
      return ctx;
    }
  } catch {
    // Fallback for headless DOM environments without 2D canvas.
  }
  scratchCtx = false;
  return false;
}

function hashKeyword(text) {
  let hash = 2166136261;
  for (let i = 0; i < text.length; i += 1) {
    hash ^= text.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  return hash >>> 0;
}

function visualLength(text) {
  let len = 0;
  for (let i = 0; i < text.length; i += 1) {
    len += text.charCodeAt(i) > 255 ? 1 : 0.56;
  }
  return Math.max(1, len);
}

function isLongEnglish(text) {
  if (!/[A-Za-z]/.test(text)) return false;
  return /\s/.test(text) || text.length > 6;
}

function isShortCjk(text) {
  return !/[A-Za-z]/.test(text) && visualLength(text) <= 4.1;
}

function canBeVertical(text, isTopTier) {
  if (isTopTier) return false;
  if (isLongEnglish(text)) return false;
  return isShortCjk(text) || text.length <= 4;
}

function description({ keyword, count, sources = {} }) {
  const labels = { original: '原文', generated: '自动提取', manual: '人工保存', unknown: '来源未知' };
  const details = Object.entries(sources).map(([source, total]) => `${labels[source] ?? source} ${total}`);
  return [`${keyword} · ${count} 篇文献`, ...details].join(' · ');
}

function paletteColor(keyword) {
  return PALETTE[hashKeyword(keyword) % PALETTE.length];
}

function fontWeightForCount(count, minCount, maxCount) {
  if (maxCount <= minCount) return 600;
  const ratio = (count - minCount) / (maxCount - minCount);
  if (ratio >= 0.85) return 700;
  if (ratio >= 0.45) return 600;
  return 500;
}

function computeTierFontSize(count, minCount, maxCount, minPx, maxPx, isDense) {
  const freqNorm = maxCount > minCount ? (count - minCount) / (maxCount - minCount) : 0.5;
  const weight = freqNorm ** (isDense ? 1.35 : 0.95);
  const raw = minPx + (maxPx - minPx) * weight;
  return Math.max(minPx, Math.round(raw * 2) / 2);
}

function wordStyle(word, index) {
  const list = words.value;
  const maxCount = Math.max(1, list[0]?.count ?? 1);
  const minCount = list[list.length - 1]?.count ?? maxCount;
  const placement = placements.value[index];
  const minPx = containerSize.value.width <= 420 ? 11 : 12;
  const size = placement?.fontSize ?? computeTierFontSize(word.count, minCount, maxCount, minPx, 24, list.length >= 35);
  return {
    fontSize: `${size}px`,
    fontWeight: fontWeightForCount(word.count, minCount, maxCount),
    color: paletteColor(word.keyword),
    left: `${placement?.cssLeft ?? 0}px`,
    top: `${placement?.cssTop ?? 0}px`,
    zIndex: placement ? Math.max(1, Math.round(100 - size)) : 0,
    transform: placement?.vertical ? 'rotate(-90deg)' : 'none',
    visibility: placement ? 'visible' : 'hidden'
  };
}

function packRows(binary, width, height) {
  const wordsPerRow = Math.ceil(width / 32);
  const packed = new Uint32Array(height * wordsPerRow);
  for (let r = 0; r < height; r += 1) {
    const rowOff = r * width;
    const outOff = r * wordsPerRow;
    for (let c = 0; c < width; c += 1) {
      if (binary[rowOff + c]) {
        packed[outOff + (c >>> 5)] |= (1 << (c & 31));
      }
    }
  }
  return { packed, wordsPerRow };
}

function testBitmask(sprite, target, targetWPR, gx, gy, gridCols, gridRows) {
  if (gx < 0 || gy < 0 || gx + sprite.w > gridCols || gy + sprite.h > gridRows) return true;
  const wordIdx = gx >>> 5;
  const shift = gx & 31;
  const invShift = 32 - shift;
  const sWPR = sprite.wordsPerRow;
  const sPacked = sprite.packed;

  for (let sr = 0; sr < sprite.h; sr += 1) {
    const tRow = (gy + sr) * targetWPR + wordIdx;
    const sRow = sr * sWPR;
    for (let w = 0; w < sWPR; w += 1) {
      const bits = sPacked[sRow + w];
      if (bits === 0) continue;
      if ((target[tRow + w] & (bits << shift)) !== 0) return true;
      if (shift > 0 && wordIdx + w + 1 < targetWPR) {
        if ((target[tRow + w + 1] & (bits >>> invShift)) !== 0) return true;
      }
    }
  }
  return false;
}

function stampBitmask(sprite, target, targetWPR, gx, gy) {
  const wordIdx = gx >>> 5;
  const shift = gx & 31;
  const invShift = 32 - shift;
  const sWPR = sprite.wordsPerRow;
  const sPacked = sprite.packed;

  for (let sr = 0; sr < sprite.h; sr += 1) {
    const tRow = (gy + sr) * targetWPR + wordIdx;
    const sRow = sr * sWPR;
    for (let w = 0; w < sWPR; w += 1) {
      const bits = sPacked[sRow + w];
      if (bits === 0) continue;
      target[tRow + w] |= (bits << shift);
      if (shift > 0 && wordIdx + w + 1 < targetWPR) {
        target[tRow + w + 1] |= (bits >>> invShift);
      }
    }
  }
}

function measureTextBox(text, fontSize, weight, fontFamily, domFallback, ctx) {
  if (ctx) {
    ctx.font = `${weight} ${fontSize}px ${fontFamily}`;
    const m = ctx.measureText(text);
    const measuredW = Math.ceil(m.width) + 4;
    const glyphH = (m.actualBoundingBoxAscent || 0) + (m.actualBoundingBoxDescent || 0);
    const measuredH = Math.ceil(Math.max(fontSize * 1.18, glyphH + 3));
    return { rawW: Math.max(4, measuredW), rawH: Math.max(8, measuredH) };
  }
  if (domFallback && domFallback.refSize > 0) {
    const ratio = fontSize / domFallback.refSize;
    return {
      rawW: Math.max(4, Math.ceil(domFallback.width * ratio)),
      rawH: Math.max(8, Math.ceil(domFallback.height * ratio))
    };
  }
  return {
    rawW: Math.max(4, Math.ceil(visualLength(text) * fontSize + 4)),
    rawH: Math.max(8, Math.ceil(fontSize * 1.18))
  };
}

function buildWordSprite(text, fontSize, weight, vertical, fontFamily, domFallback, ctx, padCells) {
  const { rawW, rawH } = measureTextBox(text, fontSize, weight, fontFamily, domFallback, ctx);
  const boxW = vertical ? rawH : rawW;
  const boxH = vertical ? rawW : rawH;
  const gw = Math.max(1, Math.ceil(boxW / CELL_SIZE));
  const gh = Math.max(1, Math.ceil(boxH / CELL_SIZE));
  const sgw = gw + padCells * 2;
  const sgh = gh + padCells * 2;

  const ink = new Uint8Array(sgw * sgh);
  let hasInk = false;

  if (ctx && scratchCanvas) {
    const margin = 4;
    const cw = boxW + margin * 2;
    const ch = boxH + margin * 2;
    if (scratchCanvas.width < cw) scratchCanvas.width = cw;
    if (scratchCanvas.height < ch) scratchCanvas.height = ch;
    ctx.clearRect(0, 0, cw, ch);
    ctx.fillStyle = '#000000';
    ctx.font = `${weight} ${fontSize}px ${fontFamily}`;
    ctx.textAlign = 'center';
    ctx.textBaseline = 'middle';
    ctx.save();
    ctx.translate(cw / 2, ch / 2);
    if (vertical) ctx.rotate(-Math.PI / 2);
    ctx.fillText(text, 0, 0);
    ctx.restore();

    const data = ctx.getImageData(margin, margin, boxW, boxH).data;
    for (let cy = 0; cy < gh; cy += 1) {
      const py0 = cy * CELL_SIZE;
      const py1 = Math.min(boxH, py0 + CELL_SIZE);
      for (let cx = 0; cx < gw; cx += 1) {
        const px0 = cx * CELL_SIZE;
        const px1 = Math.min(boxW, px0 + CELL_SIZE);
        let hit = false;
        for (let py = py0; py < py1 && !hit; py += 1) {
          const rowBase = py * boxW * 4;
          for (let px = px0; px < px1; px += 1) {
            if (data[rowBase + px * 4 + 3] >= 28) {
              hit = true;
              break;
            }
          }
        }
        if (hit) {
          ink[(cy + padCells) * sgw + (cx + padCells)] = 1;
          hasInk = true;
        }
      }
    }
  }

  // Fallback for jsdom or if canvas rendered blank
  if (!hasInk) {
    for (let cy = 0; cy < gh; cy += 1) {
      const rowOff = (cy + padCells) * sgw;
      for (let cx = 0; cx < gw; cx += 1) {
        ink[rowOff + cx + padCells] = 1;
      }
    }
  }

  const dilated = new Uint8Array(sgw * sgh);
  for (let y = 0; y < sgh; y += 1) {
    const yOff = y * sgw;
    for (let x = 0; x < sgw; x += 1) {
      if (!ink[yOff + x]) continue;
      const y0 = Math.max(0, y - padCells);
      const y1 = Math.min(sgh - 1, y + padCells);
      const x0 = Math.max(0, x - padCells);
      const x1 = Math.min(sgw - 1, x + padCells);
      for (let ny = y0; ny <= y1; ny += 1) {
        const nOff = ny * sgw;
        for (let nx = x0; nx <= x1; nx += 1) {
          dilated[nOff + nx] = 1;
        }
      }
    }
  }

  const inkPacked = packRows(ink, sgw, sgh);
  const dilPacked = packRows(dilated, sgw, sgh);
  let inkCount = 0;
  for (let i = 0; i < ink.length; i += 1) inkCount += ink[i];

  return {
    rawW,
    rawH,
    boxW,
    boxH,
    padCells,
    inkCount,
    ink: { ...inkPacked, w: sgw, h: sgh },
    dilated: { ...dilPacked, w: sgw, h: sgh }
  };
}

function buildRegionBuckets(mask) {
  const GRID = 4;
  const { offsetX, offsetY, mapW, mapH } = mask.bounds;
  const buckets = Array.from({ length: GRID * GRID }, (_, id) => ({
    id,
    total: 0,
    used: 0,
    sumC: 0,
    sumR: 0,
    centerC: 0,
    centerR: 0
  }));

  for (let r = 0; r < mask.rows; r += 1) {
    const py = (r + 0.5) * mask.cellSize;
    const by = Math.min(GRID - 1, Math.max(0, Math.floor(((py - offsetY) / mapH) * GRID)));
    const rowOff = r * mask.cols;
    for (let c = 0; c < mask.cols; c += 1) {
      if (!mask.grid[rowOff + c]) continue;
      const px = (c + 0.5) * mask.cellSize;
      const bx = Math.min(GRID - 1, Math.max(0, Math.floor(((px - offsetX) / mapW) * GRID)));
      const b = buckets[by * GRID + bx];
      b.total += 1;
      b.sumC += c;
      b.sumR += r;
    }
  }

  for (const b of buckets) {
    if (b.total > 0) {
      b.centerC = Math.round(b.sumC / b.total);
      b.centerR = Math.round(b.sumR / b.total);
    }
  }
  return { grid: GRID, buckets };
}

function runLayoutPass(list, domFallbacks, mask, fontFamily, ctx, opts) {
  const { minPx, maxPx, isDense, isNarrow, maxCount, minCount } = opts;
  const cols = mask.cols;
  const rows = mask.rows;
  const wordsPerRow = Math.ceil(cols / 32);

  // Outside-China bitmask: 1 = outside silhouette.
  const outsideOcc = new Uint32Array(rows * wordsPerRow);
  for (let r = 0; r < rows; r += 1) {
    const rowOff = r * cols;
    const outOff = r * wordsPerRow;
    for (let c = 0; c < cols; c += 1) {
      if (mask.grid[rowOff + c] === 0) {
        outsideOcc[outOff + (c >>> 5)] |= (1 << (c & 31));
      }
    }
  }
  const wordOcc = new Uint32Array(rows * wordsPerRow);

  const regionData = buildRegionBuckets(mask);
  const { offsetX, offsetY, mapW, mapH } = mask.bounds;
  const minCol = Math.max(0, Math.floor(offsetX / CELL_SIZE) - 2);
  const maxCol = Math.min(cols - 1, Math.ceil((offsetX + mapW) / CELL_SIZE) + 2);
  const minRow = Math.max(0, Math.floor(offsetY / CELL_SIZE) - 2);
  const maxRow = Math.min(rows - 1, Math.ceil((offsetY + mapH) / CELL_SIZE) + 2);

  const nextPlacements = new Array(list.length).fill(null);
  const placedVerticals = [];
  const maxVerticals = Math.max(2, Math.floor(list.length * 0.18));
  let placedCount = 0;
  let topTierPlaced = 0;
  let topTierTotal = 0;

  const spriteCache = new Map();
  function getSprite(index, fontSize, weight, vertical, padCells) {
    const key = `${index}|${fontSize}|${vertical ? 1 : 0}|${padCells}`;
    let sp = spriteCache.get(key);
    if (!sp) {
      sp = buildWordSprite(
        list[index].keyword,
        fontSize,
        weight,
        vertical,
        fontFamily,
        domFallbacks[index],
        ctx,
        padCells
      );
      spriteCache.set(key, sp);
    }
    return sp;
  }

  function hasAdjacentVertical(boxLeft, boxTop, boxW, boxH) {
    for (let i = 0; i < placedVerticals.length; i += 1) {
      const v = placedVerticals[i];
      const vOverlap = boxTop < v.bottom + 8 && boxTop + boxH > v.top - 8;
      if (!vOverlap) continue;
      const hGap = Math.max(v.left - (boxLeft + boxW), boxLeft - v.right);
      if (hGap < 26) return true;
    }
    return false;
  }

  function canPlace(sprite, gx, gy, vertical, enforceAntiStack) {
    if (testBitmask(sprite.ink, outsideOcc, wordsPerRow, gx, gy, cols, rows)) return false;
    if (testBitmask(sprite.dilated, wordOcc, wordsPerRow, gx, gy, cols, rows)) return false;
    if (vertical && enforceAntiStack) {
      const boxLeft = (gx + sprite.padCells) * CELL_SIZE;
      const boxTop = (gy + sprite.padCells) * CELL_SIZE;
      if (hasAdjacentVertical(boxLeft, boxTop, sprite.boxW, sprite.boxH)) return false;
    }
    return true;
  }

  function trySpiral(sprite, anchorC, anchorR, maxRadiusCells, seed, vertical, enforceAntiStack, preferInterior) {
    const halfW = Math.floor(sprite.ink.w / 2);
    const halfH = Math.floor(sprite.ink.h / 2);
    const angleOffset = (seed % 360) * (Math.PI / 180);
    const radialStep = sprite.boxW < 44 && sprite.boxH < 24 ? 1 : 2;

    let best = null;
    let bestScore = -Infinity;

    for (let r = 0; r <= maxRadiusCells; r += radialStep) {
      const steps = r === 0 ? 1 : Math.max(10, Math.ceil((2 * Math.PI * r) / 3));
      for (let s = 0; s < steps; s += 1) {
        const angle = angleOffset + (s / steps) * Math.PI * 2 + r * 0.13;
        const gx = Math.round(anchorC - halfW + Math.cos(angle) * r * 1.15);
        const gy = Math.round(anchorR - halfH + Math.sin(angle) * r);
        if (!canPlace(sprite, gx, gy, vertical, enforceAntiStack)) continue;

        if (!preferInterior) return { gx, gy };

        const cc = Math.min(cols - 1, Math.max(0, gx + halfW));
        const cr = Math.min(rows - 1, Math.max(0, gy + halfH));
        const edgeDist = mask.distToEdge[cr * cols + cc];
        const score = edgeDist * 2.5 - r * 0.6;
        if (score > bestScore) {
          bestScore = score;
          best = { gx, gy };
        }
        // Early accept once we find a solid interior placement close to anchor
        if (edgeDist >= 10 && r <= 14) return best;
      }
      if (best && r >= 16) return best;
    }
    return best;
  }

  function tryFullMaskScan(sprite, seed, vertical, enforceAntiStack, step) {
    const startR = minRow;
    const endR = Math.max(startR, maxRow - sprite.ink.h);
    const startC = minCol;
    const endC = Math.max(startC, maxCol - sprite.ink.w);
    const spanR = endR - startR + 1;
    const spanC = endC - startC + 1;
    if (spanR <= 0 || spanC <= 0) return null;

    const rCount = Math.ceil(spanR / step);
    const cCount = Math.ceil(spanC / step);
    const rOffset = seed % rCount;
    const cOffset = (seed >>> 5) % cCount;
    const reverseR = (seed & 1) === 1;
    const reverseC = ((seed >>> 1) & 1) === 1;

    for (let ri = 0; ri < rCount; ri += 1) {
      const rIdx = (ri + rOffset) % rCount;
      const gy = reverseR ? endR - rIdx * step : startR + rIdx * step;
      if (gy < 0 || gy + sprite.ink.h > rows) continue;
      for (let ci = 0; ci < cCount; ci += 1) {
        const cIdx = (ci + cOffset) % cCount;
        const gx = reverseC ? endC - cIdx * step : startC + cIdx * step;
        if (gx < 0 || gx + sprite.ink.w > cols) continue;
        if (canPlace(sprite, gx, gy, vertical, enforceAntiStack)) {
          return { gx, gy };
        }
      }
    }
    return null;
  }

  const maxRadius = Math.ceil(Math.hypot(mapW, mapH) / (CELL_SIZE * 2.2));

  for (let index = 0; index < list.length; index += 1) {
    const word = list[index];
    const isTopTier = word.count === maxCount && maxCount > minCount;
    if (isTopTier) topTierTotal += 1;

    const seed = hashKeyword(word.keyword);
    const weight = fontWeightForCount(word.count, minCount, maxCount);
    const tierFont = computeTierFontSize(word.count, minCount, maxCount, minPx, maxPx, isDense);
    const allowVert = canBeVertical(word.keyword, isTopTier) && placedVerticals.length < maxVerticals;
    const preferVert = allowVert && index >= 10 && isShortCjk(word.keyword) && (seed % 7 === 0);
    const orientations = allowVert
      ? (preferVert ? [true, false] : [false, true])
      : [false];

    // Individual fallback scales only if tier size fails everywhere; never below minPx.
    const stepScales = isTopTier ? [1.0, 0.9] : [1.0, 0.9, 0.82];
    const triedFonts = new Set();
    let placedResult = null;

    for (const scale of stepScales) {
      const targetFont = Math.max(minPx, Math.round(tierFont * scale * 2) / 2);
      if (triedFonts.has(targetFont)) continue;
      triedFonts.add(targetFont);

      const padCells = isNarrow ? 1 : (targetFont >= 16 ? 2 : 1);

      // Build candidate anchors: top-tier words spread across wide interior anchors;
      // mid/small words target the least-filled regions of China first!
      const candidateAnchors = [];
      if (isTopTier || index < 8) {
        const [ax, ay] = mask.toCanvas(
          CHINA_ANCHORS[index % CHINA_ANCHORS.length][0],
          CHINA_ANCHORS[index % CHINA_ANCHORS.length][1]
        );
        candidateAnchors.push({ c: Math.round(ax / CELL_SIZE), r: Math.round(ay / CELL_SIZE), rad: maxRadius * 0.65 });
      } else {
        const activeBuckets = regionData.buckets
          .filter((b) => b.total >= 18)
          .sort((a, b) => {
            const ra = a.used / a.total;
            const rb = b.used / b.total;
            if (Math.abs(ra - rb) > 0.04) return ra - rb;
            return ((a.id + seed) % 16) - ((b.id + seed) % 16);
          });
        for (let k = 0; k < Math.min(3, activeBuckets.length); k += 1) {
          candidateAnchors.push({
            c: activeBuckets[k].centerC,
            r: activeBuckets[k].centerR,
            rad: Math.max(18, Math.round(maxRadius * 0.36))
          });
        }
        const [ax, ay] = mask.toCanvas(
          CHINA_ANCHORS[seed % CHINA_ANCHORS.length][0],
          CHINA_ANCHORS[seed % CHINA_ANCHORS.length][1]
        );
        candidateAnchors.push({ c: Math.round(ax / CELL_SIZE), r: Math.round(ay / CELL_SIZE), rad: maxRadius * 0.45 });
      }

      for (const vertical of orientations) {
        const sprite = getSprite(index, targetFont, weight, vertical, padCells);
        if (sprite.boxW > mask.bounds.mapW || sprite.boxH > mask.bounds.mapH) continue;

        let pos = null;
        for (let a = 0; a < candidateAnchors.length && !pos; a += 1) {
          const anc = candidateAnchors[a];
          pos = trySpiral(sprite, anc.c, anc.r, anc.rad, seed + a * 17, vertical, true, isTopTier);
        }
        if (!pos) {
          const scanStep = targetFont <= 13 ? 1 : 2;
          pos = tryFullMaskScan(sprite, seed, vertical, true, scanStep);
        }
        if (pos) {
          placedResult = { ...pos, sprite, vertical, fontSize: targetFont };
          break;
        }
      }
      if (placedResult) break;
    }

    if (placedResult) {
      const { gx, gy, sprite, vertical, fontSize } = placedResult;
      stampBitmask(sprite.ink, wordOcc, wordsPerRow, gx, gy);

      const boxLeft = (gx + sprite.padCells) * CELL_SIZE;
      const boxTop = (gy + sprite.padCells) * CELL_SIZE;
      const cssLeft = vertical ? boxLeft + (sprite.boxW - sprite.rawW) / 2 : boxLeft;
      const cssTop = vertical ? boxTop + (sprite.boxH - sprite.rawH) / 2 : boxTop;

      if (vertical) {
        placedVerticals.push({
          left: boxLeft,
          top: boxTop,
          right: boxLeft + sprite.boxW,
          bottom: boxTop + sprite.boxH
        });
      }

      // Update regional density bucket
      const centerX = boxLeft + sprite.boxW / 2;
      const centerY = boxTop + sprite.boxH / 2;
      const bx = Math.min(regionData.grid - 1, Math.max(0, Math.floor(((centerX - offsetX) / mapW) * regionData.grid)));
      const by = Math.min(regionData.grid - 1, Math.max(0, Math.floor(((centerY - offsetY) / mapH) * regionData.grid)));
      regionData.buckets[by * regionData.grid + bx].used += sprite.inkCount;

      nextPlacements[index] = {
        cssLeft: Math.round(cssLeft * 10) / 10,
        cssTop: Math.round(cssTop * 10) / 10,
        vertical,
        fontSize
      };
      placedCount += 1;
      if (isTopTier) topTierPlaced += 1;
    }
  }

  return { placements: nextPlacements, placedCount, topTierPlaced, topTierTotal };
}

function placeWords() {
  const node = host.value;
  if (!node) return;
  const width = node.clientWidth;
  const height = node.clientHeight;
  if (!width || !height) return;

  if (containerSize.value.width !== width || containerSize.value.height !== height) {
    containerSize.value = { width, height };
  }

  const children = Array.from(node.querySelectorAll('button.keyword-cloud__word'));
  const list = words.value;
  if (!children.length || !list.length) {
    placements.value = [];
    emit('layout', { placedCount: 0, totalCount: props.keywords.length });
    return;
  }

  const overlay = buildChinaMapOverlay(width, height, 4);
  const mask = buildChinaMask(width, height, 4, CELL_SIZE, {
    bounds: overlay.bounds,
    excludeRect: overlay.inset,
    excludeMargin: 5
  });
  const ctx = getScratchContext();
  const computedFont = typeof window !== 'undefined' && window.getComputedStyle
    ? window.getComputedStyle(node).fontFamily
    : '';
  const fontFamily = computedFont || 'system-ui, -apple-system, "PingFang SC", "Microsoft YaHei", sans-serif';

  const maxCount = Math.max(1, list[0]?.count ?? 1);
  const minCount = list[list.length - 1]?.count ?? maxCount;
  const isDense = list.length >= 35;
  const isNarrow = width <= 420;
  const minPx = isNarrow ? 11 : (list.length <= 20 ? 14 : 12);

  // Capture DOM fallback metrics (used only in jsdom when 2D canvas is unavailable)
  const domFallbacks = children.map((el) => ({
    width: el.offsetWidth || 0,
    height: el.offsetHeight || 0,
    refSize: parseFloat(el.style.fontSize) || 14
  }));

  // Estimate area budget from actual measured text widths at reference size 20px
  const refSize = 20;
  let unitAreaSum = 0;
  let topTierCount = 0;
  for (let i = 0; i < list.length; i += 1) {
    const word = list[i];
    if (word.count === maxCount) topTierCount += 1;
    const weight = fontWeightForCount(word.count, minCount, maxCount);
    const { rawW, rawH } = measureTextBox(word.keyword, refSize, weight, fontFamily, domFallbacks[i], ctx);
    unitAreaSum += (rawW / refSize) * (rawH / refSize);
  }

  const targetFill = list.length <= 20 ? 0.36 : 0.62;
  const avgFontFromArea = Math.sqrt((mask.insideArea * targetFill) / Math.max(1, unitAreaSum));
  let baseMaxPx;
  if (list.length <= 20) {
    baseMaxPx = Math.min(34, Math.max(22, mask.bounds.mapW * 0.062));
  } else {
    const topTieFactor = topTierCount >= 5 ? 0.86 : topTierCount >= 3 ? 0.92 : 1.0;
    const areaDrivenMax = avgFontFromArea * 1.95 * topTieFactor;
    const widthCap = mask.bounds.mapW * (isNarrow ? 0.068 : 0.052);
    baseMaxPx = Math.min(isNarrow ? 22 : 30, widthCap, Math.max(minPx + 6, areaDrivenMax));
  }
  baseMaxPx = Math.round(baseMaxPx * 2) / 2;

  // Global scale-down passes: shrink oversized top tier first and re-layout the whole cloud
  // if placement count is below target, rather than leaving huge top words + sparse gaps.
  const globalScales = isDense ? [1.0, 0.86, 0.74] : [1.0, 0.84];
  const targetPlaced = isDense
    ? Math.min(list.length, Math.max(isNarrow ? 42 : 85, Math.floor(list.length * 0.8)))
    : list.length;

  let bestPass = null;
  for (const gScale of globalScales) {
    const passMaxPx = Math.max(minPx + 4, Math.round((minPx + (baseMaxPx - minPx) * gScale) * 2) / 2);
    const pass = runLayoutPass(list, domFallbacks, mask, fontFamily, ctx, {
      minPx,
      maxPx: passMaxPx,
      isDense,
      isNarrow,
      maxCount,
      minCount
    });

    const isBetter = !bestPass
      || (pass.topTierPlaced > bestPass.topTierPlaced)
      || (pass.topTierPlaced === bestPass.topTierPlaced && pass.placedCount > bestPass.placedCount);
    if (isBetter) bestPass = pass;

    if (pass.topTierPlaced === pass.topTierTotal && pass.placedCount >= targetPlaced) {
      break;
    }
  }

  placements.value = bestPass ? bestPass.placements : [];
  emit('layout', {
    placedCount: bestPass ? bestPass.placedCount : 0,
    totalCount: props.keywords.length
  });
}

async function refresh() {
  const token = ++layoutToken;
  if (host.value) {
    containerSize.value = {
      width: host.value.clientWidth || 520,
      height: host.value.clientHeight || 380
    };
  }
  await nextTick();
  if (typeof document !== 'undefined' && document.fonts?.ready) {
    try {
      await document.fonts.ready;
    } catch {
      // Ignore font loading errors and proceed with fallback font.
    }
  }
  if (token !== layoutToken) return;
  placeWords();
}

onMounted(async () => {
  await refresh();
  if (typeof ResizeObserver !== 'undefined' && host.value) {
    observer = new ResizeObserver(() => {
      refresh();
    });
    observer.observe(host.value);
  }
});

watch(words, () => refresh(), { flush: 'post' });
onBeforeUnmount(() => {
  layoutToken += 1;
  observer?.disconnect();
});
</script>

<style scoped>
.keyword-cloud-shell {
  container-type: inline-size;
  width: 100%;
}
.keyword-cloud {
  position: relative;
  height: 380px;
  background: #ffffff;
  border-radius: 10px;
  overflow: hidden;
}
.keyword-cloud:empty { height: 0; }
.keyword-cloud__geo {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
  user-select: none;
  z-index: 0;
}
.keyword-cloud__island {
  fill: rgb(15 118 110 / 11%);
  stroke: rgb(15 118 110 / 52%);
  stroke-width: 1.25;
  stroke-linejoin: round;
}
.keyword-cloud__island-dot {
  fill: rgb(15 118 110 / 62%);
}
.keyword-cloud__scs-frame {
  fill: #fafcff;
  stroke: #cbd5e1;
  stroke-width: 1;
}
.keyword-cloud__scs-land {
  fill: rgb(148 163 184 / 16%);
  stroke: rgb(100 116 139 / 35%);
  stroke-width: 0.75;
  stroke-linejoin: round;
}
.keyword-cloud__scs-island {
  fill: rgb(15 118 110 / 16%);
  stroke: rgb(15 118 110 / 55%);
  stroke-width: 0.9;
  stroke-linejoin: round;
}
.keyword-cloud__scs-reef {
  fill: rgb(15 118 110 / 70%);
}
.keyword-cloud__scs-dash {
  fill: none;
  stroke: #334155;
  stroke-width: 1.55;
  stroke-linecap: round;
  stroke-linejoin: round;
}
.keyword-cloud__scs-dash--compact {
  stroke-width: 1.25;
}
.keyword-cloud__scs-title {
  fill: #475569;
  font-family: var(--ps-font-sans);
  font-weight: 500;
  letter-spacing: 0.04em;
}
.keyword-cloud__word {
  position: absolute;
  width: max-content;
  box-sizing: border-box;
  padding: 0;
  border: 0;
  border-radius: 3px;
  background: transparent;
  color: inherit;
  font-family: var(--ps-font-sans);
  line-height: 1.18;
  letter-spacing: 0;
  white-space: nowrap;
  transform-origin: center center;
  cursor: pointer;
  opacity: 0;
  pointer-events: none;
  transition: background-color 0.15s ease;
}
.keyword-cloud__word--placed {
  opacity: 1;
  pointer-events: auto;
}
.keyword-cloud__word:is(:hover, :focus-visible) {
  background: rgb(15 23 42 / 7%);
  z-index: 200 !important;
}
.keyword-cloud__word:focus-visible {
  outline: 2px solid #0369a1;
  outline-offset: 1px;
}
@container (min-width: 640px) {
  .keyword-cloud { height: 520px; }
}
@container (max-width: 420px) {
  .keyword-cloud { height: 316px; }
}
@media (max-width: 600px) {
  .keyword-cloud { height: 316px; }
}
@media (prefers-reduced-motion: reduce) {
  .keyword-cloud__word { transition: none; }
}
</style>
