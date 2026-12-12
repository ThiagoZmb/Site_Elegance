// Desenha o armário com portas de giro sobre o panorama da cozinha, no mesmo contexto WebGL:
// primeiro o recorte sem portas (um por estado da luz), depois as duas folhas em 3D.
globalThis.createPortas = gl => {
  const L = PortasLogica;

  // O que está atrás de um raio: o panorama, com o recorte do armário por cima.
  const BACKGROUND = `
    uniform sampler2D pano, patchMap;
    uniform vec4 rect;
    vec2 lonlat(vec3 ray){
      return vec2(fract(.5+atan(ray.x,ray.z)/6.283185307), .5-asin(clamp(ray.y,-1.,1.))/3.141592654);
    }
    float cover(vec2 uv){
      vec2 edge=vec2(6./8192., 6./4096.);
      vec2 inner=smoothstep(rect.xy,rect.xy+edge,uv)*(1.-smoothstep(rect.zw-edge,rect.zw,uv));
      return inner.x*inner.y;
    }
    vec3 background(vec3 ray){
      vec2 uv=lonlat(normalize(ray));
      vec3 patchColor=texture2D(patchMap,clamp((uv-rect.xy)/(rect.zw-rect.xy),0.,1.)).rgb;
      return mix(texture2D(pano,uv).rgb,patchColor,cover(uv));
    }`;

  function program(vertex, fragment) {
    const result = gl.createProgram();
    for (const [type, source] of [[gl.VERTEX_SHADER, vertex], [gl.FRAGMENT_SHADER, fragment]]) {
      const shader = gl.createShader(type);
      gl.shaderSource(shader, source);
      gl.compileShader(shader);
      if (!gl.getShaderParameter(shader, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(shader));
      gl.attachShader(result, shader);
      gl.deleteShader(shader);
    }
    gl.linkProgram(result);
    if (!gl.getProgramParameter(result, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(result));
    const uniforms = {};
    for (let i = 0; i < gl.getProgramParameter(result, gl.ACTIVE_UNIFORMS); i++) {
      const {name} = gl.getActiveUniform(result, i);
      uniforms[name] = gl.getUniformLocation(result, name);
    }
    return {id: result, uniforms};
  }

  const patchProgram = program(`attribute vec2 point;
    varying vec2 screen;
    void main(){ screen=point; gl_Position=vec4(point,0.,1.); }`,
  `precision highp float;
    varying vec2 screen;
    uniform vec3 forward, right, up;
    uniform vec2 spread;
    ${BACKGROUND}
    void main(){
      vec3 ray=normalize(forward+right*screen.x*spread.x+up*screen.y*spread.y);
      float amount=cover(lonlat(ray));
      if(amount<=0.) discard;
      gl_FragColor=vec4(background(ray),1.);
    }`);

  const doorProgram = program(`attribute vec3 position, normal;
    attribute float kind;
    uniform vec3 camera, forward, right, up;
    uniform vec2 spread, hinge;
    uniform float turn;
    varying vec3 vPoint, vNormal, vAcross;
    varying float vKind, vLocal;
    void main(){
      float c=cos(turn), s=sin(turn);
      mat2 swing=mat2(c,-s,s,c);
      vec3 world=vec3(hinge+swing*(position.xy-hinge), position.z);
      vec3 turned=vec3(swing*normal.xy, normal.z);
      vPoint=vec3(world.x-camera.x, world.z-camera.z, world.y-camera.y);
      vNormal=vec3(turned.x, turned.z, turned.y);
      vec2 across=swing*vec2(1.,0.);
      vAcross=vec3(across.x, 0., across.y);
      vKind=kind; vLocal=position.x;
      float depth=dot(vPoint,forward);
      gl_Position=vec4(dot(vPoint,right)/spread.x, dot(vPoint,up)/spread.y, 1.005*depth-.1003, depth);
    }`,
  `precision highp float;
    varying vec3 vPoint, vNormal, vAcross;
    varying float vKind, vLocal;
    uniform vec3 metal, tint;
    uniform float ribbed;
    ${BACKGROUND}
    vec3 linear(vec3 color){ return pow(color,vec3(2.2)); }
    // Reflexo borrado: algumas amostras em volta da direção.
    vec3 soft(vec3 ray, float spreadBy){
      vec3 sum=linear(background(ray))*2.;
      sum+=linear(background(ray+vec3(spreadBy,0.,0.)))+linear(background(ray-vec3(spreadBy,0.,0.)));
      sum+=linear(background(ray+vec3(0.,spreadBy,0.)))+linear(background(ray-vec3(0.,spreadBy,0.)));
      sum+=linear(background(ray+vec3(0.,0.,spreadBy)))+linear(background(ray-vec3(0.,0.,spreadBy)));
      return sum/8.;
    }
    void main(){
      vec3 ray=normalize(vPoint), n=normalize(vNormal);
      if(dot(n,ray)>0.) n=-n;
      vec3 bounce=reflect(ray,n);
      float grazing=pow(1.-max(0.,dot(-ray,n)),5.);
      vec3 color;
      if(vKind>2.5){
        // Vidro: o fundo tingido, mais um reflexo fraco. O canelado entorta o raio em frisos de 18 mm.
        float wave=sin(vLocal*6.283185307/.018)*ribbed;
        vec3 through=ray+vAcross*wave*.022;
        color=linear(background(through))*tint+soft(bounce,.04)*(.035+.6*grazing);
        color+=ribbed*(.010*wave*wave)*soft(n,.5);
      }else{
        vec3 base=vKind<.5 ? metal : (vKind<1.5 ? vec3(.008) : vec3(.50,.48,.45));
        vec3 light=soft(n,.6), mirror=soft(bounce,.18);
        color=base*(light*.45+mirror*.8)+mirror*(.006+.2*grazing);
      }
      gl_FragColor=vec4(pow(color,vec3(1./2.2)),1.);
    }`);

  // Geometria das folhas fechadas, em coordenadas do Blender (igual a swing_doors()).
  function boxMesh(data, [x0, x1], [y0, y1], [z0, z1], kind) {
    const faces = [
      [[-1, 0, 0], [[x0, y0, z0], [x0, y1, z0], [x0, y1, z1], [x0, y0, z1]]],
      [[1, 0, 0], [[x1, y0, z0], [x1, y1, z0], [x1, y1, z1], [x1, y0, z1]]],
      [[0, -1, 0], [[x0, y0, z0], [x1, y0, z0], [x1, y0, z1], [x0, y0, z1]]],
      [[0, 1, 0], [[x0, y1, z0], [x1, y1, z0], [x1, y1, z1], [x0, y1, z1]]],
      [[0, 0, -1], [[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0]]],
      [[0, 0, 1], [[x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]]],
    ];
    for (const [normal, corners] of faces) {
      for (const i of [0, 1, 2, 0, 2, 3]) data.push(...corners[i], ...normal, kind);
    }
  }

  function doorMesh(side) {
    const data = [];
    const [a, b] = L.DOORS[side].x, [z0, z1] = L.CAB_Z, p = L.PROFILE;
    const y = [L.FRONT, L.BACK], inner = [a + p, b - p];
    boxMesh(data, [a, a + p], y, [z0, z1], 0);
    boxMesh(data, [b - p, b], y, [z0, z1], 0);
    boxMesh(data, inner, y, [z0, z0 + p], 0);
    boxMesh(data, inner, y, [z1 - p, z1], 0);
    for (const x of [[inner[0], inner[0] + .004], [inner[1] - .004, inner[1]]]) {
      boxMesh(data, x, [3.736, 3.744], [z0 + p, z1 - p], 1);
    }
    for (const z of [[z0 + p, z0 + p + .004], [z1 - p - .004, z1 - p]]) boxMesh(data, inner, [3.736, 3.744], z, 1);
    const handle = side === 0 ? b - .013 : a + .013;
    boxMesh(data, [handle - .006, handle + .006], [3.697, 3.708], [.965, 1.235], 2);
    for (const z of [.995, 1.205]) boxMesh(data, [handle - .004, handle + .004], [3.706, 3.731], [z - .006, z + .006], 2);
    const hinge = side === 0 ? a - .001 : b + .001;
    for (const z of [.34, 1.28, 2.22]) boxMesh(data, [hinge - .004, hinge + .004], [3.725, 3.733], [z - .035, z + .035], 0);
    // O vidro vem por último, como lâmina única.
    const corners = [[inner[0], 3.739, z0 + p], [inner[1], 3.739, z0 + p], [inner[1], 3.739, z1 - p], [inner[0], 3.739, z1 - p]];
    for (const i of [0, 1, 2, 0, 2, 3]) data.push(...corners[i], 0, -1, 0, 3);
    const buffer = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, buffer);
    gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(data), gl.STATIC_DRAW);
    return {buffer, count: data.length / 7};
  }

  const meshes = [doorMesh(0), doorMesh(1)];
  const screenQuad = gl.createBuffer();
  gl.bindBuffer(gl.ARRAY_BUFFER, screenQuad);
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
  const textures = {};

  function texture(image) {
    const result = gl.createTexture();
    gl.activeTexture(gl.TEXTURE1);
    gl.bindTexture(gl.TEXTURE_2D, result);
    for (const axis of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, axis, gl.CLAMP_TO_EDGE);
    for (const filter of [gl.TEXTURE_MAG_FILTER, gl.TEXTURE_MIN_FILTER]) gl.texParameteri(gl.TEXTURE_2D, filter, gl.LINEAR);
    gl.getError();
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, image);
    const failed = gl.getError() !== gl.NO_ERROR;
    gl.activeTexture(gl.TEXTURE0);
    if (failed) throw Error('Recorte não pôde ser carregado na placa de vídeo.');
    return result;
  }

  let loading = null;
  const portas = {
    ready: false,
    finish: {...L.DEFAULTS},
    // Só fica pronto com os três recortes; se um faltar, o panorama original continua valendo.
    load() {
      loading ||= Promise.all(L.FINISHES.luz.map(light => new Promise((resolve, reject) => {
        const image = new Image();
        image.onload = () => {
          try { textures[light.id] = texture(image); resolve(); }
          catch (error) { reject(error); }
        };
        image.onerror = () => reject(Error('Recorte indisponível: ' + light.file));
        image.src = light.file;
      }))).then(() => { portas.ready = true; });
      return loading;
    },
    draw(view, state, panorama) {
      if (!portas.ready) return;
      const {forward, right, up, spread} = L.basis(view);
      const finish = id => L.FINISHES[id].find(item => item.id === portas.finish[id]);
      const use = ({id, uniforms}) => {
        gl.useProgram(id);
        gl.uniform1i(uniforms.pano, 0);
        gl.uniform1i(uniforms.patchMap, 1);
        gl.uniform4fv(uniforms.rect, L.RECT);
        gl.uniform3fv(uniforms.forward, forward);
        gl.uniform3fv(uniforms.right, right);
        gl.uniform3fv(uniforms.up, up);
        gl.uniform2fv(uniforms.spread, spread);
      };
      const attribute = (id, name, size, stride, offset) => {
        const location = gl.getAttribLocation(id, name);
        gl.enableVertexAttribArray(location);
        gl.vertexAttribPointer(location, size, gl.FLOAT, false, stride, offset);
        return location;
      };
      gl.activeTexture(gl.TEXTURE1);
      gl.bindTexture(gl.TEXTURE_2D, textures[finish('luz').id]);
      gl.activeTexture(gl.TEXTURE0);
      gl.bindTexture(gl.TEXTURE_2D, panorama);

      use(patchProgram);
      gl.bindBuffer(gl.ARRAY_BUFFER, screenQuad);
      attribute(patchProgram.id, 'point', 2, 0, 0);
      gl.drawArrays(gl.TRIANGLES, 0, 3);

      use(doorProgram);
      const {uniforms} = doorProgram, glass = finish('vidro');
      gl.uniform3fv(uniforms.camera, L.CAMERA);
      gl.uniform3fv(uniforms.metal, finish('perfil').color);
      gl.uniform3fv(uniforms.tint, glass.tint);
      gl.uniform1f(uniforms.ribbed, glass.ribbed ? 1 : 0);
      gl.enable(gl.DEPTH_TEST);
      gl.clear(gl.DEPTH_BUFFER_BIT);
      let used = [];
      meshes.forEach((mesh, side) => {
        gl.bindBuffer(gl.ARRAY_BUFFER, mesh.buffer);
        used = [['position', 3, 0], ['normal', 3, 12], ['kind', 1, 24]]
          .map(([name, size, offset]) => attribute(doorProgram.id, name, size, 28, offset));
        gl.uniform2f(uniforms.hinge, L.DOORS[side].hinge, L.HINGE_Y);
        gl.uniform1f(uniforms.turn, side === 0 ? state.angle[0] : -state.angle[1]);
        gl.drawArrays(gl.TRIANGLES, 0, mesh.count);
      });
      for (const location of used) if (location > 0) gl.disableVertexAttribArray(location);
      gl.disable(gl.DEPTH_TEST);
    },
  };
  return portas;
};
