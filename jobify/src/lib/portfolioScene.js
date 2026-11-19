/**
 * The hero of a candidate's portfolio: a constellation of their skills, in WebGL (three.js).
 *
 * One bright point per skill (12 to 48), joined to its two nearest neighbours, inside a dim field of background stars. The shape
 * is seeded from the person's name, so everyone gets their own constellation and a reload gives the same one. It turns slowly,
 * leans toward the pointer, and is pulled back and faded as the hero scrolls away (`setProgress`, driven by GSAP ScrollTrigger).
 *
 * This module is only ever loaded by dynamic import (PortfolioView.jsx) and only on a device `motionPlan()` allows: three.js is far
 * larger than the page, so a phone, a "save data" visitor, a weak device or anyone who prefers reduced motion never downloads it.
 *
 * Care taken: rendering pauses while the hero is off screen or the tab is hidden; pixel ratio is capped; everything (geometry,
 * materials, renderer, the GL context, observers, listeners) is released by dispose(); if WebGL cannot start, mountScene
 * returns null and the page simply has no scene.
 */

import {
  AdditiveBlending, BufferGeometry, Color, Float32BufferAttribute, Group, LineBasicMaterial, LineSegments, NormalBlending, PerspectiveCamera,
  Points, Scene, ShaderMaterial, WebGLRenderer,
} from "three";

const PALETTE = {
  dark: { node: "#FFB020", star: "#8FA8FF", line: "#8FA8FF", lineAlpha: 0.3, starAlpha: 0.55, additive: true },
  light: { node: "#B86A00", star: "#1B2A6B", line: "#1B2A6B", lineAlpha: 0.22, starAlpha: 0.5, additive: false },
};

const VERTEX = `
attribute float aSize;
attribute float aPhase;
uniform float uTime;
uniform float uPx;
varying float vTwinkle;
void main() {
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  vTwinkle = 0.82 + 0.18 * sin(uTime * 1.2 + aPhase);
  gl_PointSize = aSize * vTwinkle * uPx * (7.0 / -mv.z);
  gl_Position = projectionMatrix * mv;
}`;

const FRAGMENT = `
uniform vec3 uColor;
uniform float uOpacity;
varying float vTwinkle;
void main() {
  float d = length(gl_PointCoord - 0.5);
  float a = smoothstep(0.5, 0.05, d);
  gl_FragColor = vec4(uColor, a * uOpacity * vTwinkle);
}`;

/** A small seeded random generator, so a name always gives the same layout. */
export function seeded(seed) {
  let s = seed >>> 0 || 1;
  return () => {
    s = (Math.imul(s, 1664525) + 1013904223) >>> 0;
    return s / 4294967296;
  };
}

export function hashSeed(text) {
  let h = 2166136261;
  for (const ch of String(text || "")) h = Math.imul(h ^ ch.codePointAt(0), 16777619) >>> 0;
  return h || 1;
}

/** Node positions on a jittered Fibonacci sphere (even, but never a perfect ball), the nearest-neighbour links, and the star field. */
export function buildLayout(count, seed) {
  const rand = seeded(seed);
  const n = Math.max(12, Math.min(48, Math.round(count) || 12));
  const nodes = [];
  const golden = Math.PI * (3 - Math.sqrt(5));
  for (let i = 0; i < n; i += 1) {
    const y = 1 - (i / (n - 1)) * 2;
    const r = Math.sqrt(Math.max(0, 1 - y * y));
    const theta = golden * i + rand() * 0.5;
    const radius = 2.2 + (rand() - 0.5) * 0.9;
    nodes.push([Math.cos(theta) * r * radius, y * radius * 0.9, Math.sin(theta) * r * radius]);
  }
  const links = new Set();
  nodes.forEach((a, i) => {
    nodes
      .map((b, j) => [j, (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2])
      .filter(([j]) => j !== i)
      .sort((x, y) => x[1] - y[1])
      .slice(0, 2)
      .forEach(([j]) => links.add(i < j ? `${i}-${j}` : `${j}-${i}`));
  });
  const stars = [];
  for (let i = 0; i < 170; i += 1) {
    const u = rand() * 2 - 1;
    const t = rand() * Math.PI * 2;
    const r = 5 + rand() * 4;
    const k = Math.sqrt(1 - u * u);
    stars.push([Math.cos(t) * k * r, u * r * 0.8, Math.sin(t) * k * r]);
  }
  return { nodes, links: [...links].map((l) => l.split("-").map(Number)), stars };
}

function pointsGeometry(positions, size, rand) {
  const g = new BufferGeometry();
  g.setAttribute("position", new Float32BufferAttribute(positions.flat(), 3));
  g.setAttribute("aSize", new Float32BufferAttribute(positions.map(() => size * (0.7 + rand() * 0.6)), 1));
  g.setAttribute("aPhase", new Float32BufferAttribute(positions.map(() => rand() * Math.PI * 2), 1));
  return g;
}

/** Start the scene in `container`. Returns { dispose, setTheme, setProgress } or null if WebGL cannot start. */
export function mountScene(container, { count = 24, seed = "x", theme = "dark" } = {}) {
  let renderer;
  try {
    renderer = new WebGLRenderer({ antialias: true, alpha: true, powerPreference: "low-power" });
  } catch {
    return null;
  }
  const px = Math.min(window.devicePixelRatio || 1, 1.75);
  renderer.setPixelRatio(px);
  renderer.setClearColor(0x000000, 0);
  const canvas = renderer.domElement;
  canvas.setAttribute("aria-hidden", "true");
  canvas.style.cssText = "width:100%;height:100%;display:block;touch-action:none";
  container.appendChild(canvas);

  const scene = new Scene();
  const camera = new PerspectiveCamera(42, 1, 0.1, 60);
  camera.position.set(0, 0, 8.4);
  const group = new Group();
  scene.add(group);

  const layout = buildLayout(count, hashSeed(seed));
  const rand = seeded(hashSeed(seed) ^ 0x9e3779b9);
  const uniforms = (color) => ({ uTime: { value: 0 }, uPx: { value: px * 14 }, uColor: { value: new Color(color) }, uOpacity: { value: 1 } });

  const nodeMat = new ShaderMaterial({ vertexShader: VERTEX, fragmentShader: FRAGMENT, uniforms: uniforms("#fff"), transparent: true, depthWrite: false });
  const starMat = new ShaderMaterial({ vertexShader: VERTEX, fragmentShader: FRAGMENT, uniforms: uniforms("#fff"), transparent: true, depthWrite: false });
  const lineMat = new LineBasicMaterial({ color: "#fff", transparent: true, depthWrite: false });
  const nodeGeo = pointsGeometry(layout.nodes, 1.6, rand);
  const starGeo = pointsGeometry(layout.stars, 0.32, rand);
  const lineGeo = new BufferGeometry();
  lineGeo.setAttribute("position", new Float32BufferAttribute(layout.links.flatMap(([a, b]) => [...layout.nodes[a], ...layout.nodes[b]]), 3));
  group.add(new Points(starGeo, starMat), new LineSegments(lineGeo, lineMat), new Points(nodeGeo, nodeMat));

  let palette = PALETTE.dark;
  let progress = 0;
  const applyPalette = () => {
    nodeMat.uniforms.uColor.value.set(palette.node);
    starMat.uniforms.uColor.value.set(palette.star);
    lineMat.color.set(palette.line);
    const blending = palette.additive ? AdditiveBlending : NormalBlending;
    for (const m of [nodeMat, starMat, lineMat]) { m.blending = blending; m.needsUpdate = true; }
    nodeMat.uniforms.uOpacity.value = (1 - progress * 0.9);
    starMat.uniforms.uOpacity.value = palette.starAlpha * (1 - progress * 0.9);
    lineMat.opacity = palette.lineAlpha * (1 - progress);
  };
  const setTheme = (name) => { palette = PALETTE[name] || PALETTE.dark; applyPalette(); };
  const setProgress = (p) => {
    progress = Math.max(0, Math.min(1, p || 0));
    group.scale.setScalar(1 + progress * 0.45);
    applyPalette();
  };
  setTheme(theme);

  // size to the container
  const resize = () => {
    const w = Math.max(1, container.clientWidth);
    const h = Math.max(1, container.clientHeight);
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    camera.updateProjectionMatrix();
    camera.position.x = w / h > 1.2 ? -0.9 : 0;       // wide: sit the cluster right of the headline
  };
  const ro = new ResizeObserver(resize);
  ro.observe(container);
  resize();

  // the pointer, over the whole hero, eased
  const hero = container.closest("[data-pf-hero]") || container;
  const target = { x: 0, y: 0 };
  const current = { x: 0, y: 0 };
  const onMove = (e) => {
    const r = hero.getBoundingClientRect();
    target.x = ((e.clientX - r.left) / Math.max(1, r.width)) * 2 - 1;
    target.y = ((e.clientY - r.top) / Math.max(1, r.height)) * 2 - 1;
  };
  hero.addEventListener("pointermove", onMove, { passive: true });

  // render only while the hero is visible and the tab is shown
  let raf = 0;
  let onScreen = true;
  const t0 = performance.now();
  const frame = (now) => {
    raf = requestAnimationFrame(frame);
    const t = (now - t0) / 1000;
    current.x += (target.x - current.x) * 0.05;
    current.y += (target.y - current.y) * 0.05;
    group.rotation.y = t * 0.07 + current.x * 0.5;
    group.rotation.x = current.y * 0.25;
    nodeMat.uniforms.uTime.value = t;
    starMat.uniforms.uTime.value = t;
    renderer.render(scene, camera);
  };
  const sync = () => {
    const run = onScreen && !document.hidden;
    if (run && !raf) raf = requestAnimationFrame(frame);
    if (!run && raf) { cancelAnimationFrame(raf); raf = 0; }
  };
  const io = new IntersectionObserver((entries) => { onScreen = entries.some((e) => e.isIntersecting); sync(); }, { threshold: 0 });
  io.observe(container);
  document.addEventListener("visibilitychange", sync);
  sync();

  let disposed = false;
  const dispose = () => {
    if (disposed) return;
    disposed = true;
    cancelAnimationFrame(raf);
    io.disconnect();
    ro.disconnect();
    hero.removeEventListener("pointermove", onMove);
    document.removeEventListener("visibilitychange", sync);
    for (const o of [nodeGeo, starGeo, lineGeo, nodeMat, starMat, lineMat]) o.dispose();
    renderer.dispose();
    renderer.forceContextLoss();
    canvas.remove();
  };
  return { dispose, setTheme, setProgress };
}
