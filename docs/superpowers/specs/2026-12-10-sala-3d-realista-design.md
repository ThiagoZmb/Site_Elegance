# Showroom 3D realista: piloto na sala

## Intenção
O dono da Elegance Alumínio considera a qualidade do 3D do showroom (`dist/showroom.html`) muito baixa.
Melhorar isso substancialmente é o primeiro passo da construção do novo site.
Começamos pela sala; o resto do apartamento só é feito depois que o dono aprovar o nível da sala.

## Meta visual
`dist/assets/visita/sala.webp` (a "Vista decorada" da sala): sofá estofado com almofadas e manta,
tapete com trama, mesa de centro em madeira com objetos, Estante Evidence com perfis finos escuros,
prateleiras de madeira, fita de LED quente e objetos decorativos, plantas com folhas, cortina, luz
natural vinda da janela. É a referência de materiais, formas e luz; não precisa ser idêntica.
(Proposta do assistente, a confirmar pelo dono.)

## Objetivos
- Na sala, em "Vista geral" e em "Caminhar", móveis com formato realista, texturas nítidas e luz
  com sombras suaves.
- A Estante Evidence é a peça de maior cuidado, por ser o produto exposto.

## Fora do escopo
- Outros ambientes (ficam como estão neste piloto).
- Mudar layout da página, textos, catálogos ou a "Vista decorada".

## Seria uma falha
- Ficar bonito no Blender e continuar parecido com hoje no navegador.
- Travar no computador do dono (vídeo integrado AMD Radeon) ou em celular comum.
- Quebrar os pontos numerados, o modo caminhar (incluindo colisões), a rotação/zoom ou as outras
  interações que existem hoje.

## Restrições
- Site estático, publicado pelo GitHub Pages; sem servidor.
- Blender 5.2.3 em `C:\Program Files\Blender Foundation\Blender 5.2\blender.exe`. Não há Python
  instalado fora do Blender. Node disponível.
- Código do renderizador em `tools/showroom-renderer.mjs` (three 0.187.0), empacotado com
  `npm run build:renderer` em `tools/`.

## Como é hoje
- A geometria é uma lista de ~33 mil faces de quatro pontos (`dist/showroom.js` gera a arquitetura;
  `tools/modelar-apartamento.py` gera os móveis em `dist/assets/showroom/mobiliario.js`).
- Luz e material são pré-calculados (`tools/bake-showroom.py`) em um atlas de 3072 px na vista geral
  e 6144 px no modo caminhar. Na vista geral, metade das faces tem 4 px ou menos no lado maior.
- Há um renderizador three.js e um alternativo em Canvas 2D para quando não há WebGL2.

## Abordagens
1. **Só materiais e luz** nos móveis atuais. Rápido, mas as formas continuam retas.
2. **Materiais, luz e móveis refeitos, começando pela sala** — escolhida pelo dono. Muito mais
   trabalho, e é o que muda de fato a aparência.

## Como construir (decisão do assistente)
- Modelar a sala no Blender com malhas detalhadas e materiais PBR, com luz e sombra pré-calculadas
  em texturas próprias da sala.
- Exportar como GLB comprimido e carregar no renderizador three.js, no lugar das faces antigas da
  sala. O restante do apartamento continua no formato atual.
- O alternativo em Canvas 2D continua mostrando a versão antiga.
- A sala carrega depois da cena básica; se falhar, a versão antiga permanece visível.
- Limite: até 8 MB a mais de download.
- Modelos e texturas: feitos no Blender ou de fontes com licença livre (CC0), com a origem anotada.

## Divisão de trabalho
O Codex implementa; o Claude coordena, revisa, integra e confere no navegador.

## Aprovação do piloto
Capturas de tela antes e depois, nas duas vistas, e o dono testando no navegador dele.

## Decisões do assistente após a revisão
- Os móveis mantêm a posição e a área ocupada hoje, para preservar colisões, pontos numerados e o
  enquadramento do modo caminhar.
- Desempenho mínimo: 30 quadros por segundo nas duas vistas no computador do dono (Chrome) e em um
  celular intermediário. A sala detalhada aparece em até 5 segundos numa conexão de 20 Mbps.

## Aprovação do dono (10/12/2026)
Plano aprovado. Sem fotos ou medidas reais enviadas: a "Vista decorada" é a referência, inclusive
para a Estante Evidence.

## Acréscimo: alta resolução de perto (pedido do dono em 10/12/2026)
- Ao ver a cozinha de perto no modo "Caminhar", o dono achou as texturas muito ruins e pediu alta resolução.
- Escopo ampliado: nitidez de perto no apartamento inteiro (piso, paredes, bancadas, armários,
  estofados), além da sala nova.
- Como (decisão do assistente): texturas fotográficas CC0 que se repetem em escala real, projetadas
  em coordenadas do mundo, combinadas com a iluminação já pré-calculada (sem refazer os atlas).
- Limite de download passa de 8 MB para 20 MB no total (decisão do assistente), com as texturas
  carregando depois da cena básica.

## A critério de quem constrói
Objetos decorativos exatos, resolução de cada textura dentro do limite, método de compressão,
organização dos scripts.
