// Medidas, movimento e acabamentos do armário com portas de giro (sem DOM nem WebGL).
// Coordenadas do Blender: x para a direita, y para o fundo, z para cima (metros),
// como em swing_doors() de tools/cozinha-360.py.
globalThis.PortasLogica = (() => {
  const CAMERA = [-.05, .85, 1.55];
  const CAB_X = [-.57, .79], CAB_Z = [.09, 2.47];
  const PROFILE = .026, FRONT = 3.730, BACK = 3.754, HINGE_Y = 3.729;
  const middle = (CAB_X[0] + CAB_X[1]) / 2;
  const DOORS = [
    {x: [CAB_X[0] + .004, middle - .0022], hinge: CAB_X[0] + .003},
    {x: [middle + .0022, CAB_X[1] - .004], hinge: CAB_X[1] - .003},
  ];
  // Retângulo do recorte no panorama (igual a tools/cozinha-recortes.py).
  const RECT = [3744 / 8192, 1564 / 4096, 4528 / 8192, 2740 / 4096];
  const MAX = 100 * Math.PI / 180;
  const SPEED = 70 * Math.PI / 180;

  // Cores em espaço linear, como no Blender. Lista provisória até a fábrica confirmar.
  const FINISHES = {
    perfil: [
      {id: 'preto', name: 'Preto', color: [.012, .012, .012]},
      {id: 'bronze', name: 'Bronze escuro', color: [.030, .023, .017]},
      {id: 'champanhe', name: 'Champanhe', color: [.36, .27, .15]},
      {id: 'inox', name: 'Inox', color: [.45, .44, .42]},
    ],
    vidro: [
      {id: 'fume-bronze', name: 'Fumê bronze', tint: [.56, .47, .38], ribbed: false},
      {id: 'incolor', name: 'Incolor', tint: [.92, .95, .91], ribbed: false},
      {id: 'fume-cinza', name: 'Fumê cinza', tint: [.34, .36, .37], ribbed: false},
      {id: 'canelado', name: 'Canelado', tint: [.82, .84, .80], ribbed: true},
    ],
    luz: [
      {id: 'desligada', name: 'Desligada', file: 'cozinha-armario-desligada.webp'},
      {id: 'quente', name: 'Quente', file: 'cozinha-armario-quente.webp'},
      {id: 'neutra', name: 'Neutra', file: 'cozinha-armario-neutra.webp'},
    ],
  };
  const DEFAULTS = {perfil: 'bronze', vidro: 'fume-bronze', luz: 'quente'};

  // Para o referencial do visualizador: x à direita, y para cima, z à frente.
  const toViewer = ([x, y, z]) => [x - CAMERA[0], z - CAMERA[2], y - CAMERA[1]];
  const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];

  // A mesma base e a mesma abertura do shader do panorama.
  function basis({yaw, pitch, fov, aspect}) {
    const forward = [Math.sin(yaw) * Math.cos(pitch), Math.sin(pitch), Math.cos(yaw) * Math.cos(pitch)];
    const right = [Math.cos(yaw), 0, -Math.sin(yaw)];
    const up = [forward[1] * right[2] - forward[2] * right[1],
                forward[2] * right[0] - forward[0] * right[2],
                forward[0] * right[1] - forward[1] * right[0]];
    const vertical = Math.tan(fov / 2);
    return {forward, right, up, spread: [vertical * aspect, vertical]};
  }

  function project(point, view) {
    const {forward, right, up, spread} = basis(view);
    const front = dot(point, forward);
    return {x: dot(point, right) / (front * spread[0]), y: dot(point, up) / (front * spread[1]), front};
  }

  // Gira um ponto da folha em torno da dobradiça; as duas abrem na direção da câmera.
  function swing(side, angle, [x, y, z]) {
    const hinge = DOORS[side].hinge, turn = side === 0 ? angle : -angle;
    const c = Math.cos(turn), s = Math.sin(turn), dx = x - hinge, dy = y - HINGE_Y;
    return [hinge + dx * c + dy * s, HINGE_Y - dx * s + dy * c, z];
  }

  function inside(x, y, polygon) {
    let result = false;
    for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
      const a = polygon[i], b = polygon[j];
      if ((a.y > y) !== (b.y > y) && x < (b.x - a.x) * (y - a.y) / (b.y - a.y) + a.x) result = !result;
    }
    return result;
  }

  function hitDoor(x, y, view, angles) {
    let found = null, nearest = Infinity;
    DOORS.forEach((door, side) => {
      const corners = [[door.x[0], CAB_Z[0]], [door.x[1], CAB_Z[0]], [door.x[1], CAB_Z[1]], [door.x[0], CAB_Z[1]]]
        .map(([cx, cz]) => toViewer(swing(side, angles[side], [cx, FRONT, cz])));
      const screen = corners.map(corner => project(corner, view));
      if (screen.some(p => p.front <= .05) || !inside(x, y, screen)) return;
      const depth = corners.reduce((sum, p) => sum + Math.hypot(...p), 0);
      if (depth < nearest) { nearest = depth; found = side; }
    });
    return found;
  }

  const createState = () => ({angle: [0, 0], dir: [1, 1]});
  function hold(state, side, seconds) {
    state.angle[side] = Math.max(0, Math.min(MAX, state.angle[side] + state.dir[side] * SPEED * seconds));
  }
  // O sentido só inverte ao soltar, para a porta não voltar sozinha no fim do curso.
  function release(state, side) {
    if (state.angle[side] >= MAX) state.dir[side] = -1;
    else if (state.angle[side] <= 0) state.dir[side] = 1;
  }
  const toggleTarget = state => state.angle.every(a => a >= MAX - 1e-6) ? 0 : MAX;

  return {CAMERA, CAB_X, CAB_Z, PROFILE, FRONT, BACK, HINGE_Y, DOORS, RECT, MAX, SPEED, FINISHES, DEFAULTS,
    toViewer, basis, project, swing, hitDoor, createState, hold, release, toggleTarget};
})();
