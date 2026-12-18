// Interactive 3D simulator of the six-section STIFF finger.
// Choose a cylinder (across the sections, optionally tilted like the rig objects) or a sphere, set its diameter
// and the press depth, then click on the active face.
// Mechanics: every section is a 2D frame of corotational beams (front face, back wall, ribs), extracted from the
// FEM mesh, with large rotations, so the fin-ray wrapping and the tip motion come out of the mechanics.
// The six sections are coupled by the two rigid fastener rods; the base and the lowest rod are clamped.
// Contact: penalty on the frame nodes with Coulomb friction (friction tape). Static equilibrium by Newton's
// method with load stepping in the press depth; banded LDL^T per section, rods by a Schur complement.
// Stiffness calibrated to the rig loading curves (twin/scripts/frame_solver.py, compare_frame.py).
// Data: static/twin3d/finger.{json,bin} (twin/scripts/export_viewer_frame.py).
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

// bump together with ?v= on the script tag in index.html whenever finger.json/bin are re-exported
const DATA_VERSION = 'frame2';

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

const wrap = a => a - 2 * Math.PI * Math.round(a / (2 * Math.PI));

// ---------- the finger mechanics (no three.js)
function makeFrame(F) {
  const nN = F.n, nFree = F.n_free, nNode = nN + 2, nS = 6, nI = 3 * nFree;
  const HB = 3 * F.band_nodes + 2, W = HB + 1;             // half-band in dofs, row width of the band storage
  const X = new Float64Array(nNode * 2);
  F.X.forEach((p, i) => { X[2 * i] = p[0]; X[2 * i + 1] = p[1]; });
  F.rod_c.forEach((p, r) => { X[2 * (nN + r)] = p[0]; X[2 * (nN + r) + 1] = p[1]; });
  const nE = F.el.length;
  const ea = Int32Array.from(F.el, e => e[0]), eb = Int32Array.from(F.el, e => e[1]);
  const EA = Float64Array.from(F.EA0, v => v * F.E), EI = Float64Array.from(F.EI0, v => v * F.E);
  const L0 = new Float64Array(nE), B0 = new Float64Array(nE);
  for (let e = 0; e < nE; e++) {
    const dx = X[2 * eb[e]] - X[2 * ea[e]], dy = X[2 * eb[e] + 1] - X[2 * ea[e] + 1];
    L0[e] = Math.hypot(dx, dy); B0[e] = Math.atan2(dy, dx);
  }
  const rc = Float64Array.from(F.rc), kc = Float64Array.from(F.kc), zk = F.zk, zr = F.zr, mu = F.mu;
  // dof map: node i < nFree -> interior 3i..3i+2 ; clamped -> -1 ; rod node nN+r -> border 3r.. (coded as -2 - b)
  const dmap = new Int32Array(nNode * 3);
  for (let i = 0; i < nNode; i++) for (let c = 0; c < 3; c++)
    dmap[3 * i + c] = i < nFree ? 3 * i + c : i < nN ? -1 : -2 - (3 * (i - nN) + c);

  // state
  const U = Array.from({ length: nS }, () => new Float64Array(nNode * 3));
  const rho = new Float64Array(10);
  const actv = Array.from({ length: nS }, () => new Uint8Array(nN));      // contact active set
  const pens = Array.from({ length: nS }, () => new Float64Array(nN));
  const anchor = Array.from({ length: nS }, () => new Float64Array(nN * 2).fill(NaN));
  const trial = Array.from({ length: nS }, () => new Float64Array(nN * 2).fill(NaN));
  // work arrays per section
  const Kb = Array.from({ length: nS }, () => new Float64Array(nI * W));
  const Kib = Array.from({ length: nS }, () => new Float64Array(nI * 6));
  const Kbb = Array.from({ length: nS }, () => new Float64Array(36));
  const Ri = Array.from({ length: nS }, () => new Float64Array(nI));
  const Rb = Array.from({ length: nS }, () => new Float64Array(6));
  const Xs = Array.from({ length: nS }, () => new Float64Array(nI * 6));
  const Ys = Array.from({ length: nS }, () => new Float64Array(nI));
  const Tk = zk.map(z => { const dz = z - zr, T = new Float64Array(60);
    for (let r = 0; r < 2; r++) { T[(3 * r) * 10 + 5 * r] = 1; T[(3 * r) * 10 + 5 * r + 3] = dz; T[(3 * r + 1) * 10 + 5 * r + 1] = 1; T[(3 * r + 1) * 10 + 5 * r + 4] = dz; T[(3 * r + 2) * 10 + 5 * r + 2] = 1; }
    return T; });
  function rodsToNodes(Uk, k, rh) {
    const dz = zk[k] - zr;
    for (let r = 0; r < 2; r++) {
      const o = 3 * (nN + r);
      Uk[o] = rh[5 * r] + dz * rh[5 * r + 3]; Uk[o + 1] = rh[5 * r + 1] + dz * rh[5 * r + 4]; Uk[o + 2] = rh[5 * r + 2];
    }
  }

  let obj = null;                    // {kind, R, a:[3], c:[3] (centre at shift 0), shift}
  function dist(px, py, pz, out) {   // distance to the object surface (+ outward unit normal in out[0..2])
    const cx = obj.c[0] - obj.shift;
    let wx = px - cx, wy = py - obj.c[1], wz = pz - obj.c[2];
    if (obj.kind === 'cylinder') { const t = wx * obj.a[0] + wy * obj.a[1] + wz * obj.a[2]; wx -= t * obj.a[0]; wy -= t * obj.a[1]; wz -= t * obj.a[2]; }
    const L = Math.hypot(wx, wy, wz) || 1e-12;
    out[0] = wx / L; out[1] = wy / L; out[2] = wz / L;
    return L - obj.R;
  }

  const fl = new Float64Array(6), kl = new Float64Array(36), rr = new Float64Array(6), zz = new Float64Array(6),
    b1 = new Float64Array(6), b2 = new Float64Array(6), gN = new Float64Array(3), dofs = new Int32Array(6);
  let contact = { F: 0, Fz: 0, secs: new Set() };

  function addK(k, p, q, v) {        // p, q coded dofs (>=0 interior, <=-2 border)
    if (p >= 0 && q >= 0) { if (p >= q) Kb[k][p * W + (p - q)] += v; }
    else if (p >= 0 && q <= -2) Kib[k][p * 6 + (-2 - q)] += v;
    else if (p <= -2 && q <= -2) Kbb[k][(-2 - p) * 6 + (-2 - q)] += v;
  }
  function addR(k, p, v) { if (p >= 0) Ri[k][p] += v; else if (p <= -2) Rb[k][-2 - p] += v; }

  function assemble(k, Uk, withK) {
    Ri[k].fill(0); Rb[k].fill(0);
    if (withK) { Kb[k].fill(0); Kib[k].fill(0); Kbb[k].fill(0); }
    for (let e = 0; e < nE; e++) {
      const a = ea[e], b = eb[e];
      const xa = X[2 * a] + Uk[3 * a], ya = X[2 * a + 1] + Uk[3 * a + 1], xb = X[2 * b] + Uk[3 * b], yb = X[2 * b + 1] + Uk[3 * b + 1];
      const dx = xb - xa, dy = yb - ya, L = Math.hypot(dx, dy), c = dx / L, s = dy / L;
      const al = wrap(Math.atan2(dy, dx) - B0[e]);
      const t1 = wrap(Uk[3 * a + 2] - al), t2 = wrap(Uk[3 * b + 2] - al);
      const l0 = L0[e], N = EA[e] * (L - l0) / l0, k4 = 4 * EI[e] / l0, k2 = 2 * EI[e] / l0;
      const M1 = k4 * t1 + k2 * t2, M2 = k2 * t1 + k4 * t2;
      rr[0] = -c; rr[1] = -s; rr[2] = 0; rr[3] = c; rr[4] = s; rr[5] = 0;
      zz[0] = s; zz[1] = -c; zz[2] = 0; zz[3] = -s; zz[4] = c; zz[5] = 0;
      for (let i = 0; i < 6; i++) { b1[i] = -zz[i] / L; b2[i] = -zz[i] / L; }
      b1[2] += 1; b2[5] += 1;
      for (let i = 0; i < 6; i++) fl[i] = N * rr[i] + M1 * b1[i] + M2 * b2[i];
      for (let i = 0; i < 3; i++) { dofs[i] = dmap[3 * a + i]; dofs[i + 3] = dmap[3 * b + i]; }
      for (let i = 0; i < 6; i++) addR(k, dofs[i], fl[i]);
      if (!withK) continue;
      const kA = EA[e] / l0, g1 = N / L, g2 = (M1 + M2) / (L * L);
      for (let i = 0; i < 6; i++) {
        if (dofs[i] === -1) continue;
        for (let j = 0; j < 6; j++) {
          if (dofs[j] === -1) continue;
          const v = kA * rr[i] * rr[j] + k4 * (b1[i] * b1[j] + b2[i] * b2[j]) + k2 * (b1[i] * b2[j] + b2[i] * b1[j])
            + g1 * zz[i] * zz[j] + g2 * (rr[i] * zz[j] + zz[i] * rr[j]);
          addK(k, dofs[i], dofs[j], v);
        }
      }
    }
    // contact (free frame nodes)
    const an = anchor[k], tr = trial[k];
    for (let i = 0; i < nFree; i++) {
      tr[2 * i] = NaN; tr[2 * i + 1] = NaN;
      if (!obj) continue;
      const px = X[2 * i] + Uk[3 * i], py = X[2 * i + 1] + Uk[3 * i + 1];
      const pen = rc[i] - dist(px, py, zk[k], gN);
      pens[k][i] = pen;
      if (!actv[k][i]) continue;     // active set fixed during Newton (smooth); updated in solveStep
      const kn = kc[i], fn = kn * pen;
      let fx = fn * gN[0], fy = fn * gN[1];
      if (fn > 0) { contact.F -= fx; contact.Fz += fn * gN[2]; contact.secs.add(k); }
      const nx = gN[0], ny = gN[1];
      let K00 = kn * nx * nx, K01 = kn * nx * ny, K11 = kn * ny * ny;
      if (mu > 0 && fn > 0) {
        let tx = -ny, ty = nx; const tl = Math.hypot(tx, ty) || 1; tx /= tl; ty /= tl;
        const ox = px + obj.shift, oy = py;              // node in the object frame
        let ax = an[2 * i], ay = an[2 * i + 1];
        if (Number.isNaN(ax)) { ax = ox; ay = oy; }
        const sl = (ox - ax) * tx + (oy - ay) * ty;
        let ft = -kn * sl; const cap = mu * fn, slip = Math.abs(ft) > cap;
        if (slip) { ft = Math.sign(ft) * cap; ax = ox + (ft / kn) * tx; ay = oy + (ft / kn) * ty; }
        tr[2 * i] = ax; tr[2 * i + 1] = ay;
        fx += ft * tx; fy += ft * ty; contact.F -= ft * tx;
        if (!slip) { K00 += kn * tx * tx; K01 += kn * tx * ty; K11 += kn * ty * ty; }
      }
      addR(k, dmap[3 * i], -fx); addR(k, dmap[3 * i + 1], -fy);
      if (withK) { const p = dmap[3 * i], q = dmap[3 * i + 1]; addK(k, p, p, K00); addK(k, q, p, K01); addK(k, q, q, K11); }
    }
  }

  function factor(k) {               // banded LDL^T in place (lower band; diagonal holds D)
    const A = Kb[k];
    for (let i = 0; i < nI; i++) {
      const j0 = Math.max(0, i - HB);
      for (let j = j0; j <= i; j++) {
        let s = A[i * W + (i - j)];
        const k0 = Math.max(j0, j - HB);
        for (let m = k0; m < j; m++) s -= A[i * W + (i - m)] * A[j * W + (j - m)] * A[m * W];
        if (j < i) A[i * W + (i - j)] = s / A[j * W]; else A[i * W] = Math.abs(s) > 1e-12 ? s : 1e-12;
      }
    }
  }
  function bsolve(k, x) {            // in place
    const A = Kb[k];
    for (let i = 0; i < nI; i++) { let s = x[i]; for (let j = Math.max(0, i - HB); j < i; j++) s -= A[i * W + (i - j)] * x[j]; x[i] = s; }
    for (let i = 0; i < nI; i++) x[i] /= A[i * W];
    for (let i = nI - 1; i >= 0; i--) { let s = x[i]; for (let j = i + 1; j <= Math.min(nI - 1, i + HB); j++) s -= A[j * W + (j - i)] * x[j]; x[i] = s; }
  }
  const col = new Float64Array(nI);
  function gauss(A, b, n) {           // dense solve with partial pivoting (A n*n, b n), in place -> b
    for (let c = 0; c < n; c++) {
      let p = c; for (let r = c + 1; r < n; r++) if (Math.abs(A[r * n + c]) > Math.abs(A[p * n + c])) p = r;
      if (p !== c) { for (let j = 0; j < n; j++) { const t = A[c * n + j]; A[c * n + j] = A[p * n + j]; A[p * n + j] = t; } const t = b[c]; b[c] = b[p]; b[p] = t; }
      const d = A[c * n + c] || 1e-12;
      for (let r = c + 1; r < n; r++) { const f = A[r * n + c] / d; if (!f) continue; for (let j = c; j < n; j++) A[r * n + j] -= f * A[c * n + j]; b[r] -= f * b[c]; }
    }
    for (let c = n - 1; c >= 0; c--) { let s = b[c]; for (let j = c + 1; j < n; j++) s -= A[c * n + j] * b[j]; b[c] = s / (A[c * n + c] || 1e-12); }
  }

  const G = new Float64Array(100), g = new Float64Array(10), drho = new Float64Array(10), S6 = new Float64Array(36), r6 = new Float64Array(6), dub = new Float64Array(6);
  const dU = Array.from({ length: nS }, () => new Float64Array(nI));
  const Utr = Array.from({ length: nS }, () => new Float64Array(nNode * 3)), rhoTr = new Float64Array(10);

  function residualNorm(Us, rh) {
    let s = 0; g.fill(0); contact = { F: 0, Fz: 0, secs: new Set() };
    for (let k = 0; k < nS; k++) {
      rodsToNodes(Us[k], k, rh); assemble(k, Us[k], false);
      for (let i = 0; i < nI; i++) s += Ri[k][i] ** 2;
      const T = Tk[k]; for (let a = 0; a < 10; a++) { let v = 0; for (let b = 0; b < 6; b++) v += T[b * 10 + a] * Rb[k][b]; g[a] += v; }
    }
    for (let a = 0; a < 10; a++) s += g[a] ** 2;
    return Math.sqrt(s);
  }

  function newtonStep() {
    G.fill(0); g.fill(0); contact = { F: 0, Fz: 0, secs: new Set() };
    let r0 = 0;
    for (let k = 0; k < nS; k++) {
      rodsToNodes(U[k], k, rho); assemble(k, U[k], true);
      for (let i = 0; i < nI; i++) r0 += Ri[k][i] ** 2;
      factor(k);
      const Xk = Xs[k], Yk = Ys[k];
      for (let b = 0; b < 6; b++) {
        for (let i = 0; i < nI; i++) col[i] = Kib[k][i * 6 + b];
        bsolve(k, col);
        for (let i = 0; i < nI; i++) Xk[i * 6 + b] = col[i];
      }
      Yk.set(Ri[k]); bsolve(k, Yk);
      // S = Kbb - Kib^T X (symmetric: Kbb stored full by addK both orders), r = Rb - Kib^T y
      for (let a = 0; a < 6; a++) {
        let rv = Rb[k][a];
        for (let i = 0; i < nI; i++) rv -= Kib[k][i * 6 + a] * Yk[i];
        r6[a] = rv;
        for (let b = 0; b < 6; b++) { let v = Kbb[k][a * 6 + b]; for (let i = 0; i < nI; i++) v -= Kib[k][i * 6 + a] * Xk[i * 6 + b]; S6[a * 6 + b] = v; }
      }
      const T = Tk[k];
      for (let a = 0; a < 10; a++) {
        let v = 0; for (let p = 0; p < 6; p++) v += T[p * 10 + a] * r6[p]; g[a] += v;
        for (let b = 0; b < 10; b++) { let w = 0; for (let p = 0; p < 6; p++) { if (!T[p * 10 + a]) continue; for (let q = 0; q < 6; q++) w += T[p * 10 + a] * S6[p * 6 + q] * T[q * 10 + b]; } G[a * 10 + b] += w; }
      }
    }
    // rod residual (for the norm) = sum T^T Rb
    let rb = 0; { const gg = new Float64Array(10); for (let k = 0; k < nS; k++) { const T = Tk[k]; for (let a = 0; a < 10; a++) for (let p = 0; p < 6; p++) gg[a] += T[p * 10 + a] * Rb[k][p]; } for (const v of gg) rb += v * v; }
    r0 = Math.sqrt(r0 + rb);
    if (r0 < RTOL && !first) return { d: 0, stop: true };
    for (let a = 0; a < 10; a++) drho[a] = -g[a];
    gauss(G, drho, 10);
    let dmax = 0;
    for (let k = 0; k < nS; k++) {
      const T = Tk[k];
      for (let p = 0; p < 6; p++) { let v = 0; for (let a = 0; a < 10; a++) v += T[p * 10 + a] * drho[a]; dub[p] = v; }
      const Xk = Xs[k], Yk = Ys[k], d = dU[k];
      for (let i = 0; i < nI; i++) { let v = -Yk[i]; for (let b = 0; b < 6; b++) v -= Xk[i * 6 + b] * dub[b]; d[i] = v; if (Math.abs(v) > dmax) dmax = Math.abs(v); }
    }
    for (let a = 0; a < 10; a++) dmax = Math.max(dmax, Math.abs(drho[a]));
    // backtracking on the residual norm
    // (stick/slip switching is non-smooth: when the line search stalls, keep the state; the leftover is a few mN)
    let step = 1, ok = false;
    for (let ls = 0; ls < 10; ls++) {
      for (let k = 0; k < nS; k++) { Utr[k].set(U[k]); for (let i = 0; i < nI; i++) Utr[k][i] += step * dU[k][i]; }
      for (let a = 0; a < 10; a++) rhoTr[a] = rho[a] + step * drho[a];
      if (residualNorm(Utr, rhoTr) < r0) { ok = true; break; }
      step *= 0.5;
    }
    if (!ok) return { d: 0, stop: true };
    for (let k = 0; k < nS; k++) U[k].set(Utr[k]);
    rho.set(rhoTr);
    return { d: step * dmax, stop: false };
  }

  const RTOL = 2e-3;                  // N
  let first = true;
  function solveStep() {             // active-set loop around Newton
    let it = 0;
    for (let outer = 0; outer < 12; outer++) {
      for (let j = 0; j < 25; j++, it++) {
        first = j === 0;
        const r = newtonStep();
        if (r.stop || r.d < 1e-7) break;
      }
      residualNorm(U, rho);
      let changed = false;
      for (let k = 0; k < nS; k++) for (let i = 0; i < nFree; i++) {
        if (!obj) { if (actv[k][i]) { actv[k][i] = 0; changed = true; } continue; }
        if (!actv[k][i] && pens[k][i] > 1e-5) { actv[k][i] = 1; changed = true; }
        else if (actv[k][i] && pens[k][i] < -1e-5) { actv[k][i] = 0; changed = true; }
      }
      if (!changed) break;
    }
    residualNorm(U, rho);                         // refresh contact summary and trial anchors at the solution
    for (let k = 0; k < nS; k++) anchor[k].set(trial[k]);
    return it;
  }

  function reset() {
    for (let k = 0; k < nS; k++) { U[k].fill(0); anchor[k].fill(NaN); trial[k].fill(NaN); actv[k].fill(0); }
    rho.fill(0); contact = { F: 0, Fz: 0, secs: new Set() };
  }

  function setObject(o) {             // o: {kind, D, tilt, y, z}; returns the shift at first touch
    if (!o) { obj = null; return 0; }
    const th = o.tilt * Math.PI / 180, R = o.D / 2;
    obj = { kind: o.kind, R, a: [-Math.sin(th), 0, Math.cos(th)], c: [F.X.reduce((m, p) => Math.max(m, p[0]), 0) + R + 6, o.y, o.z], shift: 0 };
    let dmin = Infinity;
    for (let k = 0; k < nS; k++) for (let i = 0; i < nFree; i++) dmin = Math.min(dmin, dist(X[2 * i], X[2 * i + 1], zk[k], gN) - rc[i]);
    return dmin;
  }

  return { nS, nN, nNode, X, U, rho, rc, zk, zr, reset, setObject, solveStep,
    setShift: s => { if (obj) obj.shift = s; }, getObj: () => obj, contact: () => contact };
}

async function init() {
  const base = root.dataset.src || './static/twin3d/';
  const status = root.querySelector('.twin3d-status');
  const [meta, buf] = await Promise.all([
    fetch(base + 'finger.json?v=' + DATA_VERSION).then(r => r.json()),
    fetch(base + 'finger.bin?v=' + DATA_VERSION).then(r => r.arrayBuffer()),
  ]);
  if (!meta.frame) throw new Error('finger.json is from an older version of the simulator');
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
  const nF = meta.n_finger, nV1 = meta.n_sec_verts;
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

  // ---------- mechanics
  const FR = makeFrame(meta.frame);
  const xFace = meta.x_face, zMid = meta.z_mid, zk = FR.zk;
  const Y_MIN = 44, Y_MAX = 102;             // clicks: base is clamped in the adapter; tip
  const skI = view('skin_idx'), skW = view('skin_w');
  const offs = new Float32Array(nV1 * 8);    // rest offsets of each vertex from its skin nodes
  for (let v = 0; v < nV1; v++) for (let j = 0; j < 4; j++) {
    const n = skI[4 * v + j];
    offs[8 * v + 2 * j] = rest[3 * v] - FR.X[2 * n]; offs[8 * v + 2 * j + 1] = rest[3 * v + 1] - FR.X[2 * n + 1];
  }

  // ---------- deformation of the meshes from the frame state
  const BASE = new THREE.Color(0x1f1f22), HOT = new THREE.Color(0xf47230), tmp = new THREE.Color();
  const COLOR_MAX = 10.0;
  let showHeat = true;
  const cs = new Float64Array(FR.nNode), sn = new Float64Array(FR.nNode);
  function deform() {
    let umax = 0;
    for (let k = 0; k < FR.nS; k++) {
      const Uk = FR.U[k];
      for (let i = 0; i < FR.nNode; i++) { cs[i] = Math.cos(Uk[3 * i + 2]); sn[i] = Math.sin(Uk[3 * i + 2]); }
      for (let v = 0; v < nV1; v++) {
        const gv = k * nV1 + v;
        let x = 0, y = 0, wsum = 0;
        for (let j = 0; j < 4; j++) {
          const w = skW[4 * v + j]; if (!w) continue;
          const n = skI[4 * v + j], ox = offs[8 * v + 2 * j], oy = offs[8 * v + 2 * j + 1];
          x += w * (FR.X[2 * n] + Uk[3 * n] + cs[n] * ox - sn[n] * oy);
          y += w * (FR.X[2 * n + 1] + Uk[3 * n + 1] + sn[n] * ox + cs[n] * oy);
          wsum += w;
        }
        if (wsum < 1e-6) { x = rest[3 * gv]; y = rest[3 * gv + 1]; } else { x /= wsum; y /= wsum; }
        pos[3 * gv] = x; pos[3 * gv + 1] = y;
        const u = Math.hypot(x - rest[3 * gv], y - rest[3 * gv + 1]); if (u > umax) umax = u;
        tmp.copy(BASE); if (showHeat) tmp.lerp(HOT, Math.min(u / COLOR_MAX, 1));
        col[3 * gv] = tmp.r; col[3 * gv + 1] = tmp.g; col[3 * gv + 2] = tmp.b;
      }
    }
    geo.attributes.position.needsUpdate = true; geo.attributes.color.needsUpdate = true;
    geo.computeVertexNormals();
    rods.forEach((rd, r) => {
      const p = rd.g.attributes.position.array, rh = FR.rho, cx = FR.X[2 * (FR.nN + r)], cy = FR.X[2 * (FR.nN + r) + 1];
      const c = Math.cos(rh[5 * r + 2]), s = Math.sin(rh[5 * r + 2]);
      for (let v = 0; v < rd.n; v++) {
        const X0 = rd.rest[3 * v] - cx, Y0 = rd.rest[3 * v + 1] - cy, dz = rd.rest[3 * v + 2] - FR.zr;
        p[3 * v] = cx + c * X0 - s * Y0 + rh[5 * r] + dz * rh[5 * r + 3];
        p[3 * v + 1] = cy + s * X0 + c * Y0 + rh[5 * r + 1] + dz * rh[5 * r + 4];
      }
      rd.g.attributes.position.needsUpdate = true;
    });
    return umax;
  }

  // ---------- object mesh
  const objMat = new THREE.MeshStandardMaterial({ color: 0xa9adb3, metalness: 0.55, roughness: 0.35, transparent: true, opacity: 0.92 });
  let objMesh = null;
  function buildObjMesh() {
    if (objMesh) { scene.remove(objMesh); objMesh.geometry.dispose(); }
    const o = FR.getObj();
    if (!o) { objMesh = null; return; }
    if (o.kind === 'sphere') {
      objMesh = new THREE.Mesh(new THREE.SphereGeometry(o.R, 48, 32), objMat);
    } else {
      objMesh = new THREE.Mesh(new THREE.CylinderGeometry(o.R, o.R, 50, 64), objMat);   // drawn 50 mm long (spans the 24 mm stack)
      objMesh.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), new THREE.Vector3(...o.a));
    }
    scene.add(objMesh);
  }

  // ---------- press state: the solver follows the animated depth in load steps
  let d0 = 0, solved = 0;                    // shift at first touch; depth solved so far
  const STEP = 0.25;                          // mm per load step
  function placeAt(kind, D, tilt, y, z) {
    FR.reset(); solved = 0;
    d0 = FR.setObject({ kind, D, tilt, y, z: kind === 'cylinder' ? zMid : z });
    FR.setShift(d0);
    buildObjMesh();
  }
  function advance(depth, budgetMs) {        // solve toward `depth`; returns true when reached
    const t0 = performance.now();
    while (Math.abs(depth - solved) > 1e-9) {
      if (budgetMs && performance.now() - t0 > budgetMs) return false;
      solved = Math.abs(depth - solved) <= STEP ? depth : solved + Math.sign(depth - solved) * STEP;
      FR.setShift(d0 + solved); FR.solveStep();
    }
    return true;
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
  let depthTarget = parseFloat(ui.depth.value), delta = 0, dirty = true, click = null, releasing = false;
  let pending = null;                        // new object/position requested while pressed: back out first, then press it
  function apply(cfg) {
    click = { y: cfg.y, z: cfg.z }; delta = 0; releasing = false; depthTarget = parseFloat(ui.depth.value);
    placeAt(cfg.kind, cfg.D, cfg.tilt, cfg.y, cfg.z); dirty = true;
  }
  function request(cfg) {
    if (FR.getObj() && (delta > 0 || solved > 0)) { pending = cfg; depthTarget = 0; releasing = false; }
    else { pending = null; apply(cfg); }
  }
  function syncLabels() {
    ui.Dl.textContent = ui.D.value + ' mm';
    ui.tiltl.textContent = ui.tilt.value + '\u00b0';
    ui.depthl.textContent = parseFloat(ui.depth.value).toFixed(0) + ' mm';
    ui.tilt.disabled = kindNow() === 'sphere';
    ui.tilt.closest('label').classList.toggle('is-disabled', ui.tilt.disabled);
  }
  function replace() {                       // object settings changed: back out, swap the object, press again
    const at = pending || click;
    if (!at) return;
    request({ kind: kindNow(), D: parseFloat(ui.D.value), tilt: parseFloat(ui.tilt.value), y: at.y, z: at.z });
  }
  for (const e of ui.kind) e.addEventListener('change', () => { syncLabels(); replace(); });
  ui.D.addEventListener('change', () => { syncLabels(); replace(); });
  ui.D.addEventListener('input', syncLabels);
  ui.tilt.addEventListener('change', () => { syncLabels(); replace(); });
  ui.tilt.addEventListener('input', syncLabels);
  ui.depth.addEventListener('input', () => { syncLabels(); if (!pending) depthTarget = parseFloat(ui.depth.value); });
  ui.heat.addEventListener('change', () => { showHeat = ui.heat.checked; dirty = true; });
  ui.release.addEventListener('click', () => { depthTarget = 0; releasing = true; pending = null; });
  ui.reset.addEventListener('click', () => { camera.position.copy(CAM0); controls.target.copy(target); camera.up.set(1, 0, 0); });
  syncLabels();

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
    if (!hit || hit.point.y > Y_MAX + 2 || hit.point.x < xFace - 6) {
      hud.textContent = 'Click on the active (top) face of the finger to press the object there.'; return;
    }
    if (hit.point.y < Y_MIN) {
      hud.textContent = 'The base of the finger is clamped in the adapter. Click further toward the tip.'; return;
    }
    const y = Math.min(Math.max(hit.point.y, Y_MIN), Y_MAX);
    const z = Math.min(Math.max(hit.point.z, zk[zk.length - 1] - 1.5), zk[0] + 1.5);
    request({ kind: kindNow(), D: parseFloat(ui.D.value), tilt: parseFloat(ui.tilt.value), y, z });
  });

  // ---------- loop
  function resize() {
    const w = canvasWrap.clientWidth, h = Math.min(Math.round(w * 0.56), 560);
    renderer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix(); dirty = true;
  }
  window.addEventListener('resize', resize); resize();

  function show() {
    const umax = deform();
    const o = FR.getObj();
    if (objMesh && o) objMesh.position.set(o.c[0] - (d0 + solved), o.c[1], o.c[2]);
    if (o) {
      const c = FR.contact();
      const what = o.kind === 'sphere' ? `Sphere \u00d8${2 * o.R} mm` : `Cylinder \u00d8${2 * o.R} mm, tilt ${ui.tilt.value}\u00b0`;
      const secs = c.secs.size ? `sections ${[...c.secs].sort().map(s => s + 1).join(', ')}` : 'no contact';
      hud.textContent = `${what} \u00b7 depth ${solved.toFixed(1)} mm \u00b7 force ${Math.max(0, c.F).toFixed(2)} N \u00b7 ${secs} \u00b7 max. deflection ${umax.toFixed(1)} mm`;
    }
  }

  let last = performance.now();
  function update(dt, budget = 12) {
    if (FR.getObj()) {
      const rate = pending ? 40 : 20;                               // mm/s (backing out for a new object: faster)
      delta += Math.sign(depthTarget - delta) * Math.min(Math.abs(depthTarget - delta), rate * dt);
      if (Math.abs(delta - solved) > 1e-9) { advance(delta, budget); dirty = true; }
      else solved = delta;
      if (pending && delta === 0 && solved === 0) { const cfg = pending; pending = null; apply(cfg); }
      if (releasing && delta === 0 && solved === 0) {
        FR.setObject(null); FR.reset(); click = null; releasing = false; buildObjMesh(); dirty = true;
        hud.textContent = 'Click on the active face to press the object there.';
      }
    }
  }
  function tick(now) {
    const dt = Math.min((now - last) / 1000, 0.05); last = now;
    update(dt);
    if (dirty) { show(); dirty = false; }
    controls.update();
    renderer.render(scene, camera);
    requestAnimationFrame(tick);
  }
  // programmatic access (testing, embedding)
  root.twin3d = {
    press: (kind, D, tilt, y, z, depth) => {
      for (const e of ui.kind) e.checked = e.value === kind;
      ui.D.value = D; ui.tilt.value = tilt; ui.depth.value = depth; syncLabels();
      pending = null; apply({ kind, D, tilt, y, z }); depthTarget = depth;
    },
    state: () => ({ delta: solved, F: FR.contact().F, secs: [...FR.contact().secs], U: FR.U.map(u => Array.from(u)), rho: Array.from(FR.rho) }),
    sim: (seconds, dt = 1 / 60) => { for (let t = 0; t < seconds; t += dt) update(dt, 0); show(); return { delta, solved, pending: !!pending }; },
    jump: () => { delta = depthTarget; const t0 = performance.now(); advance(delta, 0); dirty = true; return performance.now() - t0; },
  };
  root.dispatchEvent(new Event('twin3d-ready'));
  if (status) status.remove();
  hud.textContent = 'Choose an object, then click on the active (top) face. Drag to rotate, scroll to zoom.';
  requestAnimationFrame(tick);
}
