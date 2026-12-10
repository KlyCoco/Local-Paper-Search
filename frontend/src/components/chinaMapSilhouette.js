/**
 * China map silhouette, island geographic layer, and South China Sea inset (南海诸岛附图).
 *
 * Authoritative map basis:
 * - Specification: Ministry of Natural Resources (自然资源部) 《公开地图内容表示规范》 (自然资规〔2023〕2号)
 * - Reference standard map series: MNR Standard Map Service (审图号体系 GS(2023)2767号 / GS(2024)0650号)
 * - Ten-Dash Line (十段线) vector coordinates: 10 verified WGS84 segments from standard China `100000`
 *   GeoJSON (`geojson.cn` / DataV GeoAtlas `100000`), preserving each segment's true position,
 *   orientation, curvature, and breaks (including the 10th segment east of Taiwan).
 * - South China Sea island groups (东沙、西沙、中沙/黄岩岛、南沙/曾母暗沙) and Diaoyu Islands (钓鱼岛)
 *   are projected from their real WGS84 coordinates into the inset/main coordinate systems.
 */

export const CHINA_MAP_ASPECT = 1.26;

export const SOUTH_CHINA_SEA_SOURCE = {
  standard: '《公开地图内容表示规范》（自然资规〔2023〕2号）',
  referenceSeries: '自然资源部标准地图体系（GS(2023)2767号 / GS(2024)0650号）',
  vectorDataset: '中国标准行政区划 100000 WGS84 十段线矢量（geojson.cn / DataV GeoAtlas）',
  dashSegmentCount: 10
};

export const CHINA_POLYGONS = [
  // Mainland China (clockwise from northern Heilongjiang)
  [
    [0.7916, 0.0031], [0.837, 0.0], [0.8815, 0.0689], [0.9376, 0.1104], [1.0, 0.0845],
    [0.9955, 0.1754], [0.9728, 0.218], [0.9707, 0.2643], [0.9345, 0.3016], [0.9062, 0.3297],
    [0.8764, 0.363], [0.8457, 0.3957], [0.8287, 0.4023], [0.8385, 0.3582], [0.8139, 0.3581],
    [0.7961, 0.384], [0.7709, 0.4109], [0.7798, 0.4426], [0.8212, 0.4401], [0.8608, 0.4369],
    [0.8543, 0.4552], [0.8233, 0.4843], [0.8085, 0.515], [0.8329, 0.5435], [0.8706, 0.6078],
    [0.8668, 0.6366], [0.8811, 0.6529], [0.8724, 0.6912], [0.8602, 0.7216], [0.8484, 0.7575],
    [0.8416, 0.7866], [0.8189, 0.8075], [0.793, 0.8424], [0.751, 0.8707], [0.7265, 0.8848],
    [0.6766, 0.9092], [0.6654, 0.9432], [0.6501, 0.9416], [0.6509, 0.9113], [0.6144, 0.9108],
    [0.5841, 0.8984], [0.5582, 0.8743], [0.5223, 0.8856], [0.4841, 0.8878], [0.4664, 0.9203],
    [0.4367, 0.908], [0.4169, 0.8683], [0.393, 0.839], [0.4101, 0.7853], [0.3968, 0.7237],
    [0.3478, 0.7079], [0.2864, 0.7219], [0.2255, 0.7226], [0.1682, 0.6939], [0.1138, 0.6524],
    [0.0715, 0.6067], [0.0435, 0.5469], [0.0417, 0.4895], [0.0183, 0.4386], [0.0064, 0.3913],
    [0.0, 0.3256], [0.0399, 0.3034], [0.0954, 0.2942], [0.1303, 0.2684], [0.1438, 0.2244],
    [0.1804, 0.2068], [0.1983, 0.1694], [0.2361, 0.1649], [0.2726, 0.1311], [0.3149, 0.1725],
    [0.3243, 0.2377], [0.37, 0.28], [0.4006, 0.3219], [0.4591, 0.3343], [0.5351, 0.3497],
    [0.6025, 0.3339], [0.6591, 0.2937], [0.714, 0.2538], [0.7578, 0.2051], [0.7693, 0.1668],
    [0.7262, 0.1634], [0.7134, 0.1294], [0.7481, 0.1069], [0.7699, 0.0498]
  ],
  // Hainan Island (clear Qiongzhou Strait gap below Leizhou Peninsula at y=0.943)
  [
    [0.625, 0.976], [0.642, 0.957], [0.674, 0.955], [0.684, 0.972], [0.667, 1.0], [0.638, 1.003]
  ],
  // Taiwan Island (clear Taiwan Strait gap east of Fujian coast at x=0.842)
  [
    [0.888, 0.764], [0.903, 0.779], [0.900, 0.824], [0.886, 0.869], [0.874, 0.858],
    [0.868, 0.824], [0.873, 0.788]
  ]
];

// Diaoyu Island & Affiliated Islands (钓鱼岛及其附属岛屿) northeast of Taiwan in main-map normalized space
export const DIAOYU_MAIN_POINTS = [
  [0.922, 0.746],
  [0.929, 0.743]
];

export const CHINA_ANCHORS = [
  [0.50, 0.50], // Central belly (wide horizontal span)
  [0.64, 0.61], // Central-south / Yangtze
  [0.24, 0.43], // Northwest (Xinjiang / Qinghai)
  [0.84, 0.22], // Northeast (Heilongjiang / Jilin)
  [0.64, 0.77], // South (Guangdong / Hunan / Guangxi)
  [0.72, 0.48], // North-central / East (Shandong / Henan)
  [0.25, 0.58], // Tibet / West-central
  [0.49, 0.74], // Southwest (Sichuan / Yunnan)
  [0.22, 0.27], // Northern Xinjiang
  [0.77, 0.67], // Southeast coast (Zhejiang / Fujian)
  [0.84, 0.10], // Far Northeast tip (Heilongjiang)
  [0.56, 0.40], // North China / Shaanxi-Shanxi
  [0.10, 0.38], // Far West Xinjiang
  [0.92, 0.16], // Far East Heilongjiang / Sanjiang
  [0.45, 0.85], // Southern Yunnan
  [0.78, 0.37]  // Liaoning / Bohai rim
];

// Verified WGS84 Ten-Dash Line (十段线) segments [lon, lat] from China standard 100000 GeoJSON
export const TEN_DASH_LINE_WGS84 = [
  // 1. Off central Vietnam
  [[109.5176, 16.3605], [109.7234, 16.0559], [109.8780, 15.7668], [109.9651, 15.5260], [109.9853, 15.3356]],
  // 2. Off southern Vietnam
  [[110.4833, 12.4314], [110.4824, 12.0858], [110.4514, 11.8638], [110.2565, 11.3936]],
  // 3. Southwest South China Sea
  [[108.3389, 7.2666], [108.3073, 6.7278], [108.3563, 6.1126]],
  // 4. South of Zengmu Ansha (曾母暗沙)
  [[111.9411, 3.5536], [112.4015, 3.6464], [112.9210, 3.8451]],
  // 5. Off Borneo / Sabah
  [[115.6908, 7.2902], [116.4095, 8.1380]],
  // 6. Off Palawan
  [[118.6350, 11.0809], [118.8559, 11.4579], [119.1013, 12.0628], [119.1218, 12.1356]],
  // 7. Off Luzon
  [[119.1684, 15.1074], [119.1698, 15.7550], [119.1782, 16.2657]],
  // 8. Off northern Luzon
  [[119.6081, 18.1435], [119.9108, 18.7719], [120.1192, 19.1177]],
  // 9. Bashi Channel / SE of Taiwan
  [[121.4059, 20.8002], [122.1222, 21.7161]],
  // 10. East of Taiwan
  [[122.8033, 23.6655], [123.0048, 24.7493]]
];

// South China Sea inset WGS84 geographic extent (standard MNR inset framing)
const SCS_EXTENT = {
  minLon: 106.5,
  maxLon: 124.2,
  minLat: 2.3,
  maxLat: 25.8
};

// Simplified WGS84 southern China coastal landmass (closed to top-left corner of inset)
const SCS_MAINLAND_COAST_WGS84 = [
  [106.5, 25.8], [120.0, 25.8], [119.6, 25.3], [118.8, 24.6], [117.5, 23.6],
  [116.5, 23.1], [114.6, 22.6], [113.5, 22.2], [112.2, 21.6], [110.9, 21.4],
  [110.3, 20.25], [109.8, 20.3], [109.7, 21.4], [108.3, 21.5], [106.5, 21.2]
];

// WGS84 Hainan Island polygon for inset
const SCS_HAINAN_WGS84 = [
  [108.62, 19.12], [109.15, 19.65], [109.95, 20.02], [110.75, 20.05],
  [111.02, 19.55], [110.55, 18.78], [109.65, 18.22], [108.85, 18.45]
];

// WGS84 Taiwan Island polygon for inset
const SCS_TAIWAN_WGS84 = [
  [121.55, 25.28], [121.98, 25.02], [121.82, 24.25], [121.45, 23.25],
  [120.85, 21.92], [120.55, 22.15], [120.15, 23.12], [120.42, 24.18], [121.05, 25.05]
];

// WGS84 South China Sea major island groups (东沙、西沙、中沙/黄岩岛、南沙/曾母暗沙)
const SCS_ISLAND_GROUPS_WGS84 = [
  // Dongsha (东沙群岛)
  { lon: 116.72, lat: 20.70, group: 'dongsha', r: 1.5 },
  // Xisha (西沙群岛)
  { lon: 112.34, lat: 16.83, group: 'xisha', r: 1.5 },
  { lon: 111.65, lat: 16.50, group: 'xisha', r: 1.3 },
  { lon: 112.73, lat: 16.65, group: 'xisha', r: 1.2 },
  { lon: 111.20, lat: 15.78, group: 'xisha', r: 1.2 },
  // Zhongsha & Huangyan (中沙群岛 / 黄岩岛)
  { lon: 114.35, lat: 15.85, group: 'zhongsha', r: 1.3 },
  { lon: 117.75, lat: 15.15, group: 'zhongsha', r: 1.4 },
  // Nansha (南沙群岛含曾母暗沙)
  { lon: 114.36, lat: 10.38, group: 'nansha', r: 1.5 },
  { lon: 113.85, lat: 11.05, group: 'nansha', r: 1.2 },
  { lon: 112.89, lat: 9.55, group: 'nansha', r: 1.4 },
  { lon: 115.54, lat: 9.90, group: 'nansha', r: 1.3 },
  { lon: 111.92, lat: 8.65, group: 'nansha', r: 1.2 },
  { lon: 114.20, lat: 7.40, group: 'nansha', r: 1.2 },
  { lon: 112.27, lat: 3.97, group: 'nansha', r: 1.2 }
];

export function fitChinaBounds(width, height, padding = 4) {
  const availW = Math.max(1, width - padding * 2);
  const availH = Math.max(1, height - padding * 2);
  const scale = Math.min(availW / CHINA_MAP_ASPECT, availH);
  const mapW = scale * CHINA_MAP_ASPECT;
  const mapH = scale;
  return {
    offsetX: (width - mapW) / 2,
    offsetY: (height - mapH) / 2,
    mapW,
    mapH
  };
}

/**
 * Computes responsive main-map bounds and South China Sea inset rectangle so that:
 * - On wide desktop cards (>= 640px), the inset sits in the open bottom-right whitespace
 *   without shrinking or shifting the mainland word cloud.
 * - On medium (421..639px) and narrow mobile (<= 420px) cards, the main map shifts slightly
 *   left/up so Taiwan, Hainan, and the inset remain clearly separated and unclipped.
 */
export function computeMapLayout(width, height, padding = 4) {
  let bounds;
  let inset;

  if (width >= 640) {
    bounds = fitChinaBounds(width, height, padding);
    const insetH = Math.min(182, Math.max(132, Math.round(height * 0.345)));
    const insetW = Math.round(insetH * 0.74);
    inset = {
      x: Math.round(width - insetW - 10),
      y: Math.round(height - insetH - 8),
      width: insetW,
      height: insetH
    };
  } else if (width > 420) {
    const insetW = Math.min(76, Math.max(66, Math.round(width * 0.172)));
    const insetH = Math.round(insetW / 0.74);
    const availW = Math.max(1, width - 64);
    const availH = Math.max(1, height - padding * 2);
    const scale = Math.min(availW / CHINA_MAP_ASPECT, availH);
    const mapW = scale * CHINA_MAP_ASPECT;
    const mapH = scale;
    bounds = {
      offsetX: 4,
      offsetY: Math.max(padding, (height - mapH) / 2 - 8),
      mapW,
      mapH
    };
    inset = {
      x: Math.round(width - insetW - 4),
      y: Math.round(height - insetH - 4),
      width: insetW,
      height: insetH
    };
  } else {
    const insetW = Math.min(78, Math.max(66, Math.round(width * 0.24)));
    const insetH = Math.round(insetW / 0.74);
    const availW = Math.max(1, width - 34);
    const availH = Math.max(1, height - insetH * 0.35 - padding * 2);
    const scale = Math.min(availW / CHINA_MAP_ASPECT, availH);
    const mapW = scale * CHINA_MAP_ASPECT;
    const mapH = scale;
    bounds = {
      offsetX: 4,
      offsetY: 6,
      mapW,
      mapH
    };
    inset = {
      x: Math.round(width - insetW - 4),
      y: Math.round(height - insetH - 4),
      width: insetW,
      height: insetH
    };
  }

  return { bounds, inset };
}

function pointsToPath(pts, closed = true) {
  if (!pts.length) return '';
  const parts = pts.map(([x, y], i) => `${i === 0 ? 'M' : 'L'}${x.toFixed(1)},${y.toFixed(1)}`);
  if (closed) parts.push('Z');
  return parts.join(' ');
}

function projectScs(lon, lat, inset) {
  const padX = 3;
  const padTop = 3;
  const padBottom = 14; // space for "南海诸岛" label
  const innerW = Math.max(1, inset.width - padX * 2);
  const innerH = Math.max(1, inset.height - padTop - padBottom);
  const nx = (lon - SCS_EXTENT.minLon) / (SCS_EXTENT.maxLon - SCS_EXTENT.minLon);
  const ny = (SCS_EXTENT.maxLat - lat) / (SCS_EXTENT.maxLat - SCS_EXTENT.minLat);
  return [
    inset.x + padX + nx * innerW,
    inset.y + padTop + ny * innerH
  ];
}

/**
 * Builds SVG path/shape descriptors for the independent geographic layer:
 * - Main-map Taiwan Island, Hainan Island, and Diaoyu Islands
 * - Bottom-right South China Sea inset (coastline context, Hainan, Taiwan,
 *   10-segment Ten-Dash Line, and Dongsha/Xisha/Zhongsha/Nansha island groups)
 */
export function buildChinaMapOverlay(width, height, padding = 4) {
  const { bounds, inset } = computeMapLayout(width, height, padding);
  const toMain = ([nx, ny]) => [bounds.offsetX + nx * bounds.mapW, bounds.offsetY + ny * bounds.mapH];

  const hainanPath = pointsToPath(CHINA_POLYGONS[1].map(toMain), true);
  const taiwanPath = pointsToPath(CHINA_POLYGONS[2].map(toMain), true);
  const diaoyuPoints = DIAOYU_MAIN_POINTS.map((pt, idx) => {
    const [cx, cy] = toMain(pt);
    return { cx: Number(cx.toFixed(1)), cy: Number(cy.toFixed(1)), r: idx === 0 ? 1.8 : 1.3 };
  });

  const scsCoastPath = pointsToPath(
    SCS_MAINLAND_COAST_WGS84.map(([lon, lat]) => projectScs(lon, lat, inset)),
    true
  );
  const scsHainanPath = pointsToPath(
    SCS_HAINAN_WGS84.map(([lon, lat]) => projectScs(lon, lat, inset)),
    true
  );
  const scsTaiwanPath = pointsToPath(
    SCS_TAIWAN_WGS84.map(([lon, lat]) => projectScs(lon, lat, inset)),
    true
  );
  const scsDashPaths = TEN_DASH_LINE_WGS84.map((seg) =>
    pointsToPath(seg.map(([lon, lat]) => projectScs(lon, lat, inset)), false)
  );
  const dotScale = inset.width < 90 ? 0.78 : 1.0;
  const scsIslandDots = SCS_ISLAND_GROUPS_WGS84.map((item) => {
    const [cx, cy] = projectScs(item.lon, item.lat, inset);
    return {
      cx: Number(cx.toFixed(1)),
      cy: Number(cy.toFixed(1)),
      r: Number((item.r * dotScale).toFixed(2)),
      group: item.group
    };
  });

  return {
    bounds,
    inset,
    islands: {
      hainanPath,
      taiwanPath,
      diaoyuPoints
    },
    scs: {
      coastPath: scsCoastPath,
      hainanPath: scsHainanPath,
      taiwanPath: scsTaiwanPath,
      dashPaths: scsDashPaths,
      islandDots: scsIslandDots,
      titleX: Number((inset.x + inset.width / 2).toFixed(1)),
      titleY: Number((inset.y + inset.height - 4).toFixed(1)),
      titleFontSize: inset.width < 90 ? 8.5 : 10
    }
  };
}

function fillPolygonScanline(poly, grid, cols, rows, cellSize, bounds) {
  const n = poly.length;
  const xs = new Float64Array(n);
  const ys = new Float64Array(n);
  for (let i = 0; i < n; i += 1) {
    xs[i] = bounds.offsetX + poly[i][0] * bounds.mapW;
    ys[i] = bounds.offsetY + poly[i][1] * bounds.mapH;
  }

  const intersections = [];
  for (let row = 0; row < rows; row += 1) {
    const py = (row + 0.5) * cellSize;
    intersections.length = 0;
    for (let i = 0, j = n - 1; i < n; j = i, i += 1) {
      const yi = ys[i];
      const yj = ys[j];
      if ((yi > py) !== (yj > py)) {
        intersections.push(xs[i] + ((py - yi) * (xs[j] - xs[i])) / (yj - yi));
      }
    }
    if (intersections.length < 2) continue;
    intersections.sort((a, b) => a - b);
    const rowOffset = row * cols;
    for (let k = 0; k + 1 < intersections.length; k += 2) {
      const c0 = Math.max(0, Math.floor(intersections[k] / cellSize));
      const c1 = Math.min(cols - 1, Math.floor(intersections[k + 1] / cellSize));
      for (let col = c0; col <= c1; col += 1) {
        grid[rowOffset + col] = 1;
      }
    }
  }
}

/**
 * Rasterizes the China silhouette onto a 2px grid, optionally excluding an inset rectangle,
 * and builds a 2D summed-area table + interior distance transform.
 */
export function buildChinaMask(width, height, padding = 4, cellSize = 2, options = {}) {
  const cols = Math.max(1, Math.ceil(width / cellSize));
  const rows = Math.max(1, Math.ceil(height / cellSize));
  const bounds = options.bounds || fitChinaBounds(width, height, padding);
  const grid = new Uint8Array(cols * rows);

  for (const poly of CHINA_POLYGONS) {
    fillPolygonScanline(poly, grid, cols, rows, cellSize, bounds);
  }

  // Carve out the South China Sea inset region (+ breathing margin) so keywords never sit under it.
  if (options.excludeRect) {
    const margin = options.excludeMargin ?? 4;
    const { x, y, width: ew, height: eh } = options.excludeRect;
    const c0 = Math.max(0, Math.floor((x - margin) / cellSize));
    const c1 = Math.min(cols - 1, Math.ceil((x + ew + margin) / cellSize));
    const r0 = Math.max(0, Math.floor((y - margin) / cellSize));
    const r1 = Math.min(rows - 1, Math.ceil((y + eh + margin) / cellSize));
    for (let r = r0; r <= r1; r += 1) {
      const rowOff = r * cols;
      for (let c = c0; c <= c1; c += 1) {
        grid[rowOff + c] = 0;
      }
    }
  }

  const stride = cols + 1;
  const sat = new Int32Array((rows + 1) * stride);
  let insideCells = 0;
  for (let r = 0; r < rows; r += 1) {
    let rowSum = 0;
    const gridRow = r * cols;
    const satRow = (r + 1) * stride;
    const prevRow = r * stride;
    for (let c = 0; c < cols; c += 1) {
      const val = grid[gridRow + c];
      insideCells += val;
      rowSum += val;
      sat[satRow + c + 1] = sat[prevRow + c + 1] + rowSum;
    }
  }

  // Two-pass Manhattan distance transform from exterior boundary into interior.
  const distToEdge = new Uint16Array(cols * rows);
  const inf = cols + rows;
  for (let r = 0; r < rows; r += 1) {
    const rowOff = r * cols;
    for (let c = 0; c < cols; c += 1) {
      const idx = rowOff + c;
      if (grid[idx] === 0) {
        distToEdge[idx] = 0;
      } else {
        const up = r > 0 ? distToEdge[idx - cols] : 0;
        const left = c > 0 ? distToEdge[idx - 1] : 0;
        distToEdge[idx] = Math.min(inf, Math.min(up, left) + 1);
      }
    }
  }
  for (let r = rows - 1; r >= 0; r -= 1) {
    const rowOff = r * cols;
    for (let c = cols - 1; c >= 0; c -= 1) {
      const idx = rowOff + c;
      if (grid[idx] === 0) continue;
      const down = r + 1 < rows ? distToEdge[idx + cols] : 0;
      const right = c + 1 < cols ? distToEdge[idx + 1] : 0;
      const best = Math.min(down, right) + 1;
      if (best < distToEdge[idx]) distToEdge[idx] = best;
    }
  }

  function containsPoint(x, y) {
    const col = Math.floor(x / cellSize);
    const row = Math.floor(y / cellSize);
    if (col < 0 || col >= cols || row < 0 || row >= rows) return false;
    return grid[row * cols + col] === 1;
  }

  function coverage(left, top, right, bottom) {
    const c0 = Math.max(0, Math.floor(left / cellSize));
    const r0 = Math.max(0, Math.floor(top / cellSize));
    const c1 = Math.min(cols, Math.ceil(right / cellSize));
    const r1 = Math.min(rows, Math.ceil(bottom / cellSize));
    const total = (c1 - c0) * (r1 - r0);
    if (total <= 0) return 0;
    const inside = sat[r1 * stride + c1] - sat[r0 * stride + c1] - sat[r1 * stride + c0] + sat[r0 * stride + c0];
    return inside / total;
  }

  function toCanvas(nx, ny) {
    return [bounds.offsetX + nx * bounds.mapW, bounds.offsetY + ny * bounds.mapH];
  }

  return {
    bounds,
    cols,
    rows,
    cellSize,
    grid,
    distToEdge,
    insideArea: insideCells * cellSize * cellSize,
    containsPoint,
    coverage,
    toCanvas
  };
}
