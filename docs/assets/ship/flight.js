// Camera maths without graphics: the smooth way from one view to another (van Wijk and Nuij, 2003), so far jumps zoom out first and in again.
const RHO = 1.25, cosh = Math.cosh, sinh = Math.sinh, tanh = Math.tanh;
export function route(a, b) { // views { x, z, vh }
  const dx = b.x - a.x, dz = b.z - a.z, u1 = Math.hypot(dx, dz), w0 = a.vh, w1 = b.vh;
  if (u1 < 1e-3 * Math.min(w0, w1)) { const S = Math.log(w1 / w0) / RHO; return { length: Math.abs(S), at: (t) => ({ x: a.x + dx * t, z: a.z + dz * t, vh: w0 * Math.exp(RHO * t * S) }) }; }
  const R2 = RHO * RHO, b0 = (w1 * w1 - w0 * w0 + R2 * R2 * u1 * u1) / (2 * w0 * R2 * u1), b1 = (w1 * w1 - w0 * w0 - R2 * R2 * u1 * u1) / (2 * w1 * R2 * u1);
  const r0 = Math.log(Math.sqrt(b0 * b0 + 1) - b0), r1 = Math.log(Math.sqrt(b1 * b1 + 1) - b1), S = (r1 - r0) / RHO;
  return { length: S, at: (t) => { const s = t * S, u = (w0 / (R2 * u1)) * (R2 * 0 + cosh(r0) * tanh(RHO * s + r0) - sinh(r0)); return { x: a.x + u * dx, z: a.z + u * dz, vh: (w0 * cosh(r0)) / cosh(RHO * s + r0) }; } };
}
export const smooth = (x) => { const u = Math.max(0, Math.min(1, x)); return u * u * (3 - 2 * u); };
export const gentle = (x) => (x < 0.5 ? 4 * x * x * x : 1 - (-2 * x + 2) ** 3 / 2);
export const approach = (now, goal, dt, pace) => goal + (now - goal) * Math.exp(-dt * pace);
// On a narrow screen the same ship needs a taller view, so every threshold is measured against q
export const SCREEN = { q: 1 };
const LN = Math.log, part = (vh, near, far) => smooth((LN(vh / SCREEN.q) - LN(near)) / (LN(far) - LN(near)));
// Seen from far the fleet lies at an angle, on board the view is steep, close to a room a little flatter again
export const tilt = (vh) => 0.9 + 0.12 * part(vh, 14, 60) - 0.24 * part(vh, 130, 330);
export const turn = (vh) => -0.12 - 0.2 * part(vh, 130, 330);
export const LIMIT = { near: 7, far: 620 }, OPEN = [176, 262], FLEET_FROM = 208;
// Height of the cut: above the dome when far away, at the top of the walls when near
export const cutAt = (vh, low, high) => low + (high - low) * smooth((vh / SCREEN.q - OPEN[0]) / (OPEN[1] - OPEN[0]));
