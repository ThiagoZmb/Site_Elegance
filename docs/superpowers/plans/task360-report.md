# Protótipo Sala 360° · Elegance Alumínio

A sala usa a referência `dist/assets/visita/sala.webp` para a composição. A posição da câmera panorâmica é (0,63 m, −0,09 m, 1,62 m). A câmera da foto é independente e enquadra a Evidence, o sofá, a mesa de centro e o canto de jantar. A Evidence tem três módulos de 994 mm entre eixos, perfis de alumínio com 28 × 32 mm, quatro níveis iluminados, frentes de gaveta e canais com difusores. As proporções foram estimadas pela imagem.

## Reprodução

Execute na raiz do repositório com os arquivos CC0 locais na pasta temporária fornecida.

```powershell
$env:BLENDER_USER_RESOURCES = Join-Path $env:TEMP 'sala-blender-user'
& 'C:/Program Files/Blender Foundation/Blender 5.2/blender.exe' -b -Y --factory-startup --python-exit-code 1 --python tools/sala-360.py
```

Passe `-- --assets CAMINHO` se o diretório que contém `assets360` e `tex` mudar. `-- --draft --tag NOME` gera as duas prévias no diretório temporário, `-- --only foto` ou `-- --only pano` gera uma saída e `-- --cpu` seleciona a CPU. O Blender abre com execução automática desabilitada e usa as bibliotecas dos modelos como dados. A cena é construída em memória. O script detecta HIP, usa Cycles com AgX e denoising e ajusta a qualidade WebP para o teto de 4.000.000 de bytes do panorama.

## Iterações inspecionadas

1. **Primeira prévia.** A pedra xadrez dominava a sala, a mesa de centro era branca na textura original e as faixas dos LEDs clareavam demais o fundo da estante. A lente também cortava quase todo o sofá.
2. **Segunda prévia.** Placas claras com juntas discretas e a mesa em nogueira aproximaram a paleta da referência. Revelei sofá e jantar e completei a parede oposta com porta, quadro e ripas. As linhas especulares no piso e a vista urbana ao nível da rua ainda denunciavam a cena.
3. **Terceira prévia.** Aumentei a rugosidade mínima, troquei a vista por edifícios abaixo da varanda e céu HDRI, modelei a manta no braço do sofá e fechei o enquadramento da foto. Para o render de entrega, clareei os tecidos, atenuei o relevo do painel, acrescentei uma almofada e reequilibrei os objetos nas prateleiras.

A composição, a sequência de materiais e o brilho dos LEDs seguem a referência. O sofá, a mesa e as cadeiras têm os desenhos dos ativos disponíveis. A vista da cidade é simplificada e a referência tem mais microdetalhe nos tecidos, plantas e objetos decorativos. As dimensões da Evidence precisam de conferência com o produto físico para uso comercial.

## Entrega e validação

- Panorama equiretangular `dist/teste-360/sala.webp` com 6.144 × 3.072 e 1.686.772 bytes. Foto `dist/teste-360/sala-foto.webp` com 1.920 × 1.080 e 217.658 bytes. Conferi as dimensões no cabeçalho WebP e inspecionei os dois renders. A foto foi gravada após 3min22s e o panorama após 21min35s de execução total, ambos via HIP na Radeon integrada.
- No Edge headless com SwiftShader e servidor HTTP restrito ao loopback, conferi os arquivos finais, a projeção WebGL, o hotspot sobre a Evidence, o arraste, o zoom pela roda e por pinça, a abertura em formato retrato e o acesso à foto. O Edge headless recusou a entrada em tela cheia e o visualizador mostrou a mensagem de indisponibilidade. O navegador de teste e o servidor foram encerrados.
- O mesmo panorama mostra a manta, o sofá inteiro e o céu ao girar em direção à varanda. Os edifícios geométricos, as folhas angulares e o painel com veio mais contrastado são diferenças visíveis em relação à referência.

## Rodada de texturas e materiais

A referência visual desta rodada foi `dist/assets/visita/sala.webp`. A disposição, a iluminação, as câmeras principais e a geometria da cena foram preservadas. A rodada usou somente os arquivos locais.

- Comparei visualmente os mapas de cor de `tex2`, as amostras PBR iluminadas em Cycles e os recortes da sala. O primeiro teste com Wood060 produziu poros fortes e um aspecto de madeira desgastada. Nos recortes com Wood027, o veio ficou mais fino e a madeira mais próxima do acabamento acetinado da referência. O painel usa UVs em metros com veio vertical e lâminas espelhadas em pares. A estante, as gavetas e os tampos usam o mesmo mapa, com o veio no sentido longitudinal.
- O tecido Fabric062 usa mapas de cor, rugosidade e normais tangentes para a trama. Mantive o desenho das ilhas UV dos modelos têxteis e normalizei a densidade pela área física. O tapete combina Carpet016 com tranças, desvio irregular e relevo procedural. A primeira trança parecia uma série de ondas idênticas. O recorte revisto mostra fios cruzados e variação entre os cordões.
- O piso usa a granulação mineral de Concrete034 com contraste reduzido e um esmalte acetinado. Como as juntas já vêm da geometria, Tiles107 repetiria as divisões dentro das placas. As paredes receberam Plaster001. Cerâmica e alumínio receberam variação de rugosidade e microrrelevo.
- A cadeira usa poros e rugosidade procedurais para evitar a costura quadriculada de Leather034A. Uma máscara por componentes aplica o couro aos assentos e encostos e preserva o acabamento dos pés. A máscara inicial por altura cortava a cor no meio da cadeira.
- Os quadros receberam impressões abstratas procedurais com grão no papel, bordas de tinta irregulares e camadas de pigmento. As folhas têm nervuras, variação de cor e translucidez. De perto, a silhueta facetada das folhas e as dobras do estofado ainda revelam os modelos existentes. As fibras da juta e o reboco também são mais regulares que os da foto.

Para reproduzir esta rodada, execute o mesmo comando de Blender da seção Reprodução com a pasta `tex2` ao lado de `assets360`. O panorama agora usa 8.192 × 4.096 e limite de 6.000.000 de bytes. A versão móvel de 4.096 × 2.048 é derivada do mesmo render. A página usa a versão móvel quando o limite WebGL é menor que 8.192 ou quando a versão maior falha ao carregar. No Windows, `-- --only texturas` renderiza 12 recortes de 600 × 400 em `%TEMP%/elegance-sala-360/texturas` e monta a prancha WebP com legendas em português. `-- --only prancha` remonta a prancha a partir dos recortes já renderizados.

| Arquivo em `dist/teste-360` | Dimensões | Bytes |
| --- | ---: | ---: |
| `sala.webp` | 8.192 × 4.096 | 2.394.246 |
| `sala-4096.webp` | 4.096 × 2.048 | 677.854 |
| `sala-foto.webp` | 1.920 × 1.080 | 188.402 |
| `texturas.webp` | 2.496 × 1.520 | 343.388 |

Conferi o cabeçalho e a aparência dos renders finais. O panorama levou cerca de 31 minutos em Cycles via HIP. No Edge headless com SwiftShader e arquivos locais, confirmei o carregamento WebGL a 8.192 px, a seleção de 4.096 px com limite simulado em retrato e a recuperação após simular falha do arquivo de 8.192 px. Os testes de lógica também cobriram o redimensionamento para um limite de 2.048 px. A validação móvel foi por simulação em navegador desktop.
