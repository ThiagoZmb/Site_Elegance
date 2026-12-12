import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import vm from 'node:vm';

const source = fs.readFileSync(new URL('../../dist/objetos-visita.js', import.meta.url), 'utf8');
const {objects, handle} = vm.runInNewContext(source + ';({objects: decoratedObjects, handle: handlePoints})');
const middle = (object, amount) => {
  const [a, b] = handle(object, amount);
  return [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2];
};

test('o puxador fica na peça e anda no sentido da abertura', () => {
  for (const [index, axis, sign] of [[1, 0, 1], [2, 0, 1], [4, 1, -1]]) {
    const closed = middle(objects[index], 0), open = middle(objects[index], 1);
    assert.ok((open[axis] - closed[axis]) * sign > .1, `peça ${index}`);
  }
});

test('toda luz tem um interruptor fora da peça', () => {
  for (const index of [0, 3]) {
    const [x, y] = objects[index].switch, [rx, ry, w, h] = objects[index].region;
    assert.ok(x > 0 && x < 1 && y > 0 && y < 1);
    assert.ok(x < rx || x > rx + w || y < ry || y > ry + h);
  }
});
