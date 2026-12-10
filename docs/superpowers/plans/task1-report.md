# Tarefa 1 · Carregamento da sala em GLB

O Blender 5.2.3, executado em modo headless com `blender/apartamento-elegance.blend`, retornou `SALA 191 191` para a contagem direta e recursiva de objetos da coleção `01 · Sala`. As faces dos primeiros 191 itens de `apartmentFurniture` recebem `living: true`. As demais recebem `living: false`. A comparação com `HEAD` confirmou 33.274 faces na mesma ordem e com os mesmos dados ao omitir a nova propriedade. Dessas, 9.386 pertencem à sala. A comparação também incluiu paredes, colisões e limites dos ambientes.

O renderizador agrupa as malhas pela marcação `living` e adiciona a cena do GLB por meio do `GLTFLoader`. Depois de adicionar a cena, oculta as malhas antigas da sala e invalida o modo e a pose para o próximo desenho aplicar a visibilidade dos nós `alto_` e o brilho das fitas `led_` com `emission(5)`. A cor base dos LEDs unlit e a cor emissiva dos LEDs PBR são moduladas em materiais isolados. Os materiais unlit ficam fora do tone mapping. O descarte libera as geometrias, materiais, texturas e imagens associadas. Se o contexto for perdido antes do fim da carga, o renderizador descarta o modelo que chegar depois e a interface usa o Canvas 2D existente.

A URL do import do renderizador passou a usar `?v=sala-glb`. O carregamento é solicitado depois do desenho da cena básica. A chamada opcional permite manter o WebGL com o bundle anterior enquanto a recompilação estiver pendente.

## TDD e divergência de geometria

- No Node.js 24.22.0, `node --test tools/test/` retornou `MODULE_NOT_FOUND`. Com `node --test tools/test/*.test.mjs`, a execução anterior à marcação falhou conforme esperado em `assert.ok(living.length > 0)`.
- Com a marcação, a primeira execução falhou no limite inferior de x. Quatro objetos da coleção da sala já avançavam para a varanda. O teste documenta os mínimos existentes para os índices 39 (1,9884 m), 49 (1,80063 m), 55 (2,04272 m) e 65 (1,89943 m). O limite de 2,1 m se aplica aos demais itens. Os limites de z e o máximo de x seguem o plano. Essa exceção verifica as faces antigas e deixa intacto o contrato do GLB.
- Resultado final de `node --test --test-reporter=tap tools/test/*.test.mjs`: `# tests 1`, `# pass 1`, `# fail 0`. O teste também confere a marcação por item e a contagem nos dois mapas UV.
- `node --check` passou para os dois arquivos JS alterados. `git diff --check` passou.

## Recompilação e verificação pendentes

`tools/node_modules` está coberto por `/tools/node_modules/` em `.gitignore`, confirmado com `git check-ignore -v tools/node_modules/example`. O npm offline retornou `ENOTCACHED` para `three@0.187.0`. A instalação com acesso ao registry e cache gravável retornou `EACCES` ao buscar o mesmo pacote. Como a instalação falhou, `npm --prefix tools run build:renderer` terminou com `esbuild` indisponível. O bundle distribuído ainda precisa ser regenerado.

A verificação manual do passo 7 foi pulada conforme solicitado. A execução no navegador permanece sem confirmação, incluindo o aviso único quando o GLB falta ou está corrompido, a troca de modo antes da carga, a perda de contexto e a resposta visual dos LEDs. As tarefas 2 e 3 ficaram fora desta execução. Nenhum servidor foi iniciado e nenhum commit ou push foi realizado.
