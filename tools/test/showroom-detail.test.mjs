import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { mkdtempSync, readFileSync, rmSync } from 'node:fs';
import { join } from 'node:path';
import { tmpdir } from 'node:os';
import test from 'node:test';
import { classifyFaceDetail, isFloorLine } from '../showroom-detail.mjs';

test('classifica os materiais das faces do showroom e separa as antigas juntas dos pisos', () => {
  const temp = mkdtempSync(join(tmpdir(), 'showroom-detail-'));
  try {
    const file = join(temp, 'faces.json');
    execFileSync(process.execPath, ['tools/export-showroom.cjs', file], { cwd: new URL('../../', import.meta.url) });
    const { faces } = JSON.parse(readFileSync(file, 'utf8'));
    const find = query => {
      const face = faces.find(query);
      assert.ok(face, 'A face de referência existe no modelo');
      return face;
    };
    for (const [material, expected] of Object.entries({
      madeira: 'wood', pedra: 'stone', tecido: 'fabric', tapete: 'fabric', metal: null, vidro: null,
    })) {
      assert.equal(classifyFaceDetail(find(face => face.material === material)), expected);
    }
    for (const [hex, expected] of [['#ddd3bf', 'tile'], ['#c29265', 'plank']]) {
      const floor = find(face => face.hex === hex && !face.material && face.normal[1] === 1);
      assert.equal(classifyFaceDetail(floor), expected);
      assert.equal(classifyFaceDetail({ ...floor, points: floor.points.map(([x, , z]) => [x, .9, z]) }), null);
      assert.equal(classifyFaceDetail({ ...floor, normal: [0, -1, 0] }), null);
    }
    assert.equal(classifyFaceDetail(find(face => face.group === 1 && face.hex === '#d1c5b2')), 'plaster');
    const line = find(face => face.hex === '#b4afa4' && face.normal[1] === 1);
    assert.equal(classifyFaceDetail(line), null);
    assert.equal(isFloorLine(line), true);
  } finally {
    rmSync(temp, { recursive: true, force: true });
  }
});
