// TrackpadNav browser demo: the same camera math as TrackpadNavMath.py,
// drawn with a tiny canvas renderer (no libraries).
(function () {
  "use strict";

  // ---------------------------------------------------------------- vectors
  const add = (a, b) => [a[0] + b[0], a[1] + b[1], a[2] + b[2]];
  const sub = (a, b) => [a[0] - b[0], a[1] - b[1], a[2] - b[2]];
  const mul = (a, s) => [a[0] * s, a[1] * s, a[2] * s];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
  const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
  const norm = (a) => { const n = Math.hypot(a[0], a[1], a[2]) || 1; return [a[0] / n, a[1] / n, a[2] / n]; };

  // ------------------------------------------------------------ quaternions
  // (x, y, z, w); qmul(a, b) applies b first, then a.
  const qaxis = (axis, ang) => { const n = norm(axis), s = Math.sin(ang / 2); return [n[0] * s, n[1] * s, n[2] * s, Math.cos(ang / 2)]; };
  const qmul = (a, b) => [
    a[3] * b[0] + a[0] * b[3] + a[1] * b[2] - a[2] * b[1],
    a[3] * b[1] - a[0] * b[2] + a[1] * b[3] + a[2] * b[0],
    a[3] * b[2] + a[0] * b[1] - a[1] * b[0] + a[2] * b[3],
    a[3] * b[3] - a[0] * b[0] - a[1] * b[1] - a[2] * b[2],
  ];
  const qnorm = (q) => { const n = Math.hypot(q[0], q[1], q[2], q[3]) || 1; return q.map((c) => c / n); };
  const qrot = (q, v) => {
    const [x, y, z, w] = q;
    const tx = 2 * (y * v[2] - z * v[1]), ty = 2 * (z * v[0] - x * v[2]), tz = 2 * (x * v[1] - y * v[0]);
    return [v[0] + w * tx + (y * tz - z * ty), v[1] + w * ty + (z * tx - x * tz), v[2] + w * tz + (x * ty - y * tx)];
  };
  // quaternion from an orthonormal basis (columns right, up, back)
  function qfromBasis(r, u, b) {
    const m00 = r[0], m01 = u[0], m02 = b[0], m10 = r[1], m11 = u[1], m12 = b[1], m20 = r[2], m21 = u[2], m22 = b[2];
    const t = m00 + m11 + m22;
    let q;
    if (t > 0) { const s = Math.sqrt(t + 1) * 2; q = [(m21 - m12) / s, (m02 - m20) / s, (m10 - m01) / s, 0.25 * s]; }
    else if (m00 > m11 && m00 > m22) { const s = Math.sqrt(1 + m00 - m11 - m22) * 2; q = [0.25 * s, (m01 + m10) / s, (m02 + m20) / s, (m21 - m12) / s]; }
    else if (m11 > m22) { const s = Math.sqrt(1 + m11 - m00 - m22) * 2; q = [(m01 + m10) / s, 0.25 * s, (m12 + m21) / s, (m02 - m20) / s]; }
    else { const s = Math.sqrt(1 + m22 - m00 - m11) * 2; q = [(m02 + m20) / s, (m12 + m21) / s, 0.25 * s, (m10 - m01) / s]; }
    return qnorm(q);
  }

  // ---------------------------------------------------------------- camera
  // Orthographic, like FreeCAD's default. Screen deltas: +x right, +y down.
  const cam = { pos: [0, 0, 0], q: [0, 0, 0, 1], focal: 200, height: 160 };
  const dir = () => qrot(cam.q, [0, 0, -1]);
  const up = () => qrot(cam.q, [0, 1, 0]);
  const right = () => qrot(cam.q, [1, 0, 0]);
  const focalPoint = () => add(cam.pos, mul(dir(), cam.focal));

  function visibleSize(w, h) {
    const aspect = Math.max(w / Math.max(h, 1), 1e-6);
    let vh = cam.height;
    if (aspect < 1) vh /= aspect;
    return [vh * aspect, vh];
  }

  function pan(dx, dy, w, h) {
    const upp = visibleSize(w, h)[1] / Math.max(h, 1);
    cam.pos = add(cam.pos, add(mul(right(), -dx * upp), mul(up(), dy * upp)));
  }

  function rotateAbout(pivot, q) {
    cam.pos = add(pivot, qrot(q, sub(cam.pos, pivot)));
    cam.q = qnorm(qmul(q, cam.q));
  }

  const ORBIT_DEG_PER_PX = 0.35;
  function orbit(dx, dy) {
    const pivot = focalPoint();
    const yaw = (-dx * ORBIT_DEG_PER_PX * Math.PI) / 180;
    const pitch = (-dy * ORBIT_DEG_PER_PX * Math.PI) / 180;
    if (yaw) rotateAbout(pivot, qaxis([0, 0, 1], yaw));      // turntable: Z stays up
    if (pitch) rotateAbout(pivot, qaxis(right(), pitch));
  }

  function spin(ccwDeg) {
    rotateAbout(focalPoint(), qaxis([0, 0, 1], (-ccwDeg * Math.PI) / 180));
  }

  function zoom(factor, cx, cy, w, h) {
    factor = Math.min(1e3, Math.max(1e-3, factor));
    const [vw, vh] = visibleSize(w, h);
    const nx = cx / w - 0.5, ny = 0.5 - cy / h;
    const lateral = add(mul(right(), nx * vw), mul(up(), ny * vh));
    const newH = Math.min(5000, Math.max(2, cam.height * factor));
    const f = newH / cam.height;
    cam.height = newH;
    cam.pos = add(cam.pos, mul(lateral, 1 - f));
  }

  function lookFrom(eyeDir, target, dist) {
    const d = norm(mul(eyeDir, -1));
    let r = cross(d, [0, 0, 1]);
    if (Math.hypot(...r) < 1e-6) r = [1, 0, 0];
    r = norm(r);
    const u = cross(r, d);
    cam.q = qfromBasis(r, u, mul(d, -1));
    cam.focal = dist;
    cam.pos = sub(target, mul(d, dist));
  }

  // ----------------------------------------------------------------- model
  // A small bracket built from convex prisms (FreeCAD's default grey).
  const faces = [];
  let modelMin = [Infinity, Infinity, Infinity], modelMax = [-Infinity, -Infinity, -Infinity];

  function addSolid(polys) {
    const all = polys.flat();
    const c = mul(all.reduce((s, p) => add(s, p), [0, 0, 0]), 1 / all.length);
    for (const pts of polys) {
      let n = norm(cross(sub(pts[1], pts[0]), sub(pts[2], pts[0])));
      const fc = mul(pts.reduce((s, p) => add(s, p), [0, 0, 0]), 1 / pts.length);
      if (dot(n, sub(fc, c)) < 0) n = mul(n, -1); // point outward
      faces.push({ pts, n, c: fc });
      for (const p of pts) for (let i = 0; i < 3; i++) { modelMin[i] = Math.min(modelMin[i], p[i]); modelMax[i] = Math.max(modelMax[i], p[i]); }
    }
  }

  function box(x0, y0, z0, x1, y1, z1) {
    const v = (x, y, z) => [x, y, z];
    addSolid([
      [v(x0, y0, z0), v(x1, y0, z0), v(x1, y1, z0), v(x0, y1, z0)],
      [v(x0, y0, z1), v(x1, y0, z1), v(x1, y1, z1), v(x0, y1, z1)],
      [v(x0, y0, z0), v(x1, y0, z0), v(x1, y0, z1), v(x0, y0, z1)],
      [v(x0, y1, z0), v(x1, y1, z0), v(x1, y1, z1), v(x0, y1, z1)],
      [v(x0, y0, z0), v(x0, y1, z0), v(x0, y1, z1), v(x0, y0, z1)],
      [v(x1, y0, z0), v(x1, y1, z0), v(x1, y1, z1), v(x1, y0, z1)],
    ]);
  }

  function cylinder(cx, cy, z0, z1, r, n) {
    const ring = (z) => Array.from({ length: n }, (_, i) => [cx + r * Math.cos((2 * Math.PI * i) / n), cy + r * Math.sin((2 * Math.PI * i) / n), z]);
    const a = ring(z0), b = ring(z1), polys = [a, b];
    for (let i = 0; i < n; i++) { const j = (i + 1) % n; polys.push([a[i], a[j], b[j], b[i]]); }
    addSolid(polys);
  }

  function cylinderY(cx, cz, y0, y1, r, n) {
    const ring = (y) => Array.from({ length: n }, (_, i) => [cx + r * Math.cos((2 * Math.PI * i) / n), y, cz + r * Math.sin((2 * Math.PI * i) / n)]);
    const a = ring(y0), b = ring(y1), polys = [a, b];
    for (let i = 0; i < n; i++) { const j = (i + 1) % n; polys.push([a[i], a[j], b[j], b[i]]); }
    addSolid(polys);
  }

  function rib(x0, x1) {
    const t = (x) => [[x, 14, 6], [x, 14, 32], [x, -10, 6]];
    const a = t(x0), b = t(x1);
    addSolid([a, b, [a[0], a[1], b[1], b[0]], [a[1], a[2], b[2], b[1]], [a[2], a[0], b[0], b[2]]]);
  }

  box(-32, -22, 0, 32, 22, 6);      // base plate
  box(-32, 14, 6, 32, 22, 46);      // upright
  rib(-26, -22);
  rib(22, 26);
  cylinder(-12, -6, 6, 14, 6, 28);  // bosses
  cylinder(12, -6, 6, 14, 6, 28);
  cylinderY(0, 32, 8, 14, 8, 28);   // round boss on the upright, facing -Y

  const modelCenter = mul(add(modelMin, modelMax), 0.5);
  const modelRadius = Math.hypot(...sub(modelMax, modelMin)) / 2;

  // -------------------------------------------------------------- rendering
  const canvas = document.getElementById("view");
  const ctx = canvas.getContext("2d");
  let W = 0, H = 0, dirty = true;

  function resize() {
    const r = canvas.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    W = r.width; H = r.height;
    canvas.width = Math.round(W * dpr); canvas.height = Math.round(H * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    dirty = true;
  }

  function project(p, R, U, D, vw, vh) {
    const rel = sub(p, cam.pos);
    return [(dot(rel, R) / vw + 0.5) * W, (0.5 - dot(rel, U) / vh) * H, dot(rel, D)];
  }

  const dark = () => window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches;

  function draw() {
    dirty = false;
    ctx.clearRect(0, 0, W, H);
    const R = right(), U = up(), D = dir();
    const [vw, vh] = visibleSize(W, H);
    const isDark = dark();

    // ground grid on z = 0
    ctx.lineWidth = 1;
    for (let i = -100; i <= 100; i += 10) {
      ctx.strokeStyle = i === 0 ? (isDark ? "rgba(255,255,255,0.18)" : "rgba(0,0,0,0.16)") : (isDark ? "rgba(255,255,255,0.06)" : "rgba(0,0,0,0.06)");
      for (const [a, b] of [[[i, -100, 0], [i, 100, 0]], [[-100, i, 0], [100, i, 0]]]) {
        const pa = project(a, R, U, D, vw, vh), pb = project(b, R, U, D, vw, vh);
        ctx.beginPath(); ctx.moveTo(pa[0], pa[1]); ctx.lineTo(pb[0], pb[1]); ctx.stroke();
      }
    }

    // faces: back-face cull, then far-to-near
    const L = norm(add(add(mul(D, -1), mul(U, 0.6)), mul(R, -0.35)));
    const vis = [];
    for (const f of faces) {
      if (dot(f.n, D) >= 0) continue;
      vis.push({ f, depth: dot(sub(f.c, cam.pos), D) });
    }
    vis.sort((a, b) => b.depth - a.depth);
    ctx.lineJoin = "round";
    for (const { f } of vis) {
      const shade = 0.5 + 0.5 * Math.max(0, dot(f.n, L));
      const base = [196, 201, 209];
      const col = base.map((c) => Math.round(c * shade));
      ctx.fillStyle = `rgb(${col[0]},${col[1]},${col[2]})`;
      ctx.strokeStyle = "rgba(25,30,40,0.55)";
      ctx.beginPath();
      f.pts.forEach((p, i) => { const s = project(p, R, U, D, vw, vh); i ? ctx.lineTo(s[0], s[1]) : ctx.moveTo(s[0], s[1]); });
      ctx.closePath(); ctx.fill(); ctx.stroke();
    }

    // axis triad, bottom left
    const ox = 46, oy = H - 46, len = 28;
    const axes = [[[1, 0, 0], "#e5484d", "X"], [[0, 1, 0], "#30a46c", "Y"], [[0, 0, 1], "#3e7bfa", "Z"]];
    axes.sort((a, b) => dot(b[0], D) - dot(a[0], D));
    ctx.lineWidth = 2.5; ctx.font = "bold 11px -apple-system, sans-serif";
    for (const [a, c, name] of axes) {
      const ex = ox + dot(a, R) * len, ey = oy - dot(a, U) * len;
      ctx.strokeStyle = c; ctx.fillStyle = c;
      ctx.beginPath(); ctx.moveTo(ox, oy); ctx.lineTo(ex, ey); ctx.stroke();
      ctx.fillText(name, ex + (ex - ox) * 0.25 - 3, ey + (ey - oy) * 0.25 + 4);
    }
  }

  function loop() { if (dirty) draw(); requestAnimationFrame(loop); }

  function resetView() {
    lookFrom([1, -1, 0.8], modelCenter, 300);
    cam.height = modelRadius * 2.6;
    dirty = true;
  }

  function fitAll() {
    const fp = focalPoint();
    const shift = sub(modelCenter, fp);
    cam.pos = add(cam.pos, shift);
    const aspect = W / Math.max(H, 1);
    cam.height = (modelRadius * 2.3) / Math.min(1, aspect);
    dirty = true;
  }

  // ------------------------------------------------------------------ input
  const modeEl = document.getElementById("mode");
  const hint = document.getElementById("hint");
  const keyEls = {};
  document.querySelectorAll(".key").forEach((el) => (keyEls[el.dataset.key] = el));

  function setKeys(e) {
    keyEls.shift.classList.toggle("on", !!e.shiftKey);
    keyEls.alt.classList.toggle("on", !!e.altKey);
    keyEls.meta.classList.toggle("on", !!e.metaKey);
  }
  function showMode(name) { modeEl.textContent = name; }
  function touched() { hint.classList.add("gone"); }

  function modeFor(e) {
    if (e.shiftKey) return "Orbit";
    if (e.altKey || e.metaKey) return "Zoom";
    return "Pan";
  }

  canvas.addEventListener("wheel", (e) => {
    e.preventDefault();
    touched(); setKeys(e);
    const rect = canvas.getBoundingClientRect();
    const cx = e.clientX - rect.left, cy = e.clientY - rect.top;
    const k = e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? H : 1;
    // Qt-style content movement: the browser's delta points the other way
    const dx = -e.deltaX * k, dy = -e.deltaY * k;

    if (e.ctrlKey) {                         // trackpad pinch (Chrome, Firefox)
      zoom(Math.exp(e.deltaY * k * 0.01), cx, cy, W, H);
      showMode("Pinch zoom");
    } else if (e.deltaMode !== 0) {          // a notched mouse wheel
      zoom(Math.exp(e.deltaY * k * 0.004), cx, cy, W, H);
      showMode("Zoom");
    } else {
      const m = modeFor(e);
      if (m === "Orbit") orbit(dx, dy);
      else if (m === "Zoom") zoom(Math.exp((Math.abs(dy) >= Math.abs(dx) ? dy : -dx) * 0.006), cx, cy, W, H);
      else pan(dx, dy, W, H);
      showMode(m);
    }
    dirty = true;
  }, { passive: false });

  // Safari reports pinch and twist as gesture events
  let gScale = 1, gRot = 0;
  canvas.addEventListener("gesturestart", (e) => { e.preventDefault(); gScale = 1; gRot = 0; touched(); });
  canvas.addEventListener("gesturechange", (e) => {
    e.preventDefault();
    const rect = canvas.getBoundingClientRect();
    const cx = e.clientX - rect.left, cy = e.clientY - rect.top;
    if (e.scale && gScale) { zoom(gScale / e.scale, cx, cy, W, H); gScale = e.scale; }
    const dr = e.rotation - gRot; gRot = e.rotation;
    if (Math.abs(dr) > 0.01) { spin(-dr); showMode("Twist: turn around Z"); } else showMode("Pinch zoom");
    dirty = true;
  });
  canvas.addEventListener("gestureend", (e) => e.preventDefault());

  // mouse / touch fallback: drag orbits, Shift + drag pans
  let drag = null;
  canvas.addEventListener("pointerdown", (e) => {
    drag = { x: e.clientX, y: e.clientY };
    canvas.setPointerCapture(e.pointerId);
    touched();
  });
  canvas.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
    drag = { x: e.clientX, y: e.clientY };
    if (e.shiftKey) { pan(dx, dy, W, H); showMode("Pan"); } else { orbit(dx, dy); showMode("Orbit"); }
    dirty = true;
  });
  const endDrag = () => (drag = null);
  canvas.addEventListener("pointerup", endDrag);
  canvas.addEventListener("pointercancel", endDrag);
  canvas.addEventListener("dblclick", () => { fitAll(); showMode("Fit all"); });

  window.addEventListener("keydown", (e) => { setKeys(e); if (["Shift", "Alt", "Meta"].includes(e.key)) showMode(modeFor(e)); });
  window.addEventListener("keyup", (e) => { setKeys(e); showMode(modeFor(e)); });
  window.addEventListener("blur", () => { setKeys({}); showMode("Pan"); });

  document.getElementById("reset").addEventListener("click", () => { resetView(); showMode("Pan"); });
  document.getElementById("fit").addEventListener("click", () => { fitAll(); showMode("Fit all"); });

  if (window.ResizeObserver) new ResizeObserver(resize).observe(canvas);
  window.addEventListener("resize", resize);
  if (window.matchMedia) window.matchMedia("(prefers-color-scheme: dark)").addEventListener?.("change", () => (dirty = true));

  resize();
  resetView();
  requestAnimationFrame(loop);

  // exposed for automated tests
  window.__trackpadDemo = { cam, faces, focalPoint, right, up, dir };
})();
