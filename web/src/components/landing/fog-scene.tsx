"use client";
/**
 * Landing hero scene: a locomotive headlight approaching through winter fog on a straight line.
 * One signature effect. Pauses when off-screen or the tab is hidden, caps pixel ratio, and disposes
 * every GPU resource on unmount. The parent only mounts it when WebGL works and motion is allowed.
 */
import { useEffect, useRef } from "react";
import * as THREE from "three";

function softTexture(size: number, draw: (ctx: CanvasRenderingContext2D, s: number) => void) {
  const c = document.createElement("canvas");
  c.width = c.height = size;
  draw(c.getContext("2d")!, size);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  return t;
}

/** Wispy fog puff: several offset radial blobs, so sprites don't read as circles. */
function fogTexture() {
  return softTexture(256, (g, s) => {
    let seed = 7;
    const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
    for (let i = 0; i < 26; i++) {
      const x = s * (0.2 + rnd() * 0.6), y = s * (0.3 + rnd() * 0.4), r = s * (0.12 + rnd() * 0.22);
      const grd = g.createRadialGradient(x, y, 0, x, y, r);
      grd.addColorStop(0, "rgba(255,255,255,0.16)");
      grd.addColorStop(1, "rgba(255,255,255,0)");
      g.fillStyle = grd;
      g.fillRect(0, 0, s, s);
    }
  });
}

function glowTexture() {
  return softTexture(128, (g, s) => {
    const grd = g.createRadialGradient(s / 2, s / 2, 0, s / 2, s / 2, s / 2);
    grd.addColorStop(0, "rgba(255,248,235,1)");
    grd.addColorStop(0.15, "rgba(255,214,160,0.75)");
    grd.addColorStop(0.45, "rgba(232,172,114,0.18)");
    grd.addColorStop(1, "rgba(232,172,114,0)");
    g.fillStyle = grd;
    g.fillRect(0, 0, s, s);
  });
}

export function FogScene({ onReady, className }: { onReady?: () => void; className?: string }) {
  const host = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const el = host.current;
    if (!el) return;
    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: window.devicePixelRatio < 2, alpha: false, powerPreference: "low-power" });
    } catch {
      return; // parent keeps the static poster
    }
    renderer.setPixelRatio(Math.min(window.devicePixelRatio, 1.5));
    renderer.setClearColor(0x0b1014);
    renderer.domElement.setAttribute("aria-hidden", "true");
    el.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    const FOG = new THREE.Color(0x1a232b);
    scene.fog = new THREE.FogExp2(FOG, 0.032);
    scene.background = FOG.clone().multiplyScalar(0.55);

    const camera = new THREE.PerspectiveCamera(48, 1, 0.1, 400);
    const camBase = new THREE.Vector3(1.4, 1.75, 8);
    camera.position.copy(camBase);

    scene.add(new THREE.HemisphereLight(0x9fb0bf, 0x0b1014, 0.35));

    // Ground, rails, sleepers, catenary masts.
    const ground = new THREE.Mesh(new THREE.PlaneGeometry(120, 420), new THREE.MeshStandardMaterial({ color: 0x12181d, roughness: 1 }));
    ground.rotation.x = -Math.PI / 2;
    ground.position.z = -190;
    scene.add(ground);

    const railMat = new THREE.MeshStandardMaterial({ color: 0x9aa4ad, metalness: 0.85, roughness: 0.35 });
    const railGeo = new THREE.BoxGeometry(0.07, 0.12, 420);
    for (const x of [-0.72, 0.72]) {
      const r = new THREE.Mesh(railGeo, railMat);
      r.position.set(x, 0.12, -190);
      scene.add(r);
    }
    const sleeperGeo = new THREE.BoxGeometry(2.3, 0.08, 0.26);
    const sleeperMat = new THREE.MeshStandardMaterial({ color: 0x2a3138, roughness: 0.95 });
    const SLEEPERS = 330;
    const sleepers = new THREE.InstancedMesh(sleeperGeo, sleeperMat, SLEEPERS);
    const m = new THREE.Matrix4();
    for (let i = 0; i < SLEEPERS; i++) sleepers.setMatrixAt(i, m.makeTranslation(0, 0.04, 10 - i * 1.25));
    scene.add(sleepers);

    const mastGeo = new THREE.BoxGeometry(0.16, 7, 0.16);
    const armGeo = new THREE.BoxGeometry(3.2, 0.08, 0.08);
    const mastMat = new THREE.MeshStandardMaterial({ color: 0x3b464f, roughness: 0.8 });
    const MASTS = 18;
    const masts = new THREE.InstancedMesh(mastGeo, mastMat, MASTS);
    const arms = new THREE.InstancedMesh(armGeo, mastMat, MASTS);
    for (let i = 0; i < MASTS; i++) {
      masts.setMatrixAt(i, m.makeTranslation(-2.6, 3.5, 6 - i * 14));
      arms.setMatrixAt(i, m.makeTranslation(-1.1, 6.6, 6 - i * 14));
    }
    scene.add(masts, arms);
    const wire = new THREE.Mesh(new THREE.BoxGeometry(0.02, 0.02, 420), mastMat);
    wire.position.set(0, 6.5, -190);
    scene.add(wire);

    // Locomotive: dark silhouette, warm headlight glow, and a spotlight that lights the rails ahead of it.
    const loco = new THREE.Group();
    const body = new THREE.Mesh(new THREE.BoxGeometry(3, 3.6, 18), new THREE.MeshStandardMaterial({ color: 0x0d1216, roughness: 0.7, metalness: 0.2 }));
    body.position.set(0, 2.25, -9);
    loco.add(body);
    const glowTex = glowTexture();
    const glow = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTex, color: 0xffffff, blending: THREE.AdditiveBlending, depthWrite: false, fog: false, transparent: true }));
    glow.position.set(0, 3.55, 0.2);
    glow.scale.setScalar(5);
    loco.add(glow);
    const halo = new THREE.Sprite(new THREE.SpriteMaterial({ map: glowTex, color: 0xe8ac72, blending: THREE.AdditiveBlending, depthWrite: false, fog: false, transparent: true, opacity: 0.35 }));
    halo.position.copy(glow.position);
    halo.scale.setScalar(22);
    loco.add(halo);
    const spot = new THREE.SpotLight(0xffd6a0, 260, 70, 0.38, 0.6, 1.6);
    spot.position.set(0, 3.5, 0.5);
    spot.target.position.set(0, 0, 40);
    loco.add(spot, spot.target);
    scene.add(loco);

    // Drifting fog sprites in front of everything.
    const fogTex = fogTexture();
    const puffs: { s: THREE.Sprite; v: number; base: number }[] = [];
    const PUFFS = window.innerWidth < 900 ? 26 : 44;
    let seed = 11;
    const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
    for (let i = 0; i < PUFFS; i++) {
      const mat = new THREE.SpriteMaterial({ map: fogTex, color: 0xb3c1cc, transparent: true, depthWrite: false, opacity: 0.22 + rnd() * 0.25 });
      const s = new THREE.Sprite(mat);
      const z = 4 - rnd() * 90;
      s.position.set(-30 + rnd() * 60, 0.6 + rnd() * 4.5, z);
      s.scale.set(14 + rnd() * 16, 5 + rnd() * 5, 1);
      puffs.push({ s, v: 0.25 + rnd() * 0.5, base: mat.opacity });
      scene.add(s);
    }

    // Size, visibility and pointer.
    const resize = () => {
      const w = el.clientWidth || 1, h = el.clientHeight || 1;
      renderer.setSize(w, h, false);
      renderer.domElement.style.width = "100%";
      renderer.domElement.style.height = "100%";
      camera.aspect = w / h;
      camera.fov = w / h < 0.9 ? 62 : 48;
      camera.updateProjectionMatrix();
    };
    resize();
    const ro = new ResizeObserver(resize);
    ro.observe(el);
    let visible = true;
    const io = new IntersectionObserver(([e]) => {
      visible = e.isIntersecting;
      if (visible) loop();
    });
    io.observe(el);
    const onVis = () => !document.hidden && loop();
    document.addEventListener("visibilitychange", onVis);
    const pointer = { x: 0, y: 0 };
    const onMove = (e: PointerEvent) => {
      pointer.x = e.clientX / window.innerWidth - 0.5;
      pointer.y = e.clientY / window.innerHeight - 0.5;
    };
    window.addEventListener("pointermove", onMove, { passive: true });

    // Animation: the train emerges from deep fog and settles at a holding distance.
    const t0 = performance.now();
    let last = t0;
    let raf = 0;
    let ready = false;
    const START = -170, HOLD = -26, ARRIVE = 11;
    function loop() {
      cancelAnimationFrame(raf);
      if (!visible || document.hidden) return;
      raf = requestAnimationFrame(tick);
    }
    function tick() {
      const now = performance.now();
      const dt = Math.min((now - last) / 1000, 0.05);
      last = now;
      const t = (now - t0) / 1000;
      const k = Math.min(t / ARRIVE, 1);
      const ease = 1 - Math.pow(1 - k, 3);
      loco.position.z = START + (HOLD - START) * ease + (k === 1 ? Math.sin(t * 0.4) * 0.6 : 0);
      const flicker = 1 + Math.sin(t * 13) * 0.015 + Math.sin(t * 3.1) * 0.02;
      glow.material.opacity = (0.55 + 0.45 * ease) * flicker;
      halo.material.opacity = (0.12 + 0.28 * ease) * flicker;
      for (const p of puffs) {
        p.s.position.x += p.v * dt;
        if (p.s.position.x > 34) p.s.position.x = -34;
        // Fog thins slightly in the beam's path, as if the light is cutting through it.
        const inBeam = Math.abs(p.s.position.x) < 4 && p.s.position.z > loco.position.z ? 0.6 : 1;
        p.s.material.opacity += (p.base * inBeam - p.s.material.opacity) * 0.04;
      }
      camera.position.x += (camBase.x + pointer.x * 1.2 - camera.position.x) * 0.04;
      camera.position.y += (camBase.y - pointer.y * 0.5 - camera.position.y) * 0.04;
      camera.lookAt(0, 2.2, -60);
      renderer.render(scene, camera);
      if (!ready) {
        ready = true;
        onReady?.();
      }
      raf = requestAnimationFrame(tick);
    }
    loop();

    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
      io.disconnect();
      document.removeEventListener("visibilitychange", onVis);
      window.removeEventListener("pointermove", onMove);
      scene.traverse((o) => {
        const mesh = o as THREE.Mesh;
        mesh.geometry?.dispose();
        const mat = mesh.material as THREE.Material | THREE.Material[] | undefined;
        (Array.isArray(mat) ? mat : mat ? [mat] : []).forEach((x) => x.dispose());
      });
      fogTex.dispose();
      glowTex.dispose();
      renderer.dispose();
      renderer.forceContextLoss();
      renderer.domElement.remove();
    };
    // onReady is a mount-time callback; the scene must not rebuild when it changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return <div ref={host} className={className} />;
}
