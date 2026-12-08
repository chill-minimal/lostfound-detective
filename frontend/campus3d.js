// WebGL campus for the Found items page (bundled to static/campus3d.js by esbuild).
// Buildings rise with the number of items handed in there; coral pins mark lost reports.
// Renders only while on screen, respects prefers-reduced-motion, and never captures page scroll.

import {
  ACESFilmicToneMapping,
  AmbientLight,
  BoxGeometry,
  Color,
  ConeGeometry,
  DirectionalLight,
  Fog,
  Group,
  HemisphereLight,
  MathUtils,
  Mesh,
  MeshStandardMaterial,
  PCFSoftShadowMap,
  PerspectiveCamera,
  PlaneGeometry,
  Raycaster,
  Scene,
  SphereGeometry,
  SRGBColorSpace,
  Vector2,
  Vector3,
  WebGLRenderer,
} from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { RoundedBoxGeometry } from "three/examples/jsm/geometries/RoundedBoxGeometry.js";

const CENTER = { x: 250, y: 210 };
const SCALE = 0.1;
const FOOTPRINT = 3.4;
const COLORS = {
  ground: 0x101012,
  road: 0x1c1c20,
  idle: 0x2b2b31,
  found: 0xf2c14e,
  active: 0xffffff,
  lost: 0xff5a36,
};

const toScene = (z) => new Vector3((z.x - CENTER.x) * SCALE, 0, (z.y - CENTER.y) * SCALE);

export function createCampus(container, { roads = [], onSelect = () => {} } = {}) {
  const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const coarse = window.matchMedia("(pointer: coarse)").matches;

  const renderer = new WebGLRenderer({ antialias: true, alpha: true, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  renderer.outputColorSpace = SRGBColorSpace;
  renderer.toneMapping = ACESFilmicToneMapping;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = PCFSoftShadowMap;
  renderer.domElement.setAttribute("aria-hidden", "true");
  container.append(renderer.domElement);

  const labelLayer = document.createElement("div");
  labelLayer.className = "c3d-labels";
  labelLayer.setAttribute("aria-hidden", "true");
  container.append(labelLayer);

  const scene = new Scene();
  scene.fog = new Fog(0x0b0b0c, 55, 120);
  const camera = new PerspectiveCamera(32, 1, 0.1, 400);
  camera.position.set(34, 40, 46);

  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true;
  controls.dampingFactor = 0.06;
  controls.enablePan = false;
  controls.enableZoom = true;
  controls.zoomSpeed = 0.6;
  controls.minDistance = 45;
  controls.maxDistance = 150;
  controls.minPolarAngle = MathUtils.degToRad(28);
  controls.maxPolarAngle = MathUtils.degToRad(62);
  controls.autoRotate = !reduceMotion;
  controls.autoRotateSpeed = 0.55;
  controls.rotateSpeed = coarse ? 0.7 : 0.9;
  controls.target.set(0, 0, 2);
  renderer.domElement.style.touchAction = "none";
  controls.addEventListener("start", () => {
    controls.autoRotate = false;
  });

  scene.add(new HemisphereLight(0xfff4e0, 0x0d0d10, 0.9));
  scene.add(new AmbientLight(0xffffff, 0.15));
  const sun = new DirectionalLight(0xffffff, 2.2);
  sun.position.set(-24, 46, 22);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024);
  Object.assign(sun.shadow.camera, { left: -40, right: 40, top: 40, bottom: -40, near: 1, far: 120 });
  sun.shadow.radius = 4;
  scene.add(sun);

  const ground = new Mesh(
    new PlaneGeometry(220, 220),
    new MeshStandardMaterial({ color: COLORS.ground, roughness: 1 }),
  );
  ground.rotation.x = -Math.PI / 2;
  ground.receiveShadow = true;
  scene.add(ground);

  const roadGroup = new Group();
  const buildingGroup = new Group();
  scene.add(roadGroup, buildingGroup);

  const raycaster = new Raycaster();
  const pointer = new Vector2(2, 2);
  const buildings = new Map(); // name -> { mesh, pin, label, target, height, zone }
  let hovered = null;
  let active = "";
  let visible = true;
  let frame = 0;
  let disposed = false;
  const born = performance.now();

  function clear(group) {
    for (const child of [...group.children]) {
      group.remove(child);
      child.traverse?.((o) => {
        o.geometry?.dispose();
        o.material?.dispose?.();
      });
    }
  }

  function update(zones) {
    clear(roadGroup);
    clear(buildingGroup);
    labelLayer.replaceChildren();
    buildings.clear();
    const byName = Object.fromEntries(zones.map((z) => [z.name, z]));
    const roadMat = new MeshStandardMaterial({ color: COLORS.road, roughness: 0.95 });
    for (const [a, b] of roads) {
      if (!byName[a] || !byName[b]) continue;
      const p1 = toScene(byName[a]);
      const p2 = toScene(byName[b]);
      const length = p1.distanceTo(p2);
      const road = new Mesh(new BoxGeometry(length, 0.06, 1.1), roadMat);
      road.position.copy(p1).lerp(p2, 0.5);
      road.position.y = 0.03;
      road.rotation.y = -Math.atan2(p2.z - p1.z, p2.x - p1.x);
      road.receiveShadow = true;
      roadGroup.add(road);
    }

    const max = Math.max(1, ...zones.map((z) => z.found));
    for (const zone of zones) {
      const height = 0.9 + (zone.found / max) * 7.5;
      const material = new MeshStandardMaterial({
        color: zone.found ? COLORS.found : COLORS.idle,
        roughness: zone.found ? 0.42 : 0.8,
        metalness: zone.found ? 0.15 : 0,
        emissive: new Color(zone.found ? COLORS.found : 0x000000),
        emissiveIntensity: 0,
      });
      const mesh = new Mesh(new RoundedBoxGeometry(FOOTPRINT, 1, FOOTPRINT, 3, 0.28), material);
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      mesh.position.copy(toScene(zone));
      mesh.scale.y = reduceMotion ? height : 0.001;
      mesh.position.y = mesh.scale.y / 2;
      mesh.userData.zone = zone.name;
      buildingGroup.add(mesh);

      let pin = null;
      if (zone.lost) {
        pin = new Group();
        const pinMat = new MeshStandardMaterial({
          color: COLORS.lost,
          emissive: COLORS.lost,
          emissiveIntensity: 0.35,
          roughness: 0.4,
        });
        const head = new Mesh(new SphereGeometry(0.55, 24, 16), pinMat);
        head.position.y = 1.25;
        const tip = new Mesh(new ConeGeometry(0.3, 0.9, 20), pinMat);
        tip.rotation.x = Math.PI;
        tip.position.y = 0.55;
        head.castShadow = tip.castShadow = true;
        pin.add(head, tip);
        pin.position.copy(toScene(zone));
        buildingGroup.add(pin);
      }

      const label = document.createElement("span");
      label.className = "c3d-label";
      const name = document.createElement("b");
      name.textContent = zone.name;
      label.append(name);
      if (zone.found || zone.lost) {
        const meta = document.createElement("small");
        meta.textContent = [zone.found ? `${zone.found} found` : "", zone.lost ? `${zone.lost} lost` : ""]
          .filter(Boolean)
          .join(" · ");
        label.append(meta);
      } else {
        label.classList.add("is-quiet");
      }
      labelLayer.append(label);
      buildings.set(zone.name, { mesh, pin, label, height, zone, lift: 0 });
    }
    setActive(active);
  }

  function setActive(name) {
    active = name || "";
    for (const [key, b] of buildings) {
      const on = key === active;
      b.label.classList.toggle("is-active", on);
      b.mesh.material.color.set(on ? COLORS.active : b.zone.found ? COLORS.found : COLORS.idle);
      b.mesh.material.opacity = active && !on ? 0.55 : 1;
      b.mesh.material.transparent = Boolean(active && !on);
    }
  }

  function resize() {
    const { clientWidth: w, clientHeight: h } = container;
    if (!w || !h) return;
    renderer.setSize(w, h, false);
    camera.aspect = w / h;
    // Pull back on narrow screens so the whole campus fits.
    // Framing comes from CSS custom properties so each layout can keep the campus clear of its panels.
    const css = getComputedStyle(container);
    const num = (name, fallback) => Number.parseFloat(css.getPropertyValue(name)) || fallback;
    const fit = MathUtils.clamp(900 / w, 1, 1.9);
    camera.position.setLength(num("--frame-distance", 80) * fit);
    camera.setViewOffset(w, h, w * num("--frame-x", 0), h * num("--frame-y", 0), w, h);
    camera.updateProjectionMatrix();
  }
  const resizeObserver = new ResizeObserver(resize);
  resizeObserver.observe(container);

  const io = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    if (visible) loop();
  });
  io.observe(container);

  function pick(event) {
    const rect = renderer.domElement.getBoundingClientRect();
    pointer.set(
      ((event.clientX - rect.left) / rect.width) * 2 - 1,
      -((event.clientY - rect.top) / rect.height) * 2 + 1,
    );
    raycaster.setFromCamera(pointer, camera);
    const hit = raycaster.intersectObjects([...buildings.values()].map((b) => b.mesh))[0];
    return hit ? hit.object.userData.zone : null;
  }

  let downAt = null;
  renderer.domElement.addEventListener("pointermove", (e) => {
    hovered = pick(e);
    renderer.domElement.style.cursor = hovered ? "pointer" : coarse ? "default" : "grab";
  });
  renderer.domElement.addEventListener("pointerleave", () => {
    hovered = null;
  });
  renderer.domElement.addEventListener("pointerdown", (e) => {
    downAt = { x: e.clientX, y: e.clientY };
  });
  renderer.domElement.addEventListener("pointerup", (e) => {
    if (!downAt || Math.hypot(e.clientX - downAt.x, e.clientY - downAt.y) > 6) return; // it was a drag
    const name = pick(e);
    if (name) onSelect(name === active ? "" : name);
  });

  const projected = new Vector3();
  function loop() {
    if (disposed || !visible || document.hidden) return;
    cancelAnimationFrame(frame);
    frame = requestAnimationFrame(loop);
    const t = (performance.now() - born) / 1000;
    controls.update();

    let i = 0;
    for (const [name, b] of buildings) {
      // Grow in with a stagger, then ease hover lift.
      const grow = reduceMotion ? 1 : MathUtils.clamp((t - 0.15 - i * 0.06) / 0.9, 0, 1);
      const eased = 1 - (1 - grow) ** 3;
      b.lift = MathUtils.lerp(b.lift, hovered === name ? 0.9 : 0, 0.18);
      const h = Math.max(0.001, b.height * eased + b.lift);
      b.mesh.scale.y = h;
      b.mesh.position.y = h / 2;
      b.mesh.material.emissiveIntensity = MathUtils.lerp(
        b.mesh.material.emissiveIntensity,
        hovered === name && b.zone.found ? 0.18 : 0,
        0.18,
      );
      if (b.pin) b.pin.position.y = h + 0.2 + (reduceMotion ? 0 : Math.sin(t * 2.2 + i) * 0.18);

      projected.set(b.mesh.position.x, h + (b.pin ? 2.4 : 0.9), b.mesh.position.z).project(camera);
      const x = (projected.x * 0.5 + 0.5) * container.clientWidth;
      const y = (-projected.y * 0.5 + 0.5) * container.clientHeight;
      b.label.style.transform = `translate3d(${x.toFixed(1)}px, ${y.toFixed(1)}px, 0) translate(-50%, -100%)`;
      b.label.style.zIndex = String(1000 - Math.round(projected.z * 1000));
      i += 1;
    }
    renderer.render(scene, camera);
  }

  document.addEventListener("visibilitychange", loop);
  resize();
  loop();

  return {
    update,
    setActive,
    destroy() {
      disposed = true;
      cancelAnimationFrame(frame);
      resizeObserver.disconnect();
      io.disconnect();
      document.removeEventListener("visibilitychange", loop);
      controls.dispose();
      clear(roadGroup);
      clear(buildingGroup);
      renderer.dispose();
      container.replaceChildren();
    },
  };
}
