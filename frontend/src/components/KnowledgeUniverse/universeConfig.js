export const colors = {
  space: '#07111d',
  core: '#ffd793',
  inner: '#96d8e7',
  outer: '#829fcb',
  selected: '#fff0c8',
  star: '#a4c7dd',
  orbit: '#7799bc',
  ambient: '#183b69',
  edge: [111, 163, 196],
  activeEdge: [255, 215, 162]
};

export const sceneConfig = {
  radius: 203,
  orbitRadii: [231, 252, 271],
  dustCount: 780,
  maxPixelRatio: 1.65,
  cameraDistance: 715,
  focusDistance: 255,
  cameraDuration: 820,
  orbitSpeed: 0.075,
  maxLabels: 14,
  nearMaxLabels: 24,
  closeLabelDistance: 510,
  labelInterval: 65,
  graphRefresh: 22000,
  baseEdgeOpacity: 0.33
};

export const cameraViews = {
  front: [0, 0, 1],
  side: [1, 0, 0],
  top: [0, 1, 0.001]
};
