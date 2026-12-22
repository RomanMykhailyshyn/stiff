// STIFF interactive assembly guide (three.js).
// Geometry: static/assembly/asm.json + asm.bin, meshed from the SolidWorks STEP assembly
// (grip_asembl_with_finger.STEP); bolts, nuts and heat-set inserts are generated from the empty holes of the CAD.
// URL options (used to render the step images and the video):
//   ?shot=1&step=K&p=P[&w=W&h=H]   one frozen frame, window.__asmReady = true when drawn
//   ?record=1&fps=30               plays every step once and POSTs PNG frames to /frame?i=N, then /done
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { toCreasedNormals } from 'three/addons/utils/BufferGeometryUtils.js';

const DATA_V = 6;                                              // raise together with ?v= in hardware.html when asm.json/.bin change
const Q = new URLSearchParams(location.search);
const BATCH = Q.get('batch');                                  // "k,p,mode[,az,el,dist,x,y,z];..." -> POST /frame?i=n
const SHOT = Q.has('shot') || !!BATCH, RECORD = Q.has('record');
const root = document.getElementById('asm3d');
if (root) init(root).catch(err => {
  console.error(err);
  const s = root.querySelector('.asm3d-status'); if (s) s.textContent = 'The 3D assembly could not be loaded in this browser.' + (SHOT ? ' ' + err : '');
});

// ---------------------------------------------------------------- assembly steps
// parts are matched by their STEP occurrence id (NAUOn); dir = direction the part comes from (mm)
const STEPS = [
  { title: 'Rail and end blocks',
    text: 'Keep the M2.5 T-nuts from the ALOHA gripper. Fit an M3 heat-set insert in each printed end block, then secure the rail with two M3 bolts from above.',
    parts: [['NAUO1', [0, 0, 0]], ['NAUO2', [0, 0, 0]], ['NAUO3', [0, 45, 0]]],
    bolts: b => b.parts.includes('base_con'), stagger: 0.18,    // blocks, then inserts, rail and bolts
    view: { az: 38, el: 26, dist: 320, target: [0.5, 44, -4.6] } },
  { title: 'Carriage',
    text: 'Slide the steel carriage onto the rail from the open end. Keep the balls in the carriage: do not remove the plastic retainer before the carriage is on the rail.',
    parts: [['NAUO4', [0, 0, 70]]],
    view: { az: 52, el: 26, dist: 250, target: [8, 36, 34] } },
  { title: 'Carriage adapter',
    text: 'Secure the printed adapter to the carriage with four M3 bolts. The central M3 bolt and nut connect the adapter to the drive link of the ALOHA gripper.',
    parts: [['NAUO5', [0, 45, 0]]],
    bolts: b => b.parts.includes('karet') || (b.parts[0] === 'karet_adapter' && b.nut),
    view: { az: 40, el: 24, dist: 290, target: [22, 66, 20] } },
  { title: 'Finger mount',
    text: 'Set the finger mount on the adapter so its four pockets cover the bolt heads. Secure the mount from below with two M3 bolts.',
    parts: [['NAUO7', [0, 50, 0]]],
    bolts: b => b.parts.length === 1 && b.parts[0] === 'karet_adapter' && !b.nut,
    view: { az: 36, el: 10, dist: 290, target: [1, 67, 40] } },
  { title: 'Finger sections',
    text: 'Glue a strip of 3M TB641 onto the active wall of each section. Then slide the six TPU sections into the T-slots of the mount from the side, one after another; the slots set the 1 mm gaps between them.',
    parts: [['NAUO14', [70, 0, 0]], ['NAUO13', [70, 0, 0]], ['NAUO12', [70, 0, 0]],
            ['NAUO11', [70, 0, 0]], ['NAUO10', [70, 0, 0]], ['NAUO8', [70, 0, 0]]],
    stagger: 0.13, oneArrow: 2, arrowY: 80,
    view: { az: 24, el: 16, dist: 330, target: [40, 90, 28] } },
  { title: 'Back-wall holders',
    text: 'Slide one back-wall holder onto each end of the mount. The holders close the T-slots and support the back wall.',
    parts: [['NAUO15', [-45, 0, 0]], ['NAUO9', [45, 0, 0]]],
    view: { az: 22, el: 16, dist: 330, target: [8, 86, 34] } },
  { title: 'Holder bolts',
    text: 'Slide one M2.5 T-nut from the ALOHA gripper into the slot at each end of the finger mount. Tighten an M2.5 bolt through the recess in each back-wall holder into its T-nut.',
    parts: [], lift: 34,                                        // bolts and T-nuts only
    bolts: b => b.parts.includes('hold') || b.parts.includes('hold_1'),
    view: { az: 180, el: 42, dist: 212, target: [8.563, 82, 28] } },
  { title: 'Section fasteners',
    text: 'Fit the lower fastener into the side holders. Place the other two in the middle and upper notches, clear of the ribs (configuration 101010). Secure each fastener with two M2 bolts and two nuts.',
    parts: [['NAUO16', 'out', 26], ['NAUO17', 'in', 26], ['NAUO18', 'out', 26], ['NAUO19', 'in', 26],
            ['NAUO20', 'out', 26], ['NAUO21', 'in', 26]],
    stagger: 0.06,
    bolts: b => b.parts.some(p => p.startsWith('3mmx6')),
    view: { az: 122, el: 18, dist: 360, target: [0, 99, 23] } },
];
const FINAL_VIEW = { az: 58, el: 20, dist: 390, target: [8, 72, -22] };
const EXPLODED_VIEW = { az: 50, el: 18, dist: 430, target: [8, 75, 20] };
const AXIS_Z = -22.478;                                        // rail centre: the second finger is this finger turned 180 deg about y
const DUR = 3.2;                                               // seconds per step animation
const BACK_N = new THREE.Vector3(0, 0.5311, 0.84731);           // back-wall normal (fastener axis)

// ---------------------------------------------------------------- materials
function makeMaterials() {
  const std = (c, r, m = 0) => new THREE.MeshStandardMaterial({ color: c, roughness: r, metalness: m });
  return {
    tpuOrange: std(0xf06e28, 0.5), tpuBlack: std(0x26282c, 0.5),
    pla: std(0xf3f3f1, 0.55), plaGrey: std(0xe9eaec, 0.6),
    steel: std(0xc3c8cf, 0.36, 0.6), steelDark: std(0xa4aab2, 0.4, 0.6),
    bolt: std(0xd5d8dd, 0.3, 0.9), socket: std(0x2a2c30, 0.6, 0.3), brass: std(0xf2bf55, 0.38, 0.45),
  };
}
function materialFor(product, i, M) {
  if (product.startsWith('finger_alfa')) return i % 2 ? M.tpuBlack : M.tpuOrange;
  if (product === 'rail') return M.steel;
  if (product === 'karet') return M.steelDark;
  if (product === 'base_con' || product === 'karet_adapter') return M.plaGrey;
  return M.pla;
}

// ---------------------------------------------------------------- bolts
const ISO = { 2: { k: 2, dk: 3.8, s: 1.5, nut: 4, m: 1.6 }, 2.5: { k: 2.5, dk: 4.5, s: 2, nut: 5, m: 2 }, 3: { k: 3, dk: 5.5, s: 2.5, nut: 5.5, m: 2.4 },
              4: { k: 4, dk: 7, s: 3, nut: 7, m: 3.2 } };
function boltMeshes(b, M) {
  const iso = ISO[b.d], r = b.d / 2, c = 0.12 * b.d;
  const head = new THREE.LatheGeometry([new THREE.Vector2(0, -iso.k), new THREE.Vector2(iso.dk / 2 - c, -iso.k),
    new THREE.Vector2(iso.dk / 2, -iso.k + c), new THREE.Vector2(iso.dk / 2, -c), new THREE.Vector2(iso.dk / 2 - c, 0),
    new THREE.Vector2(0, 0)], 40);
  const sock = new THREE.CircleGeometry(iso.s / Math.sqrt(3), 6); sock.rotateX(Math.PI / 2); sock.translate(0, -iso.k - 0.02, 0);
  const shank = new THREE.LatheGeometry([new THREE.Vector2(0, 0), new THREE.Vector2(r * 0.97, 0),
    new THREE.Vector2(r * 0.97, b.L - 0.15 * b.d), new THREE.Vector2(r * 0.8, b.L), new THREE.Vector2(0, b.L)], 28);
  const bolt = new THREE.Group();
  bolt.add(new THREE.Mesh(head, M.bolt), new THREE.Mesh(shank, M.bolt), new THREE.Mesh(sock, M.socket));
  let nut = null;
  if (b.nut) {
    const sh = new THREE.Shape(); const R = iso.nut / Math.sqrt(3);
    for (let k = 0; k < 6; k++) { const a = Math.PI / 6 + k * Math.PI / 3; k ? sh.lineTo(R * Math.cos(a), R * Math.sin(a)) : sh.moveTo(R * Math.cos(a), R * Math.sin(a)); }
    const hole = new THREE.Path(); hole.absarc(0, 0, r, 0, Math.PI * 2, true); sh.holes.push(hole);
    const g = new THREE.ExtrudeGeometry(sh, { depth: iso.m - 0.3, bevelEnabled: true, bevelThickness: 0.15, bevelSize: 0.15, bevelSegments: 1, curveSegments: 20 });
    g.rotateX(-Math.PI / 2); g.translate(0, 0.15, 0);
    nut = new THREE.Mesh(g, M.bolt);
  }
  return { bolt, nut };
}

// M3 heat-set insert for the rail bolts: two knurled bands and a plain lead-in, axis +y, top face at y = 0
const INSERT_L = 5;
function insertMesh(M) {
  const ring = (y0, y1, teeth, rOut, rIn) => {
    const sh = new THREE.Shape();
    for (let k = 0; k <= 2 * teeth; k++) {
      const a = k * Math.PI / teeth, r = k % 2 ? rIn : rOut;
      k ? sh.lineTo(r * Math.cos(a), r * Math.sin(a)) : sh.moveTo(r, 0);
    }
    const hole = new THREE.Path(); hole.absarc(0, 0, 1.5, 0, Math.PI * 2, true); sh.holes.push(hole);
    const g = new THREE.ExtrudeGeometry(sh, { depth: y1 - y0, bevelEnabled: false, curveSegments: 24 });
    g.rotateX(-Math.PI / 2); g.translate(0, y0, 0); return new THREE.Mesh(g, M.brass);
  };
  const ins = new THREE.Group();
  ins.add(ring(0, 1.8, 22, 2.55, 2.25), ring(1.8, 2.5, 22, 2.1, 2.1), ring(2.5, 4.2, 22, 2.55, 2.25), ring(4.2, INSERT_L, 22, 2.1, 2.1));
  return ins;
}

// M2.5 T-nut for the 1010 slot: 6 mm long along x, axis +y, top face at y = 0
function tnutMesh(M) {
  const sh = new THREE.Shape();
  [[-2.75, 0], [2.75, 0], [2.75, 0.5], [1.3, 2], [-1.3, 2], [-2.75, 0.5]].forEach(([z, y], i) => i ? sh.lineTo(z, y) : sh.moveTo(z, y));
  const body = new THREE.ExtrudeGeometry(sh, { depth: 6, bevelEnabled: false }); body.translate(0, 0, -3); body.rotateY(Math.PI / 2);
  const hole = new THREE.CircleGeometry(1.25, 24); hole.rotateX(Math.PI / 2); hole.translate(0, -0.02, 0);
  const g = new THREE.Group(); g.add(new THREE.Mesh(body, M.steelDark), new THREE.Mesh(hole, M.socket)); return g;
}

// ---------------------------------------------------------------- helpers
const ease = t => t <= 0 ? 0 : t >= 1 ? 1 : 1 - Math.pow(1 - t, 3);
const easeIO = t => t <= 0 ? 0 : t >= 1 ? 1 : t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
const clamp01 = t => Math.max(0, Math.min(1, t));
function viewToCam(v) {
  const az = THREE.MathUtils.degToRad(v.az), el = THREE.MathUtils.degToRad(v.el);
  const t = new THREE.Vector3(...v.target);
  return { pos: t.clone().add(new THREE.Vector3(Math.sin(az) * Math.cos(el), Math.sin(el), Math.cos(az) * Math.cos(el)).multiplyScalar(v.dist)), target: t };
}

async function init(root) {
  const base = root.dataset.src || 'static/assembly/';
  const host = root.querySelector('.asm3d-canvas');
  const [meta, bin] = await Promise.all([
    fetch(base + 'asm.json?v=' + DATA_V).then(r => r.json()), fetch(base + 'asm.bin?v=' + DATA_V).then(r => r.arrayBuffer())]);

  const W = SHOT || RECORD ? +(Q.get('w') || 1600) : host.clientWidth;
  const H = SHOT || RECORD ? +(Q.get('h') || 1000) : Math.round(Math.min(620, Math.max(360, W * 0.62)));
  const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: SHOT || RECORD });
  renderer.setPixelRatio(SHOT || RECORD ? 1 : Math.min(2, window.devicePixelRatio || 1));
  renderer.setSize(W, H); renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.0;
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  host.querySelector('.asm3d-status')?.remove(); host.appendChild(renderer.domElement);

  const scene = new THREE.Scene();
  const bg = document.createElement('canvas'); bg.width = 4; bg.height = 256;
  const g2 = bg.getContext('2d'); const gr = g2.createLinearGradient(0, 0, 0, 256);
  gr.addColorStop(0, '#f6f7f9'); gr.addColorStop(1, '#d9dde2'); g2.fillStyle = gr; g2.fillRect(0, 0, 4, 256);
  const bgTex = new THREE.CanvasTexture(bg); bgTex.colorSpace = THREE.SRGBColorSpace; scene.background = bgTex;
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture; scene.environmentIntensity = 0.75;
  const key = new THREE.DirectionalLight(0xffffff, 1.6); key.position.set(160, 260, 220); key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048); key.shadow.bias = -0.0004; key.shadow.radius = 6;
  Object.assign(key.shadow.camera, { left: -200, right: 200, top: 200, bottom: -200, near: 10, far: 800 });
  scene.add(key, key.target); scene.add(new THREE.HemisphereLight(0xffffff, 0x9aa0a8, 0.55));
  const fill = new THREE.DirectionalLight(0xffffff, 1.5); fill.position.set(-70, 170, -240); scene.add(fill);   // gripping side

  const camera = new THREE.PerspectiveCamera(28, W / H, 1, 4000);
  const controls = new OrbitControls(camera, renderer.domElement);
  controls.enableDamping = true; controls.dampingFactor = 0.08; controls.minDistance = 60; controls.maxDistance = 900;

  // ---- parts
  const M = makeMaterials();
  const geoms = meta.geoms.map(g => {
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(bin, g.vOff, g.vCount * 3), 3));
    geo.setIndex(new THREE.BufferAttribute(g.i32 ? new Uint32Array(bin, g.iOff, g.iCount) : new Uint16Array(bin, g.iOff, g.iCount), 1));
    return toCreasedNormals(geo, THREE.MathUtils.degToRad(32));
  });
  const parts = {}; let sec = 0; const box = new THREE.Box3();
  for (const p of meta.parts) {
    const mat = materialFor(p.product, p.product.startsWith('finger_alfa') ? sec++ : 0, M).clone();
    const mesh = new THREE.Mesh(geoms[p.gid], mat); mesh.position.fromArray(p.t);
    mesh.castShadow = mesh.receiveShadow = true;
    const grp = new THREE.Group(); grp.add(mesh); scene.add(grp);
    parts[p.occ] = { grp, mat, product: p.product, bbox: p.bbox };
    box.expandByPoint(new THREE.Vector3(p.bbox[0], p.bbox[1], p.bbox[2])).expandByPoint(new THREE.Vector3(p.bbox[3], p.bbox[4], p.bbox[5]));
  }
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(2000, 2000), new THREE.ShadowMaterial({ opacity: 0.16 }));
  ground.rotation.x = -Math.PI / 2; ground.position.y = box.min.y - 0.05; ground.receiveShadow = true; scene.add(ground);
  key.target.position.copy(box.getCenter(new THREE.Vector3()));

  // ---- bolts (one list for the whole assembly, assigned to steps by their parts)
  const bolts = (meta.bolts || []).map(b => {
    const { bolt, nut } = boltMeshes(b, M);
    const dir = new THREE.Vector3(...b.dir).normalize(), p0 = new THREE.Vector3(...b.p0);
    const q = new THREE.Quaternion().setFromUnitVectors(new THREE.Vector3(0, 1, 0), dir);
    bolt.quaternion.copy(q); bolt.traverse(o => { if (o.isMesh) o.castShadow = true; }); scene.add(bolt);
    if (nut) { nut.quaternion.copy(q); nut.castShadow = true; scene.add(nut); }
    const ins = b.insert && b.parts.includes('base_con') ? insertMesh(M) : null;
    if (ins) { ins.quaternion.copy(q); ins.traverse(o => { if (o.isMesh) o.castShadow = true; }); scene.add(ins); }
    let tn = null;
    if (b.tnut) {                                          // slides in along x from the nearer end of the mount
      const ex = new THREE.Vector3(1, 0, 0), mount = Object.values(parts).find(p => p.product.startsWith('finger_adapt'));
      tn = { mesh: tnutMesh(M), home: new THREE.Vector3(...b.tnut), mount };
      tn.q = new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(ex, dir, ex.clone().cross(dir)));
      tn.out = ex.clone().multiplyScalar(p0.x > (mount.bbox[0] + mount.bbox[3]) / 2 ? 1 : -1);
      tn.mesh.quaternion.copy(tn.q); tn.mesh.traverse(o => { if (o.isMesh) o.castShadow = true; }); scene.add(tn.mesh);
    }
    return { ...b, bolt, nut, ins, tn, dirV: dir, p0V: p0, q, step: -1 };
  });
  STEPS.forEach((s, k) => { if (s.bolts) bolts.forEach(b => { if (b.step < 0 && s.bolts(b)) b.step = k; }); });

  // explode vectors ('out'/'in' along the back-wall normal for the fastener halves)
  STEPS.forEach(s => {
    s.items = s.parts.map(([occ, d, dist]) => {
      let v = Array.isArray(d) ? new THREE.Vector3(...d) : BACK_N.clone().multiplyScalar(d === 'out' ? dist : -dist);
      return { part: parts[occ], v };
    }).filter(it => it.part);
    s.bolts_ = bolts.filter(b => b.step === STEPS.indexOf(s));
  });

  // ---- second finger (shown when the guide is finished)
  const twin = new THREE.Group(); twin.visible = false; scene.add(twin);
  for (const [occ, p] of Object.entries(parts)) {
    if (['base_con', 'rail'].includes(p.product)) continue;
    const m = p.grp.children[0].clone(); m.material = p.mat.clone(); twin.add(m);
  }
  bolts.forEach(b => {
    if (b.parts.includes('base_con')) return;
    const c = b.bolt.clone(); c.position.copy(b.p0V); c.quaternion.copy(b.q); c.visible = true; twin.add(c);
    if (b.tn) { const n = b.tn.mesh.clone(); n.position.copy(b.tn.home); n.visible = true; twin.add(n); }
    if (b.nut) { const n = b.nut.clone(); n.position.copy(b.p0V).addScaledVector(b.dirV, b.span); n.quaternion.copy(b.q); n.visible = true; twin.add(n); }
  });
  const twinPivot = new THREE.Group(); twinPivot.add(twin); scene.add(twinPivot);
  function placeTwin(t) {                                // t: 0 = away (slid along the rail), 1 = in place
    twin.visible = t >= 0; if (t < 0) return;
    const e = ease(t);
    twinPivot.position.set(8.563, 0, AXIS_Z); twinPivot.rotation.set(0, Math.PI, 0);
    twin.position.set(-8.563, 0, -AXIS_Z + 90 * (1 - e));
    twin.traverse(o => { if (o.isMesh) { o.material.transparent = e < 1; o.material.opacity = Math.min(1, t * 3); } });
  }

  // ---- illustration pose: parts pulled out just far enough for a clear gap, an arrow in the gap,
  //      bolts hovering on a dashed line through their holes (step images and the exploded view)
  const ARROW = new THREE.MeshStandardMaterial({ color: 0x2f6fd6, roughness: 0.45, metalness: 0.0 });
  const TNUT_OUT = 24;
  const DASH = new THREE.LineDashedMaterial({ color: 0x5b6470, dashSize: 2.2, gapSize: 1.6 });
  function arrowMesh(a, b) {
    const d = b.clone().sub(a), L = d.length(), head = Math.min(7, L * 0.45);
    const g = new THREE.Group();
    const shaft = new THREE.Mesh(new THREE.CylinderGeometry(0.9, 0.9, L - head, 16), ARROW); shaft.position.y = (L - head) / 2;
    const cone = new THREE.Mesh(new THREE.ConeGeometry(2.6, head, 24), ARROW); cone.position.y = L - head / 2;
    g.add(shaft, cone); g.position.copy(a); g.quaternion.setFromUnitVectors(new THREE.Vector3(0, 1, 0), d.normalize());
    g.visible = false; scene.add(g); return g;
  }
  STEPS.forEach(s => {
    s.items.forEach(it => {
      const bb = it.part.bbox, c = new THREE.Vector3((bb[0] + bb[3]) / 2, s.arrowY ?? (bb[1] + bb[4]) / 2, (bb[2] + bb[5]) / 2);
      const size = new THREE.Vector3(bb[3] - bb[0], bb[4] - bb[1], bb[5] - bb[2]);
      const u = it.v.clone().normalize(), h = 0.5 * Math.abs(size.x * u.x) + 0.5 * Math.abs(size.y * u.y) + 0.5 * Math.abs(size.z * u.z);
      if (it.v.lengthSq() < 1e-6) { it.ill = new THREE.Vector3(); it.arrow = null; return; }
      const D = Math.max(0.7 * it.v.length(), 2 * h + 24);
      it.ill = u.clone().multiplyScalar(D);
      const want = s.oneArrow === undefined || s.items.indexOf(it) === s.oneArrow;
      it.arrow = want && D - 2 * h - 6 >= 10 ? arrowMesh(c.clone().addScaledVector(u, D - h - 3), c.clone().addScaledVector(u, h + 3)) : null;
    });
    s.bolts_.forEach(b => {
      // bolts and nuts stay outside the parts of their step that are pulled out along their axis
      const back = Math.max(0, ...s.items.map(it => -it.ill.dot(b.dirV))), fwd = Math.max(0, ...s.items.map(it => it.ill.dot(b.dirV)));
      b.liftIll = s.lift ?? b.L * 0.6 + 12 + back; b.nutIll = 10 + b.d * 2 + fwd;
      const a = b.p0V.clone().addScaledVector(b.dirV, -b.liftIll - 3), e = b.p0V.clone().addScaledVector(b.dirV, b.span + (b.nut ? b.nutIll + 3 : 0));
      const ln = new THREE.Line(new THREE.BufferGeometry().setFromPoints([a, e]), DASH); ln.computeLineDistances();
      ln.visible = false; scene.add(ln); b.dash = ln;
      if (!s.items.length) {                               // bolt-only step: arrow between bolt and hole; in the
        const home = STEPS.flatMap(o => o.items).find(it => b.parts.includes(it.part.product));   // exploded view the bolt stays in line with its part
        b.shift = home ? home.ill : null;
        b.arrow = arrowMesh(b.p0V.clone().addScaledVector(b.dirV, b.L + 3 - b.liftIll), b.p0V.clone().addScaledVector(b.dirV, -8));
        b.arrow0 = b.arrow.position.clone();
        if (b.tn) {
          const mount = STEPS.flatMap(o => o.items).find(it => it.part === b.tn.mount);
          b.tn.shift = mount ? mount.ill : null;
          b.tn.arrow = arrowMesh(b.tn.home.clone().addScaledVector(b.tn.out, TNUT_OUT - 4), b.tn.home.clone().addScaledVector(b.tn.out, 6.5));
          b.tn.arrow0 = b.tn.arrow.position.clone();
        }
      }
    });
  });
  function poseTnut(b, ill, exploded, t) {               // t: 0 = outside the slot, 1 = under the bolt
    const n = b.tn, sh = exploded && n.shift ? n.shift : ZERO;
    n.mesh.visible = t >= 0; n.arrow.visible = ill; n.arrow.position.copy(n.arrow0).add(sh);
    n.mesh.position.copy(n.home).addScaledVector(n.out, TNUT_OUT * (1 - easeIO(Math.max(0, t)))).add(sh);
  }
  const spin = (q, axisAngle) => q.clone().multiply(new THREE.Quaternion().setFromAxisAngle(new THREE.Vector3(0, 1, 0), axisAngle));

  // ---- pose: step k at progress p (0 = exploded, 1 = assembled); steps after k hidden
  //      mode 'anim' (default), 'illus' (step k illustrated), 'exploded' (every step illustrated)
  const NOW = { k: STEPS.length, p: 1 }, ZERO = new THREE.Vector3();
  function pose(k, p, mode = 'anim') {
    STEPS.forEach((s, i) => {
      const n = s.items.length, nb = s.bolts_.length, st = s.stagger ?? 0.05;
      const partEnd = nb ? 0.62 : 1.0;
      const ill = mode === 'exploded' || (mode === 'illus' && i === k);
      s.items.forEach((it, j) => {
        let t;                                         // local progress of this part
        if (ill) t = 0; else if (i < k) t = 1; else if (i > k) t = -1;
        else { const t0 = j * st * partEnd, t1 = t0 + partEnd * (1 - st * (n - 1)); t = clamp01((p - t0) / Math.max(1e-6, t1 - t0)); }
        const vis = t >= 0; it.part.grp.visible = vis;
        if (it.arrow) it.arrow.visible = ill;
        if (!vis) return;
        if (ill) it.part.grp.position.copy(it.ill); else it.part.grp.position.copy(it.v).multiplyScalar(1 - ease(t));
        const a = ill ? 1 : clamp01(t * 3.5); it.part.mat.transparent = a < 1; it.part.mat.opacity = a;
      });
      s.bolts_.forEach((b, j) => {
        b.dash.visible = ill;
        const sh = mode === 'exploded' && b.shift ? b.shift : ZERO;
        b.dash.position.copy(sh);
        if (b.arrow) { b.arrow.visible = ill; b.arrow.position.copy(b.arrow0).add(sh); }
        if (b.ins) {                                   // pressed into the printed block before the rail comes down
          const ti = ill ? 0 : i < k ? 1 : i > k || p < 0.2 ? -1 : clamp01((p - 0.2) / 0.22);
          b.ins.visible = ti >= 0;
          b.ins.position.copy(b.p0V).addScaledVector(b.dirV, b.span - (ill ? INSERT_L + 7 : 14 * (1 - easeIO(ti))));
        }
        if (b.tn) poseTnut(b, ill, mode === 'exploded', ill ? 0 : i < k ? 1 : i > k ? -1 : clamp01(p / 0.3));
        let t;
        if (ill) t = 0; else if (i < k) t = 1; else if (i > k) t = -1;
        else {
          const u = nb > 1 ? j / (nb - 1) : 0, t0 = n ? 0.52 + 0.2 * u : 0.34 + 0.12 * u, t1 = t0 + (n ? 0.27 : 0.5);
          t = clamp01((p - t0) / (t1 - t0)); if (p < t0) t = -1;
        }
        b.bolt.visible = t >= 0; if (b.nut) b.nut.visible = b.bolt.visible;
        if (!b.bolt.visible) return;
        const e = easeIO(t), lift = ill ? b.liftIll : (s.lift ?? b.L + 14) * (1 - e);
        b.bolt.position.copy(b.p0V).addScaledVector(b.dirV, -lift).add(sh);
        b.bolt.quaternion.copy(ill ? b.q : spin(b.q, -(1 - e) * 6 * Math.PI));
        if (b.nut) {
          b.nut.position.copy(b.p0V).addScaledVector(b.dirV, b.span + (ill ? b.nutIll : (12 + b.L * 0.3) * (1 - e)));
          b.nut.quaternion.copy(ill ? b.q : spin(b.q, (1 - e) * 4 * Math.PI));
        }
      });
    });
    placeTwin(mode !== 'anim' ? -1 : k >= STEPS.length ? p : -1);
    NOW.k = k; NOW.p = p;
  }

  // ---- camera
  let camTween = null;
  function setView(v, instant) {
    const c = viewToCam(v);
    if (instant) { camera.position.copy(c.pos); controls.target.copy(c.target); controls.update(); camTween = null; return; }
    const o = camera.position.clone().sub(controls.target), dist = o.length();
    const from = { az: THREE.MathUtils.radToDeg(Math.atan2(o.x, o.z)), el: THREE.MathUtils.radToDeg(Math.asin(o.y / dist)), dist, target: controls.target.toArray() };
    const turn = THREE.MathUtils.euclideanModulo(v.az - from.az + 180, 360) - 180;          // shorter way round
    camTween = { a: from, b: { ...v, az: from.az + turn }, s: performance.now(), d: 900 + 5 * Math.abs(turn) };
  }
  function viewAt(k) { return k >= STEPS.length ? FINAL_VIEW : STEPS[k].view; }
  function lerpView(a, b, t) {
    return { az: a.az + (b.az - a.az) * t, el: a.el + (b.el - a.el) * t, dist: a.dist + (b.dist - a.dist) * t,
             target: a.target.map((x, i) => x + (b.target[i] - x) * t) };
  }

  // ---- render-only modes
  if (BATCH) {
    let i = 0;
    for (const item of BATCH.split(';')) {
      const [k, p, mode, ...v] = item.split(','); pose(Math.min(+k, STEPS.length), +p, mode || 'anim');
      setView(v.length === 6 ? { az: +v[0], el: +v[1], dist: +v[2], target: v.slice(3).map(Number) } : viewAt(+k), true);
      renderer.render(scene, camera);
      const blob = await new Promise(r => renderer.domElement.toBlob(r, 'image/png'));
      await fetch('/frame?i=' + (i++), { method: 'POST', body: blob });
    }
    await fetch('/done', { method: 'POST' }); return;
  }
  if (SHOT) {
    const k = +(Q.get('step') ?? STEPS.length), p = +(Q.get('p') ?? 1);
    pose(Math.min(k, STEPS.length), k >= STEPS.length ? 1 : p, Q.has('exploded') ? 'exploded' : Q.has('illus') ? 'illus' : 'anim');
    const v = Q.has('az') ? { az: +Q.get('az'), el: +Q.get('el'), dist: +Q.get('dist'), target: Q.get('target').split(',').map(Number) } : viewAt(k);
    setView(v, true); renderer.render(scene, camera); window.__asmReady = true; return;
  }
  if (RECORD) { await record(); return; }

  // ---- UI
  const ui = root.querySelector('.asm3d-ui');
  const stepsEl = ui.querySelector('.asm3d-steps'), cap = root.querySelector('.asm3d-caption');
  const btns = [];
  STEPS.concat([{ title: 'Done' }]).forEach((s, k) => {
    const b = document.createElement('button'); b.type = 'button'; b.className = 'asm3d-step';
    b.textContent = k < STEPS.length ? String(k + 1) : '\u2713'; b.title = s.title;
    b.addEventListener('click', () => go(k, true)); stepsEl.appendChild(b); btns.push(b);
  });
  const playBtn = ui.querySelector('[data-act=play]'), explBtn = ui.querySelector('[data-act=explode]');
  ui.querySelector('[data-act=prev]').addEventListener('click', () => go(Math.max(0, cur - 1), true));
  ui.querySelector('[data-act=next]').addEventListener('click', () => go(Math.min(STEPS.length, cur + 1), true));
  playBtn.addEventListener('click', () => { if (playing) stop(); else { if (cur >= STEPS.length) go(0, false); playAll = true; start(); } });
  explBtn.addEventListener('click', () => { exploded = !exploded; explBtn.classList.toggle('is-on', exploded); stop(); if (exploded) { pose(STEPS.length, 0, 'exploded'); setView(EXPLODED_VIEW); } else go(cur, false, true); });

  let cur = STEPS.length, prog = 1, playing = false, playAll = false, exploded = false, last = 0;
  function caption(k) {
    btns.forEach((b, i) => b.classList.toggle('is-active', i === k));
    if (k >= STEPS.length) cap.innerHTML = '<strong>Finished gripper.</strong> The second finger is built in the same way (steps 2&ndash;8) and slides onto the other end of the rail, turned by 180&deg;. Drag to rotate, scroll to zoom; press a step number or <em>Play</em> to watch the sequence.';
    else cap.innerHTML = `<strong>Step ${k + 1}. ${STEPS[k].title}.</strong> ${STEPS[k].text}`;
  }
  function go(k, animate, keepProg) {
    exploded = false; explBtn.classList.remove('is-on');
    cur = k; prog = keepProg ? prog : (animate ? 0 : 1); caption(k); setView(viewAt(k));
    pose(cur, prog); if (animate) { playAll = false; start(); } else stop();
  }
  function start() { playing = true; playBtn.classList.add('is-on'); playBtn.querySelector('span:last-child').textContent = 'Pause'; last = performance.now(); }
  function stop() { playing = false; playBtn.classList.remove('is-on'); playBtn.querySelector('span:last-child').textContent = 'Play'; }

  caption(cur); pose(cur, 1); setView(FINAL_VIEW, true);
  const ro = new ResizeObserver(() => {
    const w = host.clientWidth, h = Math.round(Math.min(620, Math.max(360, w * 0.62)));
    renderer.setSize(w, h); camera.aspect = w / h; camera.updateProjectionMatrix();
  });
  ro.observe(host);
  controls.addEventListener('start', () => { camTween = null; });

  let visible = true;
  new IntersectionObserver(es => { visible = es[0].isIntersecting; }).observe(host);
  renderer.setAnimationLoop(now => {
    if (!visible) return;
    if (playing) {
      prog += (now - last) / 1000 / DUR; last = now;
      if (prog >= 1) {
        prog = 1; pose(cur, 1);
        if (playAll && cur < STEPS.length) { cur += 1; prog = 0; caption(cur); setView(viewAt(cur)); }
        else stop();
      }
      if (!exploded) pose(cur, prog);
    }
    if (camTween) {
      const t = easeIO(clamp01((now - camTween.s) / camTween.d));
      const c = viewToCam(lerpView(camTween.a, camTween.b, t)); camera.position.copy(c.pos); controls.target.copy(c.target);
      if (t >= 1) camTween = null;
    }
    controls.update(); renderer.render(scene, camera);
  });

  // ---- video recording: every step, camera moving smoothly between the step views
  async function record() {
    const fps = +(Q.get('fps') || 30), hold = 0.6;
    let i = 0;
    const send = async () => {
      renderer.render(scene, camera);
      const blob = await new Promise(r => renderer.domElement.toBlob(r, 'image/jpeg', 0.95));
      await fetch('/frame?i=' + (i++), { method: 'POST', body: blob });
    };
    const frames = (sec) => Math.round(sec * fps);
    pose(0, 0); let prevV = STEPS[0].view;
    for (let k = 0; k <= STEPS.length; k++) {
      const v = viewAt(k), tr = Math.abs(v.az - prevV.az) > 100 ? 1.8 : 1.0;                 // timing also in twin/scripts/asm_video.py
      for (let f = 0; f < frames(tr); f++) { setView(lerpView(prevV, v, easeIO((f + 1) / frames(tr))), true); pose(k, 0); await send(); }
      {
        const n = frames(k < STEPS.length ? DUR : 2.2);
        for (let f = 0; f <= n; f++) { pose(k, f / n); setView(v, true); await send(); }
        for (let f = 0; f < frames(hold); f++) await send();
      }
      prevV = v;
    }
    // final turntable
    const n = frames(6);
    for (let f = 0; f < n; f++) { setView({ ...FINAL_VIEW, az: FINAL_VIEW.az + 360 * easeIO(f / n) }, true); await send(); }
    await fetch('/done', { method: 'POST' });
  }
}
