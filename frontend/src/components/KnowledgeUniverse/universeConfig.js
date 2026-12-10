export const colors = {
  space: '#090714',
  core: '#eee2ff',
  coreEmission: '#cbb0f6',
  inner: '#a78be4',
  outer: '#bbadd1',
  selected: '#f5e7ff',
  dust: ['#d3c7f0', '#e8d9f0', '#b8a8de', '#c7b8d8'],
  atmosphere: '#a476d9',
  orbit: ['#ba9ae1', '#7f72c4', '#a69bd5'],
  edge: [168, 144, 201],
  strongEdge: [200, 162, 237],
  activeEdge: [233, 198, 255]
};

export const sceneConfig = {
  radius: 238,
  radiusBands: { core: [6, 77], inner: [88, 156], outer: [169, 228] },
  orbitRadii: [249, 281, 311],
  dustCount: 1000,
  maxPixelRatio: 1.5,
  softwarePixelBudget: 650000,
  focusDistance: 239,
  cameraDuration: 900,
  overviewHeight: 0.746,
  overviewWidth: 0.79,
  orbitSpeed: 0.053,
  maxLabels: 14,
  nearMaxLabels: 23,
  closeLabelDistance: 495,
  labelInterval: 78,
  graphRefresh: 22000,
  flowingEdgeLimit: 9,
  bloom: { threshold: 0.91, strength: 0.29, radius: 0.68, resolution: 0.47 }
};

export const cameraViews = {
  front: [0.06, 0.075, 1],
  side: [1, 0, 0],
  top: [0, 1, 0.001]
};
