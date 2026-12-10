# Tarefa 2 · Modelagem e exportação da sala

A sala parte da coleção `01 · Sala` do apartamento editável para manter as posições e a área ocupada pelos móveis. Na Evidence, a estrutura fina de alumínio escuro recebeu travessas superiores, frentes de armário em madeira, fundos claros, cerâmicas torneadas, livros com miolo e lombada e duas jiboias pendentes com folhas individuais. O sofá ganhou vivo ajustado à superfície dos assentos e franja na manta. A mesa recebeu acabamento de nogueira e ramos de eucalipto no vaso, o tapete ganhou trama em tom de juta e os pendentes passaram a ter discos de bronze com difusores quentes.

A iluminação no Cycles combina áreas grandes na janela e na varanda, luz linear âmbar na Evidence e luz quente dos pendentes. A luz direta e indireta, inclusive o contato com o tapete, foi assada em quatro atlas. Três têm 2048 × 2048 px e o atlas de painéis e quadro tem 1536 × 1536 px. O gerador grava a aparência final com AgX antes da codificação WebP, para os materiais `KHR_materials_unlit` que o renderizador exibe com `toneMapped = false`. O alumínio e o bronze usam materiais PBR. Os painéis e o quadro usam `alto_` e as fitas usam `led_Evidence`. O carregador existente pode escurecer o material das fitas. A luz indireta gravada nas texturas é fixa.

## Reproduzir

Na raiz do repositório, com o Blender 5.2.3:

```powershell
& 'C:/Program Files/Blender Foundation/Blender 5.2/blender.exe' -b --python-exit-code 1 -P tools/sala-realista.py -- dist/assets/showroom/sala.glb blender/sala-realista.blend
node --test --test-reporter=tap tools/test/*.test.mjs
```

O `blender/sala-realista.blend` mantém as peças, os materiais procedurais, as câmeras e as luzes editáveis. O GLB contém somente os móveis e acessórios. Piso, paredes, janelas e iluminação de referência servem ao bake e à composição das prévias. A procedência está em `blender/FONTES.md`.

## Comparação visual

- `blender/previa-sala.png` mostra a câmera de Caminhar, posição (7,22, 1,60, 8,69) em coordenadas do site.
- `blender/previa-sala-overview.png` mostra a composição isométrica aberta vista de cima, com os nós `alto_` ocultos.
- As duas imagens finais foram renderizadas após reimportar o GLB exportado, com transformação Standard para exibir as cores já assadas. A arquitetura e o ambiente PBR nas imagens são os do estúdio de referência do Blender.
- A comparação com `dist/assets/visita/sala.webp` levou à redução da luz difusa que lavava a madeira, maior definição do veio e da trama, recorte mais quente sob as prateleiras, ajuste das costuras e do caimento da manta à curva do sofá, luz de preenchimento no topo das cortinas e suavização do ruído do bake. A prévia mantém a perspectiva do showroom e a organização da sala existente.

## Verificação

Antes da implementação, o teste novo falhou com `ENOENT` para `sala.glb`. A verificação cobre o limite de download, a contagem de triângulos, os limites no espaço global do glTF, os atlas WebP embutidos e a presença dos nós de visibilidade e de iluminação.

A validação de desempenho nos dispositivos e o teste interativo de visibilidade e iluminação no showroom pertencem à Tarefa 3. Não houve downloads, servidor, commit ou push.


## Resultado final

| Métrica | Resultado |
| --- | ---: |
| GLB | 3.931.592 bytes (3,75 MiB) |
| Geometria | 53.352 triângulos |
| Limites em x | 1,80063 a 7,83625 m |
| Limites em z | 5,18100 a 9,67817 m |
| Prévia por câmera | 1440 × 900 px |

O GLB usa WebP embutido e geometria sem compressão adicional. O teste final retornou:

```text
# tests 2
# pass 2
# fail 0
```

Na inspeção final, o sombreado no topo de algumas pregas da cortina ficou mais marcado que na referência fotográfica. As duas prévias mostram o caimento corrigido da manta, com a trama e as franjas visíveis na vista isométrica.
