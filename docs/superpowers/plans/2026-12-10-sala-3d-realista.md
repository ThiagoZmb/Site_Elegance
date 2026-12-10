# Sala 3D realista Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Substituir os móveis da sala no showroom 3D por um modelo realista feito no Blender.

**Architecture:** Um GLB só da sala (`dist/assets/showroom/sala.glb`) é carregado pelo renderizador three.js depois da cena básica; quando chega, as faces antigas da sala são escondidas. O resto do apartamento e o alternativo em Canvas 2D não mudam.

**Tech Stack:** Blender 5.2.3 (Python embutido), three 0.187.0 + GLTFLoader, esbuild 0.28.2, `node --test`.

**Spec:** `docs/superpowers/specs/2026-12-10-sala-3d-realista-design.md`

**Execução:** o Codex implementa; o Claude revisa cada tarefa e confere no navegador.

## Global Constraints

- Site estático (GitHub Pages), sem servidor. Caminhos relativos.
- Até 8 MB a mais de download.
- 30 quadros por segundo no computador do dono (AMD Radeon integrada, Chrome) e em celular intermediário; sala detalhada em até 5 s a 20 Mbps.
- Móveis mantêm posição e área ocupada. Não alterar `solids`, `rooms`, posições de produtos, layout da página, textos, catálogos nem a "Vista decorada".
- Não regenerar `mobiliario.js` nem os atlas (`planta.webp`, `interior.webp`, `*-uv.json`): a contagem de faces precisa continuar igual.
- Referência visual: `dist/assets/visita/sala.webp`. A Estante Evidence é a peça de maior cuidado.
- Modelos e texturas próprios ou CC0, com a origem anotada em `blender/FONTES.md`.
- Blender: `"C:\Program Files\Blender Foundation\Blender 5.2\blender.exe"`. Não há Python no sistema.
- Commits no ramo `novo-site-elegance`; sem push.

## Review Focus

- `sala.glb` ausente ou corrompido: a sala antiga continua visível, só um `console.warn`. (Tarefa 1)
- Sem WebGL2 ou contexto perdido: Canvas 2D com a sala antiga, sem erro, mesmo que o GLB chegue depois. (Tarefa 1)
- Usuário troca para "Caminhar" antes do GLB chegar: ao chegar, a visibilidade de paredes e teto fica correta para o modo atual. (Tarefa 1)
- Acionar a Estante Evidence continua reduzindo a luz das fitas. (Tarefas 1 e 2)
- Nada duplicado ou piscando por sobreposição entre móvel antigo e novo. (Tarefa 3)

## Contrato do GLB

- Coordenadas iguais às do site: Y para cima, em metros, sem transformação extra no carregamento. Área da sala: x 2.2–8.35, z 5.2–10.
- Nós cujo nome começa com `alto_` (painel ripado, quadro, o que hoje é `group 7`) ficam visíveis só no modo "Caminhar".
- Nós cujo nome começa com `led_` são as fitas da estante (hoje `group 5`).
- Superfícies foscas: luz e sombra assadas na textura, material `KHR_materials_unlit`. Metal e vidro: PBR, iluminados pelo `scene.environment`.
- Texturas WebP. Compressão de geometria só se necessária para o limite, com o decodificador incluído no pacote.
- Contém apenas o que hoje está na coleção `01 · Sala` do `.blend`. Piso, paredes e janelas continuam sendo os atuais.

---

### Task 1: Carregar a sala em GLB e esconder a antiga

**Files:**
- Modify: `dist/showroom.js` (`makeApartment`, `enableThreeRenderer`)
- Modify: `tools/showroom-renderer.mjs`
- Rebuild: `dist/assets/showroom/renderer.mjs` (`cd tools && npm install && npm run build:renderer`)
- Create: `tools/test/sala-faces.test.mjs`

**Interfaces:**
- Produces: em `dist/showroom.js`, `const livingRoomItems = <N>` e a propriedade `living: boolean` em cada face; `true` só para os primeiros N itens de `apartmentFurniture` (N = número de objetos da coleção `01 · Sala`, que o `modelar-apartamento.py` cria primeiro).
- Produces: no objeto devolvido por `createShowroomRenderer`, `loadLivingRoom(url: string): Promise<void>`. Rejeita se o download ou a leitura falhar; não faz nada se o renderizador já foi descartado.

- [ ] **Step 1: Escrever o teste que falha** em `tools/test/sala-faces.test.mjs`. Carregar o modelo como `tools/export-showroom.cjs` faz (via `vm`, rodando `makeApartment()`), e verificar:

```js
const living = faces.filter(f => f.living);
assert.ok(living.length > 0);
for (const f of living) for (const [x, , z] of f.points) {
  assert.ok(x >= 2.1 && x <= 8.45 && z >= 5.1 && z <= 10.1);
}
const uv = JSON.parse(readFileSync('dist/assets/showroom/showroom-uv.json'));
assert.equal(faces.length, uv.faces.length);
```

- [ ] **Step 2: Rodar** `node --test tools/test/` na raiz. Esperado: FAIL em `living.length > 0`.
- [ ] **Step 3: Marcar as faces** em `makeApartment`. Obter N abrindo `blender/apartamento-elegance.blend` em modo `-b` e contando os objetos da coleção `01 · Sala`.
- [ ] **Step 4: Rodar o teste.** Esperado: PASS.
- [ ] **Step 5: Implementar `loadLivingRoom`.** Incluir `living` na chave de agrupamento das malhas; adicionar o GLB à cena com `GLTFLoader`; só depois de carregado, esconder as malhas `living`; invalidar `renderMode` e `lastPose` para o próximo `draw` aplicar `alto_` e a emissão de `led_` (`emission(5)`). Materiais unlit com `toneMapped = false`. `dispose()` libera o GLB. A visibilidade do modo não pode reexibir malhas `living` escondidas.
- [ ] **Step 6: Chamar em `enableThreeRenderer`:** `engine.loadLivingRoom('assets/showroom/sala.glb?v=1').then(() => render()).catch(error => console.warn('Sala detalhada:', error.message))`. Atualizar o `?v=` do import de `renderer.mjs`.
- [ ] **Step 7: Recompilar e conferir no navegador** sem o `sala.glb`: sala antiga visível nos dois modos, um aviso no console, nenhum erro.
- [ ] **Step 8: Commit** `feat: carregar a sala do showroom a partir de um GLB`.

### Task 2: Modelar a sala no Blender e exportar o GLB

**Files:**
- Create: `tools/sala-realista.py` (uso: `blender -b -P tools/sala-realista.py -- dist/assets/showroom/sala.glb blender/sala-realista.blend`)
- Create: `dist/assets/showroom/sala.glb`, `blender/sala-realista.blend`, `blender/FONTES.md`
- Create: `tools/test/sala-glb.test.mjs`

**Interfaces:**
- Consumes: o "Contrato do GLB" acima; as posições e medidas das peças em `tools/modelar-apartamento.py`, linhas 167–333.
- Produces: `dist/assets/showroom/sala.glb`.

- [ ] **Step 1: Escrever o teste que falha** em `tools/test/sala-glb.test.mjs`, lendo o bloco JSON do GLB:

```js
assert.ok(statSync(path).size <= 8 * 1024 * 1024);
assert.ok(json.nodes.some(n => n.name?.startsWith('alto_')));
assert.ok(json.nodes.some(n => n.name?.startsWith('led_')));
assert.ok(json.extensionsUsed.includes('KHR_materials_unlit'));
assert.ok(triangles <= 250000);
// limites dos acessores POSITION, já com as transformações dos nós
// 1.75: folhagem e cortinas da coleção atual avançam para a varanda
assert.ok(min[0] >= 1.75 && max[0] <= 8.45 && min[2] >= 5.1 && max[2] <= 10.1);
```

- [ ] **Step 2: Rodar** `node --test tools/test/`. Esperado: FAIL por arquivo inexistente.
- [ ] **Step 3: Modelar,** nesta ordem de cuidado: Estante Evidence (perfis finos de alumínio escuro, prateleiras de madeira com veio, fitas de LED quentes, vasos, livros, plantas pendentes); sofá (volumes macios, costuras, almofadas, manta); mesa de centro e objetos; tapete com trama; cortinas; plantas com folhas; pendentes, aparador e quadro.
- [ ] **Step 4: Iluminar e assar** no Cycles: luz natural vindo das janelas (z ≈ 9.83) e da varanda, luz quente das fitas e pendentes, sombras de contato no tapete e nos móveis. Atlas de até 2048 px.
- [ ] **Step 5: Exportar e rodar o teste.** Esperado: PASS.
- [ ] **Step 6: Renderizar uma prévia** da câmera do modo caminhar (x 7.22, y 1.6, z 8.69) para `blender/previa-sala.png` e comparar com `dist/assets/visita/sala.webp`; ajustar até materiais e luz se aproximarem.
- [ ] **Step 7: Commit** `feat: sala realista do showroom em GLB`.

### Task 3: Integrar e conferir no navegador

**Files:**
- Modify: `tools/sala-realista.py` e `tools/showroom-renderer.mjs` (somente ajustes)
- Rebuild: `sala.glb`, `renderer.mjs`

**Interfaces:**
- Consumes: Tarefas 1 e 2.

- [ ] **Step 1: Rodar** `node --test tools/test/`. Esperado: tudo PASS.
- [ ] **Step 2: Conferir em "Vista geral" e "Caminhar":** sala nova aparece em até 5 s; nada duplicado ou piscando; pontos numerados no lugar; girar, zoom e caminhar com colisões como antes; Estante Evidence acende e apaga; demais ambientes iguais; fluidez.
- [ ] **Step 3: Conferir as falhas:** renomear `sala.glb` temporariamente (sala antiga aparece); trocar para "Caminhar" durante o carregamento com rede lenta.
- [ ] **Step 4: Ajustar cor e exposição** até a sala nova combinar com os ambientes vizinhos, sem parecer recortada.
- [ ] **Step 5: Pedir ao dono** para comparar o antes e depois no navegador dele. Os outros ambientes só começam após a aprovação.
- [ ] **Step 6: Commit** `fix: ajustes de integração da sala realista`.
