'use strict';

const decoratedObjects = {
  0: { region: [.42,.05,.49,.68], switch: [.975,.5], hint: 'Use o interruptor na parede para acender ou apagar a luz da estante.' },
  1: {
    closed: [[.663,.042],[.797,.019],[.797,.828],[.663,.821]],
    open: [[.834,.012],[.795,.061],[.795,.828],[.838,.90]],
    handle: [[.035,.557],[.035,.628]], hint: 'Puxe o puxador da folha direita da cristaleira.',
  },
  2: {
    closed: [[.215,.015],[.425,.045],[.425,.827],[.215,.854]],
    open: [[.424,.046],[.601,.068],[.599,.806],[.424,.825]],
    handle: [[.06,.52],[.06,.63]], transparent: true, hint: 'Puxe o puxador da folha esquerda para a direita. Puxe de volta para fechar.',
  },
  3: { region: [.435,.026,.309,.498], switch: [.795,.47], hint: 'Use o interruptor na parede para acender ou apagar a luz do espelho.' },
  4: {
    closed: [[.359,.112],[.841,.109],[.842,.341],[.36,.34]],
    open: [[.343,.058],[.835,.058],[.867,.164],[.326,.164]],
    handle: [[.45,.93],[.535,.93]], hint: 'Puxe o puxador para cima. Puxe para baixo para fechar.',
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

// Reveal only the cabinet opening and move the original photographed door over it.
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

  ctx.save();
  polygonPath(ctx,source);
  ctx.clip();
  ctx.drawImage(interior,0,0,width,height);
  ctx.restore();

  const sample = (q,u,v) => q[0].map((_,d) =>
    (q[0][d]*(1-u)+q[1][d]*u)*(1-v)+(q[3][d]*(1-u)+q[2][d]*u)*v);
  function paintPatch(corners) {
    const from=corners.map(([u,v])=>sample(source,u,v));
    const to=corners.map(([u,v])=>sample(destination,u,v));
    for (const indices of [[0,1,2],[0,2,3]]) {
      mapTriangle(ctx,photo,indices.map(k=>from[k]),indices.map(k=>to[k]));
    }
  }
  ctx.save();
  polygonPath(ctx,destination);
  ctx.clip();
  if (object.transparent) {
    const reflection=ctx.createLinearGradient(destination[0][0],destination[0][1],destination[2][0],destination[2][1]);
    reflection.addColorStop(0,'#35231770');
    reflection.addColorStop(.43,'#674d3645');
    reflection.addColorStop(.47,'#ae8c6429');
    reflection.addColorStop(.52,'#674d364d');
    reflection.addColorStop(1,'#2b241b84');
    ctx.fillStyle=reflection;
    ctx.fillRect(0,0,width,height);
    for (const [u,v,U,V] of [[0,0,1,.022],[0,.98,1,1],[0,.022,.034,.98],[.970,.022,1,.98],[.036,.535,.092,.67]]) {
      paintPatch([[u,v],[U,v],[U,V],[u,V]]);
    }
  } else {
    const steps=5;
    for (let j=0;j<steps;j++) for(let i=0;i<steps;i++) {
      paintPatch([[i,j],[i+1,j],[i+1,j+1],[i,j+1]].map(([u,v])=>[u/steps,v/steps]));
    }
  }
  ctx.restore();
}
