'use strict';

const get = id => document.getElementById(id);
const links = [...document.querySelectorAll('[data-line]')];
let line = doorLines.giro;
let isOpen = true;

function renderImage(open) {
  isOpen = open;
  const photo = get('catalog-photo');
  photo.src = doorImage(line, isOpen);
  photo.alt = isOpen ? line.alt : `${line.title} fechadas no mobiliário.`;
  get('open').setAttribute('aria-pressed', String(open));
  get('closed').setAttribute('aria-pressed', String(!open));
}

function selectFromHash() {
  const hash = location.hash.slice(1);
  const key = Object.hasOwn(doorLines, hash) ? hash : 'giro';
  line = doorLines[key];
  links.forEach(link => {
    if (link.dataset.line === key) link.setAttribute('aria-current', 'true');
    else link.removeAttribute('aria-current');
  });
  get('catalog-title').textContent = line.title;
  get('catalog-description').textContent = line.description;
  get('catalog-caption').textContent = line.caption;
  get('catalog-applications').textContent = line.applications;
  get('catalog-clearance').textContent = line.clearance;
  get('catalog-tour').href = `showroom.html?vista=decorada&ambiente=${line.room}`;
  renderImage(true);
}
get('open').addEventListener('click', () => renderImage(true));
get('closed').addEventListener('click', () => renderImage(false));
window.addEventListener('hashchange', selectFromHash);
selectFromHash();
