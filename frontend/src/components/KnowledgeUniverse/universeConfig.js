export const colors = {
  space: '#03060f',
  core: '#ffd9a3',
  coreEmission: '#ffb45f',
  inner: '#9fd8ff',
  outer: '#b7c8e6',
  selected: '#ffe6b8',
  atmosphere: '#6fb6ff',
  orbit: ['#ffcf8a', '#8cc8ff', '#c9b0ff', '#7fe0d0'],
  edge: [92, 138, 206],
  strongEdge: [146, 190, 255],
  activeEdge: [255, 205, 138]
};

export const sceneConfig = {
  // Historical solar-system composition: the gold core at the centre, textured
  // planets in three radial bands and genuine co-occurrence communities sharing
  // an orbital anchor. These values come from the restored pre-V3 scene.
  radius: 348,
  radiusBands: { core: [9, 17], inner: [112, 186], outer: [236, 356] },
  orbitRadii: [148, 212, 280, 338],
  backgroundGiants: [
    { position: [-880, 235, -1150], size: 70, surface: 'gasAmber', ring: true, tilt: [0.42, 0.18, -0.24] },
    { position: [1060, -300, -880], size: 46, surface: 'ocean', ring: false, tilt: [0.1, 0.2, 0.3] }
  ],
  maxPixelRatio: 1.5,
  softwarePixelBudget: 780000,
  focusDistance: 240,
  focusPanelOffset: 0.2,
  cameraDuration: 1100,
  entranceDuration: 3600,
  // Frame the real node cloud by projecting it, not by trusting the nominal
  // bounding radius: the tilted disc needs far more distance at the near edge
  // than a sphere of the same radius would suggest. Margin .9 keeps the whole
  // system and its labels inside the lens while still filling ~80% of its height.
  overviewScale: 1,
  overviewMargin: 0.9,
  overviewLift: 0.04,
  orbitSpeed: 0.02,
  maxLabels: 9,
  nearMaxLabels: 14,
  // The restored system is physically compact (radius ~356), so "close" is a
  // much shorter camera distance than the V3 galaxy needed. Keep the sparse
  // overview labels from V3 and unlock the nearby cloud only on a real approach.
  closeLabelDistance: 470,
  nearLabelDistance: 220,
  labelInterval: 78,
  graphRefresh: 22000,
  flowingEdgeLimit: 10,
  bloom: { threshold: 0.58, strength: 0.55, radius: 0.7, resolution: 0.5 }
};

export const cameraViews = {
  // Historical observing angle: a low three-quarter view keeps the rings and
  // the central sun readable while the outer disc still recedes into depth.
  front: [0.12, 0.4, 1],
  side: [1, 0.16, 0.12],
  top: [0.001, 1, 0.001]
};
