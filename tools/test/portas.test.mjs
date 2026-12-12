import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

vm.runInThisContext(fs.readFileSync(new URL('../../dist/teste-360/portas-logica.js', import.meta.url), 'utf8'));
const L = globalThis.PortasLogica;
const view = {yaw: 0, pitch: 0, fov: 1.16, aspect: 1};
const near = (a, b) => a.forEach((v, i) => assert.ok(Math.abs(v - b[i]) < 1e-9, `${a} != ${b}`));
const center = side => {
  const [a, b] = L.DOORS[side].x;
  return L.project(L.toViewer([(a + b) / 2, L.FRONT, 1.28]), view);
};

test('converte coordenadas do Blender e projeta como o shader', () => {
  near(L.toViewer([-.05, 3.73, 1.55]), [0, 0, 2.88]);
  const p = L.project([0, 0, 2.88], view);
  near([p.x, p.y], [0, 0]);
  assert.ok(p.front > 0);
});

test('as duas folhas abrem na direção da câmera e a dobradiça fica parada', () => {
  for (const side of [0, 1]) {
    const door = L.DOORS[side];
    const free = side === 0 ? door.x[1] : door.x[0];
    assert.ok(L.swing(side, L.MAX, [free, L.FRONT, 1])[1] < 3.4);
    near(L.swing(side, L.MAX, [door.hinge, L.HINGE_Y, 1]), [door.hinge, L.HINGE_Y, 1]);
  }
});

test('segurar abre até o fim, e o toque seguinte fecha', () => {
  const state = L.createState();
  L.hold(state, 0, 10);
  L.hold(state, 0, 1);
  assert.equal(state.angle[0], L.MAX);
  L.release(state, 0);
  L.hold(state, 0, .5);
  assert.ok(state.angle[0] < L.MAX);
  assert.equal(state.angle[1], 0);
});

test('soltar no meio e segurar de novo continua no mesmo sentido', () => {
  const state = L.createState();
  L.hold(state, 1, .3);
  L.release(state, 1);
  const before = state.angle[1];
  L.hold(state, 1, .3);
  assert.ok(state.angle[1] > before);
});

test('acha a folha sob o ponteiro', () => {
  for (const side of [0, 1]) {
    const p = center(side);
    assert.equal(L.hitDoor(p.x, p.y, view, [0, 0]), side);
  }
  assert.equal(L.hitDoor(-.9, 0, view, [0, 0]), null);
  assert.equal(L.hitDoor(0, 0, {...view, yaw: Math.PI}, [0, 0]), null);
});

test('botão abre tudo se alguma folha não está toda aberta', () => {
  assert.equal(L.toggleTarget({angle: [L.MAX, L.MAX / 2]}), L.MAX);
  assert.equal(L.toggleTarget({angle: [L.MAX, L.MAX]}), 0);
});
