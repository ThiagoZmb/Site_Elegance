import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

vm.runInThisContext(fs.readFileSync(new URL('../../dist/teste-360/portas-logica.js', import.meta.url), 'utf8'));
const L = globalThis.PortasLogica;
const view = {yaw: 0, pitch: 0, fov: 1.16, aspect: 1};
const near = (a, b) => a.forEach((v, i) => assert.ok(Math.abs(v - b[i]) < 1e-9, `${a} != ${b}`));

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

const onScreen = (side, angle, z = 1.1) => L.project(L.handlePoint(side, angle, z), view);
const deg = Math.PI / 180;

test('a porta acompanha o puxador arrastado', () => {
  for (const side of [0, 1]) {
    for (const angle of [0, 15 * deg, 40 * deg, 80 * deg]) {
      assert.ok(Math.abs(L.dragAngle(side, onScreen(side, angle), 1.1, view) - angle) < .5 * deg, side + ' ' + angle / deg);
    }
  }
});

test('puxar além do curso para no limite', () => {
  assert.equal(L.dragAngle(0, {x: -2, y: 0}, 1.1, view), L.MAX);
  assert.equal(L.dragAngle(0, {x: 1, y: 0}, 1.1, view), 0);
  assert.equal(L.dragAngle(1, {x: 3, y: 0}, 1.1, view), L.MAX);
  assert.equal(L.dragAngle(1, {x: -1, y: 0}, 1.1, view), 0);
});

test('só o puxador pega a porta', () => {
  const size = [1280, 720], wide = {...view, aspect: 1280 / 720};
  const pixel = p => [(p.x + 1) / 2 * size[0], (1 - p.y) / 2 * size[1]];
  for (const side of [0, 1]) {
    const hit = L.hitHandle(pixel(L.project(L.handlePoint(side, 0, 1.1), wide)), wide, [0, 0], size, 16);
    assert.equal(hit.side, side);
    assert.ok(Math.abs(hit.z - 1.1) < .02);
  }
  const [a, b] = L.DOORS[0].x;
  const middle = pixel(L.project(L.toViewer([(a + b) / 2, L.FRONT, 1.1]), wide));
  assert.equal(L.hitHandle(middle, wide, [0, 0], size, 16), null);
  assert.equal(L.hitHandle(middle, {...wide, yaw: Math.PI}, [0, 0], size, 16), null);
});

test('botão abre tudo se alguma folha não está toda aberta', () => {
  assert.equal(L.toggleTarget({angle: [L.MAX, L.MAX / 2]}), L.MAX);
  assert.equal(L.toggleTarget({angle: [L.MAX, L.MAX]}), 0);
});
