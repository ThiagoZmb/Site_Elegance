'use strict';

const decoratedObjects = {
  0: { region: [.42,.05,.49,.68], switch: [.975,.5], hint: 'Use o interruptor na parede para acender ou apagar a luz da estante.' },
  1: {
    closed: [[.663,.042],[.797,.019],[.797,.828],[.663,.821]],
    open: [[.836,.012],[.795,.061],[.795,.828],[.836,.90]],
    handle: [[.035,.557],[.035,.628]], frame: [.05,.014], grip: [0,.545,.075,.64],
    // A foto "aberta" tem a própria porta na borda direita: estica uma coluna limpa das prateleiras.
    patches: [{from:[1286,20,7,815], to:[1292,20,42,815]}], hint: 'Puxe o puxador da folha direita da cristaleira.',
  },
  2: {
    closed: [[.215,.015],[.425,.045],[.425,.827],[.215,.854]],
    open: [[.424,.046],[.601,.068],[.599,.806],[.424,.825]],
    handle: [[.06,.52],[.06,.63]], frame: [.028,.012], grip: [.03,.505,.095,.635],
    patches: [{from:[370,30,46,790], to:[662,30,48,790]}], hint: 'Puxe o puxador da folha esquerda para a direita. Puxe de volta para fechar.',
  },
  3: { region: [.435,.026,.309,.498], switch: [.795,.47], hint: 'Use o interruptor na parede para acender ou apagar a luz do espelho.' },
  4: {
    closed: [[.359,.112],[.841,.109],[.842,.341],[.36,.34]],
    open: [[.343,.058],[.835,.058],[.867,.164],[.326,.164]],
    handle: [[.45,.93],[.535,.93]], frame: [.018,.062], grip: [.44,.86,.55,.985],
    // A tampa erguida da foto "aberta" invade o alto do vão: repete a faixa de parede logo abaixo.
    patches: [{from:[610,160,790,22], to:[598,100,812,60]}], hint: 'Puxe o puxador para cima. Puxe para baixo para fechar.',
  },
};

function doorCorners(object, amount) {
  return object.closed.map(([x,y],i) => [
    x+(object.open[i][0]-x)*amount,
    y+(object.open[i][1]-y)*amount,
  ]);
}

// Pontas do puxador na foto. `handle` é dado em (u, v) dentro da folha: u da esquerda, v de cima.
function handlePoints(object, amount) {
  const [topLeft, topRight, bottomRight, bottomLeft] = doorCorners(object, amount);
  const mix = (a, b, t) => [a[0]+(b[0]-a[0])*t, a[1]+(b[1]-a[1])*t];
  return object.handle.map(([u,v]) => mix(mix(topLeft,topRight,u), mix(bottomLeft,bottomRight,u), v));
}

function polygonPath(ctx, points) {
  ctx.beginPath();
  ctx.moveTo(...points[0]);
  for (let i=1;i<points.length;i++) ctx.lineTo(...points[i]);
  ctx.closePath();
}

function mapTriangle(ctx, photo, src, dst) {
  const [[x,y],[x1,y1],[x2,y2]] = src;
  const [[u,v],[u1,v1],[u2,v2]] = dst;
  const dx1=x1-x, dy1=y1-y, dx2=x2-x, dy2=y2-y;
  const det=dx1*dy2-dx2*dy1;
  if (Math.abs(det)<.01) return;
  const a=((u1-u)*dy2-(u2-u)*dy1)/det;
  const b=((v1-v)*dy2-(v2-v)*dy1)/det;
  const c=((u2-u)*dx1-(u1-u)*dx2)/det;
  const d=((v2-v)*dx1-(v1-v)*dx2)/det;
  const [mx,my]=[(u+u1+u2)/3,(v+v1+v2)/3];
  ctx.save();
  polygonPath(ctx,dst.map(([X,Y]) => {
    const grow=.65/Math.max(1,Math.hypot(X-mx,Y-my));
    return [X+(X-mx)*grow,Y+(Y-my)*grow];
  }));
  ctx.clip();
  ctx.setTransform(a,b,c,d,u-a*x-c*y,v-b*x-d*y);
  ctx.drawImage(photo,0,0);
  ctx.restore();
}

// Interior da foto "aberta" sem os restos da porta. Os remendos são em pixels de uma foto 1672 x 941.
function cleanInterior(interior, object, width, height) {
  if (object.plate?.width === width) return object.plate;
  const plate = document.createElement('canvas');
  plate.width = width;
  plate.height = height;
  const ctx = plate.getContext('2d');
  ctx.drawImage(interior,0,0,width,height);
  for (const {from, to, flip} of object.patches || []) {
    const scale = width/1672;
    const [fx,fy,fw,fh] = from.map(n=>n*scale), [tx,ty,tw,th] = to.map(n=>n*scale);
    ctx.save();
    ctx.translate(flip ? tx+tw : tx, ty);
    ctx.scale(flip ? -1 : 1, 1);
    ctx.drawImage(plate,fx,fy,fw,fh,0,0,tw,th);
    ctx.restore();
  }
  object.plate = plate;
  return plate;
}

// Vidro de verdade: o que está atrás fica parado e é visto através de uma película fumê.
// Só o perfil e o puxador, que são sólidos, se movem com a folha.
function paintDoor(canvas, photo, interior, object, amount) {
  const width=photo.naturalWidth, height=photo.naturalHeight;
  if (!width || !height) return;
  if (canvas.width!==width || canvas.height!==height) {
    canvas.width=width;
    canvas.height=height;
  }
  const ctx=canvas.getContext('2d');
  if (!ctx) return;
  ctx.clearRect(0,0,width,height);
  if (amount<=.001) return;
  const px = points=>points.map(([x,y])=>[x*width,y*height]);
  const source=px(object.closed);
  const destination=px(doorCorners(object,amount));
  const plate=cleanInterior(interior, object, width, height);
  const clip = (polygon, draw) => {
    ctx.save();
    polygonPath(ctx,polygon);
    ctx.clip();
    draw();
    ctx.restore();
  };

  // 1. O vão deixado pela folha mostra o interior.
  clip(source, () => ctx.drawImage(plate,0,0));
  // 2. Atrás do vidro: a cena parada (móvel ao redor e interior).
  clip(destination, () => {
    ctx.drawImage(photo,0,0);
    clip(source, () => ctx.drawImage(plate,0,0));
    // 3. A película: tinge o que passa e reflete um pouco de luz.
    ctx.globalCompositeOperation='multiply';
    ctx.fillStyle='#c2a285';
    ctx.fillRect(0,0,width,height);
    ctx.globalCompositeOperation='screen';
    const [a,b]=[destination[0],destination[2]];
    const reflection=ctx.createLinearGradient(a[0],a[1],b[0],b[1]);
    reflection.addColorStop(0,'#1a120c');
    reflection.addColorStop(.4,'#120d09');
    reflection.addColorStop(.48,'#34281d');
    reflection.addColorStop(.56,'#110c08');
    reflection.addColorStop(1,'#1c150f');
    ctx.fillStyle=reflection;
    ctx.fillRect(0,0,width,height);
  });

  // 4. Perfil e puxador, copiados da folha fotografada.
  const sample = (q,u,v) => q[0].map((_,d) =>
    (q[0][d]*(1-u)+q[1][d]*u)*(1-v)+(q[3][d]*(1-u)+q[2][d]*u)*v);
  function paintPatch([u,v,U,V]) {
    const corners=[[u,v],[U,v],[U,V],[u,V]];
    const from=corners.map(([a,b])=>sample(source,a,b));
    const to=corners.map(([a,b])=>sample(destination,a,b));
    for (const indices of [[0,1,2],[0,2,3]]) {
      mapTriangle(ctx,photo,indices.map(k=>from[k]),indices.map(k=>to[k]));
    }
  }
  const [fu,fv]=object.frame;
  // O recorte externo impede que a folga entre os triângulos vaze para fora da folha.
  clip(destination, () => {
    for (const strip of [[0,0,1,fv],[0,1-fv,1,1],[0,fv,fu,1-fv],[1-fu,fv,1,1-fv],object.grip]) paintPatch(strip);
  });
}
