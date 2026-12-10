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
