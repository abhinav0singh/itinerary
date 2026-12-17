"use client";

import { useEffect, useRef } from "react";
import * as THREE from "three";
import { useReducedMotion } from "@/hooks/use-reduced-motion";

/**
 * Landing hero: a winter night-into-dawn railway in fog, in three.js.
 * An Indian electric loco (red, cream band) pulls lit blue coaches along an
 * embankment under overhead-wire masts, its headlight cutting through drifting
 * grey fog. Palette from the two paintings: paper sky, Prussian hills, vermilion.
 * Pauses offscreen; a single still frame with reduced motion.
 */

const PAPER = 0xe9e5da;
const INK = 0x1f2630;
const VERMILION = 0xa9402b;
const CREAM = 0xf1e6cc;
const COACH = 0x3f6886;

/** Smooth pseudo-noise from a few sines: good enough for low hills. */
function hills(x: number, z: number) {
  return Math.sin(x * 0.045) * 2.2 + Math.sin(z * 0.06 + 1.3) * 1.8 + Math.sin((x + z) * 0.11) * 0.7 + Math.sin(x * 0.17 - z * 0.13) * 0.35;
}

function fogTexture() {
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const g = c.getContext("2d")!;
  const grd = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  grd.addColorStop(0, "rgba(255,255,255,0.9)");
  grd.addColorStop(0.45, "rgba(240,240,238,0.45)");
  grd.addColorStop(1, "rgba(235,235,232,0)");
  g.fillStyle = grd;
  g.fillRect(0, 0, 128, 128);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

function glowTexture() {
  const c = document.createElement("canvas");
  c.width = c.height = 128;
  const g = c.getContext("2d")!;
  const grd = g.createRadialGradient(64, 64, 0, 64, 64, 64);
  grd.addColorStop(0, "rgba(255,244,214,1)");
  grd.addColorStop(0.2, "rgba(255,226,160,0.7)");
  grd.addColorStop(1, "rgba(255,210,140,0)");
  g.fillStyle = grd;
  g.fillRect(0, 0, 128, 128);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

function box(w: number, h: number, d: number, color: number, opts: Partial<THREE.MeshStandardMaterialParameters> = {}) {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), new THREE.MeshStandardMaterial({ color, roughness: 0.7, metalness: 0.05, ...opts }));
  m.castShadow = true;
  return m;
}

/** Car body along +X. Loco = WAP-7-like: red, cream band, sloped cab ends, pantograph. */
function makeLoco(glow: THREE.Texture) {
  const g = new THREE.Group();
  const L = 19;
  const body = box(L, 3.0, 3.1, VERMILION, { roughness: 0.55 });
  body.position.y = 2.6;
  g.add(body);
  const band = box(L + 0.02, 0.38, 3.12, CREAM);
  band.position.y = 2.35;
  g.add(band);
  const roof = box(L - 1.2, 0.35, 2.7, 0x6b6f74, { metalness: 0.3 });
  roof.position.y = 4.25;
  g.add(roof);
  // cab windscreens at both ends
  for (const s of [1, -1]) {
    const ws = box(0.08, 0.9, 2.3, 0x1a2430, { roughness: 0.2, metalness: 0.4 });
    ws.position.set((s * L) / 2 + s * 0.01, 3.35, 0);
    g.add(ws);
  }
  // pantograph
  const pant = new THREE.Group();
  const armMat = new THREE.MeshStandardMaterial({ color: 0x2b2f35, metalness: 0.6, roughness: 0.4 });
  const a1 = new THREE.Mesh(new THREE.BoxGeometry(0.08, 1.6, 0.08), armMat);
  a1.position.set(0.4, 0.75, 0);
  a1.rotation.z = -0.55;
  const a2 = new THREE.Mesh(new THREE.BoxGeometry(0.08, 1.4, 0.08), armMat);
  a2.position.set(0.2, 1.75, 0);
  a2.rotation.z = 0.6;
  const shoe = new THREE.Mesh(new THREE.BoxGeometry(0.15, 0.08, 1.7), armMat);
  shoe.position.set(-0.15, 2.35, 0);
  pant.add(a1, a2, shoe);
  pant.position.set(-L / 4, 4.4, 0);
  g.add(pant);
  // bogies
  for (const x of [-L / 3, L / 3]) {
    const b = box(4, 0.8, 2.4, 0x2a2d31);
    b.position.set(x, 0.75, 0);
    g.add(b);
  }
  // headlight
  const lamp = new THREE.Mesh(new THREE.CircleGeometry(0.28, 20), new THREE.MeshBasicMaterial({ color: 0xfff3d0 }));
  lamp.position.set(L / 2 + 0.06, 3.95, 0);
  lamp.rotation.y = Math.PI / 2;
  g.add(lamp);
  const halo = new THREE.Sprite(new THREE.SpriteMaterial({ map: glow, color: 0xffe2a6, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false }));
  halo.scale.set(9, 9, 1);
  halo.position.set(L / 2 + 0.6, 3.95, 0);
  g.add(halo);
  // beam: open cone pointing forward, faint
  const coneGeo = new THREE.ConeGeometry(4.2, 34, 32, 1, true);
  coneGeo.translate(0, -17, 0);
  coneGeo.rotateZ(Math.PI / 2);
  const cone = new THREE.Mesh(
    coneGeo,
    new THREE.MeshBasicMaterial({ color: 0xffe7b0, transparent: true, opacity: 0.07, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide }),
  );
  cone.position.set(L / 2 + 0.3, 3.7, 0);
  g.add(cone);
  const spot = new THREE.SpotLight(0xffe7b8, 60, 60, 0.45, 0.6, 1.2);
  spot.position.set(L / 2 + 0.3, 3.9, 0);
  spot.target.position.set(L / 2 + 20, 0.5, 0);
  g.add(spot, spot.target);
  g.userData.len = L;
  return g;
}

/** ICF/LHB-like coach: blue, cream stripe, warm lit windows. */
function makeCoach() {
  const g = new THREE.Group();
  const L = 21;
  const body = box(L, 2.9, 3.0, COACH, { roughness: 0.6 });
  body.position.y = 2.55;
  g.add(body);
  const stripe = box(L + 0.02, 0.22, 3.02, CREAM);
  stripe.position.y = 1.55;
  g.add(stripe);
  const roof = box(L, 0.45, 2.6, 0x8c949b);
  roof.position.y = 4.2;
  g.add(roof);
  const winMat = new THREE.MeshStandardMaterial({ color: 0xffe0a0, emissive: 0xffc870, emissiveIntensity: 1.1 });
  const winGeo = new THREE.BoxGeometry(0.75, 0.6, 3.04);
  const wins = new THREE.InstancedMesh(winGeo, winMat, 14);
  const m = new THREE.Matrix4();
  for (let i = 0; i < 14; i++) {
    m.makeTranslation(-L / 2 + 1.4 + i * 1.4, 2.95, 0);
    wins.setMatrixAt(i, m);
  }
  g.add(wins);
  for (const x of [-L / 3, L / 3]) {
    const b = box(3.4, 0.7, 2.4, 0x2a2d31);
    b.position.set(x, 0.7, 0);
    g.add(b);
  }
  g.userData.len = L;
  return g;
}

export function Hero3D({ className }: { className?: string }) {
  const host = useRef<HTMLDivElement>(null);
  const reduced = useReducedMotion();

  useEffect(() => {
    const el = host.current;
    if (!el) return;
    let w = el.clientWidth;
    let h = el.clientHeight;

    const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.75));
    renderer.setSize(w, h);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.05;
    renderer.shadowMap.enabled = true;
    renderer.shadowMap.type = THREE.PCFShadowMap;
    el.appendChild(renderer.domElement);
    renderer.domElement.setAttribute("aria-hidden", "true");

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(PAPER);
    scene.fog = new THREE.Fog(PAPER, 45, 230);

    const camera = new THREE.PerspectiveCamera(32, w / h, 0.5, 600);
    const camBase = new THREE.Vector3(-34, 9.5, 46);
    const look = new THREE.Vector3(10, 2.5, -6);

    // Light: cool sky, warm low sun behind the fog.
    scene.add(new THREE.HemisphereLight(0xf4efe4, 0x6d7266, 1.05));
    const sun = new THREE.DirectionalLight(0xffe9c8, 1.6);
    sun.position.set(60, 40, -80);
    sun.castShadow = true;
    sun.shadow.mapSize.set(1024, 1024);
    Object.assign(sun.shadow.camera, { left: -80, right: 80, top: 40, bottom: -40, near: 1, far: 260 });
    scene.add(sun);

    // Sun disc in the haze.
    const disc = new THREE.Mesh(new THREE.CircleGeometry(16, 48), new THREE.MeshBasicMaterial({ color: 0xf8f2e2, fog: false, transparent: true, opacity: 0.9 }));
    disc.position.set(70, 34, -220);
    scene.add(disc);

    // Far ridges (Friedrich layers): flat silhouettes that the fog fades.
    const ridgeColors = [0x9aa7b4, 0x7d8ea1, 0x5e7389];
    ridgeColors.forEach((c, k) => {
      const shape = new THREE.Shape();
      shape.moveTo(-400, -5);
      for (let x = -400; x <= 400; x += 18) shape.lineTo(x, 10 + k * -3 + Math.sin(x * 0.03 + k * 2) * 7 + Math.sin(x * 0.011 + k) * 9 + ((x * 7 + k * 13) % 5));
      shape.lineTo(400, -5);
      const m = new THREE.Mesh(new THREE.ShapeGeometry(shape), new THREE.MeshBasicMaterial({ color: c }));
      m.position.set(0, -2, -230 + k * 30);
      scene.add(m);
    });

    // Terrain with a flat bed along the track.
    const trackZ = (x: number) => Math.sin(x * 0.012) * 9 + Math.sin(x * 0.031 + 0.8) * 2.5;
    const tg = new THREE.PlaneGeometry(520, 300, 150, 90);
    tg.rotateX(-Math.PI / 2);
    const pos = tg.attributes.position;
    const colors: number[] = [];
    const cLow = new THREE.Color(0x7f8a6c);
    const cHigh = new THREE.Color(0xb3ae92);
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i);
      const z = pos.getZ(i);
      const d = Math.abs(z - trackZ(x));
      const flat = THREE.MathUtils.smoothstep(d, 6, 26);
      const y = hills(x, z) * flat - 0.4 * (1 - flat);
      pos.setY(i, y);
      const c = cLow.clone().lerp(cHigh, THREE.MathUtils.clamp((y + 2) / 6, 0, 1));
      colors.push(c.r, c.g, c.b);
    }
    tg.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));
    tg.computeVertexNormals();
    const ground = new THREE.Mesh(tg, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 1, flatShading: true }));
    ground.receiveShadow = true;
    scene.add(ground);

    // Track curve.
    const pts: THREE.Vector3[] = [];
    for (let x = -260; x <= 260; x += 10) pts.push(new THREE.Vector3(x, 0, trackZ(x)));
    const curve = new THREE.CatmullRomCurve3(pts);
    const CL = curve.getLength();
    const N = 900;
    const frames = curve.computeFrenetFrames(N, false);
    const side = (i: number) => {
      const t = curve.getTangentAt(i / N);
      return new THREE.Vector3(-t.z, 0, t.x).normalize();
    };

    // Embankment (ballast) as a ribbon with sloped sides.
    const bPos: number[] = [];
    const bIdx: number[] = [];
    const prof = [
      [-4.6, -0.6],
      [-2.4, 0.45],
      [2.4, 0.45],
      [4.6, -0.6],
    ];
    for (let i = 0; i <= N; i++) {
      const p = curve.getPointAt(i / N);
      const s = side(i);
      for (const [o, y] of prof) bPos.push(p.x + s.x * o, y, p.z + s.z * o);
      if (i < N) {
        const a = i * 4;
        for (let k = 0; k < 3; k++) bIdx.push(a + k, a + k + 4, a + k + 1, a + k + 1, a + k + 4, a + k + 5);
      }
    }
    const bg = new THREE.BufferGeometry();
    bg.setAttribute("position", new THREE.Float32BufferAttribute(bPos, 3));
    bg.setIndex(bIdx);
    bg.computeVertexNormals();
    const ballast = new THREE.Mesh(bg, new THREE.MeshStandardMaterial({ color: 0x8f877a, roughness: 1, side: THREE.DoubleSide }));
    ballast.receiveShadow = true;
    scene.add(ballast);
    void frames;

    // Sleepers.
    const SLEEPERS = Math.floor(CL / 0.75);
    const sleepers = new THREE.InstancedMesh(new THREE.BoxGeometry(0.28, 0.16, 2.7), new THREE.MeshStandardMaterial({ color: 0x5b5650, roughness: 0.9 }), SLEEPERS);
    const m4 = new THREE.Matrix4();
    const q = new THREE.Quaternion();
    const up = new THREE.Vector3(0, 1, 0);
    for (let i = 0; i < SLEEPERS; i++) {
      const u = i / SLEEPERS;
      const p = curve.getPointAt(u);
      const t = curve.getTangentAt(u);
      q.setFromAxisAngle(up, Math.atan2(-t.z, t.x));
      m4.compose(new THREE.Vector3(p.x, 0.52, p.z), q, new THREE.Vector3(1, 1, 1));
      sleepers.setMatrixAt(i, m4);
    }
    sleepers.receiveShadow = true;
    scene.add(sleepers);

    // Rails: two steel tubes offset from the centre line.
    const railMat = new THREE.MeshStandardMaterial({ color: 0x9aa0a6, metalness: 0.8, roughness: 0.35 });
    for (const off of [-0.84, 0.84]) {
      const rp: THREE.Vector3[] = [];
      for (let i = 0; i <= 260; i++) {
        const u = i / 260;
        const p = curve.getPointAt(u);
        const t = curve.getTangentAt(u);
        const s = new THREE.Vector3(-t.z, 0, t.x).normalize();
        rp.push(new THREE.Vector3(p.x + s.x * off, 0.66, p.z + s.z * off));
      }
      scene.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(rp), 600, 0.075, 5, false), railMat));
    }

    // Overhead-wire masts and the contact wire.
    const MASTS = Math.floor(CL / 14);
    const mastMat = new THREE.MeshStandardMaterial({ color: 0x4a5058, metalness: 0.4, roughness: 0.6 });
    const masts = new THREE.InstancedMesh(new THREE.BoxGeometry(0.22, 7.2, 0.22), mastMat, MASTS);
    const arms = new THREE.InstancedMesh(new THREE.BoxGeometry(0.1, 0.1, 3.6), mastMat, MASTS);
    const wireP: THREE.Vector3[] = [];
    for (let i = 0; i < MASTS; i++) {
      const u = i / MASTS;
      const p = curve.getPointAt(u);
      const t = curve.getTangentAt(u);
      const s = new THREE.Vector3(-t.z, 0, t.x).normalize();
      const rot = Math.atan2(-t.z, t.x);
      q.setFromAxisAngle(up, rot);
      m4.compose(new THREE.Vector3(p.x - s.x * 3.6, 3.6, p.z - s.z * 3.6), q, new THREE.Vector3(1, 1, 1));
      masts.setMatrixAt(i, m4);
      m4.compose(new THREE.Vector3(p.x - s.x * 1.8, 6.6, p.z - s.z * 1.8), q, new THREE.Vector3(1, 1, 1));
      arms.setMatrixAt(i, m4);
      wireP.push(new THREE.Vector3(p.x, 6.45, p.z));
    }
    masts.castShadow = true;
    scene.add(masts, arms);
    scene.add(new THREE.Mesh(new THREE.TubeGeometry(new THREE.CatmullRomCurve3(wireP), 800, 0.03, 4, false), new THREE.MeshBasicMaterial({ color: INK })));

    // Train.
    const glow = glowTexture();
    const cars: THREE.Group[] = [makeLoco(glow), makeCoach(), makeCoach(), makeCoach(), makeCoach(), makeCoach()];
    cars.forEach((c) => scene.add(c));
    const GAP = 1.2;
    const offsets: number[] = [];
    let acc = 0;
    cars.forEach((c, i) => {
      if (i > 0) acc += cars[i - 1].userData.len / 2 + GAP + c.userData.len / 2;
      offsets.push(acc);
    });
    const tmp = new THREE.Vector3();
    const placeTrain = (head: number) => {
      cars.forEach((c, i) => {
        const d = head - offsets[i];
        const u = THREE.MathUtils.clamp(d / CL, 0.001, 0.999);
        const p = curve.getPointAt(u);
        const ahead = curve.getPointAt(Math.min(0.9995, u + 0.002));
        c.position.set(p.x, 0.55, p.z);
        tmp.copy(ahead).sub(p);
        c.rotation.y = Math.atan2(-tmp.z, tmp.x);
        c.visible = d > 2 && d < CL - 2;
      });
    };

    // Fog: drifting translucent grey sprites low over the land.
    const fogTex = fogTexture();
    const fogs: { s: THREE.Sprite; v: number; base: number }[] = [];
    for (let i = 0; i < 70; i++) {
      const mat = new THREE.SpriteMaterial({ map: fogTex, color: i % 3 ? 0xf3f2ee : 0xd8dbdf, transparent: true, opacity: 0.12 + Math.random() * 0.2, depthWrite: false });
      const s = new THREE.Sprite(mat);
      const sc = 18 + Math.random() * 34;
      s.scale.set(sc * 1.8, sc * 0.55, 1);
      const x = -150 + Math.random() * 300;
      s.position.set(x, 0.6 + Math.random() * 4, -90 + Math.random() * 80);
      scene.add(s);
      fogs.push({ s, v: 0.6 + Math.random() * 1.4, base: s.position.y });
    }

    // Interaction: mouse parallax and scroll dolly.
    const mouse = { x: 0, y: 0, tx: 0, ty: 0 };
    const onMove = (e: PointerEvent) => {
      mouse.tx = (e.clientX / window.innerWidth) * 2 - 1;
      mouse.ty = (e.clientY / window.innerHeight) * 2 - 1;
    };
    window.addEventListener("pointermove", onMove, { passive: true });

    let head = CL * 0.45;
    const speed = 7; // units per second, about 58 km/h at this scale
    let last = performance.now();
    let raf = 0;
    let visible = true;

    const frame = (now: number) => {
      const dt = Math.min(0.05, (now - last) / 1000);
      last = now;
      if (!reduced) {
        head += speed * dt;
        if (head > CL * 0.86) head = CL * 0.3;
        fogs.forEach((f) => {
          f.s.position.x += f.v * dt * 1.6;
          if (f.s.position.x > 160) f.s.position.x = -160;
          f.s.position.y = f.base + Math.sin(now * 0.0003 + f.v * 10) * 0.4;
        });
      }
      placeTrain(head);
      mouse.x += (mouse.tx - mouse.x) * 0.04;
      mouse.y += (mouse.ty - mouse.y) * 0.04;
      const sc = Math.min(1, window.scrollY / Math.max(1, h));
      const loco = cars[0].position;
      const narrowView = w < 700;
      camera.position.set(loco.x + (narrowView ? 30 : 36) + mouse.x * 3, 7.5 - mouse.y * 1.2 + sc * 5, loco.z + (narrowView ? 30 : 22) - sc * 4);
      camera.lookAt(loco.x - (narrowView ? 4 : 27) + sc * 8, narrowView ? 6 : 4.2, loco.z - (narrowView ? 2 : 22));
      renderer.render(scene, camera);
      if (!reduced && visible) raf = requestAnimationFrame(frame);
    };
    raf = requestAnimationFrame(frame);

    const io = new IntersectionObserver(([e]) => {
      const was = visible;
      visible = e.isIntersecting;
      if (visible && !was && !reduced) {
        last = performance.now();
        raf = requestAnimationFrame(frame);
      }
    });
    io.observe(el);

    const ro = new ResizeObserver(() => {
      w = el.clientWidth;
      h = el.clientHeight;
      renderer.setSize(w, h);
      camera.aspect = w / h;
      // Narrow screens: pull back so the train still reads.
      camera.fov = w < 700 ? 44 : 32;
      camera.updateProjectionMatrix();
      if (reduced) renderer.render(scene, camera);
    });
    ro.observe(el);

    return () => {
      cancelAnimationFrame(raf);
      io.disconnect();
      ro.disconnect();
      window.removeEventListener("pointermove", onMove);
      scene.traverse((o) => {
        const m = o as THREE.Mesh;
        m.geometry?.dispose?.();
        const mat = m.material as THREE.Material | THREE.Material[] | undefined;
        (Array.isArray(mat) ? mat : mat ? [mat] : []).forEach((x) => x.dispose());
      });
      fogTex.dispose();
      glow.dispose();
      renderer.dispose();
      renderer.domElement.remove();
    };
  }, [reduced]);

  return <div ref={host} className={className} />;
}
