// Who is out there, where, and how they are connected. Names come from the fictional example that ships with open-bridge.
export const MINE = { x: -33, z: 0 };
export const FLEET = {
  jordan: { x: -252, z: -40, s: 0.6, ry: 0.16, paint: { hull: '#4f9fd3', under: '#173f5a' }, r: 52 },
  priya: { x: 172, z: 40, s: 0.6, ry: -0.18, paint: { hull: '#f0963f', under: '#70401a' }, r: 52 },
  sealed: { x: -196, z: 186, s: 0.6, ry: 0.1, paint: { hull: '#9db4c4', under: '#33434f' }, r: 52 },
  stranger: { x: 66, z: 186, s: 0.8, ry: Math.PI - 0.5, r: 34 },
  yard: { x: 70, z: -190, s: 0.78, ry: 0, r: 70 },
  depot: { x: -146, z: -206, s: 0.95, ry: 0.3, r: 36 },
  relay: { x: 136, z: -88, s: 1.1, ry: 0, r: 14 },
};
