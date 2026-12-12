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

  // Interruptor da luz do armário, no pilar de nogueira à esquerda das portas.
  const SWITCH = [-.645, 3.73, 1.15];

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

  // Puxadores (mesma posição de swing_doors): vareta junto ao encontro das folhas.
  const HANDLE_Z = [.965, 1.235], HANDLE_Y = 3.7025;
  const handleX = side => side === 0 ? DOORS[0].x[1] - .013 : DOORS[1].x[0] + .013;
  const handlePoint = (side, angle, z) => toViewer(swing(side, angle, [handleX(side), HANDLE_Y, z]));

  // Puxador sob o ponteiro (em pixels): devolve a folha e a altura agarrada, ou null.
  function hitHandle([px, py], view, angles, [width, height], radius) {
    let found = null, best = radius;
    for (const side of [0, 1]) {
      const ends = HANDLE_Z.map(z => project(handlePoint(side, angles[side], z), view));
      if (ends.some(p => p.front <= .05)) continue;
      const [a, b] = ends.map(p => [(p.x + 1) / 2 * width, (1 - p.y) / 2 * height]);
      const dx = b[0] - a[0], dy = b[1] - a[1];
      const t = Math.max(0, Math.min(1, ((px - a[0]) * dx + (py - a[1]) * dy) / (dx * dx + dy * dy || 1)));
      const distance = Math.hypot(px - a[0] - t * dx, py - a[1] - t * dy);
      if (distance <= best) { best = distance; found = {side, z: HANDLE_Z[0] + t * (HANDLE_Z[1] - HANDLE_Z[0])}; }
    }
    return found;
  }

  // Ângulo que leva o puxador mais perto do ponto {x, y} (NDC): a porta acompanha o mouse.
  function dragAngle(side, target, z, view) {
    const {aspect} = view;
    const distance = angle => {
      const p = project(handlePoint(side, angle, z), view);
      return p.front <= .05 ? Infinity : Math.hypot((p.x - target.x) * aspect, p.y - target.y);
    };
    let best = 0, step = MAX / 100;
    for (let i = 1; i <= 100; i++) if (distance(i * step) < distance(best)) best = i * step;
    for (let i = 0; i < 6; i++) {
      step /= 2;
      for (const angle of [best - step, best + step]) {
        if (angle >= 0 && angle <= MAX && distance(angle) < distance(best)) best = angle;
      }
    }
    return best;
  }

  const createState = () => ({angle: [0, 0], grip: null});
  const toggleTarget = state => state.angle.every(a => a >= MAX - 1e-6) ? 0 : MAX;

  return {SWITCH, CAMERA, CAB_X, CAB_Z, PROFILE, FRONT, BACK, HINGE_Y, DOORS, RECT, MAX, SPEED, FINISHES, DEFAULTS,
    toViewer, basis, project, swing, handlePoint, hitHandle, dragAngle, createState, toggleTarget};
})();
