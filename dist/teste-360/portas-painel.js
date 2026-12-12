// Painel de acabamentos e movimento das portas (segurar ou botão).
globalThis.createPainelPortas = ({panel, portas, state, redraw, close}) => {
  const L = PortasLogica;
  const open = panel.querySelector('#piece-open');
  const srgb = color => `rgb(${color.map(c => Math.round(255 * c ** (1 / 2.2))).join(',')})`;
  let frame = 0, held = null;

  const relabel = () => { open.textContent = L.toggleTarget(state()) ? 'Abrir portas' : 'Fechar portas'; };

  function stop() {
    cancelAnimationFrame(frame);
    if (held !== null) L.release(state(), held);
    held = null;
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

  function hold(side) {
    stop();
    held = side;
    animate(seconds => { L.hold(state(), side, seconds); return true; });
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
      const moving = doors.angle.some(angle => Math.abs(angle - target) > 1e-6);
      if (!moving) { L.release(doors, 0); L.release(doors, 1); }
      return moving;
    });
  }

  for (const [kind, items] of Object.entries(L.FINISHES)) {
    const group = panel.querySelector(`[data-group="${kind}"]`);
    const buttons = items.map(item => {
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
      button.addEventListener('click', () => {
        portas.finish[kind] = item.id;
        for (const other of buttons) other.setAttribute('aria-pressed', String(other === button));
        redraw();
      });
      group.append(button);
      return button;
    });
  }
  open.addEventListener('click', toggle);
  panel.querySelector('#piece-close').addEventListener('click', close);
  panel.addEventListener('keydown', event => { if (event.key === 'Escape') close(); });

  return {hold, stop, relabel};
};
