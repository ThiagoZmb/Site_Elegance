'use strict';
document.documentElement.classList.add('js');
const menu = document.querySelector('.menu'), nav = document.querySelector('#nav');
function toggleMenu(open) { menu.setAttribute('aria-expanded',String(open)); nav.classList.toggle('open',open); }
menu.addEventListener('click',()=>toggleMenu(menu.getAttribute('aria-expanded')!=='true'));
nav.addEventListener('click',e=>{if(e.target.closest('a')) toggleMenu(false);});
document.addEventListener('keydown',e=>{if(e.key==='Escape' && menu.getAttribute('aria-expanded')==='true'){toggleMenu(false);menu.focus();}});
const tabs = [...document.querySelectorAll('[role=tab]')];
function selectTab(i, moveFocus=false) {
  tabs.forEach((tab,k)=>{ const on=k===i;tab.setAttribute('aria-selected',String(on));tab.tabIndex=on?0:-1;document.getElementById(tab.getAttribute('aria-controls')).hidden=!on; });
  const type = tabs[i].getAttribute('aria-controls');
  const line = doorLines[type];
  const photo = document.getElementById('door-photo');
  photo.src = doorImage(line);
  photo.alt = line.alt;
  document.getElementById('door-caption').textContent = line.caption;
  const catalog = document.getElementById('door-catalog-link');
  catalog.href = `catalogos.html#${type}`;
  catalog.textContent = `Explorar catálogo de ${line.label.toLowerCase()}`;
  if(moveFocus) tabs[i].focus();
}
selectTab(0);
tabs.forEach((tab,i)=>{
  tab.addEventListener('click',()=>selectTab(i));
  tab.addEventListener('keydown',e=>{ const offset={ArrowRight:i+1,ArrowLeft:i-1,Home:0,End:tabs.length-1}[e.key]; if(offset===undefined)return; e.preventDefault(); selectTab((offset+tabs.length)%tabs.length,true); });
});
