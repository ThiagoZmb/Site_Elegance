# Tarefa 3 · Texturas de perto no showroom

O renderer WebGL projeta albedo fotográfico repetível em coordenadas do mundo. A projeção triplanar pondera os três eixos pela normal da superfície. Cada material divide o albedo pela média RGB linear do WebP para modular o detalhe sobre a cor e a iluminação assadas. A projeção usa períodos diferentes para trama, madeira, pedra, pisos e reboco. Ajustei a escala e reduzi o contraste do padrão cerâmico após ver a primeira captura da cozinha.

Nas faces do modelo base, a classificação usa `face.material` para os móveis, a cor e altura do piso para distinguir madeira e cerâmica, e a cor e grupo para o reboco. O shader suaviza os riscos assados com quatro amostras adicionais limitadas aos UVs de cada face. As juntas geométricas antigas do piso são ocultadas quando as seis texturas terminam de carregar. As superfícies reflexivas, translúcidas e o material próprio do roupeiro continuam com seu tratamento específico.

Os seis mapas Color têm 1024 ou 2048 pixels por lado e usam mipmaps trilineares e a anisotropia máxima disponível. Os mapas do GLB também usam mipmaps e anisotropia. Os atlas antigos mantêm a filtragem linear para evitar que os mipmaps de um empacotamento com margens estreitas misturem faces vizinhas. Normal e roughness não foram baixados pelo site. Mantive os materiais assados da sala como unlit.

O carregamento dos WebPs começa após o primeiro desenho da cena. Se algum arquivo falhar, o renderer descarta os demais mapas de detalhe, avisa no console e mantém a aparência base. A entrega preserva os atlas, `mobiliario.js`, a geometria de colisão, os controles e o caminho Canvas 2D.

## Sala

- Reexportei o GLB com nomes de material por tipo de superfície. O renderer reconhece madeira, tecido e pedra, mantendo os mapas assados compartilhados entre os materiais de cada lote.
- As cortinas receberam um mapa próprio e uma contribuição difusa quente nos texels escuros. O exportador também reconhece os sufixos numéricos de materiais do Blender. Atribuí o material de tecido aos dois grupos de triângulos das cortinas no GLB entregue.
- Os cabos, canoplas, discos de bronze e difusores dos pendentes da sala estão nos nós `alto_Pendentes` e `alto_Difusores quentes`. Ambos aparecem em Caminhar e são ocultados na Vista geral.

## Tamanho e verificação

| Arquivo | Bytes |
| --- | ---: |
| GLB da sala | 3.992.452 |
| Seis WebPs de detalhe | 3.998.832 |
| Total | 7.991.284 |

- Os três testes de `node --test tools/test/*.test.mjs` passaram. A cobertura inclui a classificação de faces com a geometria real, os limites do GLB, o material das cortinas e os nós dos pendentes. `git diff --check` passou.
- Executei `npm run build:renderer` em `tools/`. O CLI do esbuild retornou acesso negado ao consultar um diretório ancestral no Windows. Gerei `dist/assets/showroom/renderer.mjs` pela API local da mesma versão do esbuild, com as opções do script npm e leitura dos módulos pelo Node.
- Conferi a ilha no modo Caminhar no Edge headless com WebGL2 via SwiftShader, incluindo a comparação da mesma câmera com e sem os mapas. Também conferi o topo da cortina na sala e a ausência dos pendentes da sala na Vista geral. Uma resposta HTTP 404 intencional para Wood049 manteve a cena base em WebGL e gerou o aviso de textura indisponível.
- A captura [task3-cozinha.png](task3-cozinha.png) mostra a ilha, o piso, a marcenaria e as banquetas. O servidor local foi encerrado após a sessão. O teste em SwiftShader não mede a taxa de quadros no computador do proprietário ou em dispositivos móveis.
