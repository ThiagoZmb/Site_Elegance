import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';

const path = new URL('../../dist/assets/showroom/sala.glb', import.meta.url);

function worldPoint(node, point) {
  const [x, y, z] = point;
  if (node.matrix) {
    const m = node.matrix;
    return [0, 1, 2].map(i => m[i]*x + m[i+4]*y + m[i+8]*z + m[i+12]);
  }
  const [qx, qy, qz, qw] = node.rotation ?? [0, 0, 0, 1];
  const [sx, sy, sz] = node.scale ?? [1, 1, 1];
  const [tx, ty, tz] = node.translation ?? [0, 0, 0];
  const a = x*sx, b = y*sy, c = z*sz;
  const u = 2*(qy*c-qz*b), v = 2*(qz*a-qx*c), w = 2*(qx*b-qy*a);
  return [a+qw*u+qy*w-qz*v+tx, b+qw*v+qz*u-qx*w+ty, c+qw*w+qx*v-qy*u+tz];
}

test('o GLB da sala respeita o contrato do showroom', t => {
  const glb = readFileSync(path);
  assert.ok(glb.length <= 8 * 1024 * 1024);
  assert.equal(glb.toString('ascii', 0, 4), 'glTF');
  assert.equal(glb.readUInt32LE(4), 2);
  assert.equal(glb.readUInt32LE(8), glb.length);
  assert.equal(glb.toString('ascii', 16, 20), 'JSON');
  const json = JSON.parse(glb.toString('utf8', 20, 20 + glb.readUInt32LE(12)));
  assert.ok(json.extensionsUsed.includes('KHR_materials_unlit'));
  assert.ok(json.images.length && json.images.every(
    image => image.mimeType === 'image/webp' && Number.isInteger(image.bufferView),
  ));
  assert.ok(json.nodes.some(node => node.mesh !== undefined && node.name?.startsWith('alto_')));
  for (const name of ['alto_Pendentes', 'alto_Difusores quentes']) {
    assert.ok(json.nodes.some(node => node.mesh !== undefined && node.name === name));
  }
  const curtains = json.nodes.find(node => node.name === 'Cortinas');
  assert.ok(curtains?.mesh !== undefined);
  for (const primitive of json.meshes[curtains.mesh].primitives) {
    assert.match(json.materials[primitive.material].name, /^luz-\d+_fabric$/);
  }

  const ledNodes = json.nodes.filter(node => node.mesh !== undefined && node.name?.startsWith('led_'));
  assert.ok(ledNodes.length > 0);
  for (const node of ledNodes) {
    for (const primitive of json.meshes[node.mesh].primitives) {
      const material = json.materials[primitive.material];
      assert.ok(material.extensions?.KHR_materials_unlit);
      assert.ok(material.pbrMetallicRoughness.baseColorFactor.some((value, i) => i < 3 && value > 0));
    }
  }
  const min = [Infinity, Infinity, Infinity];
  const max = [-Infinity, -Infinity, -Infinity];
  let triangles = 0;

  function visit(index, parents = []) {
    const node = json.nodes[index];
    const chain = [node, ...parents];
    if (node.mesh !== undefined) {
      for (const primitive of json.meshes[node.mesh].primitives) {
        const bounds = json.accessors[primitive.attributes.POSITION];
        assert.equal(primitive.mode ?? 4, 4);
        triangles += (primitive.indices === undefined ? bounds.count : json.accessors[primitive.indices].count) / 3;
        // Transform all eight corners to cover rotation, scale and parent transforms.
        for (let corner = 0; corner < 8; corner++) {
          const local = bounds.min.map((low, axis) => corner & (1 << axis) ? bounds.max[axis] : low);
          const point = chain.reduce((position, transform) => worldPoint(transform, position), local);
          point.forEach((value, axis) => {
            min[axis] = Math.min(min[axis], value);
            max[axis] = Math.max(max[axis], value);
          });
        }
      }
    }
    for (const child of node.children ?? []) visit(child, chain);
  }

  for (const root of json.scenes[json.scene ?? 0].nodes) visit(root);
  t.diagnostic(JSON.stringify({ bytes: glb.length, triangles, min, max }));
  assert.ok(triangles > 0 && triangles <= 250000);
  assert.ok(min[0] >= 1.75 && max[0] <= 8.45 && min[2] >= 5.1 && max[2] <= 10.1);
});

