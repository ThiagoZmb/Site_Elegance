# Peças interativas (armário de giro) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: superpowers:executing-plans. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** No panorama da cozinha, o visitante abre as portas do armário segurando sobre elas e escolhe perfil, vidro e luz.

**Architecture:** Um recorte do panorama renderizado sem as portas (três estados de luz) é composto no shader atual. As portas são desenhadas no mesmo contexto WebGL, com a mesma projeção do shader, o que garante o alinhamento. Sem `three`: a geometria são caixas com medidas conhecidas.

**Tech Stack:** WebGL 1, JavaScript sem bibliotecas, Blender 5.2 (bpy), `node:test`.

**Spec:** `docs/superpowers/specs/2026-12-12-pecas-interativas-design.md`

## Global Constraints

- Câmera do panorama: (-0,05; 0,85; 1,55) m, voltada para +Y. Vista do visualizador: x = dx, y = dz, z = dy.
- `CAB_X = (-.57, .79)`, `CAB_Z = (.09, 2.47)`, perfil 26 mm, folhas entre y 3,730 e 3,754, dobradiça em y 3,729.
- Abertura máxima 100°. Toque: mais de 8 px antes de 200 ms é giro.
- Perfil: preto, bronze escuro (atual), champanhe, inox. Vidro: fumê bronze (atual), incolor, fumê cinza, canelado. Luz: desligada, quente 2700 K (atual), neutra 4000 K.
- Recorte, em pixels do panorama 8192×4096: x 3744–4528, y 1564–2740 (do topo).
- Peso extra carregado pela página abaixo de 800 KB.
- Um render por vez, trava `mkdir "$TEMP/elegance-render.lock"`.

## Review Focus

1. Trocar de ambiente com o dedo ainda na porta: a porta para e volta fechada na próxima visita.
2. Segundo dedo durante a abertura: a porta para e vira zoom.
3. Recorte ausente ou corrompido: aparece a foto com as portas, sem painel.
4. Celular em pé: o painel não cobre as portas e o botão alcança tudo.
5. Porta aberta girando o ambiente até ela sair da tela ou ficar atrás: nada de triângulos esticados.

---

### Task 1: Recortes sem portas

**Files:**
- Create: `tools/cozinha-recortes.py`
- Create: `dist/teste-360/cozinha-armario-{desligada,quente,neutra}.webp`

**Interfaces:**
- Produces: três imagens 784×1176, mesmo enquadramento do retângulo das Global Constraints.

- [ ] **Step 1:** Abrir `blender/cozinha-360.blend`; listar e apagar os objetos cujo nome começa com `Porta · `; luzes do armário = objetos `Armário · luz*` e `Armário · fita LED*` (fita recebe cópia própria do material, pois o LED é compartilhado). Aceitar `--draft` (amostras 12) e `--only <estado>`.
- [ ] **Step 2:** Imprimir os objetos à frente de y 3,73 cuja projeção cruza o curso das folhas. Se houver algum, gerar também `cozinha-armario-frente.png` (RGBA, só esses objetos).
- [ ] **Step 3:** Render com `use_border` e `use_crop_to_border` na câmera `Panorama`, 8192×4096, 20 amostras, AgX e exposição salvos no arquivo.
- [ ] **Step 4:** Conferir tamanho 784×1176 e olhar as três imagens: sem portas, luz coerente com o nome.
- [ ] **Step 5:** Commit `teste: recortes do armário sem portas`.

### Task 2: Lógica das portas

**Files:**
- Create: `dist/teste-360/portas-logica.js` (script clássico que define `globalThis.PortasLogica`)
- Test: `tools/test/portas.test.mjs` (carrega com `node:vm`)

**Interfaces (Produces):**
- `toViewer([x,y,z]) -> [x,y,z]`
- `project(p, {yaw,pitch,fov,aspect}) -> {x,y,front}` (x, y em NDC)
- `swing(side, angle, [x,y,z]) -> [x,y,z]` em coordenadas do Blender; `side` 0 esquerda, 1 direita; `angle` em radianos
- `hitDoor(ndcX, ndcY, view, angles) -> 0 | 1 | null`
- `createState() -> {angle:[0,0], dir:[1,1]}`; `hold(state, side, seconds)`; `release(state, side)`; `toggleTarget(state) -> 0 | MAX`
- `MAX = 100°`, `SPEED = 70°/s`, `FINISHES = {perfil:[{id,name,color}], vidro:[{id,name,tint,ribbed}], luz:[{id,name,file}]}`

- [ ] **Step 1: Testes que falham**
  - `toViewer([-.05, 3.73, 1.55])` = `[0, 0, 2.88]`.
  - Com `yaw=0,pitch=0,fov=1.16,aspect=1`, o ponto `[0,0,2.88]` projeta em (0,0) e `front > 0`.
  - `swing(0, MAX, [borda livre esquerda])` tem y < 3,4 (abre para a câmera); idem para a direita; a dobradiça não se move.
  - `hold` por 10 s para em `MAX` e inverte `dir`; novo `hold` por 0,5 s reduz o ângulo.
  - `hitDoor` no centro projetado de cada folha devolve 0 e 1; fora do armário devolve `null`; olhando para trás (`yaw=π`) devolve `null`.
  - `toggleTarget` com uma folha meio aberta = `MAX`; com as duas em `MAX` = 0.
- [ ] **Step 2:** `node --test tools/test/portas.test.mjs` → FAIL.
- [ ] **Step 3:** Implementar. `hitDoor`: projetar os 4 cantos da folha, ponto em polígono, ignorar folha com canto atrás da câmera, vence a mais próxima.
- [ ] **Step 4:** Rodar → PASS.
- [ ] **Step 5:** Commit `teste: lógica das portas de giro`.

### Task 3: Desenho 3D e recorte no panorama

**Files:**
- Create: `dist/teste-360/portas.js` (define `globalThis.createPortas(gl) -> {load():Promise, setFinish(kind,id), draw(view), ready}`)
- Modify: `dist/teste-360/index.html` (shader do panorama, `draw`, `setRoom`, `rooms.cozinha.piece = 'giro'`)

**Interfaces:**
- Consumes: tudo da Task 2.
- `view = {yaw, pitch, fov, aspect}`; `angles` vivem no estado da peça, zerado em `setRoom`.

- [ ] **Step 1:** Shader do panorama ganha o recorte (uniform com o retângulo em UV, borda suavizada de 6 px do panorama).
- [ ] **Step 2:** Portas: caixas para montantes, travessas, gaxetas, puxadores, fixações e dobradiças; vértice projetado com a mesma base `forward/right/up` e `spread` do shader, com recorte pelo w. Alumínio: cor do acabamento mais reflexo do panorama. Vidro: opaco, amostra o panorama com recorte no próprio raio vezes `tint`, mais reflexo de Fresnel; canelado desloca o raio em faixas verticais de 18 mm.
- [ ] **Step 3:** Restaurar programa, buffer e textura do panorama a cada quadro. Falha em `load()` deixa `ready = false` e nada muda na tela.
- [ ] **Step 4:** No Edge headless, portas fechadas com bronze e fumê: comparar captura com o panorama original na vista inicial, com zoom mínimo e máximo, tela em pé e deitada. Contornos coincidem.
- [ ] **Step 5:** Commit `teste: portas em 3D sobre o panorama da cozinha`.

### Task 4: Controles

**Files:**
- Modify: `dist/teste-360/index.html` (painel), `dist/teste-360/portas.js` (eventos)

**Interfaces:**
- O painel `#piece` aparece pelo marcador "+" quando `room.piece` e `piece.ready`. Elementos: `[data-perfil]`, `[data-vidro]`, `[data-luz]` com `aria-pressed`, e `#piece-open` ("Abrir portas" / "Fechar portas"), `#piece-close`.

- [ ] **Step 1:** Arbitragem do ponteiro: sobre uma porta, esperar 200 ms; andou mais de 8 px → gira; segundo dedo, soltar, cancelar ou trocar de ambiente → para.
- [ ] **Step 2:** Painel embaixo; em tela estreita ou baixa, compacto e sem cobrir as portas; o rodapé de texto some enquanto o painel está aberto.
- [ ] **Step 3:** Teste no navegador com eventos reais (CDP `Input.dispatchMouseEvent`): segurar 1 s abre ~49°; arrastar 100 px gira e não abre; botão abre e fecha; cada acabamento muda pixels na região; recorte com 404 não mostra painel; sem erros de JavaScript.
- [ ] **Step 4:** Rodar `node --test tools/test/*.test.mjs` e o teste dos 9 ambientes.
- [ ] **Step 5:** Commit `teste: controles do armário interativo`.

### Task 5: Revisão

- [ ] **Step 1:** Codex revisa o diff (somente leitura). Corrigir o que for real.
- [ ] **Step 2:** Medir o peso extra (< 800 KB), abrir o passeio para o dono aprovar. Sem push até ele pedir.
