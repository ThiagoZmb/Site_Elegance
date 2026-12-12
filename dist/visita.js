'use strict';

(() => {
const scenes = [
  { room: 'Sala', point: [.70,.48], state: 'Iluminação da estante apagada.',
    alt: 'Sala decorada com sofá de linho, luz natural e estante escura com prateleiras iluminadas.',
    use: 'A iluminação nas prateleiras destaca livros e objetos e dá profundidade à parede quando a luz principal está baixa.' },
  { room: 'Cozinha', point: [.64,.44], state: 'Porta direita aberta.',
    alt: 'Cozinha com bancada de pedra, armários de madeira e portas de vidro fumê com perfis de alumínio.',
    use: 'Abra as folhas pela frente para alcançar a louça e conferir o que está dentro do armário antes de abrir.' },
  { room: 'Quarto 1', point: [.41,.43], state: 'Porta deslocada para a direita, com acesso ao vão esquerdo.',
    alt: 'Quarto decorado com roupeiro de portas de correr em vidro e perfis escuros.',
    use: 'Deslize uma folha sobre a outra para acessar o roupeiro mesmo com pouco espaço entre a cama e o móvel.' },
  { room: 'Banheiro', point: [.58,.29], state: 'Iluminação do espelho apagada.',
    alt: 'Banheiro com bancada de pedra e espelho redondo com iluminação integrada.',
    use: 'A luz junto ao espelho pode ser usada para criar uma iluminação mais suave no banheiro.' },
  { room: 'Lavanderia', point: [.60,.23], state: 'Porta levantada, com acesso ao armário aéreo.',
    alt: 'Lavanderia planejada com máquina de lavar sob a bancada e armário aéreo de vidro.',
    use: 'Levante a frente do armário para pegar os produtos de limpeza acima da bancada.' },
  { room: 'Quarto 2', point: [.68,.44],
    alt: 'Quarto de hóspedes com bancada de trabalho e painel de vidro canelado com iluminação vertical.',
    use: 'O painel entra no desenho da marcenaria, com proporções e posição da luz definidas para esse móvel.' },
];

const get = (id) => document.getElementById(id);
const stage = get('visit-stage');
const view = get('scene-view');
const plane = get('scene-plane');
const photo = get('scene-photo');
const alternate = get('scene-alternate');
const doorCanvas = get('scene-door');
const doorHandle = get('scene-door-handle');
const lightTarget = get('scene-light');
const objectHint = get('object-hint');
const amounts = products.map(() => 0);
let doorDrag;
let doorFrame;
const catalogType = { cozinha: 'giro', quarto1: 'correr', lavanderia: 'basculante' };
const pin = get('scene-pin');
const detail = get('scene-detail');
const status = get('scene-status');
const detailView = get('detail-view');
const strip = get('room-strip');
const mobile = matchMedia('(max-width: 680px)');
const clamp = (value, min, max) => Math.min(Math.max(value, min), max);

let current = 0;
let zoom = 1;
let shiftX = 0;
let shiftY = 0;
let closeFocus;
let request = 0;
let drag;
let layout;
let productZoom = false;
let operating = false;
let alternateReady = false;

const roomButtons = scenes.map(({ room }, index) => {
  const file = products[index].scene;
  const li = document.createElement('li');
  const button = document.createElement('button');
  button.type = 'button';
  const thumbnail = document.createElement('img');
  thumbnail.src = `assets/visita/${file}-thumb.webp`;
  thumbnail.alt = '';
  const title = document.createElement('span');
  title.textContent = room;
  button.append(thumbnail, title);
  button.addEventListener('click', () => showScene(index));
  li.append(button);
  strip.append(li);
  return button;
});

function arrange() {
  if (!photo.naturalWidth || !view.clientWidth || !view.clientHeight) return;
  const { clientWidth: w, clientHeight: h } = view;
  const scene = scenes[current];
  const base = Math.max(w / photo.naturalWidth, h / photo.naturalHeight);
  const imageW = photo.naturalWidth * base * zoom;
  const imageH = photo.naturalHeight * base * zoom;
  let focalX = productZoom ? scene.point[0] : mobile.matches ? scene.point[0] : .5;
  const object = decoratedObjects[current];
  if (object && !productZoom) {
    // Em tela estreita, desloca só o bastante para o puxador ou o interruptor aparecer.
    const target = object.closed ? handlePoints(object, 0)[0][0] : object.switch[0];
    const reach = Math.max(0, w / 2 - 34) / imageW;
    focalX = clamp(focalX, target - reach, target + reach);
  }
  const focalY = productZoom ? scene.point[1] : .5;
  const anchorX = productZoom && !mobile.matches ? (scene.point[0] > .53 ? .65 : .35) : .5;
  const anchorY = productZoom && mobile.matches ? .27 : .5;
  const left = clamp(w * anchorX - imageW * focalX + shiftX, w - imageW, 0);
  const top = clamp(h * anchorY - imageH * focalY + shiftY, h - imageH, 0);
  layout = { left, top, imageW, imageH };
  plane.style.width = `${photo.naturalWidth * base}px`;
  plane.style.height = `${photo.naturalHeight * base}px`;
  plane.style.transform = `translate(${left}px,${top}px) scale(${zoom})`;
  pin.style.left = `${scene.point[0] * 100}%`;
  pin.style.top = `${scene.point[1] * 100}%`;
  pin.style.transform = `translate(-50%,-50%) scale(${1 / zoom})`;
  const px = left + imageW * scene.point[0];
  const py = top + imageH * scene.point[1];
  pin.hidden = Boolean(decoratedObjects[current]) || !detail.hidden || productZoom || px < 24 || px > w - 24 || py < 24 || py > h - 60;
  get('zoom-in').disabled = zoom >= 2.8;
  get('zoom-out').disabled = zoom <= 1;
  view.classList.toggle('is-zoomed', zoom > 1);
}

function reset() {
  zoom = 1;
  shiftX = shiftY = 0;
  productZoom = false;
  detailView.setAttribute('aria-pressed', 'false');
  detailView.textContent = 'Ver de perto';
  arrange();
}

function setDetail(open, opener) {
  if (open) closeFocus = opener;
  detail.hidden = !open;
  pin.setAttribute('aria-expanded', String(open));
  get('open-detail').setAttribute('aria-expanded', String(open));
  if (!open && productZoom) reset();
  else arrange();
}

function updateProduct() {
  const scene = scenes[current], product = products[current];
  detail.classList.toggle('detail-left', scene.point[0] > .53);
  get('scene-title').textContent = scene.room;
  get('pin-label').textContent = product.name;
  get('open-detail').textContent = product.name;
  get('detail-title').textContent = product.name;
  get('detail-room').textContent = scene.room;
  get('detail-description').textContent = product.description;
  get('detail-use').textContent = scene.use;
  const type = catalogType[product.room];
  get('detail-link').href = type ? `catalogos.html#${type}` : `index.html#${product.link}`;
  objectHint.hidden = true;
  doorHandle.hidden = doorCanvas.hidden = lightTarget.hidden = true;
}

function showScene(index) {
  if (index < 0 || index >= scenes.length) return;
  current = index;
  operating = tourProductStates[index];
  alternateReady = false;
  alternate.classList.remove('is-active');
  layout = undefined;
  setDetail(false);
  view.setAttribute('aria-busy', 'true');
  status.hidden = true;
  plane.style.visibility = 'hidden';
  updateProduct();
  document.dispatchEvent(new CustomEvent('tour:room', { detail: products[index].room }));
  reset();
  roomButtons.forEach((button, i) => button.setAttribute('aria-current', String(i === index)));
  const activeRoom = roomButtons[index];
  const offset = activeRoom.getBoundingClientRect().left - strip.getBoundingClientRect().left;
  if (offset < 0 || offset + activeRoom.offsetWidth > strip.clientWidth) {
    strip.scrollLeft += offset - (strip.clientWidth - activeRoom.offsetWidth) / 2;
  }
  get('previous-room').disabled = index === 0;
  get('next-room').disabled = index === scenes.length - 1;
  const id = ++request;
  const image = new Image();
  image.onload = () => {
    if (id !== request) return;
    photo.src = image.src;
    photo.alt = operating ? `${scenes[index].alt} ${scenes[index].state}` : scenes[index].alt;
    const reveal = () => {
      if (id !== request) return;
      view.removeAttribute('aria-busy');
      arrange();
      plane.style.visibility = 'visible';
      if (tourOperations[index]) {
        alternate.onload = () => {
          if (id !== request) return;
          alternateReady = true;
          showObject();
        };
        alternate.src = `assets/visita/${products[index].scene}-uso.webp`;
      }
    };
    if (photo.complete && photo.naturalWidth) reveal();
    else photo.addEventListener('load', reveal, { once: true });
    for (const neighbor of [products[index + 1], products[index - 1]]) {
      if (neighbor) new Image().src = `assets/visita/${neighbor.scene}.webp`;
    }
  };
  image.onerror = () => {
    if (id !== request) return;
    view.removeAttribute('aria-busy');
    status.textContent = 'A imagem deste ambiente está indisponível. Escolha outro ambiente ou abra a planta 3D.';
    status.hidden = false;
  };
  image.src = `assets/visita/${products[index].scene}.webp`;
}

function pan(dx, dy) {
  if (!layout) return;
  const old = layout;
  const x = clamp(old.left + dx, view.clientWidth - old.imageW, 0);
  const y = clamp(old.top + dy, view.clientHeight - old.imageH, 0);
  shiftX += x - old.left;
  shiftY += y - old.top;
  arrange();
}
function zoomBy(amount) {
  zoom = clamp(zoom + amount, 1, 2.8);
  if (zoom === 1) reset();
  else arrange();
}

for (const opener of [pin, get('open-detail')]) {
  opener.addEventListener('click', () => {
    setDetail(true, opener);
    get('detail-title').focus({ preventScroll: true });
  });
}
function closeProduct() {
  setDetail(false);
  const focus = closeFocus?.hidden ? get('open-detail') : closeFocus;
  focus?.focus({ preventScroll: true });
}
get('close-detail').addEventListener('click', closeProduct);
function focusProduct() {
  productZoom = true;
  zoom = 2;
  shiftX = shiftY = 0;
  detailView.setAttribute('aria-pressed', 'true');
  detailView.textContent = 'Voltar à vista';
  arrange();
}
detailView.addEventListener('click', () => {
  if (productZoom) reset();
  else focusProduct();
});
function placeTarget(target, [x,y,w,h]) {
  Object.assign(target.style, {left:`${x*100}%`,top:`${y*100}%`,width:`${w*100}%`,height:`${h*100}%`});
}

function showObject() {
  const object = decoratedObjects[current];
  if (!object || !alternateReady) return;
  objectHint.textContent = object.hint;
  objectHint.hidden = false;
  if (object.closed) {
    doorCanvas.hidden = doorHandle.hidden = false;
    doorHandle.setAttribute('aria-label', `Abertura · ${products[current].name}`);
    const [start, end] = [0, 1].map(amount => handlePoints(object, amount)[0]);
    doorHandle.setAttribute('aria-orientation', Math.abs(end[0]-start[0]) > Math.abs(end[1]-start[1]) ? 'horizontal' : 'vertical');
    refreshDoor();
  } else {
    lightTarget.hidden = false;
    placeTarget(lightTarget, [...object.switch, 0, 0]);
    refreshLight();
  }
}

function refreshLight() {
  alternate.classList.toggle('is-active', operating);
  // Interruptor: ligado é o estado da foto original; `operating` mostra a foto com a luz trocada.
  const lit = !operating;
  lightTarget.setAttribute('aria-label', `Luz · ${products[current].name}`);
  lightTarget.setAttribute('aria-checked', String(lit));
  lightTarget.setAttribute('title', tourOperations[current][Number(operating)]);
  const scene = scenes[current];
  photo.alt = operating ? `${scene.alt} ${scene.state}` : scene.alt;
}

function refreshDoor() {
  const object = decoratedObjects[current];
  const amount = amounts[current];
  const points = handlePoints(object,amount);
  const xs=points.map(point=>point[0]), ys=points.map(point=>point[1]);
  // O alvo é só o puxador (o CSS garante um tamanho mínimo para o dedo).
  placeTarget(doorHandle,[(xs[0]+xs[1])/2,(ys[0]+ys[1])/2,Math.abs(xs[1]-xs[0]),Math.abs(ys[1]-ys[0])]);
  doorHandle.setAttribute('aria-valuenow', String(Math.round(amount*100)));
  doorHandle.setAttribute('aria-valuetext', `${Math.round(amount*100)}% aberta`);
  doorHandle.title = object.hint;
  if (!doorFrame) doorFrame = requestAnimationFrame(() => {
    doorFrame = undefined;
    const selected = decoratedObjects[current];
    if (selected?.closed && alternateReady) paintDoor(doorCanvas,photo,alternate,selected,amounts[current]);
  });
}

function commitDoor() {
  setTourProductState(current, amounts[current] >= .5, amounts[current]);
}

document.addEventListener('tour:product', ({detail: operation}) => {
  amounts[operation.index] = operation.progress;
});

lightTarget.addEventListener('click', () => {
  if (!alternateReady) return;
  operating = !operating;
  setTourProductState(current, operating);
  refreshLight();
});

doorHandle.addEventListener('pointerdown', event => {
  if (!alternateReady || event.button !== 0 || !layout || doorDrag) return;
  const object = decoratedObjects[current];
  event.preventDefault();
  doorHandle.focus({preventScroll:true});
  // O caminho do puxador, em pixels: a folha acompanha o ponteiro ao longo dele.
  const [from, to] = [0, 1].map(amount => handlePoints(object, amount)[0]);
  doorDrag = { id:event.pointerId, index:current, x:event.clientX, y:event.clientY,
    dx:(to[0]-from[0])*layout.imageW, dy:(to[1]-from[1])*layout.imageH, amount:amounts[current] };
  doorHandle.setPointerCapture(event.pointerId);
});
doorHandle.addEventListener('pointermove', event => {
  if (doorDrag?.id !== event.pointerId || doorDrag.index !== current) return;
  const {x, y, dx, dy, amount} = doorDrag;
  amounts[current] = clamp(amount + ((event.clientX-x)*dx + (event.clientY-y)*dy) / (dx*dx + dy*dy),0,1);
  refreshDoor();
});
doorHandle.addEventListener('lostpointercapture', event => {
  if (doorDrag?.id !== event.pointerId) return;
  if (doorDrag.index === current) commitDoor();
  doorDrag = undefined;
});
doorHandle.addEventListener('keydown', event => {
  const delta = {ArrowRight:.06,ArrowUp:.06,ArrowLeft:-.06,ArrowDown:-.06}[event.key];
  if (delta === undefined && !['Home','End'].includes(event.key)) return;
  event.preventDefault();
  amounts[current] = event.key==='Home' ? 0 : event.key==='End' ? 1 : clamp(amounts[current]+delta,0,1);
  refreshDoor();
  commitDoor();
});
get('reset-view').addEventListener('click', reset);
get('zoom-in').addEventListener('click', () => zoomBy(.28));
get('zoom-out').addEventListener('click', () => zoomBy(-.28));
get('previous-room').addEventListener('click', () => showScene(current - 1));
get('next-room').addEventListener('click', () => showScene(current + 1));

const fullscreen = get('fullscreen');
fullscreen.hidden = !document.fullscreenEnabled;
fullscreen.addEventListener('click', async () => {
  try {
    if (document.fullscreenElement) await document.exitFullscreen();
    else await stage.requestFullscreen();
  } catch {
    status.textContent = 'A tela cheia está indisponível neste navegador.';
    status.hidden = false;
  }
});
document.addEventListener('fullscreenchange', () => {
  const label = document.fullscreenElement ? 'Sair da tela cheia' : 'Tela cheia';
  fullscreen.setAttribute('aria-label', label);
  fullscreen.title = label;
  arrange();
});
stage.addEventListener('keydown', event => {
  if (event.key === 'Escape' && !detail.hidden) closeProduct();
});
view.addEventListener('keydown', event => {
  if (event.target !== view) return;
  const deltas = { ArrowLeft: [55,0], ArrowRight: [-55,0], ArrowUp: [0,55], ArrowDown: [0,-55] };
  if (deltas[event.key]) { event.preventDefault(); pan(...deltas[event.key]); }
  if (event.key === '+' || event.key === '-') {
    event.preventDefault();
    zoomBy(event.key === '+' ? .28 : -.28);
  }
});
view.addEventListener('pointerdown', event => {
  if (event.target.closest('button,[data-product-target]') || event.button !== 0 || drag) return;
  drag = { id: event.pointerId, x: event.clientX, y: event.clientY };
  view.setPointerCapture(event.pointerId);
  plane.classList.add('is-dragging');
});
view.addEventListener('pointermove', event => {
  if (!drag || drag.id !== event.pointerId) return;
  pan(event.clientX - drag.x, event.clientY - drag.y);
  drag.x = event.clientX;
  drag.y = event.clientY;
});
view.addEventListener('lostpointercapture', () => {
  drag = undefined;
  plane.classList.remove('is-dragging');
});
new ResizeObserver(arrange).observe(view);
document.addEventListener('tour:decorate', event => {
  const index = products.findIndex(product => product.room === event.detail);
  showScene(index < 0 ? 0 : index);
});
})();
