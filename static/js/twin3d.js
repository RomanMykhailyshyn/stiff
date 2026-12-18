// Interactive 3D simulator of the six-section STIFF finger.
// Choose a cylinder (across the sections, optionally tilted like the rig objects) or a sphere, set its diameter
// and the press depth, then click on the active face. A static contact problem is solved on 48 face pads:
//   pad forces f(q) = E K q + k2 q|q| + k3 q^3  (K: condensed FEM stiffness, law fitted to the rig loading curves),
//   q_i >= p_i (no penetration of the rigid object), f_i >= 0, f_i (q_i - p_i) = 0,
// by projected Gauss-Seidel. The finger shape is the linear FEM response to the pad displacements q.
// Data: static/twin3d/finger.{json,bin} (twin/scripts/export_viewer.py).
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

const root = document.getElementById('twin3d');
if (root && root.dataset.eager !== undefined) {
  init().catch(err => fail(err));
} else if (root) {
  const io = new IntersectionObserver(es => {
    if (es.some(e => e.isIntersecting)) { io.disconnect(); init().catch(err => fail(err)); }
  }, { rootMargin: '300px' });
  io.observe(root);
}

function fail(err) {
  console.error(err);
  const s = root.querySelector('.twin3d-status');
  if (s) s.textContent = 'The 3D simulator could not be loaded in this browser.';
}

async function init() {
  const base = root.dataset.src || './static/twin3d/';
  const status = root.querySelector('.twin3d-status');
  const [meta, buf] = await Promise.all([
    fetch(base + 'finger.json').then(r => r.json()),
    fetch(base + 'finger.bin').then(r => r.arrayBuffer()),
  ]);
  const TYPES = { float32: Float32Array, uint32: Uint32Array, int16: Int16Array };
  const view = name => {
    const L = meta.layout[name];
    return new TYPES[L.dtype](buf, L.offset, L.shape.reduce((a, b) => a * b, 1));
  };

  // ---------- scene
  const canvasWrap = root.querySelector('.twin3d-canvas');
  const renderer = new THREE.WebGLRenderer({ antialias: true });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
  canvasWrap.append(renderer.domElement);
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0xd9dbde);
  const camera = new THREE.PerspectiveCamera(30, 16 / 9, 1, 2000);
  camera.up.set(1, 0, 0);                                   // active face up, as in the photos
  const target = new THREE.Vector3(26, 62, 33.3);
  const CAM0 = new THREE.Vector3(80, 25, -150);
  camera.position.copy(CAM0);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.target.copy(target);
  controls.enableDamping = true;
  controls.minDistance = 60; controls.maxDistance = 600;
  scene.add(new THREE.HemisphereLight(0xffffff, 0x8a8f99, 1.3));
  const sun = new THREE.DirectionalLight(0xffffff, 1.4); sun.position.set(200, 120, -150); scene.add(sun);
  const fill = new THREE.DirectionalLight(0xffffff, 0.5); fill.position.set(-150, 200, 200); scene.add(fill);

  // ---------- finger and fixed parts
  const nF = meta.n_finger;
  const rest = view('finger_pos');
  const geo = new THREE.BufferGeometry();
  const pos = new Float32Array(rest); geo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  const col = new Float32Array(nF * 3); geo.setAttribute('color', new THREE.BufferAttribute(col, 3));
  geo.setIndex(new THREE.BufferAttribute(view('finger_idx'), 1));
  geo.computeVertexNormals();
  const finger = new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.6, metalness: 0.0, side: THREE.DoubleSide }));
  scene.add(finger);
  const rods = meta.rods.map((r, i) => {
    const g = new THREE.BufferGeometry();
    const rp = view(`rod${i}_pos`);
    g.setAttribute('position', new THREE.BufferAttribute(new Float32Array(rp), 3));
    g.setIndex(new THREE.BufferAttribute(view(`rod${i}_idx`), 1)); g.computeVertexNormals();
    scene.add(new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color: 0xf0f0f0, roughness: 0.7 })));
    return { g, rest: rp, n: r.n };
  });
  const whites = [0xdcdcda, 0xe2e2e0, 0xe2e2e0, 0xc8c8cc];
  for (let i = 0; i < meta.n_static; i++) {
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.BufferAttribute(view(`static${i}_pos`), 3));
    g.setIndex(new THREE.BufferAttribute(view(`static${i}_idx`), 1)); g.computeVertexNormals();
    scene.add(new THREE.Mesh(g, new THREE.MeshStandardMaterial({ color: whites[i] || 0xdddddd, roughness: 0.85 })));
  }

  // ---------- FEM data
  const r = meta.n_modes, nP = meta.n_pads;
  const B = view('modes'), scale = view('mode_scale'), W = view('W'), K = view('K');
  const nRows = B.length / r;
  const disp = new Float32Array(nRows), coef = new Float32Array(r);
  const law = meta.law || { E_MPa: 1.64, k2_N_per_mm2: 0.0036, k3_N_per_mm3: 0 };
  const Ep = law.E_MPa, k2 = law.k2_N_per_mm2, k3 = law.k3_N_per_mm3;
  const P = meta.pad_centres, xFace = meta.x_face, yEdges = meta.y_edges, secZ = meta.section_z;
  const nY = yEdges.length - 1;
  const Y_MIN = 44;                        // below this the face sits on the clamped base (adapter): no clicks there

  // nonlinear shape correction learned from the full FEM (twin/scripts/fit_shape_correction.py):
  // section k gets a_k M1(y_k) + a_k^2 M2(y_k), a_k = its indentation, y_k = its contact position
  const CO = meta.corr;
  const cSec = CO ? view('corr_sec') : null, cNode = CO ? view('corr_node') : null, cM = CO ? view('corr_M') : null;
  function anchorWeights(y) {             // weights over the anchor positions for a contact at y
    const A = CO.anchors_y, w = new Float64Array(A.length);
    if (A.length === 1) { w[0] = Math.max(0, 1 - Math.abs(y - A[0]) / 20); return w; }   // fade until more positions exist
    if (y <= A[0]) { w[0] = 1; return w; }
    if (y >= A[A.length - 1]) { w[A.length - 1] = 1; return w; }
    let j = 0; while (y > A[j + 1]) j++;
    const t = (y - A[j]) / (A[j + 1] - A[j]); w[j] = 1 - t; w[j + 1] = t; return w;
  }

  // ---------- contact solver (pads)
  const q = new Float64Array(nP), pLim = new Float64Array(nP), fPad = new Float64Array(nP);
  const SAMP = [];
  for (const dy of [-4, -2, 0, 2, 4]) for (const dz of [-1.2, 0, 1.2]) SAMP.push([dy, dz]);
  const gap = new Float64Array(nP);       // pad clearance to the object at first touch (Infinity: never touched)

  function heightAt(obj, y, z) {           // lowest x of the object surface on the line (t, y, z), centre x = 0
    const R = obj.D / 2;
    if (obj.kind === 'sphere') {
      const r2 = (y - obj.y) ** 2 + (z - obj.z) ** 2;
      return r2 < R * R ? -Math.sqrt(R * R - r2) : Infinity;
    }
    const a = obj.axis, w0 = [0, y - obj.y, z - obj.z];
    const wa = w0[1] * a[1] + w0[2] * a[2];
    const A = 1 - a[0] * a[0], Bq = 2 * (w0[0] - a[0] * wa), Cq = w0[1] ** 2 + w0[2] ** 2 - wa * wa - R * R;
    const disc = Bq * Bq - 4 * A * Cq;
    return disc >= 0 ? (-Bq - Math.sqrt(disc)) / (2 * A) : Infinity;
  }

  let obj = null;                          // {kind, D, tilt, axis, y, z, x0}
  function place(kind, D, tilt, y, z) {
    const th = tilt * Math.PI / 180;
    obj = { kind, D, tilt, y, z, axis: [-Math.sin(th), 0, Math.cos(th)] };
    if (kind === 'cylinder') obj.z = 33.28;                // the cylinder spans all sections (as the rig object)
    let hmin = Infinity;
    for (let i = 0; i < nP; i++) {
      let h = Infinity;
      for (const [dy, dz] of SAMP) h = Math.min(h, heightAt(obj, P[i][1] + dy, P[i][2] + dz));
      gap[i] = h; hmin = Math.min(hmin, h);
    }
    for (let i = 0; i < nP; i++) gap[i] -= hmin;
    obj.x0 = xFace - hmin;                // object centre x at first touch
    q.fill(0);
  }

  function solve(delta, sweeps = 60) {
    for (let i = 0; i < nP; i++) pLim[i] = Number.isFinite(gap[i]) ? delta - gap[i] : -Infinity;
    for (let s = 0; s < sweeps; s++) {
      for (let i = 0; i < nP; i++) {
        const o = i * nP;
        for (let n = 0; n < 2; n++) {
          let kq = 0; for (let j = 0; j < nP; j++) kq += K[o + j] * q[j];
          const qi = q[i], fi = Ep * kq + k2 * qi * Math.abs(qi) + k3 * qi * qi * qi;
          q[i] = qi - fi / (Ep * K[o + i] + 2 * k2 * Math.abs(qi) + 3 * k3 * qi * qi);
        }
        if (q[i] < pLim[i]) q[i] = pLim[i];
      }
    }
    let F = 0, nc = 0, secs = new Set();
    for (let i = 0; i < nP; i++) {
      const o = i * nP; let kq = 0; for (let j = 0; j < nP; j++) kq += K[o + j] * q[j];
      fPad[i] = Math.max(0, Ep * kq + k2 * q[i] * Math.abs(q[i]) + k3 * q[i] ** 3);
      if (fPad[i] > 1e-3) { F += fPad[i]; nc++; secs.add(Math.floor(i / nY)); }
    }
    return { F, nc, secs: [...secs].sort() };
  }

  // ---------- deformation: linear FEM response to the pad displacements (u = U K q, E cancels)
  const BASE = new THREE.Color(0x1f1f22), HOT = new THREE.Color(0xf47230), tmp = new THREE.Color();
  const COLOR_MAX = 10.0;
  let showHeat = true;
  const fLin = new Float64Array(nP);
  function deform() {
    for (let i = 0; i < nP; i++) { let s = 0; const o = i * nP; for (let j = 0; j < nP; j++) s += K[o + j] * q[j]; fLin[i] = s; }
    for (let j = 0; j < r; j++) {
      let s = 0; for (let p = 0; p < nP; p++) s += W[j * nP + p] * fLin[p];
      coef[j] = s * scale[j];
    }
    for (let i = 0; i < nRows; i++) {
      let s = 0; const o = i * r;
      for (let j = 0; j < r; j++) s += B[o + j] * coef[j];
      disp[i] = s;
    }
    if (CO) {
      const nA = CO.anchors_y.length, ns = CO.ns, cw = [];
      for (let k = 0; k < 6; k++) {
        let a = 0, sw = 0, sy = 0;
        for (let j = 0; j < nY; j++) { const v = q[k * nY + j]; if (v > a) a = v; if (v > 0) { sw += v; sy += v * P[k * nY + j][1]; } }
        a = Math.min(a, CO.a_max);
        const w = sw > 0 ? anchorWeights(sy / sw) : new Float64Array(nA);
        cw.push([a, w]);
      }
      const nv = nRows / 3;
      for (let v = 0; v < nv; v++) {
        const [a, w] = cw[cSec[v]], node = cNode[v];
        if (a <= 0) continue;
        for (let an = 0; an < nA; an++) {
          if (!w[an]) continue;
          const o1 = ((an * 2) * ns + node) * 3, o2 = ((an * 2 + 1) * ns + node) * 3, f1 = w[an] * a, f2 = w[an] * a * a;
          disp[3 * v] += f1 * cM[o1] + f2 * cM[o2];
          disp[3 * v + 1] += f1 * cM[o1 + 1] + f2 * cM[o2 + 1];
          disp[3 * v + 2] += f1 * cM[o1 + 2] + f2 * cM[o2 + 2];
        }
      }
    }
    let umax = 0;
    for (let v = 0; v < nF; v++) {
      const ux = disp[3 * v], uy = disp[3 * v + 1], uz = disp[3 * v + 2];
      pos[3 * v] = rest[3 * v] + ux; pos[3 * v + 1] = rest[3 * v + 1] + uy; pos[3 * v + 2] = rest[3 * v + 2] + uz;
      const u = Math.hypot(ux, uy, uz); if (u > umax) umax = u;
      tmp.copy(BASE); if (showHeat) tmp.lerp(HOT, Math.min(u / COLOR_MAX, 1));
      col[3 * v] = tmp.r; col[3 * v + 1] = tmp.g; col[3 * v + 2] = tmp.b;
    }
    geo.attributes.position.needsUpdate = true; geo.attributes.color.needsUpdate = true;
    geo.computeVertexNormals();
    let row = 3 * nF;
    for (const rd of rods) {
      const p = rd.g.attributes.position.array;
      for (let v = 0; v < rd.n * 3; v++) p[v] = rd.rest[v] + disp[row + v];
      row += rd.n * 3;
      rd.g.attributes.position.needsUpdate = true;
    }
    return umax;
  }

  // ---------- object mesh
  const objMat = new THREE.MeshStandardMaterial({ color: 0xa9adb3, metalness: 0.55, roughness: 0.35, transparent: true, opacity: 0.92 });
  let objMesh = null;
  function buildObjMesh() {
    if (objMesh) { scene.remove(objMesh); objMesh.geometry.dispose(); }
    if (!obj) { objMesh = null; return; }
    const R = obj.D / 2;
    if (obj.kind === 'sphere') {
      objMesh = new THREE.Mesh(new THREE.SphereGeometry(R, 48, 32), objMat);
    } else {
      objMesh = new THREE.Mesh(new THREE.CylinderGeometry(R, R, 50, 64), objMat);   // drawn 50 mm long (spans the 24 mm stack)
      objMesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3(...obj.axis));
    }
    scene.add(objMesh);
  }

  // ---------- UI
  const hud = root.querySelector('.twin3d-hud');
  const ui = {
    kind: [...root.querySelectorAll('input[name="twin3d-obj"]')],
    D: root.querySelector('#twin3d-d'), Dl: root.querySelector('#twin3d-d-label'),
    tilt: root.querySelector('#twin3d-tilt'), tiltl: root.querySelector('#twin3d-tilt-label'),
    depth: root.querySelector('#twin3d-depth'), depthl: root.querySelector('#twin3d-depth-label'),
    heat: root.querySelector('#twin3d-heat'), release: root.querySelector('#twin3d-release'), reset: root.querySelector('#twin3d-reset'),
  };
  const kindNow = () => (ui.kind.find(e => e.checked) || { value: 'cylinder' }).value;
  let depthTarget = parseFloat(ui.depth.value), delta = 0, dirty = true, click = null;
  function syncLabels() {
    ui.Dl.textContent = ui.D.value + ' mm';
    ui.tiltl.textContent = ui.tilt.value + '\u00b0';
    ui.depthl.textContent = parseFloat(ui.depth.value).toFixed(0) + ' mm';
    ui.tilt.disabled = kindNow() === 'sphere';
    ui.tilt.closest('label').classList.toggle('is-disabled', ui.tilt.disabled);
  }
  function replace() {                               // object settings changed: re-place at the last click, keep depth
    if (!click) return;
    place(kindNow(), parseFloat(ui.D.value), parseFloat(ui.tilt.value), click.y, click.z);
    buildObjMesh(); dirty = true;
  }
  for (const e of ui.kind) e.addEventListener('change', () => { syncLabels(); replace(); });
  ui.D.addEventListener('input', () => { syncLabels(); replace(); });
  ui.tilt.addEventListener('input', () => { syncLabels(); replace(); });
  ui.depth.addEventListener('input', () => { syncLabels(); depthTarget = parseFloat(ui.depth.value); });
  ui.heat.addEventListener('change', () => { showHeat = ui.heat.checked; dirty = true; });
  ui.release.addEventListener('click', () => { depthTarget = 0; releasing = true; });
  ui.reset.addEventListener('click', () => { camera.position.copy(CAM0); controls.target.copy(target); camera.up.set(1, 0, 0); });
  syncLabels();
  let releasing = false;

  // click on the active face: place the object there and press it in
  const ray = new THREE.Raycaster(), ndc = new THREE.Vector2();
  let down = null;
  renderer.domElement.addEventListener('pointerdown', e => { down = { x: e.clientX, y: e.clientY }; });
  renderer.domElement.addEventListener('pointerup', e => {
    if (!down || Math.hypot(e.clientX - down.x, e.clientY - down.y) > 5) { down = null; return; }   // a drag rotates
    down = null;
    const rect = renderer.domElement.getBoundingClientRect();
    ndc.set(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1);
    ray.setFromCamera(ndc, camera);
    const hit = ray.intersectObject(finger)[0];
    if (!hit || hit.point.y > yEdges[nY] || hit.point.x < xFace - 6) {
      hud.textContent = 'Click on the active (top) face of the finger to press the object there.'; return;
    }
    if (hit.point.y < Y_MIN) {
      hud.textContent = 'The base of the finger is clamped in the adapter. Click further toward the tip.'; return;
    }
    // contact location on the face (clamped to the pad area)
    const y = Math.min(Math.max(hit.point.y, Y_MIN), yEdges[nY] - 2);
    const z = Math.min(Math.max(hit.point.z, secZ[secZ.length - 1] - 1.5), secZ[0] + 1.5);
    click = { y, z }; delta = 0; releasing = false; depthTarget = parseFloat(ui.depth.value);
    place(kindNow(), parseFloat(ui.D.value), parseFloat(ui.tilt.value), y, z);
    buildObjMesh(); dirty = true;
  });

  // ---------- loop
  function resize() {
    const w = canvasWrap.clientWidth, h = Math.min(Math.round(w * 0.56), 560);
    renderer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix(); dirty = true;
  }
  window.addEventListener('resize', resize); resize();

  let last = performance.now();
  function tick(now) {
    const dt = Math.min((now - last) / 1000, 0.05); last = now;
    if (obj) {
      const before = delta;
      const rate = 20;                                              // mm/s
      delta += Math.sign(depthTarget - delta) * Math.min(Math.abs(depthTarget - delta), rate * dt);
      if (delta !== before) dirty = true;
    }
    if (dirty) {
      let res = { F: 0, nc: 0, secs: [] };
      if (obj) res = solve(delta); else q.fill(0);
      const umax = deform();
      if (objMesh) objMesh.position.set(obj.x0 - delta, obj.y, obj.z);
      if (obj) {
        const what = obj.kind === 'sphere' ? `Sphere \u00d8${obj.D} mm` : `Cylinder \u00d8${obj.D} mm, tilt ${obj.tilt}\u00b0`;
        const secs = res.secs.length ? `sections ${res.secs.map(s => s + 1).join(', ')}` : 'no contact';
        hud.textContent = `${what} \u00b7 depth ${delta.toFixed(1)} mm \u00b7 force ${res.F.toFixed(2)} N \u00b7 ${secs} \u00b7 max. deflection ${umax.toFixed(1)} mm`;
        if (releasing && delta === 0) { obj = null; click = null; buildObjMesh(); releasing = false; hud.textContent = 'Click on the active face to press the object there.'; q.fill(0); deform(); }
      }
      dirty = false;
    }
    controls.update();
    renderer.render(scene, camera);
    requestAnimationFrame(tick);
  }
  // programmatic access (testing, embedding)
  root.twin3d = {
    press: (kind, D, tilt, y, z, depth) => {
      for (const e of ui.kind) e.checked = e.value === kind;
      ui.D.value = D; ui.tilt.value = tilt; ui.depth.value = depth; syncLabels();
      click = { y, z }; delta = 0; depthTarget = depth; releasing = false;
      place(kind, D, tilt, y, z); buildObjMesh(); dirty = true;
    },
    state: () => ({ delta, F: fPad.reduce((a, b) => a + b, 0) }),
    jump: () => { delta = depthTarget; dirty = true; },
  };
  root.dispatchEvent(new Event('twin3d-ready'));
  if (status) status.remove();
  hud.textContent = 'Choose an object, then click on the active (top) face. Drag to rotate, scroll to zoom.';
  requestAnimationFrame(tick);
}
