// Veios contínuos adaptados de folhaDeMadeira, do APP_SITE.
export function veneerCanvas() {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 512;
  const ctx = canvas.getContext('2d');
  let seed = 11;
  const random = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  ctx.fillStyle = '#ece5da';
  ctx.fillRect(0, 0, 512, 512);
  for (let i = 0; i < 170; i++) {
    const y = random() * 512;
    const amplitude = 1 + random() * 5;
    const phase = random() * 6;
    const cycles = 1 + Math.floor(random() * 3);
    ctx.strokeStyle = `rgba(${random() > .35 ? '95,62,36' : '255,250,240'},${.07 + random() * .2})`;
    ctx.lineWidth = .6 + random() * 2.6;
    for (const offset of [-512, 0, 512]) {
      ctx.beginPath();
      for (let x = 0; x <= 512; x += 16) {
        const height = y + offset + Math.sin(x / 512 * Math.PI * 2 * cycles + phase) * amplitude;
        if (x === 0) ctx.moveTo(x, height);
        else ctx.lineTo(x, height);
      }
      ctx.stroke();
    }
  }
  return canvas;
}

export function veneerUV([x, y, z], [nx, ny, nz]) {
  if (Math.abs(ny) > .65) return [z / .9, x / .58];
  return [y / .9, (Math.abs(nx) > Math.abs(nz) ? z : x) / .58];
}

export function wardrobeCanvasPatches(faces, texture, layout) {
  const grain = veneerCanvas();
  const result = new Map();
  for (const [index, face] of faces.entries()) {
    if (!face.wardrobe || face.material !== 'madeira') continue;
    const [x, y, w, h] = layout.faces[index];
    if (Math.min(w, h) < 8) continue;
    const canvas = document.createElement('canvas');
    canvas.width = w + 4;
    canvas.height = h + 4;
    const ctx = canvas.getContext('2d');
    ctx.fillStyle = `rgb(${face.tint.map(v => Math.round(v * 255)).join(',')})`;
    ctx.fillRect(0, 0, w + 4, h + 4);
    ctx.globalAlpha = .36;
    ctx.filter = 'blur(2px)';
    ctx.drawImage(texture, x - 2, y - 2, w + 4, h + 4, 0, 0, w + 4, h + 4);
    ctx.filter = 'none';
    ctx.globalAlpha = .65;
    ctx.globalCompositeOperation = 'multiply';
    const [[u0,v0], [u1,v1], , [u3,v3]] = face.points.map(point => veneerUV(point, face.normal));
    const a = (u1-u0)*512/w, b = (v1-v0)*512/w, c = (u3-u0)*512/h, d = (v3-v0)*512/h;
    const det = a*d-b*c;
    if (Math.abs(det) > .0001) {
      const pattern = ctx.createPattern(grain, 'repeat');
      // Invert the surface-to-texture mapping to paint the same grain as WebGL.
      const u = u0*512 - 2*(a+c), v = v0*512 - 2*(b+d);
      pattern.setTransform(new DOMMatrix([d/det,-b/det,-c/det,a/det,(c*v-d*u)/det,(b*u-a*v)/det]));
      ctx.fillStyle = pattern;
      ctx.fillRect(0, 0, w + 4, h + 4);
    }
    result.set(index, { image: canvas, rect: [2,2,w,h] });
  }
  return result;
}

export function wardrobeContactCanvas() {
  const canvas = document.createElement('canvas');
  canvas.width = canvas.height = 128;
  const ctx = canvas.getContext('2d');
  const gradient = ctx.createRadialGradient(64, 64, 16, 64, 64, 62);
  gradient.addColorStop(0, '#2c2118aa');
  gradient.addColorStop(.62, '#2c211863');
  gradient.addColorStop(1, '#2c211800');
  ctx.fillStyle = gradient;
  ctx.fillRect(0, 0, 128, 128);
  return canvas;
}
