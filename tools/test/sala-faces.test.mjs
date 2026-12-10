import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { runInNewContext } from 'node:vm';

test('as faces dos móveis da sala respeitam os limites e preservam os atlas', () => {
  const source = readFileSync('dist/showroom.js', 'utf8');
  const boundary = source.indexOf('const byId =');
  assert.ok(boundary >= 0);
  const furniture = readFileSync('dist/assets/showroom/mobiliario.js', 'utf8');
  const { faces, itemFaceCounts } = runInNewContext(furniture + source.slice(0, boundary) +
    ';makeApartment(); ({ faces, itemFaceCounts: apartmentFurniture.map(item => item.polygons.length) });');

  const living = faces.filter(face => face.living);
  assert.ok(living.length > 0);
  const architectureCount = faces.length - itemFaceCounts.reduce((total, count) => total + count, 0);
  assert.ok(faces.slice(0, architectureCount).every(face => face.living === false));
  // Quatro peças da coleção existente avançam para a varanda.
  const balconyEdges = new Map([[39, 1.9884], [49, 1.80063], [55, 2.04272], [65, 1.89943]]);
  let offset = architectureCount;
  for (const [index, count] of itemFaceCounts.entries()) {
    const isLiving = index < 191;
    for (const face of faces.slice(offset, offset + count)) {
      assert.equal(face.living, isLiving);
      if (!isLiving) continue;
      for (const [x, , z] of face.points) {
        assert.ok(x >= (balconyEdges.get(index) ?? 2.1) && x <= 8.45 && z >= 5.1 && z <= 10.1);
      }
    }
    offset += count;
  }

  for (const name of ['showroom-uv.json', 'showroom-walk-uv.json']) {
    const uv = JSON.parse(readFileSync('dist/assets/showroom/' + name, 'utf8'));
    assert.equal(faces.length, uv.faces.length);
  }
});
