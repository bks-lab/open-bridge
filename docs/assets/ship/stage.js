// The picture: space, light, camera, movement. Knows places and states, no words. The picture is averaged over many frames while nothing moves, which gives the soft shadows.
import * as T from './three.js';
import { H, ROOMS, contains, roomById, ENGINE } from './plan.js';
import { buildShip, buildYard, buildDepot, buildRelay, buildStranger, buildDeck, collector, tint } from './model.js';
import { PALETTE } from './palette.js';
import { FLEET } from './fleet.js';
import { SKY_GLSL } from './sky.js';
import { route, gentle, smooth, approach, tilt, turn, cutAt, LIMIT, OPEN, SCREEN, FLEET_FROM } from './flight.js';
const V = (x, y, z) => new T.Vector3(x, y, z), clamp = (x, a, b) => Math.max(a, Math.min(b, x)), TOP = 12.4;
const halton = (i, b) => { let f = 1, x = 0; while (i > 0) { f /= b; x += f * (i % b); i = Math.floor(i / b); } return x; };
const axes = (d, n) => ({ R: V(Math.cos(d), 0, -Math.sin(d)), U: V(-Math.sin(d) * Math.sin(n), Math.cos(n), -Math.cos(d) * Math.sin(n)), D: V(Math.sin(d) * Math.cos(n), Math.sin(n), Math.cos(d) * Math.cos(n)) });

export function startStage({ canvas, cargo, calm, hooks, view }) {
  const r = new T.WebGLRenderer({ canvas, antialias: true, powerPreference: 'high-performance' }), gl = r.getContext(), info = gl.getExtension('WEBGL_debug_renderer_info');
  if (/swiftshader|llvmpipe|softpipe|software|basic render/i.test(String(gl.getParameter(info ? info.UNMASKED_RENDERER_WEBGL : gl.RENDERER)))) throw new Error('no graphics card');
  const small = innerWidth < 900, SKIES = small ? 4 : 6, MAX = small ? 32 : 64;
  Object.assign(r.shadowMap, { enabled: true, type: T.PCFShadowMap, autoUpdate: false }); r.toneMapping = T.NoToneMapping; r.autoClear = false; r.localClippingEnabled = true;
  const scene = new T.Scene(), over = new T.Scene(), cam = new T.OrthographicCamera(-1, 1, 1, -1, 1, 1600); let paint = PALETTE.day.model;
  const cut = new T.Plane(V(0, -1, 0), TOP);

  /* Light */
  const lights = [], lamp = (n) => { const l = new T.DirectionalLight(0xffffff, 1); l.castShadow = true; l.shadow.mapSize.set(n, n); Object.assign(l.shadow.camera, { near: 1, far: 1100 }); l.shadow.bias = -0.0005; scene.add(l, l.target); lights.push(l); return l; };
  const sun = lamp(small ? 2048 : 4096), skies = Array.from({ length: SKIES }, () => lamp(small ? 512 : 1024)), ground = new T.HemisphereLight(0xffffff, 0xffffff, 1); scene.add(ground);
  const focus = V(0, 0, 0); let reach = 0;
  function castShadows() { // the shadow maps cover what is on screen, in steps, so that they stand still while the camera moves
    const goal = 14 * 1.6 ** Math.ceil(Math.log(clamp(at.vh * 1.15, 14, 420) / 14) / Math.log(1.6)), g = goal / 3, x = Math.round(at.x / g) * g, z = Math.round(at.z / g) * g;
    if (goal === reach && x === focus.x && z === focus.z) return; reach = goal; focus.set(x, 0, z); shade = true;
    for (const l of lights) { Object.assign(l.shadow.camera, { left: -goal, right: goal, top: goal, bottom: -goal }); l.shadow.camera.updateProjectionMatrix(); l.shadow.normalBias = clamp(goal / 700, 0.02, 0.3); l.target.position.copy(focus); l.target.updateMatrixWorld(); }
  }
  function placeLight(n) {
    const a = halton(n + 1, 2) * 6.283, q = Math.sqrt(halton(n + 1, 3)) * (n ? 0.08 : 0);
    sun.position.set(-0.62 + Math.cos(a) * q, 1.05 + Math.sin(a) * q, 0.5 + Math.sin(a * 1.7) * q).normalize().multiplyScalar(500).add(focus);
    skies.forEach((l, i) => { const k = n * SKIES + i, phi = n ? halton(k + 1, 2) * 6.283 : (i / SKIES) * 6.283 + 0.4, u = n ? halton(k + 1, 3) : i % 2 ? 0.25 : 0.6, s = Math.sqrt(u * 0.9); l.position.set(Math.cos(phi) * s, Math.sqrt(1 - s * s), Math.sin(phi) * s).multiplyScalar(500).add(focus); l.intensity = (paint.night ? 1 : 1.9) / SKIES; });
    sun.intensity = paint.night ? 1.25 : 2.3; ground.intensity = paint.night ? 0.5 : 0.95;
  }

  /* Matter: vertex colours, a brightness per room from a small table, cut faces in one flat colour */
  const N = 64, table = new Float32Array(N * 4).fill(1), states = new T.DataTexture(table, N, 1, T.RGBAFormat, T.FloatType); for (let i = 0; i < N; i++) table[i * 4 + 1] = table[i * 4 + 2] = 0; states.needsUpdate = true;
  const g = { states: { value: states }, night: { value: 0 }, section: { value: new T.Color() }, wave: { value: new T.Color() }, bg: { value: new T.Color() } };
  const matter = (own = {}, clipped = false) => {
    const m = new T.MeshStandardMaterial({ vertexColors: true, roughness: 0.62, metalness: 0, side: T.DoubleSide, shadowSide: T.BackSide, clippingPlanes: clipped ? [cut] : [], clipShadows: true });
    m.onBeforeCompile = (s) => {
      Object.assign(s.uniforms, { uStates: g.states, uNight: g.night, uSection: g.section, uBg: g.bg, uPale: own.pale || { value: 0 }, uWave: g.wave, uKeep: { value: own.keep ? 1 : 0 } });
      s.vertexShader = s.vertexShader.replace('#include <common>', '#include <common>\nuniform sampler2D uStates; attribute float room,glow; varying float vGlow; varying vec3 vState; varying float vY;').replace('#include <begin_vertex>', '#include <begin_vertex>\nvGlow=glow; vY=position.y; vState=texelFetch(uStates,ivec2(int(room+.5),0),0).xyz;');
      s.fragmentShader = s.fragmentShader.replace('#include <common>', '#include <common>\nvarying float vGlow,vY; varying vec3 vState; uniform vec3 uSection,uBg,uWave; uniform float uNight,uPale,uKeep;')
        .replace('#include <opaque_fragment>', `outgoingLight+=diffuseColor.rgb*vGlow*mix(.45,1.3,uNight); ${clipped ? 'if(!gl_FrontFacing) outgoingLight=uSection;' : 'if(vY<2.45&&vY>-.02) outgoingLight+=diffuseColor.rgb*vec3(1.,.82,.6)*.34*uNight;'} outgoingLight+=diffuseColor.rgb*vState.y*mix(.28,.6,uNight); outgoingLight=mix(outgoingLight,uWave,clamp(vState.z*(1.-uKeep),0.,1.)*.72); outgoingLight=mix(outgoingLight,uBg,clamp((1.-vState.x)*.8+uPale,0.,1.));\n#include <opaque_fragment>`);
    };
    return m;
  };
  const meshes = [], place = (k, mat, own = null) => { const m = new T.Mesh(k.finished(), mat); m.castShadow = m.receiveShadow = true; m.frustumCulled = false; m.userData.paint = own; scene.add(m); meshes.push(m); return m; };
  const ship = buildShip(cargo), hullM = place(ship.lower, matter()), roofM = place(ship.roof, matter({}, true)), tiers = {};
  for (const t of ['core', 'org', 'user']) { const pale = { value: 0 }; tiers[t] = { mesh: place(ship.tiers[t], matter({ pale, keep: t !== 'core' })), y: 0, goal: 0, pale, paleGoal: 0 }; }
  const deck = place(buildDeck(), matter()); deck.castShadow = false; deck.visible = false;
  const others = {};
  for (const [id, f] of Object.entries(FLEET)) {
    const pale = { value: 0 }, mat = matter({ pale }), group = []; let list;
    if (id === 'yard') list = [[buildYard().finished(), null]]; else if (id === 'depot') list = [[buildDepot().finished(), null]]; else if (id === 'relay') list = [[buildRelay().finished(), null]]; else if (id === 'stranger') list = [[buildStranger().finished(), null]];
    else list = [hullM, roofM].map((m) => { const c = new T.BufferGeometry(); for (const [k, a] of Object.entries(m.geometry.attributes)) c.setAttribute(k, k === 'color' ? a.clone() : k === 'room' ? new T.BufferAttribute(new Float32Array(a.count), 1) : a); c.userData.ranges = m.geometry.userData.ranges; return [c, f.paint]; });
    for (const [geo, own] of list) { const m = new T.Mesh(geo, mat); m.castShadow = m.receiveShadow = true; m.userData.paint = own; m.position.set(f.x, 0, f.z); m.rotation.y = f.ry; m.scale.setScalar(f.s); if (own) m.position.add(V(33 * f.s, 0, 0).applyAxisAngle(V(0, 1, 0), f.ry)); scene.add(m); meshes.push(m); group.push(m); }
    others[id] = { group, pale, goal: 0 };
  }

  /* Whatever moves is drawn over the finished picture and hidden by the ship where it is behind it */
  const dyn = (k, n) => { const m = new T.InstancedMesh(k.finished(), new T.MeshLambertMaterial({ vertexColors: true }), n); m.frustumCulled = false; over.add(m); meshes.push(m); return m; };
  const kid = (role) => { const k = collector(); k.human(0, 0, 0, role, 1.15); return k; };
  const CREW = 26, crew = [dyn(kid('human'), CREW), dyn(kid('figure'), CREW)];
  const boat = collector(); boat.add(new T.CapsuleGeometry(1, 2.8, 8, 20), 'bright', 0, 0, 0, 0, 0, Math.PI / 2); boat.box('coral', 3.4, 0.24, 2.2, -0.2, -0.3, 0); boat.box('dark', 1.3, 0.62, 1.7, 1.2, 0.16, 0); for (const z of [-1.2, 1.2]) boat.lying('metal', 0.32, 1.7, -1.1, -0.25, z); const boats = dyn(boat, 2);
  const ol = new T.DirectionalLight(0xffffff, 2.1), oa = new T.AmbientLight(0xffffff, 1.5); ol.position.set(-5, 9, 6); over.add(ol, oa);
  const DOTS = 5200, dots = new T.InstancedMesh(new T.SphereGeometry(1, 12, 8), new T.MeshBasicMaterial({ depthTest: false }), DOTS); dots.frustumCulled = false; dots.renderOrder = 5; dots.setColorAt(0, new T.Color()); over.add(dots);
  const halo = new T.Mesh(new T.RingGeometry(0.86, 1.02, 48).rotateX(-Math.PI / 2), new T.MeshBasicMaterial({ depthTest: false, transparent: true })); halo.renderOrder = 4; halo.visible = false; over.add(halo);
  const plumeU = { time: { value: 0 }, paint: { value: new T.Color() } }, plumes = [-1, 1].map((s) => { const m = new T.Mesh(new T.PlaneGeometry(26, 7).rotateX(-Math.PI / 2), new T.ShaderMaterial({ uniforms: plumeU, transparent: true, depthWrite: false, side: T.DoubleSide, vertexShader: 'varying vec2 v; void main(){ v=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.); }', fragmentShader: 'varying vec2 v; uniform float time; uniform vec3 paint; void main(){ float x=1.-v.x,y=(v.y-.5)*2.; float rim=1.-smoothstep(.5,.97,abs(y)+x*.3); float a=rim*pow(max(0.,1.-x),2.)*(.8+.2*sin(y*17.+sin(time*2.+y*5.)))*(.9+.1*sin(x*30.+time*11.)); float core=rim*exp(-x*x*60.); gl_FragColor=vec4(mix(paint,vec3(1.),core*.8),clamp(a,0.,1.)); }' })); m.position.set(-125.4, 0.4, s * ENGINE); m.frustumCulled = false; over.add(m); return m; });
  const depthOnly = new T.MeshBasicMaterial({ colorWrite: false, side: T.DoubleSide }), depthCut = new T.MeshBasicMaterial({ colorWrite: false, side: T.DoubleSide, clippingPlanes: [cut] });

  /* Averaging and output */
  const target = () => new T.WebGLRenderTarget(4, 4, { type: T.HalfFloatType, depthBuffer: false, minFilter: T.NearestFilter, magFilter: T.NearestFilter }), raw = new T.WebGLRenderTarget(4, 4, { type: T.HalfFloatType, samples: 4 }); let a = target(), b = target();
  const quad = new T.Mesh(new T.PlaneGeometry(2, 2)), qs = new T.Scene(), qk = new T.OrthographicCamera(-1, 1, 1, -1, 0, 1); quad.frustumCulled = false; qs.add(quad); const vs = 'varying vec2 v; void main(){ v=uv; gl_Position=vec4(position.xy,0.,1.); }';
  const mixer = new T.ShaderMaterial({ vertexShader: vs, fragmentShader: 'varying vec2 v; uniform sampler2D old,fresh; uniform float k; void main(){ gl_FragColor=mix(texture2D(old,v),texture2D(fresh,v),k); }', uniforms: { old: { value: null }, fresh: { value: null }, k: { value: 1 } }, depthTest: false, depthWrite: false });
  const su = { image: { value: null }, time: { value: 0 }, way: { value: 0 }, extent: { value: new T.Vector2(1, 1) }, centre: { value: new T.Vector2() }, close: { value: 1 }, heading: { value: new T.Vector2(1, 0.1) }, uBg: g.bg, uPlanet: { value: new T.Color() }, uPlanet2: { value: new T.Color() }, uRim: { value: new T.Color() }, uStars: { value: new T.Color() } };
  const output = new T.ShaderMaterial({ vertexShader: vs, fragmentShader: `varying vec2 v; uniform sampler2D image; ${SKY_GLSL} void main(){ vec4 t=texture2D(image,v); vec3 c=t.rgb+space(v)*(1.-t.a); vec3 h=max(c-.82,0.); c=min(c,.82)+.18*(1.-exp(-h/.18)); gl_FragColor=vec4(mix(c*12.92,1.055*pow(max(c,0.),vec3(1./2.4))-.055,step(.0031308,c)),1.); }`, uniforms: su, depthTest: false, depthWrite: false });
  const pass = (mat, to) => { quad.material = mat; r.setRenderTarget(to); r.render(qs, qk); };

  /* Camera: a point on deck, in the middle of the free part of the screen, and a visible height */
  let at = { ...view }, trip = null, bw = 1, bh = 1, free = { x: 0, y: 0, w: 1, h: 1 }, axis = axes(turn(at.vh), tilt(at.vh)), n = 0, shade = true, raf = 0, before = 0, clock = 0, seen = true, glide = null;
  const look = () => { axis = axes(turn(at.vh), tilt(at.vh)); };
  const middle = () => [free.x + free.w / 2, free.y + free.h / 2], p3 = V(0, 0, 0);
  function project(x, y, z) { p3.set(x - at.x, y, z - at.z); const k = bh / at.vh, [mx, my] = middle(); return [mx + p3.dot(axis.R) * k, my - p3.dot(axis.U) * k]; }
  function groundAt(px, py, vh = at.vh) { const k = vh / bh, [mx, my] = middle(), d = turn(vh), s = Math.sin(tilt(vh)), p = (px - mx) * k, q = (my - py) * k / s; return [p * Math.cos(d) - q * Math.sin(d), -p * Math.sin(d) - q * Math.cos(d)]; }
  const onDeck = (px, py) => { const [x, z] = groundAt(px, py); return [at.x + x, at.z + z]; };
  function aim() {
    const vw = (at.vh * bw) / bh, k = at.vh / bh, [mx, my] = middle(), c = V(at.x, 0, at.z).addScaledVector(axis.R, (bw / 2 - mx) * k).addScaledVector(axis.U, (my - bh / 2) * k);
    Object.assign(cam, { left: -vw / 2, right: vw / 2, top: at.vh / 2, bottom: -at.vh / 2 }); cam.updateProjectionMatrix(); cam.position.copy(c).addScaledVector(axis.D, 700); cam.up.copy(axis.U); cam.lookAt(c); cam.updateMatrixWorld();
  }
  const jitter = (x, y) => { cam.projectionMatrix.elements[12] += (x * 2) / raw.width; cam.projectionMatrix.elements[13] += (y * 2) / raw.height; cam.projectionMatrixInverse.copy(cam.projectionMatrix).invert(); };
  const bound = (v) => ({ x: clamp(v.x, -260, 230), z: clamp(v.z, -250, 240), vh: clamp(v.vh, LIMIT.near, LIMIT.far * SCREEN.q) });
  function moved() { n = 0; look(); castShadows(); wake(); }
  function fly(to, now) { const goal = bound(to); glide = null; if (now || calm) { at = goal; trip = null; moved(); hooks.arrived?.(); return; } const w = route(at, goal); trip = { ...w, goal, t: 0, takes: clamp(0.35 + w.length * 0.52, 0.5, 2.6) }; wake(); }
  function zoomAt(px, py, factor) { trip = null; const from = groundAt(px, py), vh = clamp(at.vh * factor, LIMIT.near, LIMIT.far * SCREEN.q), to = groundAt(px, py, vh); at = bound({ x: at.x + from[0] - to[0], z: at.z + from[1] - to[1], vh }); moved(); }
  function pan(dx, dy) { trip = null; const [mx, my] = middle(), [x, z] = groundAt(mx - dx, my - dy); at = bound({ x: at.x + x, z: at.z + z, vh: at.vh }); moved(); }

  /* Things in motion */
  const o3 = new T.Object3D(), f3 = new T.Color(), pa = V(), pb = V(), pm = V(), pt = V();
  const put = (m, i, x, y, z, ry, s) => { o3.position.set(x, y, z); o3.rotation.set(0, ry, 0); o3.scale.setScalar(s); o3.updateMatrix(); m.setMatrixAt(i, o3.matrix); };
  const bow = (u) => pt.copy(pa).multiplyScalar((1 - u) * (1 - u)).addScaledVector(pm, 2 * u * (1 - u)).addScaledVector(pb, u * u);
  function span(l) { pa.set(...l.from); pb.set(...l.to); const d = pa.distanceTo(pb); pm.copy(pa).add(pb).multiplyScalar(0.5); pm.y += (l.rise ?? 0.42) * d; return d; }
  function drawDots() {
    let i = 0; const px = at.vh / bh, dot = (q, size, f) => { if (i >= DOTS || size < 0.05) return; put(dots, i, q.x, q.y, q.z, 0, size * px); dots.setColorAt(i++, f); };
    for (const l of hooks.lines(clock)) { // a dotted way, its dots wander in the direction of the reference
      if (l.show < 0.02) continue; const d = span(l), count = clamp(Math.round(d / px / (l.gap || 9)), 5, 110), f = f3.set(paint[l.paint] || l.paint).clone(), run = calm ? 0 : (clock * 14 * px) / Math.max(d, 1) * 1.2;
      for (let q = 0; q < count; q++) { const u = (q / count + run) % 1, edge = Math.min(1, u * 9, (1 - u) * 9); dot(bow(u), l.size * l.show * edge, f); }
    }
    for (const s of hooks.signals(clock)) { span(s); const f = f3.set(paint[s.paint]).clone(), u = gentle(clamp(s.u, 0, 1)); for (let q = 11; q >= 0; q--) { const w = u - q * 0.012; if (w >= 0) dot(bow(w), (q ? 4 * (1 - q / 12) : 6.4) * (s.size || 1) * Math.min(1, (1 - s.u) * 10 + 0.25), f); } }
    dots.count = i; dots.instanceMatrix.needsUpdate = true; if (dots.instanceColor) dots.instanceColor.needsUpdate = true;
  }
  function drawCrew() {
    const near = at.vh / SCREEN.q < OPEN[1] ? 1 : 0, c = [0, 0];
    if (near) for (let i = 0; i < CREW; i++) {
      const w = i % 3 ? 1 : 0, dir = i % 2 ? 1 : -1, pace = 1.1 + ((i * 7) % 5) * 0.12, s = clock * pace * (calm ? 0 : 1) + i * 17.3; let x, z, ry;
      if (i < 6) { const q = 8.05 + dir * 0.3, t = (dir * s) / q; x = q * Math.cos(t); z = -q * Math.sin(t); ry = t; } else if (i < 13) { const q = 16 + dir * 0.36, t = (dir * s) / q; x = q * Math.cos(t); z = -q * Math.sin(t); ry = t; } else if (i < 18) { const q = 23.4 + dir * 0.34, t = (dir * s) / q; x = q * Math.cos(t); z = -q * Math.sin(t); ry = t; }
      else { const L = 76, t = s % L; x = dir > 0 ? -8 - t : -84 + t; z = dir * 0.55; ry = 0; }
      put(crew[w], c[w]++, x, 0.03 + (calm ? 0 : Math.abs(Math.sin(s * 4.4)) * 0.05), z, ry, 1);
    }
    crew.forEach((m, i) => { m.count = c[i]; m.instanceMatrix.needsUpdate = true; });
    for (const i of [0, 1]) { const q = 0.5 - 0.5 * Math.cos(clock * 0.21 + i * 2.6), dir = Math.sin(clock * 0.21 + i * 2.6) > 0 ? 1 : -1; put(boats, i, 52 + q * 30, 1.6 + Math.sin(clock * 0.8 + i) * 0.2 + i * 3, (i ? 1 : -1) * (3 + q * 13), i ? -0.35 : 0.35, 1); void dir; } boats.instanceMatrix.needsUpdate = true;
  }

  const rooms = ROOMS.map(() => ({ light: 1, glow: 0, wave: 0 }));
  function ease(dt) { // every state eases towards its goal, nothing flips over
    let fresh = false; const to = (now, goal, pace) => { if (Math.abs(now - goal) < 0.003) return goal; fresh = true; return calm ? goal : approach(now, goal, dt, pace); };
    ROOMS.forEach((q, i) => { const [light, glow, wave = 0] = hooks.room(q.id); const s = rooms[i], l = to(s.light, light, 7), w = to(s.glow, glow, 7); if (l !== s.light || w !== s.glow) { s.light = l; s.glow = w; fresh = true; } table[(i + 1) * 4] = l; table[(i + 1) * 4 + 1] = w; if (wave !== s.wave) { s.wave = table[(i + 1) * 4 + 2] = wave; fresh = true; } });
    if (fresh) states.needsUpdate = true;
    for (const [k, t] of Object.entries(tiers)) { const goal = hooks.tier(k), y = to(t.y, goal.y, 4.5); if (y !== t.y || t.mesh.position.y !== y) { t.y = y; t.mesh.position.y = y; t.mesh.castShadow = y < 1; shade = fresh = true; if (k === 'user') { deck.position.y = y - 0.02; deck.visible = y > 0.6; } } t.mesh.visible = y > -2.3; t.pale.value = to(t.pale.value, goal.pale, 7); }
    const fog = 1 - smooth((at.vh / SCREEN.q - FLEET_FROM * 0.95) / 60); // the others come out of the haze while zooming out
    for (const [id, s] of Object.entries(others)) { s.goal = to(s.goal, hooks.ship(id), 6); s.pale.value = Math.max(s.goal, fog); }
    return fresh;
  }
  function frame(t) {
    raf = 0; const real = before ? (t - before) / 1000 : 0.016, dt = Math.min(0.05, real); before = t; clock += dt;
    if (trip) { trip.t = Math.min(1, trip.t + dt / trip.takes); at = trip.t === 1 ? trip.goal : trip.at(gentle(trip.t)); const done = trip.t === 1; if (done) trip = null; moved(); if (done) hooks.arrived?.(); }
    else if (glide) { glide.x *= Math.exp(-dt * 5); glide.y *= Math.exp(-dt * 5); if (Math.hypot(glide.x, glide.y) < 12) glide = null; else { const q = glide; pan(q.x * dt, q.y * dt); glide = q; } }
    hooks.tick(dt, clock); if (ease(dt)) n = 0;
    const y = hooks.open() ? H : cutAt(at.vh, H, TOP); if (Math.abs(y - cut.constant) > 1e-4) { cut.constant = y; shade = true; n = 0; } roofM.visible = y > H + 0.02;
    const far = at.vh / SCREEN.q > FLEET_FROM * 0.95; for (const s of Object.values(others)) for (const m of s.group) m.visible = far;
    aim();
    if (n < MAX) {
      placeLight(n); if (n) jitter(halton(n, 2) - 0.5, halton(n, 3) - 0.5); if (n || shade) { r.shadowMap.needsUpdate = true; shade = n > 0; }
      r.setRenderTarget(raw); r.setClearColor(0x000000, 0); r.clear(); r.render(scene, cam);
      mixer.uniforms.old.value = b.texture; mixer.uniforms.fresh.value = raw.texture; mixer.uniforms.k.value = n < 2 ? 1 : 1 / n; pass(mixer, a); [a, b] = [b, a]; n++;
    }
    aim();
    su.time.value = plumeU.time.value = clock % 1000; if (!calm) su.way.value = (su.way.value + dt * 7) % 1e5; const [hx, hy] = project(at.x, 0, at.z), [gx, gy] = project(at.x + 10, 0, at.z), hl = Math.hypot(gx - hx, gy - hy) || 1; su.heading.value.set((gx - hx) / hl, (hy - gy) / hl); su.close.value = (at.vh / 110) ** -0.2; const c = V(at.x, 0, at.z); su.centre.value.set(c.dot(axis.R) * 0.9, c.dot(axis.U) * 0.9);
    drawDots(); drawCrew(); for (const m of plumes) m.scale.x = 1 + Math.sin(clock * 3) * 0.02;
    const h = hooks.halo(); halo.visible = !!h; if (h) { halo.position.set(h.x, h.y ?? 0.1, h.z); halo.scale.setScalar(h.r * (1 + Math.sin(clock * 3) * 0.04)); halo.material.color.set(paint.human); }
    output.uniforms.image.value = b.texture; r.setRenderTarget(null); r.clear(); pass(output, null); r.clearDepth();
    roofM.visible && (roofM.visible = false, scene.overrideMaterial = depthOnly, r.render(scene, cam), scene.overrideMaterial = depthCut, roofM.visible = true, r.render(scene, cam)) || (scene.overrideMaterial = depthOnly, r.render(scene, cam)); scene.overrideMaterial = null; r.render(over, cam);
    hooks.drawn({ project, k: bh / at.vh, at, trip: !!trip }); document.documentElement.dataset.samples = n;
    if (!calm || n < MAX || trip) wake(); // wake() may already have been called during this frame; one frame is planned, never two
  }
  const wake = () => { if (!raf && seen && !document.hidden) raf = requestAnimationFrame(frame); };
  function extent() { const w = canvas.clientWidth, h = canvas.clientHeight; if (!w || !h) return; bw = w; bh = h; free = hooks.frame(w, h); const dpr = Math.min(devicePixelRatio || 1, small ? 1.5 : 1.75); r.setPixelRatio(dpr); r.setSize(w, h, false); su.extent.value.set(w, h); for (const q of [raw, a, b]) q.setSize(Math.round(w * dpr), Math.round(h * dpr)); moved(); }
  function setTheme(name) {
    paint = PALETTE[name].model; for (const m of meshes) tint(m.geometry, m.userData.paint ? { ...paint, ...m.userData.paint } : paint);
    sun.color.set(paint.sun); skies.forEach((l) => l.color.set(paint.sky)); ground.color.set(paint.sky); ground.groundColor.set(paint.slab).lerp(new T.Color(paint.bg), 0.4);
    su.uPlanet.value.set(paint.planet); su.uPlanet2.value.set(paint.planet2); su.uRim.value.set(paint.planetRim); su.uStars.value.set(paint.stars); plumeU.paint.value.set(paint.plume); g.night.value = paint.night; g.section.value.set(paint.section); g.wave.value.set(paint.wave); g.bg.value.set(paint.bg); oa.intensity = paint.night ? 1.1 : 1.5; n = 0; shade = true; wake();
  }
  function pick(px, py) {
    const [x, z] = onDeck(px, py), inside = at.vh / SCREEN.q < (OPEN[0] + OPEN[1]) / 2;
    if (inside) { let best = null, near = 26; for (const c of cargo) { if (c.quiet || tiers[c.tier].y < -1) continue; const [cx, cy] = project(c.x, 0.5 + tiers[c.tier].y, c.z), d = Math.hypot(cx - px, cy - py); if (d < near && d < (bh / at.vh) * 0.9) { near = d; best = c; } } const room = ROOMS.find((q) => contains(q, x, z)); if (best || room) return { room: best ? best.room : room.id, item: best }; }
    for (const [id, f] of Object.entries(FLEET)) if (!inside && Math.hypot(x - f.x, z - f.z) < f.r) return { ship: id };
    return !inside && Math.hypot((x + 33) / 84, z / 41) < 1 ? { ship: 'mine' } : null;
  }
  new ResizeObserver(extent).observe(canvas); document.addEventListener('visibilitychange', wake); look(); castShadows(); extent();
  return { fly, zoomAt, pan, pick, onDeck, setTheme, wake, project, reframe: extent, fling: (x, y) => { glide = calm ? null : { x, y }; wake(); }, get at() { return at; }, get goal() { return trip?.goal || at; }, tierY: (t) => tiers[t].y, smooth,
    // the view that shows this room, or these points, in the free part of the screen
    fit(points, pad = 1.25) { let vh = at.vh, x = 0, z = 0; for (let i = 0; i < 6; i++) { const ax = axes(turn(vh), tilt(vh)), rs = points.map((p) => p[0] * ax.R.x + p[1] * ax.R.z), us = points.map((p) => p[0] * ax.U.x + p[1] * ax.U.z), w = Math.max(...rs) - Math.min(...rs), h = Math.max(...us) - Math.min(...us), mr = (Math.max(...rs) + Math.min(...rs)) / 2, mu = (Math.max(...us) + Math.min(...us)) / 2, d = turn(vh), q = mu / Math.sin(tilt(vh)); x = mr * Math.cos(d) - q * Math.sin(d); z = -mr * Math.sin(d) - q * Math.cos(d); vh = Math.max((w * bh) / free.w, (h * bh) / free.h) * pad; } return { x, z, vh }; } };
}
export { roomById };
