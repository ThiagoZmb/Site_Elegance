'use strict';

const rooms = [
  { id: 'sala', name: 'Sala', bounds: [2.2, 5.2, 8.35, 10], view: [7.22, 8.69, -.99] },
  { id: 'cozinha', name: 'Cozinha', bounds: [8.35, 5.2, 11.8, 10], view: [9.3, 8.0, .78] },
  { id: 'quarto1', name: 'Quarto 1', bounds: [0, 0, 4.25, 4.15], view: [3.45, 3.45, -.87] },
  { id: 'banheiro1', name: 'Banheiro 1', bounds: [4.25, 0, 6.35, 4.15], view: [5.4, 2.86, -.08] },
  { id: 'banheiro2', name: 'Banheiro 2', bounds: [6.35, 0, 8.45, 4.15], view: [7.52, 2.83, -.08] },
  { id: 'quarto2', name: 'Quarto 2', bounds: [8.45, 0, 14, 4.15], view: [9.55, 3.45, .75] },
  { id: 'corredor', name: 'Corredor', bounds: [0, 4.15, 14, 5.2], view: [7.3, 4.69, -1.57] },
  { id: 'varanda', name: 'Varanda', bounds: [0, 5.2, 2.2, 10], view: [1.45, 8.4, -.4] },
  { id: 'lavanderia', name: 'Lavanderia', bounds: [11.8, 5.2, 14, 10], view: [12.19, 6.82, 1.53] },
];

const roomById = Object.fromEntries(rooms.map(room => [room.id, room]));
const palette = {
  ivory: '#e5d8c8', plaster: '#d1c5b2', cap: '#837360', oak: '#795339',
  wood: '#573b2c', lightWood: '#a38162', metal: '#292724', dark: '#35302a',
  glass: '#77948c', lightGlass: '#b6c1bb', cream: '#e8dacc', stone: '#b9b0a2',
  fabric: '#c5b59e', white: '#eeeae1', black: '#232625', led: '#ffdf8a',
  leaf: '#61744e', leafDark: '#435b40', clay: '#a7775d',
};

const faces = [];
const livingRoomItems = 191; // Objetos da coleção 01 · Sala, exportada primeiro.
let floorFaces = 0;
let atlas;
let bindAtlas = () => {};

function loadImage(path) {
  return new Promise((resolve, reject) => {
    const image = new Image();
    image.onload = () => resolve(image);
    image.onerror = () => reject(new Error(`Textura indisponível: ${path}`));
    image.src = path;
  });
}

async function loadBakedLighting() {
  const loadLayout = path => fetch(path).then(response => {
    if (!response.ok) throw new Error('Mapa de iluminação indisponível');
    return response.json();
  });
  const [plan, walk, exterior, interior] = await Promise.all([
    loadLayout('assets/showroom/showroom-uv.json?v=materiais-detalhados'),
    loadLayout('assets/showroom/showroom-walk-uv.json?v=materiais-detalhados'),
    loadImage('assets/showroom/planta.webp?v=materiais-detalhados'),
    loadImage('assets/showroom/interior.webp?v=materiais-detalhados'),
  ]);
  if ([plan,walk].some(layout=>layout.faces.length!==faces.length)) {
    throw new Error('Mapa de iluminação incompatível');
  }
  let wardrobe, wardrobeContact;
  try {
    const { wardrobeCanvasPatches, wardrobeContactCanvas } = await import('./assets/showroom/roupeiro.mjs?v=1');
    wardrobe = wardrobeCanvasPatches(faces, interior, walk);
    wardrobeContact = wardrobeContactCanvas();
  } catch (error) {
    console.warn('Textura do roupeiro:', error.message);
  }
  atlas = { plan, walk, exterior, interior, wardrobe, wardrobeContact };
  bindAtlas();
  render();
}

const walls = [];
const solids = [];
const roomFloors = ['#c29265', '#ddd3bf', '#cba27a', '#b7c0b6', '#b7c0b6', '#cba27a', '#d4c4a9', '#b6baad', '#d0ccbf'];
const light = (normal) => .81 + Math.max(0, normal[0] * -.31 + normal[1] * .8 + normal[2] * .41) * .24;
function color(hex, scale) {
  return [1, 3, 5].map(index => Math.min(1, parseInt(hex.slice(index, index + 2), 16) / 255 * scale));
}
function quad(a, b, c, d, hex, normal, group, pane = false) {
  const tint = color(hex, light(normal));
  faces.push({ points: [a,b,c,d], tint, group, hex, normal, pane, living: false });
}
function box(x, y, z, w, h, d, hex, group = 0) {
  const X = x + w, Y = y + h, Z = z + d;
  const a = [x, y, z], b = [X, y, z], c = [X, y, Z], e = [x, y, Z];
  const A = [x, Y, z], B = [X, Y, z], C = [X, Y, Z], E = [x, Y, Z];
  quad(a, b, B, A, hex, [0, 0, -1], group);
  quad(c, e, E, C, hex, [0, 0, 1], group);
  quad(e, a, A, E, hex, [-1, 0, 0], group);
  quad(b, c, C, B, hex, [1, 0, 0], group);
  quad(A, B, C, E, hex, [0, 1, 0], group);
  quad(e, c, b, a, hex, [0, -1, 0], group);
}
function wall(x, z, w, d, height = 2.48) {
  walls.push([x, z, x + w, z + d]);
  box(x, 0, z, w, height - .05, d, palette.plaster, 1);
  box(x, height - .05, z, w, .05, d, palette.cap, 1);
}
function makeApartment() {
  box(-.13, -.28, -.13, 14.26, .27, 10.26, '#6e685b');
  for (const [index, room] of rooms.entries()) {
    const [x, z, X, Z] = room.bounds;
    box(x, -.015, z, X - x, .02, Z - z, roomFloors[index]);
    const tiles = ['cozinha', 'banheiro1', 'banheiro2', 'varanda', 'lavanderia'].includes(room.id);
    const step = tiles ? .7 : .37;
    for (let row = z + step; row < Z; row += step) box(x, .006, row, X - x, .002, .012, tiles ? '#b4afa4' : '#ad8968');
    if (tiles) for (let col = x + step; col < X; col += step) box(col, .006, z, .013, .002, Z - z, '#b4afa4');
  }
  floorFaces = faces.length;
  wall(0, 0, 14, .15); wall(0, 0, .15, 10); wall(13.85, 0, .15, 10); wall(0, 9.85, 14, .15, 1.12);
  for (const [x,z,w,d] of [[0,0,14,5.22],[2.22,5.22,11.78,4.77]]) {
    box(x, 2.49, z, w, .09, d, '#ebe4d9', 7);
  }
  // Drop lintels over doorways so the walking view has a continuous ceiling.
  for (const [a,b] of [[2.63,3.82],[4.67,5.67],[6.8,7.8],[8.98,10.08]]) {
    box(a, 2.13, 4.09, b-a, .36, .13, palette.plaster, 7);
  }
  for (const [x,z,w,d] of [[2.36,5.27,2.78,.04],[9.95,5.27,1.75,.04],[.16,4.24,2.42,.04],[10.21,4.24,3.58,.04]]) {
    box(x,.012,z,w,.085,d,'#b8a58d');
  }
  // Opaque window panels catch daylight and remain readable in both renderers.
  for (const [a,b] of [[2.48,3.67],[3.72,4.91],[4.96,6.14]]) {
    box(a,.19,9.83,b-a,2.1,.055,'#b5c3b6',7);
    box(a-.045,.14,9.782,.048,2.23,.096,'#43372d',7);
    box(a,.16,9.745,b-a,.058,.11,'#43372d',7);
    box(a,2.26,9.745,b-a,.056,.11,'#43372d',7);
  }
  for (const x of [4.25, 6.35, 8.45]) wall(x - .06, 0, .12, 4.21);
  for (const [a,b] of [[0,2.63],[3.82,4.67],[5.67,6.8],[7.8,8.98],[10.08,14]]) wall(a, 4.09, b - a, .13);
  wall(0, 5.13, 2.18, .13); wall(2.12, 5.13, .13, 1.28); wall(2.12, 8.15, .13, 1.73);
  wall(2.22, 5.13, 3.68, .13); wall(10, 5.13, 1.82, .13);
  wall(11.75, 5.15, .13, .68); wall(11.75, 7.0, .13, 2.9);
  for (const [x,w] of [[1.04,2.26],[9.3,2.26],[11.85,1.24]]) {
    box(x, .98, .158, w, 1.08, .035, palette.lightGlass, 1);
    box(x + w / 2, .98, .198, .042, 1.08, .032, palette.metal, 1);
    box(x, .95, .15, w, .052, .1, palette.white, 1);
  }
  box(.24, .05, 9.66, 1.63, .72, .045, palette.lightGlass);
  box(.24, .77, 9.64, 1.63, .045, .085, palette.metal);
  solids.push(
    [2.67,6.4,3.55,9.52],[4.22,7.38,5.74,8.38],[2.36,5.71,2.85,6.20],[3.16,5.53,5.78,6.04],
    [6.53,5.29,7.9,5.75],[.23,7.11,1.44,8.61],[7.97,6.98,8.92,9.47],
    [10.94,5.37,11.72,9.73],[13.1,7.82,13.82,9.68],[.21,1.52,1.07,3.55],
    [1.28,.58,2.86,3.16],[10.31,.58,12.13,3.12],[13.23,1.19,13.8,3.32],
    [4.43,.17,6.07,.75],[6.54,.17,8.17,.75]
  );
  const furniture = typeof apartmentFurniture === 'undefined' ? [] : apartmentFurniture;
  for (const [index, item] of furniture.entries()) {
    for (const [a,b,c,d,normal,override] of item.polygons) {
      const order = a === d ? [c,b,a,c] : [d,c,b,a];
      const points = order.map(index=>item.vertices[index]);
      const hex = override ?? item.color;
      const smoothNormals = order.map(index=>item.normals[index]);
      faces.push({points,tint:color(hex,light(normal)),group:item.group || (item.double ? 8 : 0),
        hex,normal,pane:item.material === 'vidro',smoothNormals,material:item.material,wardrobe:item.wardrobe,
        living:index < livingRoomItems});
    }
  }
}

const byId = (id) => document.getElementById(id);
const canvas = byId('scene');
const markers = byId('markers');
const roomSelect = byId('rooms');
const overview = byId('overview');
const walk = byId('walk');
const decorated = byId('decorated');
const modelView = byId('model-view');
const decoratedView = byId('decorated-view');
const portal = byId('room-portal');
const tryModel = byId('try-model');
let inDecoratedView = false;
let decoratedRoom = 'sala';
const help = byId('help');
const locationLabel = byId('location');
const cameraControls = byId('camera-controls');
const visit = byId('visit');
const state = { mode: 'overview', orbit: -.22, tilt: -.88, zoom: 1, x: 7.22, z: 8.69, yaw: -.99, pitch: -.07, room: 'sala' };
let selected = -1;
const movement = products.map(() => 0);
const reducedMotion = matchMedia('(prefers-reduced-motion: reduce)');
let movementFrame;

function mechanicalPose([x,y,z], group) {
  if (group === 2) {
    const angle = movement[1] * 1.18;
    const dx = x - 11.073, dz = z - 7.716;
    return [11.073 + dx * Math.cos(angle) + dz * Math.sin(angle), y, 7.716 - dx * Math.sin(angle) + dz * Math.cos(angle)];
  }
  if (group === 3) return [x + movement[2] * .058, y, z + movement[2] * .92];
  if (group === 4) {
    const angle = movement[4] * 1.12;
    const dx = x - 13.113, dy = y - 2.12;
    return [13.113 + dx * Math.cos(angle) + dy * Math.sin(angle), 2.12 - dx * Math.sin(angle) + dy * Math.cos(angle), z];
  }
  return [x,y,z];
}

function emission(group) {
  if (group === 5) return 1 - movement[0] * .72;
  if (group === 6) return 1 - movement[3] * .72;
  return 1;
}

function operateModel(event) {
  syncProductControl();
  const { index, progress: goal } = event.detail;
  if (inDecoratedView || reducedMotion.matches) {
    movement[index] = goal;
    if (!inDecoratedView) render();
    return;
  }
  if (!movementFrame) movementFrame = requestAnimationFrame(animateProducts);
}

function animateProducts() {
  let pending = false;
  tourProductProgress.forEach((goal, index) => {
    const distance = goal - movement[index];
    movement[index] = Math.abs(distance) < .013 ? goal : movement[index] + distance * .22;
    if (movement[index] !== goal) pending = true;
  });
  render();
  movementFrame = pending ? requestAnimationFrame(animateProducts) : undefined;
}
let render = () => {};
let graphics = false;

for (const room of rooms) roomSelect.add(new Option(room.name, room.id));
const items = products.map((product, index) => {
  const marker = document.createElement('button');
  marker.type = 'button';
  marker.className = 'marker';
  marker.textContent = index + 1;
  marker.setAttribute('aria-label', `${product.name} · ${roomById[product.room].name}`);
  marker.title = product.name;
  marker.hidden = true;
  marker.addEventListener('click', () => {
    selectProduct(index);
    if (state.mode === 'overview') { openDecorated(product.room); decorated.focus(); return; }
    if (window.matchMedia('(max-width: 850px)').matches) byId('product-title').focus();
  });
  markers.append(marker);

  const li = document.createElement('li');
  const button = document.createElement('button');
  button.type = 'button';
  const number = document.createElement('span');
  number.textContent = index + 1;
  number.setAttribute('aria-hidden', 'true');
  const label = document.createElement('span');
  const name = document.createElement('strong');
  name.textContent = product.name;
  const room = document.createElement('small');
  room.textContent = roomById[product.room].name;
  label.append(name, room);
  button.append(number, label);
  button.addEventListener('click', () => {
    selectProduct(index);
    if (graphics && state.mode === 'walk' && state.room !== product.room) visitRoom(product.room);
  });
  li.append(button);
  byId('products').append(li);
  return { marker, button };
});
function selectProduct(index) {
  selected = index;
  const product = products[index];
  for (const [i, item] of items.entries()) {
    item.marker.setAttribute('aria-pressed', String(i === index));
    item.button.setAttribute('aria-pressed', String(i === index));
  }
  const photo = byId('product-photo');
  photo.src = `assets/visita/${product.scene}-thumb.webp`;
  photo.hidden = false;
  byId('product-room').hidden = false;
  byId('product-room').textContent = roomById[product.room].name;
  byId('product-title').textContent = product.name;
  byId('product-description').textContent = product.description;
  byId('product-actions').hidden = false;
  const type = { cozinha: 'giro', quarto1: 'correr', lavanderia: 'basculante' }[product.room];
  byId('product-link').href = type ? `catalogos.html#${type}` : `index.html#${product.link}`;
  syncProductControl();
  render();
}
function syncProductControl() {
  const operation = tourOperations[selected];
  tryModel.hidden = !graphics || !operation;
  if (operation) tryModel.textContent = operation[Number(tourProductStates[selected])];
}

function updatePortal() {
  const available = products.some(product => product.room === state.room);
  portal.hidden = state.mode !== 'walk' || !available;
}

function setView(decoratedActive) {
  inDecoratedView = decoratedActive;
  modelView.hidden = decoratedActive;
  decoratedView.hidden = !decoratedActive;
  byId('reset').hidden = decoratedActive || !graphics;
  decorated.setAttribute('aria-pressed', String(decoratedActive));
  overview.setAttribute('aria-pressed', String(!decoratedActive && state.mode === 'overview'));
  walk.setAttribute('aria-pressed', String(!decoratedActive && state.mode === 'walk'));
}

function openDecorated(room) {
  if (document.fullscreenElement === byId('stage')) {
    document.exitFullscreen().catch(error => console.info('Tela cheia indisponível:', error.message));
  }
  setView(true);
  document.dispatchEvent(new CustomEvent('tour:decorate', { detail: room }));
}

document.addEventListener('tour:room', event => { decoratedRoom = event.detail; });
document.addEventListener('tour:product', operateModel);
tryModel.addEventListener('click', () => {
  if (selected < 0 || !tourOperations[selected]) return;
  if (state.mode !== 'walk' || state.room !== products[selected].room) visitRoom(products[selected].room);
  setTourProductState(selected, !tourProductStates[selected]);
});

function updateMode() {
  const isWalk = state.mode === 'walk';
  setView(false);
  updatePortal();
  syncProductControl();
  roomSelect.value = isWalk ? state.room : '';
  locationLabel.textContent = isWalk ? roomById[state.room].name : 'Planta 3D';
  help.textContent = isWalk
    ? 'Arraste para olhar. Caminhe com os botões ou use W, A, S, D e as setas com foco na cena.'
    : 'Arraste para girar. Selecione um ponto numerado para entrar na vista decorada.';
  for (const [id, symbol, label] of [
    ['near', isWalk ? '↑' : '+', isWalk ? 'Andar para a frente' : 'Aproximar'],
    ['far', isWalk ? '↓' : '−', isWalk ? 'Andar para trás' : 'Afastar'],
  ]) {
    const button = byId(id);
    button.textContent = symbol;
    button.setAttribute('aria-label', label);
    button.title = label;
  }
  render();
}
function visitRoom(id) {
  const [x, z, yaw] = roomById[id].view;
  Object.assign(state, { mode: 'walk', room: id, x, z, yaw, pitch: id === 'sala' ? -.125 : -.065 });
  updateMode();
}
overview.addEventListener('click', () => { state.mode = 'overview'; updateMode(); });
walk.addEventListener('click', () => {
  if (inDecoratedView) {
    const index = products.findIndex(product => product.room === decoratedRoom);
    if (index >= 0) selectProduct(index);
    if (state.mode === 'walk' && state.room === decoratedRoom) updateMode();
    else visitRoom(decoratedRoom);
  } else if (state.mode === 'overview') visitRoom(selected >= 0 ? products[selected].room : state.room);
});
decorated.addEventListener('click', () => {
  if (inDecoratedView) return;
  const activeRoom = state.mode === 'walk' ? state.room : products[selected]?.room;
  openDecorated(activeRoom ?? decoratedRoom);
});
portal.addEventListener('click', () => {
  openDecorated(state.room);
  decorated.focus();
});
byId('show-realistic').addEventListener('click', () => {
  if (selected >= 0) { openDecorated(products[selected].room); decorated.focus(); }
});
visit.addEventListener('click', () => { if (selected >= 0) { visitRoom(products[selected].room); canvas.focus(); } });
roomSelect.addEventListener('change', () => {
  if (roomSelect.value) visitRoom(roomSelect.value);
  else { state.mode = 'overview'; updateMode(); }
});
byId('reset').addEventListener('click', () => {
  if (state.mode === 'walk') visitRoom(state.room);
  else { Object.assign(state, { orbit: -.22, tilt: -.88, zoom: 1 }); render(); }
});

const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
function move(forward, side) {
  const dx = Math.sin(state.yaw) * forward + Math.cos(state.yaw) * side;
  const dz = -Math.cos(state.yaw) * forward + Math.sin(state.yaw) * side;
  const blocked = (x, z) => x < .21 || x > 13.79 || z < .21 || z > 9.79 ||
    [...walls, ...solids].some(([a,b,c,d]) => x > a - .13 && x < c + .13 && z > b - .13 && z < d + .13);
  if (!blocked(state.x + dx, state.z)) state.x += dx;
  if (!blocked(state.x, state.z + dz)) state.z += dz;
  const current = rooms.find(({ bounds: [x,z,X,Z] }) => state.x >= x && state.x <= X && state.z >= z && state.z <= Z);
  if (current && state.room !== current.id) {
    state.room = current.id;
    updateMode();
  } else render();
}
function cameraAction(action) {
  if (state.mode === 'walk') {
    if (action === 'near' || action === 'far') { move(action === 'near' ? .24 : -.24, 0); return; }
    state.yaw += action === 'left' ? -.16 : .16;
  } else if (action === 'near' || action === 'far') {
    state.zoom = clamp(state.zoom * (action === 'near' ? 1.12 : 1 / 1.12), .72, 1.7);
  } else state.orbit += action === 'left' ? -.2 : .2;
  render();
}
cameraControls.addEventListener('click', event => {
  const button = event.target.closest('[data-camera]');
  if (button) cameraAction(button.dataset.camera);
});
const stage = byId('stage');
const fullscreenModel = byId('fullscreen-model');
fullscreenModel.hidden = !document.fullscreenEnabled;
fullscreenModel.addEventListener('click', async () => {
  try {
    if (document.fullscreenElement === stage) await document.exitFullscreen();
    else await stage.requestFullscreen();
  } catch (error) {
    console.info('Tela cheia indisponível:', error.message);
  }
});
document.addEventListener('fullscreenchange', () => {
  const label = document.fullscreenElement === stage ? 'Sair da tela cheia' : 'Tela cheia no 3D';
  fullscreenModel.setAttribute('aria-label',label);
  fullscreenModel.title = label;
});
let drag;
canvas.addEventListener('pointerdown', event => {
  if (event.button !== 0 || drag) return;
  canvas.focus({ preventScroll: true });
  canvas.setPointerCapture(event.pointerId);
  drag = { id: event.pointerId, x: event.clientX, y: event.clientY };
});
canvas.addEventListener('pointermove', event => {
  if (!drag || drag.id !== event.pointerId) return;
  const dx = event.clientX - drag.x, dy = event.clientY - drag.y;
  drag.x = event.clientX;
  drag.y = event.clientY;
  if (state.mode === 'walk') {
    state.yaw -= dx * .006;
    state.pitch = clamp(state.pitch + dy * .005, -.72, .55);
  } else {
    state.orbit -= dx * .008;
    state.tilt = clamp(state.tilt - dy * .006, -1.43, -.42);
  }
  render();
});
canvas.addEventListener('lostpointercapture', () => { drag = undefined; });
canvas.addEventListener('wheel', event => {
  if (state.mode !== 'overview' || document.activeElement !== canvas) return;
  event.preventDefault();
  state.zoom = clamp(state.zoom * Math.exp(-event.deltaY * .001), .72, 1.7);
  render();
}, { passive: false });
canvas.addEventListener('keydown', event => {
  const key = event.key.toLowerCase();
  const actions = { arrowleft: 'left', arrowright: 'right', arrowup: 'near', arrowdown: 'far', '+': 'near', '-': 'far' };
  if (actions[key]) { event.preventDefault(); cameraAction(actions[key]); }
  if (state.mode === 'walk' && ['w', 'a', 's', 'd'].includes(key)) {
    event.preventDefault();
    move(key === 'w' ? .19 : key === 's' ? -.19 : 0, key === 'a' ? -.19 : key === 'd' ? .19 : 0);
  }
});

const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];

function camera(w, h) {
  const inside = state.mode === 'walk';
  const yaw = inside ? state.yaw : state.orbit, pitch = inside ? state.pitch : state.tilt;
  const sy = Math.sin(yaw), cy = Math.cos(yaw), sp = Math.sin(pitch), cp = Math.cos(pitch);
  const right = [cy, 0, sy], up = [-sy * sp, cp, cy * sp], forward = [sy * cp, sp, -cy * cp];
  const eye = inside ? [state.x, 1.56, state.z] : [7 - forward[0] * 22, .35 - forward[1] * 22, 5 - forward[2] * 22];
  const aspect = w / h;
  const unit = inside ? (aspect < 1.12 ? 1.18 * aspect : 1.38) : Math.min(.125 * aspect, .17) * state.zoom;
  return { inside, eye, right, up, forward, scale: [unit / aspect, unit] };
}

function toCamera(point, view, group = 0) {
  const { inside, eye, right, up, forward } = view;
  const [x,y,z] = group >= 2 && group <= 4 ? mechanicalPose(point, group) : point;
  const offset = [x - eye[0], (inside || group !== 1 ? y : y * .34) - eye[1], z - eye[2]];
  return [dot(offset, right), dot(offset, up), dot(offset, forward)];
}

function project(point, view) {
  const depth = view.inside ? point[2] : 1;
  return [point[0] * view.scale[0] / depth, point[1] * view.scale[1] / depth];
}

function positionMarkers(view) {
  for (const [i, product] of products.entries()) {
    const point = toCamera(product.position, view);
    const [x, y] = project(point, view);
    const marker = items[i].marker;
    marker.hidden = (view.inside && (point[2] < .27 || product.room !== state.room)) || Math.abs(x) > .92 || Math.abs(y) > .86;
    if (!marker.hidden) {
      marker.style.left = `${(x + 1) * 50}%`;
      marker.style.top = `${(1 - y) * 50}%`;
    }
  }
}

function sizeCanvas() {
  const w = canvas.clientWidth, h = canvas.clientHeight;
  const pixels = Math.min(window.devicePixelRatio || 1, 3, Math.sqrt(6000000 / Math.max(1,w*h)));
  const width = Math.round(w * pixels), height = Math.round(h * pixels);
  if (canvas.width !== width || canvas.height !== height) {
    canvas.width = width;
    canvas.height = height;
  }
  return { w, h, width, height };
}

function clipNear(points) {
  const near = .065;
  const result = [];
  for (const [i, point] of points.entries()) {
    const previous = points[(i + points.length - 1) % points.length];
    if ((point[2] >= near) !== (previous[2] >= near)) {
      const t = (near - previous[2]) / (point[2] - previous[2]);
      result.push(previous.map((value,index) => index === 2 ? near : value + (point[index]-value)*t));
    }
    if (point[2] >= near) result.push(point);
  }
  return result;
}

function pathPolygon(ctx, points) {
  ctx.beginPath();
  ctx.moveTo(points[0][0],points[0][1]);
  for (let i=1; i<points.length; i++) ctx.lineTo(points[i][0],points[i][1]);
  ctx.closePath();
}

function drawTexturedTriangle(ctx, image, rect, points) {
  const [sx,sy,w,h] = rect;
  const [[x0,y0,u0,v0],[x1,y1,u1,v1],[x2,y2,u2,v2]] = points;
  const du1 = (u1-u0)*w, dv1 = (v1-v0)*h, du2 = (u2-u0)*w, dv2 = (v2-v0)*h;
  const det = du1*dv2-du2*dv1;
  if (Math.abs(det) < .01) return;
  const a = ((x1-x0)*dv2 - (x2-x0)*dv1)/det;
  const b = ((y1-y0)*dv2 - (y2-y0)*dv1)/det;
  const c = ((x2-x0)*du1 - (x1-x0)*du2)/det;
  const d = ((y2-y0)*du1 - (y1-y0)*du2)/det;
  ctx.save();
  // A subpixel overlap prevents the Canvas rasterizer from exposing seams
  // between neighboring triangles on the same surface.
  const center = points.reduce(([x,y], point) => [x+point[0]/3,y+point[1]/3], [0,0]);
  const expanded = points.map(([x,y]) => {
    const dx = x-center[0], dy = y-center[1];
    const factor = .72 / Math.max(1,Math.hypot(dx,dy));
    return [x+dx*factor,y+dy*factor];
  });
  pathPolygon(ctx, expanded);
  ctx.clip();
  ctx.setTransform(a,b,c,d,x0-a*u0*w-c*v0*h,y0-b*u0*w-d*v0*h);
  ctx.drawImage(image,sx-2,sy-2,w+4,h+4,-2,-2,w+4,h+4);
  ctx.restore();
}

function createCanvasRenderer() {
  const ctx = canvas.getContext('2d', { alpha: false });
  if (!ctx) throw new Error('Canvas indisponível');
  const mix = (a, b, t) => a.map((value, i) => value + (b[i] - value) * t);
  const distance = (a, b) => Math.hypot(...a.map((value, i) => value - b[i]));
  // Subdivide large faces so depth sorting works close to walls and furniture.
  const softwareFaces = faces.flatMap(({ points: [a,b,c,d], tint, group, pane, wardrobe }, index) => {
    const ground = index < floorFaces || [a,b,c,d].every(point => point[1] <= .036);
    const triangle = a === d;
    const step = wardrobe && pane ? 3 : ground ? .57 : .63;
    const nx = triangle ? 1 : Math.max(1, Math.ceil(distance(a,b) / step));
    const ny = triangle ? 1 : Math.max(1, Math.ceil(distance(a,d) / step));
    const fill = `rgb(${tint.map(channel => Math.round(channel * 255)).join(',')})`;
    const center = [0,1,2].map(axis=>(a[axis]+b[axis]+c[axis]+d[axis])*.25);
    const radius = Math.max(...[a,b,c,d].map(point=>distance(point,center)));
    const patches = [];
    for (let ix = 0; ix < nx; ix++) for (let iy = 0; iy < ny; iy++) {
      const at = (u,v) => mix(mix(a,b,u / nx), mix(d,c,u / nx), v / ny);
      const coords = [[ix/nx,iy/ny],[(ix+1)/nx,iy/ny],[(ix+1)/nx,(iy+1)/ny],[ix/nx,(iy+1)/ny]];
      patches.push({ points: [at(ix,iy),at(ix+1,iy),at(ix+1,iy+1),at(ix,iy+1)], coords, index, group, pane, wardrobe, center, radius, order: ground ? index : null, fill, tint });
    }
    return patches;
  });
  return () => {
    const { w, h, width, height } = sizeCanvas();
    if (!w || !h) return;
    const view = camera(w, h);
    const lighting = view.inside ? atlas?.walk : atlas?.plan;
    const backdrop = ctx.createRadialGradient(width*.48,height*.38,width*.05,width*.48,height*.44,width*.63);
    backdrop.addColorStop(0, '#eee7d9');
    backdrop.addColorStop(1, '#c6bbab');
    ctx.fillStyle = backdrop;
    ctx.fillRect(0, 0, width, height);
    ctx.lineWidth = .75;
    const queue = [];
    for (const face of softwareFaces) {
      if (!view.inside && face.group === 7) continue;
      if (view.inside && (face.group < 2 || face.group > 4)) {
        const [x,y,z] = toCamera(face.center,view,face.group);
        const radius = face.radius;
        if (z+radius<=.065 || Math.abs(x)*view.scale[0]>z+radius*(1+view.scale[0])
            || Math.abs(y)*view.scale[1]>z+radius*(1+view.scale[1])) continue;
      }
      const patch = view.inside ? atlas?.wardrobe?.get(face.index) : null;
      const rect = face.group === 5 || face.group === 6 ? null : lighting?.faces[face.index];
      const points = face.points.map((point,i) => [...toCamera(point, view, face.group), ...face.coords[i]]);
      const clipped = view.inside ? clipNear(points) : points;
      if (clipped.length < 3) continue;
      const screen = clipped.map(point => [...project(point, view), point[3], point[4]]);
      if (screen.every(([x]) => x < -1) || screen.every(([x]) => x > 1)) continue;
      if (screen.every(([,y]) => y < -1) || screen.every(([,y]) => y > 1)) continue;
      let area = 0;
      for (const [i, [x,y]] of screen.entries()) {
        const [X,Y] = screen[(i + 1) % screen.length];
        area += x * Y - y * X;
      }
      if (area >= 0 && face.group !== 8 && !face.pane) continue;
      const depth = clipped.reduce((sum, point) => sum + point[2], 0) / clipped.length;
      const fill = view.inside && face.wardrobe && face.pane ? '#8eaca5' : face.group === 5 || face.group === 6
        ? `rgb(${face.tint.map(channel => Math.round(channel * emission(face.group) * 255)).join(',')})`
        : face.fill;
      queue.push({ screen, fill, image: patch?.image, rect: Math.abs(area)*width*height>12 ? patch?.rect ?? rect : null, pane: face.pane, wardrobe: face.wardrobe, depth: face.order === null ? depth : 200 - face.order * .001 });
    }
    if (view.inside && state.room === 'quarto1' && atlas?.wardrobeContact) {
      const contact = [[.13,1.35,0,0],[1.29,1.35,1,0],[1.29,3.72,1,1],[.13,3.72,0,1]];
      const screen = clipNear(contact.map(([x,z,u,v]) => [...toCamera([x,.013,z],view,0),u,v]))
        .map(point => [...project(point,view),point[3],point[4]]);
      if (screen.length >= 3) {
        queue.push({ screen, fill: 'transparent', image: atlas.wardrobeContact, rect: [2,2,124,124], depth: 100 });
      }
    }
    queue.sort((a,b) => b.depth - a.depth);
    const texture = view.inside ? atlas?.interior : atlas?.exterior;
    for (const { screen, fill, rect, pane, wardrobe, image } of queue) {
      const points = screen.map(([x,y,u,v]) => [(x+1)*width/2,(1-y)*height/2,u,v]);
      pathPolygon(ctx, points);
      ctx.globalAlpha = pane ? (view.inside && wardrobe ? .29 : .48) : 1;
      ctx.fillStyle = ctx.strokeStyle = fill;
      ctx.fill();
      if (rect && (image || texture) && !pane) {
        for (let i=1; i<points.length-1; i++) {
          drawTexturedTriangle(ctx, image ?? texture, rect, [points[0], points[i], points[i+1]]);
        }
      } else ctx.stroke();
    }
    ctx.globalAlpha = 1;
    positionMarkers(view);
  };
}
async function enableThreeRenderer() {
  const output = document.createElement('canvas');
  const context = output.getContext('webgl2', { alpha: false, antialias: true, powerPreference: 'high-performance' });
  if (!context) return;
  output.className = 'three-output';
  output.setAttribute('aria-hidden', 'true');
  const fallback = render;
  let engine;
  const restore = () => {
    engine?.dispose();
    output.remove();
    canvas.classList.remove('render-input');
    bindAtlas = () => {};
    render = fallback;
    render();
  };
  try {
    const { createShowroomRenderer } = await import('./assets/showroom/renderer.mjs?v=texturas');
    engine = createShowroomRenderer(output, context, faces);
    output.addEventListener('webglcontextlost', restore, { once: true });
    canvas.before(output);
    canvas.classList.add('render-input');
    bindAtlas = () => engine.setAtlas(atlas);
    if (atlas) bindAtlas();
    render = () => {
      const width = canvas.clientWidth, height = canvas.clientHeight;
      if (!width || !height) return;
      try {
        const view = camera(width,height);
        const ratio = Math.min(window.devicePixelRatio || 1, 2, Math.sqrt(4400000/(width*height)));
        engine.draw({ view, width, height, ratio, poses: movement, mechanicalPose, emission });
        positionMarkers(view);
      } catch (error) {
        console.warn('Renderização com aceleração gráfica:', error.message);
        restore();
      }
    };
    render();
    engine.loadDetails()
      .then(() => render())
      .catch(error => console.warn('Detalhes do showroom:', error.message));
    engine.loadLivingRoom?.('assets/showroom/sala.glb?v=texturas')
      .then(() => render())
      .catch(error => console.warn('Sala detalhada:', error.message));
  } catch (error) {
    console.warn('Renderização com aceleração gráfica:', error.message);
    restore();
  }
}

function showFallback() {
  graphics = false;
  canvas.hidden = markers.hidden = true;
  byId('fallback').hidden = false;
  byId('reset').hidden = cameraControls.hidden = visit.hidden = roomSelect.parentElement.hidden = true;
  overview.disabled = walk.disabled = true;
  syncProductControl();
  locationLabel.textContent = 'Planta de referência';
  help.textContent = 'A visão 3D está indisponível neste navegador. Consulte os produtos na lista.';
}
try {
  makeApartment();
  render = createCanvasRenderer();
  enableThreeRenderer();
  graphics = true;
  const loading = byId('model-loading');
  loading.hidden = false;
  loadBakedLighting()
    .catch(error => console.warn('Iluminação do showroom:', error.message))
    .finally(() => { loading.hidden = true; });
  const incomingRoom = new URLSearchParams(location.search).get('ambiente');
  if (rooms.some(room => room.id === incomingRoom)) visitRoom(incomingRoom);
  else updateMode();
  new ResizeObserver(() => { if (graphics) render(); }).observe(byId('stage'));
  canvas.addEventListener('webglcontextlost', showFallback);
} catch (error) {
  console.warn('Showroom 3D:', error);
  showFallback();
}

const tourQuery = new URLSearchParams(location.search);
if (tourQuery.get('vista') === 'decorada') openDecorated(tourQuery.get('ambiente') ?? 'sala');
