/* 3D outputs: the exported geometry as surfaces, a point cloud or a mesh. Colors mark parts, as in the paper. */
import * as T from './vendor/three.module.min.js';
const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
const load = async f => {
  const b = await (await fetch(`models/${f}.bin`)).arrayBuffer(), n = new DataView(b).getUint32(0, true), m = JSON.parse(new TextDecoder().decode(new Uint8Array(b, 4, n))), o = 4 + n;
  const c = m.lo.map((v, i) => (v + m.hi[i]) / 2), k = 2 / Math.max(...m.hi.map((v, i) => v - m.lo[i]));
  m.parts = m.groups.map(g => {
    const q = new Uint16Array(b.slice(o + g.v, o + g.v + g.nv * 6)), p = new Float32Array(g.nv * 3); for (let i = 0; i < p.length; i++) p[i] = (m.lo[i % 3] + q[i] * m.s - c[i % 3]) * k;
    const s = b.slice(o + g.i, o + g.i + g.ni * g.w), x = g.w === 4 ? new Uint32Array(s) : new Uint16Array(s); return { c: g.c, p, x };
  });
  m.at = v => new T.Vector3(...v.map((a, i) => (a - c[i]) * k)); m.size = new T.Vector3(...m.hi.map((v, i) => (v - m.lo[i]) * k)); return m;
};
function sample(parts, N) {
  const A = [], pos = new Float32Array(N * 3), col = new Float32Array(N * 3), a = new T.Vector3(), b = new T.Vector3(), c = new T.Vector3(), C = new T.Color(); let sum = 0;
  for (const g of parts) for (let i = 0; i < g.x.length; i += 3) { a.fromArray(g.p, g.x[i] * 3); b.fromArray(g.p, g.x[i + 1] * 3); c.fromArray(g.p, g.x[i + 2] * 3); sum += b.sub(a).cross(c.sub(a)).length(); A.push([sum, g, i]); }
  let s = 7; const rnd = () => (s = (s * 16807) % 2147483647) / 2147483647; let j = 0;
  for (let n = 0; n < N; n++) {
    const t = (n + rnd()) / N * sum; while (j < A.length - 1 && A[j][0] < t) j++; const [, g, i] = A[j]; let u = rnd(), v = rnd(); if (u + v > 1) { u = 1 - u; v = 1 - v; }
    a.fromArray(g.p, g.x[i] * 3); b.fromArray(g.p, g.x[i + 1] * 3); c.fromArray(g.p, g.x[i + 2] * 3); a.addScaledVector(b.sub(a.clone()), u); c.sub(new T.Vector3().fromArray(g.p, g.x[i] * 3)); a.addScaledVector(c, v); a.toArray(pos, n * 3); C.set(g.c).toArray(col, n * 3);
  }
  const G = new T.BufferGeometry(); G.setAttribute('position', new T.BufferAttribute(pos, 3)); G.setAttribute('color', new T.BufferAttribute(col, 3)); return G;
}
class View {
  constructor(el) {
    this.el = el; this.az = +el.dataset.az || -.6; this.el2 = +el.dataset.el || .35; this.zoom = +el.dataset.zoom || 1; this.auto = !still; this.mode = el.dataset.mode || 'surface'; this.cache = {};
    const r = this.r = new T.WebGLRenderer({ antialias: true, alpha: true }); r.setPixelRatio(Math.min(devicePixelRatio, 2)); this.s = new T.Scene(); this.cam = new T.PerspectiveCamera(26, 1, .1, 30);
    this.s.add(new T.HemisphereLight(0xffffff, 0xb9b4cf, 2.1)); const d = this.sun = new T.DirectionalLight(0xffffff, 2.2); d.position.set(2, 4, 3); this.s.add(d);
    const cv = r.domElement; cv.setAttribute('role', 'img'); cv.setAttribute('aria-label', el.dataset.label); el.querySelector('img')?.remove(); el.prepend(cv);
    let p = null; cv.addEventListener('pointerdown', e => { p = [e.clientX, e.clientY]; cv.setPointerCapture(e.pointerId); this.auto = false; });
    cv.addEventListener('pointermove', e => { if (!p) return; this.az -= (e.clientX - p[0]) * .009; this.el2 = Math.max(-.1, Math.min(1.45, this.el2 + (e.clientY - p[1]) * .007)); p = [e.clientX, e.clientY]; this.draw(); });
    ['pointerup', 'pointercancel'].forEach(k => cv.addEventListener(k, () => { p = null; }));
    el.querySelectorAll('.seg button').forEach(b => b.addEventListener('click', () => { this.mode = b.dataset.mode; this.show(); }));
    new ResizeObserver(() => this.size()).observe(el);
    new IntersectionObserver(([e]) => { this.vis = e.isIntersecting; if (this.vis) this.spin(); }, { threshold: .1 }).observe(el);
  }
  async use(f) { const m = this.cache[f] ||= await load(f); this.m = m; this.show(); }
  build(m) {
    const surf = new T.Group(), mesh = new T.Group(), key = m.parts.map(g => {
      const G = new T.BufferGeometry(); G.setAttribute('position', new T.BufferAttribute(g.p, 3)); G.setIndex(new T.BufferAttribute(g.x, 1));
      surf.add(new T.Mesh(G, new T.MeshLambertMaterial({ color: g.c, flatShading: true, side: T.DoubleSide })));
      mesh.add(new T.Mesh(G, new T.MeshBasicMaterial({ color: 0xffffff, side: T.DoubleSide, polygonOffset: true, polygonOffsetFactor: 1.5, polygonOffsetUnits: 1 })), new T.Mesh(G, new T.MeshBasicMaterial({ color: 0x5a4a9c, wireframe: true, transparent: true, opacity: .42 }))); return g;
    });
    const N = +this.el.dataset.points || 40000, pts = new T.Points(sample(key, N), new T.PointsMaterial({ size: (+this.el.dataset.dot || 1.7) * Math.min(devicePixelRatio, 2), sizeAttenuation: false, vertexColors: true }));
    const z = m.size, box = new T.LineSegments(new T.EdgesGeometry(new T.BoxGeometry(z.x, z.y, z.z)), new T.LineBasicMaterial({ color: 0xa9a9b4 })); return { surface: surf, mesh, points: pts, box };
  }
  show() {
    if (!this.m) return; const v = this.m.v ||= this.build(this.m); if (this.cur) this.s.remove(...this.cur); this.cur = [v[this.mode], v.box]; this.s.add(...this.cur);
    this.el.querySelectorAll('.seg button').forEach(b => b.setAttribute('aria-pressed', b.dataset.mode === this.mode)); this.draw();
  }
  mark(p) { if (!this.dot) { this.dot = new T.Mesh(new T.SphereGeometry(.075, 20, 14), new T.MeshBasicMaterial({ color: 0xf0ae14, transparent: true, opacity: .82, depthTest: false })); this.s.add(this.dot); } this.dot.visible = !!p; if (p && this.m) this.dot.position.copy(this.m.at(p)); this.draw(); }
  size() { const w = this.el.clientWidth, h = this.el.clientHeight; if (!w || !h) return; this.r.setSize(w, h, false); this.cam.aspect = w / h; this.cam.updateProjectionMatrix(); this.draw(); }
  draw() {
    if (!this.m) return; const z = this.m.size, R = z.length() / 2, a = this.cam.aspect, half = Math.tan(this.cam.fov * Math.PI / 360) * Math.min(1, a), D = R / Math.sin(Math.atan(half)) / this.zoom;
    this.cam.position.set(D * Math.sin(this.az) * Math.cos(this.el2), D * Math.sin(this.el2), D * Math.cos(this.az) * Math.cos(this.el2)); this.cam.lookAt(0, 0, 0); this.sun.position.copy(this.cam.position).add(new T.Vector3(-1, 3, 0)); this.r.render(this.s, this.cam);
  }
  spin() { if (this.raf) return; const t0 = performance.now(), a0 = this.az; const f = t => { if (!this.vis || !this.auto) { this.raf = 0; return; } this.az = a0 + Math.sin((t - t0) / 5200) * .55; this.draw(); this.raf = requestAnimationFrame(f); }; this.raf = requestAnimationFrame(f); }
}
const BAR = [[.1795, .6566, .045], [-.1795, .5198, -.045], [.1795, .3848, .045], [-.1795, .2498, -.045], [.1795, .1148, .045]];
const near = new IntersectionObserver(es => es.forEach(e => {
  if (!e.isIntersecting) return; near.unobserve(e.target); let v; try { v = new View(e.target); } catch { return; }      // without WebGL the still image stays
  const demo = e.target.closest('#demo'), cur = () => demo.querySelector('.turns [aria-pressed=true]').dataset.turn; v.use(demo ? cur() : e.target.dataset.model); e.target.view = v;
  if (demo) { demo.addEventListener('turn', x => v.use(x.detail)); demo.addEventListener('strike', x => v.mark(x.detail < 0 ? null : BAR[x.detail])); }
}), { rootMargin: '500px' });
document.querySelectorAll('.v3').forEach(e => near.observe(e));
