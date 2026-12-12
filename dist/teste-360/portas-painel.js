// Painel de acabamentos, interruptor e botão de abrir as portas.
globalThis.createPainelPortas = ({panel, portas, state, redraw, close, lightSwitch}) => {
  const L = PortasLogica;
  const open = panel.querySelector('#piece-open');
  const srgb = color => `rgb(${color.map(c => Math.round(255 * c ** (1 / 2.2))).join(',')})`;
  let frame = 0, lastLight = 'quente';
  const choices = {};

  const relabel = () => { open.textContent = L.toggleTarget(state()) ? 'Abrir portas' : 'Fechar portas'; };

  function stop() {
    cancelAnimationFrame(frame);
    relabel();
  }

  function animate(step) {
    let last = performance.now();
    const tick = now => {
      const seconds = Math.min(.05, (now - last) / 1000);
      last = now;
      const again = step(seconds);
      redraw();
      if (again) frame = requestAnimationFrame(tick);
      else stop();
    };
    frame = requestAnimationFrame(tick);
  }

  function toggle() {
    stop();
    const doors = state(), target = L.toggleTarget(doors);
    const instant = matchMedia('(prefers-reduced-motion: reduce)').matches;
    animate(seconds => {
      const amount = instant ? L.MAX : L.SPEED * 1.6 * seconds;
      doors.angle.forEach((angle, side) => {
        doors.angle[side] = angle + Math.max(-amount, Math.min(amount, target - angle));
      });
      return doors.angle.some(angle => Math.abs(angle - target) > 1e-6);
    });
  }

  // Painel e interruptor mostram sempre o mesmo estado.
  function setFinish(kind, id) {
    portas.finish[kind] = id;
    for (const [value, button] of Object.entries(choices[kind])) button.setAttribute('aria-pressed', String(value === id));
    if (kind === 'luz') {
      if (id !== 'desligada') lastLight = id;
      lightSwitch.setAttribute('aria-checked', String(id !== 'desligada'));
    }
    redraw();
  }

  for (const [kind, items] of Object.entries(L.FINISHES)) {
    const group = panel.querySelector(`[data-group="${kind}"]`);
    choices[kind] = {};
    for (const item of items) {
      const button = document.createElement('button');
      button.type = 'button';
      button.dataset[kind] = item.id;
      const color = item.color || item.tint;
      if (color) {
        const swatch = document.createElement('i');
        swatch.style.background = srgb(color);
        if (item.ribbed) swatch.style.backgroundImage = 'repeating-linear-gradient(90deg,#fff9 0 2px,#0000 2px 5px)';
        button.append(swatch);
      }
      button.append(item.name);
      button.setAttribute('aria-pressed', String(portas.finish[kind] === item.id));
      button.addEventListener('click', () => setFinish(kind, item.id));
      choices[kind][item.id] = button;
      group.append(button);
    }
  }
  lightSwitch.addEventListener('click', () => setFinish('luz', portas.finish.luz === 'desligada' ? lastLight : 'desligada'));
  open.addEventListener('click', toggle);
  panel.querySelector('#piece-close').addEventListener('click', close);
  panel.addEventListener('keydown', event => { if (event.key === 'Escape') close(); });

  return {stop, relabel};
};
